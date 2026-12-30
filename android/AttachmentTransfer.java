package org.minibrowser.mmb.dev;

import android.content.Context;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructPollfd;
import java.io.*;
import java.util.concurrent.*;

// Runs on the host's file worker. Only this process knows the chosen URI.
// DocumentsUI may already have created an empty document when it returns.
final class AttachmentTransfer {
    static final int LIMIT=16*1024*1024;

    static void save(Context context,Pages pages,long token,int expected,Uri target) throws Exception {
        if (token==0 || expected<0 || expected>LIMIT) throw new IOException();
        File tmp=File.createTempFile("attachment-",null,context.getCacheDir());
        boolean linked=true;
        try (RandomAccessFile staged=new RandomAccessFile(tmp,"rw")) {
            // Remove the directory entry before the first byte arrives.
            if (!tmp.delete()) throw new IOException();
            linked=false;
            byte[] buffer=new byte[64*1024];
            receive(pages,token,expected,staged,buffer);
            staged.seek(0);
            try (OutputStream out=context.getContentResolver().openOutputStream(target,"wt")) {
                if (out==null) throw new IOException();
                for (int n;(n=staged.read(buffer))!=-1;) out.write(buffer,0,n);
            }
        } finally {
            if (linked) tmp.delete();
        }
    }

    private static void receive(Pages pages,long token,int expected,RandomAccessFile staged,
                                byte[] buffer) throws Exception {
        long deadline=SystemClock.elapsedRealtime()+45000;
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
                    int wait=(int)(deadline-SystemClock.elapsedRealtime());
                    if (wait<=0 || Os.poll(fds,wait)==0 ||
                        (poll.revents & (OsConstants.POLLIN|OsConstants.POLLHUP))==0)
                        throw new IOException();
                    // Even at the advertised size, require EOF before saving.
                    int n=Os.read(poll.fd,buffer,0,Math.min(buffer.length,left+1));
                    if (n==0) break;
                    if (n<0 || n>left) throw new IOException();
                    staged.write(buffer,0,n);
                    left-=n;
                }
                long wait=deadline-SystemClock.elapsedRealtime();
                if (left!=0 || wait<=0 || !reply.get(wait,TimeUnit.MILLISECONDS)) throw new IOException();
            } finally {
                reply.complete(false);
            }
        }
    }
}
