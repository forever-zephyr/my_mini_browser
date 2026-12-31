package org.minibrowser.mmb.testdocs;

import android.database.*;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.DocumentsContract.Root;
import android.provider.DocumentsProvider;
import android.system.*;
import android.util.Log;
import java.io.*;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

// No storage access or network. DocumentsUI grants the real browser access
// to individual streams. Test IDs never become filesystem paths.
public final class TestDocuments extends DocumentsProvider {
    private static final String TAG="MMBDocuments", ROOT="fixtures", TITLE="MMB Test Files";
    private static final String[] names={"blocked","broken","late","opening","retry","short","slow"};
    private static final String[] columns={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_MIME_TYPE,
        Document.COLUMN_DISPLAY_NAME,Document.COLUMN_FLAGS,Document.COLUMN_SIZE,Document.COLUMN_LAST_MODIFIED};

    @Override public boolean onCreate() { return true; }
    @Override public Cursor queryRoots(String[] projection) {
        MatrixCursor rows=new MatrixCursor(projection!=null?projection:new String[]{Root.COLUMN_ROOT_ID,
            Root.COLUMN_TITLE,Root.COLUMN_FLAGS,Root.COLUMN_DOCUMENT_ID,Root.COLUMN_MIME_TYPES,Root.COLUMN_ICON});
        rows.newRow().add(Root.COLUMN_ROOT_ID,ROOT).add(Root.COLUMN_TITLE,TITLE)
            .add(Root.COLUMN_FLAGS,Root.FLAG_LOCAL_ONLY|Root.FLAG_SUPPORTS_CREATE).add(Root.COLUMN_DOCUMENT_ID,ROOT)
            .add(Root.COLUMN_MIME_TYPES,"*/*").add(Root.COLUMN_ICON,android.R.drawable.ic_menu_save);
        return rows;
    }
    private void add(MatrixCursor rows,String id) throws FileNotFoundException {
        boolean root=ROOT.equals(id);
        boolean sink=TestSinks.accepts(id);
        if (!root && !sink && !Arrays.asList(names).contains(id)) throw new FileNotFoundException();
        rows.newRow().add(Document.COLUMN_DOCUMENT_ID,id)
            .add(Document.COLUMN_MIME_TYPE,root?Document.MIME_TYPE_DIR:"application/octet-stream")
            .add(Document.COLUMN_DISPLAY_NAME,root?TITLE:id+".bin")
            .add(Document.COLUMN_FLAGS,root?Document.FLAG_DIR_SUPPORTS_CREATE:sink?Document.FLAG_SUPPORTS_WRITE:0)
            .add(Document.COLUMN_SIZE,("short".equals(id) || "retry".equals(id))?65539:null);
    }
    @Override public Cursor queryDocument(String id,String[] projection) throws FileNotFoundException {
        MatrixCursor rows=new MatrixCursor(projection==null?columns:projection);
        add(rows,id);
        return rows;
    }
    @Override public Cursor queryChildDocuments(String id,String[] projection,String order) throws FileNotFoundException {
        if (!ROOT.equals(id)) throw new FileNotFoundException();
        MatrixCursor rows=new MatrixCursor(projection==null?columns:projection);
        for (String name:names) add(rows,name);
        return rows;
    }
    // Check only the caller's access to the selected synthetic document.
    // Query the system grant table, not whether the already-open pipe works.
    private CountDownLatch watchGrant(String id,boolean writing) throws FileNotFoundException {
        CountDownLatch released=new CountDownLatch(1);
        int uid=Binder.getCallingUid();
        Uri document=DocumentsContract.buildDocumentUri("org.minibrowser.mmb.testdocs",id);
        int read=Intent.FLAG_GRANT_READ_URI_PERMISSION,write=Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
        if (getContext().checkUriPermission(document,-1,uid,writing?write:read)!=PackageManager.PERMISSION_GRANTED)
            throw new FileNotFoundException("Missing test document grant");
        Log.i(TAG,"Grant active "+id);
        new Thread(()->{
            long deadline=SystemClock.elapsedRealtime()+55000;
            while (SystemClock.elapsedRealtime()<deadline) {
                if (getContext().checkUriPermission(document,-1,uid,read)!=PackageManager.PERMISSION_GRANTED &&
                    getContext().checkUriPermission(document,-1,uid,write)!=PackageManager.PERMISSION_GRANTED) {
                    Log.i(TAG,"Grant released "+id);
                    released.countDown();
                    return;
                }
                SystemClock.sleep(100);
            }
            Log.e(TAG,"Grant retained "+id);
        },"GrantCheck").start();
        return released;
    }
    @Override public ParcelFileDescriptor openDocument(String id,String mode,CancellationSignal signal)
            throws FileNotFoundException {
        if (TestSinks.accepts(id) && "wt".equals(mode)) {
            watchGrant(id,true);
            return TestSinks.open(id,signal);
        }
        if (!"r".equals(mode) || !Arrays.asList(names).contains(id)) throw new FileNotFoundException();
        CountDownLatch released=watchGrant(id,false);
        if (id.equals("broken")) TestSinks.overlappingRead.countDown();
        if (id.equals("late")) {
            // Act like a slow provider that returns a valid file despite
            // cancellation. Never return until the grant is actually gone.
            long start=SystemClock.elapsedRealtime();
            Log.i(TAG,"Awaiting cancelled import");
            try {
                if (!released.await(25,TimeUnit.SECONDS)) throw new FileNotFoundException();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new FileNotFoundException();
            }
            while (signal!=null && !signal.isCanceled() && SystemClock.elapsedRealtime()-start<27000)
                SystemClock.sleep(50);
            if (signal==null || !signal.isCanceled()) throw new FileNotFoundException();
        }
        if (id.equals("opening")) {
            Log.i(TAG,"Waiting in open");
            long deadline=SystemClock.elapsedRealtime()+45000;
            while (SystemClock.elapsedRealtime()<deadline) {
                if (signal!=null && signal.isCanceled()) {
                    Log.i(TAG,"Cancelled in open");
                    throw new OperationCanceledException();
                }
                SystemClock.sleep(100);
            }
            throw new FileNotFoundException();
        }
        try {
            ParcelFileDescriptor[] pipe=ParcelFileDescriptor.createReliablePipe();
            if (id.equals("late")) {
                // Small enough to prefill, even if the client rejects the descriptor.
                write(pipe[1],id);
                Log.i(TAG,"Returning profile after cancellation and grant release");
            } else new Thread(()->write(pipe[1],id)).start();
            return pipe[0];
        } catch (IOException e) { throw new FileNotFoundException(); }
    }
    // Created documents are write-only test sinks. No uploaded bytes or user
    // filenames are stored. An emulator run always starts with a fresh APK.
    @Override public synchronized String createDocument(String parent,String mime,String name)
            throws FileNotFoundException {
        if (!ROOT.equals(parent)) throw new FileNotFoundException();
        android.content.SharedPreferences ids=getContext().getSharedPreferences("sinks",0);
        int n=ids.getInt("next",1);
        if (!TestSinks.accepts("out"+n) || !ids.edit().putInt("next",n+1).commit()) throw new FileNotFoundException();
        Log.i(TAG,"Created out"+n);
        return "out"+n;
    }
    private void write(ParcelFileDescriptor writer,String id) {
        try (OutputStream out=new ParcelFileDescriptor.AutoCloseOutputStream(writer)) {
            if (id.equals("slow")) {
                byte[] block=new byte[64*1024];
                for (int i=0;i<256;i++) {
                    for (int j=0;j<block.length;j++) block[j]=(byte)((i*block.length+j)%251);
                    out.write(block);
                    if (i==1) SystemClock.sleep(1200);
                }
            } else if (id.equals("retry")) {
                for (int i=0;i<256;i++) {
                    byte[] block=new byte[256];
                    for (int j=0;j<block.length;j++) block[j]=(byte)j;
                    out.write(block);
                }
                out.write(new byte[]{0,-1,0});
            } else {
                // A complete-looking prefix must never replace the profile
                // when the transfer stalls, fails, or ends short of its size.
                out.write("MMB/1\nhome=\nzoom=90\n".getBytes(java.nio.charset.StandardCharsets.UTF_8));
                if (id.equals("broken")) writer.closeWithError("incomplete test stream");
                if (id.equals("blocked")) {
                    // Keep the pipe open and silent until the browser closes
                    // its reader. No more bytes, not even a heartbeat.
                    StructPollfd poll=new StructPollfd();
                    poll.fd=writer.getFileDescriptor();
                    long started=SystemClock.elapsedRealtime();
                    Log.i(TAG,"Pipe waiting");
                    if (Os.poll(new StructPollfd[]{poll},45000)>0 && (poll.revents&OsConstants.POLLERR)!=0)
                        Log.i(TAG,"Reader closed after "+(SystemClock.elapsedRealtime()-started)+" ms");
                    else Log.e(TAG,"Reader failed to close");
                }
            }
            Log.i(TAG,"Finished "+id);
        } catch (Exception e) { Log.e(TAG,"Writer failed for "+id,e); }
    }
}
