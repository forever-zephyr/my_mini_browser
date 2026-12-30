package org.minibrowser.mmb.dev;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.ArrayList;
import static java.nio.charset.StandardCharsets.UTF_8;

// The Activity process never forwards a URI, path, grant or provider handle.
// Build one complete bounded packet before delivering any selected document.
final class UploadSelection extends ByteArrayOutputStream {
    private static final int LIMIT=16*1024*1024, MAX_FILES=16;
    private int remaining=LIMIT;
    private void length(int offset,int value) {
        for (int i=0;i<4;i++) buf[offset+i]=(byte)(value>>>(8*i));
    }
    private void append(ContentResolver resolver,Uri uri) throws IOException {
        if (uri==null || !"content".equals(uri.getScheme())) throw new IOException();
        String name=null;
        long expected=-1;
        String[] columns={OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        try (Cursor cursor=resolver.query(uri,columns,null,null,null)) {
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
        try (InputStream in=resolver.openInputStream(uri)) {
            if (in==null) throw new IOException();
            byte[] block=new byte[65536];
            for (int n;(n=in.read(block))!=-1;) {
                if (n<=0 || n>remaining) throw new IOException();
                write(block,0,n);
                remaining-=n;
            }
        }
        if (expected>=0 && expected!=count-start) throw new IOException();
        length(header,label.length);
        length(header+4,count-start);
    }
    static ParcelFileDescriptor read(ContentResolver resolver,Intent result,boolean multiple) throws IOException {
        ArrayList<Uri> files=new ArrayList<>();
        ClipData clip=result.getClipData();
        if (clip!=null) {
            if (clip.getItemCount()>(multiple?MAX_FILES:1)) throw new IOException();
            for (int i=0;i<clip.getItemCount();i++) files.add(clip.getItemAt(i).getUri());
        } else files.add(result.getData());
        UploadSelection packet=new UploadSelection();
        for (Uri file:files) packet.append(resolver,file);
        int fd=Browser.makeUpload(packet.buf,packet.count);
        if (fd<0) throw new IOException();
        return ParcelFileDescriptor.adoptFd(fd);
    }
}
