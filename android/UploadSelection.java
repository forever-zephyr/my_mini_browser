package org.minibrowser.mmb.dev;

import android.content.*;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.net.Uri;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.provider.OpenableColumns;
import android.system.*;
import java.io.*;
import java.util.ArrayList;
import static java.nio.charset.StandardCharsets.UTF_8;

// The Activity process never forwards a URI, path, grant or provider handle.
// Build one complete bounded packet before delivering any selected document.
final class UploadSelection extends ByteArrayOutputStream {
    private static final int LIMIT=16*1024*1024, MAX_FILES=16;
    final CancellationSignal signal=new CancellationSignal();
    final long deadline=SystemClock.elapsedRealtime()+30000;
    private int remaining=LIMIT;
    private void check() throws IOException {
        signal.throwIfCanceled();
        if (SystemClock.elapsedRealtime()>=deadline) throw new IOException();
    }
    // Pipes can pause indefinitely between two chunks, even after reporting
    // a size. Keep the descriptor on this worker and check cancellation
    // between short waits. The platform stream handles slices and pipe errors.
    private void copy(AssetFileDescriptor asset) throws IOException {
        long declared=asset.getDeclaredLength();
        if (declared>remaining) throw new IOException();
        int start=count;
        try (InputStream in=asset.createInputStream()) {
            StructPollfd poll=new StructPollfd();
            poll.fd=asset.getFileDescriptor();
            poll.events=(short)OsConstants.POLLIN;
            StructPollfd[] fds={poll};
            byte[] block=new byte[65536];
            while (declared<0 || count-start<declared) {
                check();
                if (Os.poll(fds,200)==0) continue;
                if ((poll.revents & (OsConstants.POLLIN|OsConstants.POLLHUP))==0) throw new IOException();
                int n=in.read(block,0,Math.min(block.length,remaining+1));
                if (n==-1) break;
                if (n<=0 || n>remaining) throw new IOException();
                write(block,0,n);
                remaining-=n;
            }
            if (declared>=0 && count-start!=declared) throw new IOException();
            ParcelFileDescriptor fd=asset.getParcelFileDescriptor();
            if (fd.canDetectErrors()) fd.checkError();
        } catch (ErrnoException e) { throw new IOException(e); }
    }
    private void length(int offset,int value) {
        for (int i=0;i<4;i++) buf[offset+i]=(byte)(value>>>(8*i));
    }
    private void append(ContentResolver resolver,Uri uri) throws IOException {
        if (uri==null || !"content".equals(uri.getScheme())) throw new IOException();
        String name=null;
        long expected=-1;
        String[] columns={OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        check();
        try (Cursor cursor=resolver.query(uri,columns,null,null,null,signal)) {
            if (cursor!=null && cursor.moveToFirst()) {
                name=cursor.getString(cursor.getColumnIndexOrThrow(columns[0]));
                int size=cursor.getColumnIndex(columns[1]);
                if (size>=0 && !cursor.isNull(size)) expected=cursor.getLong(size);
            }
        }
        if (name==null || name.isEmpty() || name.equals(".") || name.equals("..") ||
                name.indexOf('/')>=0 || name.indexOf('\\')>=0) throw new IOException();
        byte[] label=name.getBytes(UTF_8);
        if (label.length>1024 || !name.equals(new String(label,UTF_8))) throw new IOException();
        for (byte b:label) if ((b&255)<32 || b==127) throw new IOException();
        if (expected>remaining) throw new IOException();
        int header=count;
        write(new byte[8]);
        write(label);
        int start=count;
        check();
        // Android 14 routes a resolver read through "*/*". DocumentsProvider
        // then calls its signal-less overload. A direct, read-only client
        // keeps the signal attached to openDocument and the same URI grant.
        try (ContentProviderClient provider=resolver.acquireUnstableContentProviderClient(uri)) {
            if (provider==null) throw new IOException();
            try (AssetFileDescriptor asset=provider.openAssetFile(uri,"r",signal)) {
                if (asset==null) throw new IOException();
                check();
                copy(asset);
            }
        } catch (android.os.RemoteException e) { throw new IOException(e); }
        if (expected>=0 && expected!=count-start) throw new IOException();
        length(header,label.length);
        length(header+4,count-start);
    }
    ParcelFileDescriptor read(ContentResolver resolver,Intent result,boolean multiple) throws IOException {
        ArrayList<Uri> files=new ArrayList<>();
        ClipData clip=result.getClipData();
        if (clip!=null) {
            if (clip.getItemCount()>(multiple?MAX_FILES:1)) throw new IOException();
            for (int i=0;i<clip.getItemCount();i++) files.add(clip.getItemAt(i).getUri());
        } else files.add(result.getData());
        if (files.isEmpty()) throw new IOException();
        for (Uri file:files) append(resolver,file);
        check();
        int fd=Browser.shareReadOnly(buf,count);
        if (fd<0) throw new IOException();
        return ParcelFileDescriptor.adoptFd(fd);
    }
}
