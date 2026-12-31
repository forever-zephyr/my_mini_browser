package org.minibrowser.mmb.dev;

import android.content.ContentProviderClient;
import android.content.Context;
import android.net.Uri;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import java.io.*;
import java.util.concurrent.*;

// Configuration exports and attachments share one bounded output worker.
// Only this worker touches the descriptor, even when the UI cancels a save.
final class DocumentOutput {
    interface Source { int read(byte[] bytes) throws IOException; }
    private final CancellationSignal signal=new CancellationSignal();
    static final int TIMEOUT=30000;
    final long started=SystemClock.elapsedRealtime();
    private volatile long deadline;

    DocumentOutput(boolean attachment) {
        deadline=started+TIMEOUT+(attachment?AttachmentTransfer.RECEIVE_TIMEOUT:0);
    }
    long remaining() { return deadline-SystemClock.elapsedRealtime(); }
    void cancel() { signal.cancel(); }
    void check() throws IOException {
        signal.throwIfCanceled();
        if (remaining()<=0) throw new IOException("Document write timed out");
    }
    void write(Context app,Uri uri,Source source,int length) throws Exception {
        check();
        deadline=Math.min(deadline,SystemClock.elapsedRealtime()+TIMEOUT);
        try (ContentProviderClient provider=app.getContentResolver().acquireUnstableContentProviderClient(uri)) {
            if (provider==null) throw new IOException();
            check();
            try (ParcelFileDescriptor target=provider.openFile(uri,"wt",signal)) {
                if (target==null) throw new IOException();
                try {
                    check();
                    copy(target,source,length);
                    check();
                    if (target.canDetectErrors()) target.checkError();
                } catch (Exception error) {
                    // A reliable pipe must distinguish a cancelled prefix from valid EOF.
                    if (target.canDetectErrors()) target.closeWithError("Document write interrupted");
                    throw error;
                }
            }
        }
    }
    private void copy(ParcelFileDescriptor target,Source source,int length) throws Exception {
        FileDescriptor fd=target.getFileDescriptor();
        int mode=Os.fstat(fd).st_mode;
        boolean regular=OsConstants.S_ISREG(mode);
        StructPollfd poll=new StructPollfd();
        poll.fd=fd;
        poll.events=(short)OsConstants.POLLOUT;
        StructPollfd[] fds={poll};
        byte[] block=new byte[65536];
        for (;;) {
            check();
            int count=source.read(block);
            if (count==-1) break;
            if (count<=0 || count>length) throw new IOException();
            int offset=0;
            while (offset<count) {
                check();
                int chunk=count-offset;
                if (!regular) {
                    if (Os.poll(fds,200)==0) continue;
                    if ((poll.revents&(OsConstants.POLLERR|OsConstants.POLLHUP))!=0 ||
                        (poll.revents&OsConstants.POLLOUT)==0) throw new IOException();
                    // One writer. Keep each pipe write within Linux PIPE_BUF.
                    chunk=Math.min(chunk,4096);
                }
                int written;
                try { written=Os.write(fd,block,offset,chunk); }
                catch (android.system.ErrnoException e) {
                    if (!regular && e.errno==OsConstants.EAGAIN) continue;
                    throw e;
                }
                if (written<=0) throw new IOException();
                offset+=written;
            }
            length-=count;
        }
        if (length!=0) throw new IOException();
        if (regular) Os.fsync(fd);
    }
}

// Runs on the host's output worker. Only this process knows the chosen URI.
// DocumentsUI may already have created an empty document when it returns.
final class AttachmentTransfer {
    static final int LIMIT=16*1024*1024;
    static final int RECEIVE_TIMEOUT=45000;

    static void save(Context context,Pages pages,long token,int expected,Uri target,DocumentOutput output)
            throws Exception {
        if (token==0 || expected<0 || expected>LIMIT) throw new IOException();
        File tmp=File.createTempFile("attachment-",null,context.getCacheDir());
        boolean linked=true;
        try (RandomAccessFile staged=new RandomAccessFile(tmp,"rw")) {
            // Remove the directory entry before the first byte arrives.
            if (!tmp.delete()) throw new IOException();
            linked=false;
            byte[] buffer=new byte[64*1024];
            receive(pages,token,expected,staged,buffer,output);
            staged.seek(0);
            output.write(context,target,staged::read,expected);
        } finally {
            if (linked) tmp.delete();
        }
    }

    private static void receive(Pages pages,long token,int expected,RandomAccessFile staged,
                                byte[] buffer,DocumentOutput output) throws Exception {
        long deadline=SystemClock.elapsedRealtime()+RECEIVE_TIMEOUT;
        output.check();
        ParcelFileDescriptor[] pipe=ParcelFileDescriptor.createPipe();
        try (ParcelFileDescriptor input=pipe[0]) {
            // The main thread owns and closes our write end after Binder send.
            CompletableFuture<Boolean> reply=pages.sendAttachment(token,pipe[1],expected);
            try {
                StructPollfd poll=new StructPollfd();
                poll.fd=input.getFileDescriptor();
                poll.events=(short)OsConstants.POLLIN;
                StructPollfd[] fds={poll};
                int left=expected;
                for (;;) {
                    output.check();
                    int wait=(int)(deadline-SystemClock.elapsedRealtime());
                    if (wait<=0) throw new IOException();
                    if (Os.poll(fds,Math.min(wait,200))==0) continue;
                    if ((poll.revents & (OsConstants.POLLIN|OsConstants.POLLHUP))==0)
                        throw new IOException();
                    // Even at the advertised size, require EOF before saving.
                    int n=Os.read(poll.fd,buffer,0,Math.min(buffer.length,left+1));
                    if (n==0) break;
                    if (n<0 || n>left) throw new IOException();
                    staged.write(buffer,0,n);
                    left-=n;
                }
                if (left!=0) throw new IOException();
                for (;;) {
                    output.check();
                    long wait=deadline-SystemClock.elapsedRealtime();
                    if (wait<=0) throw new IOException();
                    try {
                        if (!reply.get(Math.min(wait,200),TimeUnit.MILLISECONDS)) throw new IOException();
                        break;
                    } catch (TimeoutException waiting) { /* Check cancellation before waiting again. */ }
                }
            } finally {
                reply.complete(false);
            }
        }
    }
}
