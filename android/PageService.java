package org.minibrowser.mmb.dev;

import android.app.Service;
import android.content.Intent;
import android.os.*;
import java.io.IOException;
import static java.nio.charset.StandardCharsets.UTF_8;

// Only the app can bind. Each manifest slot lives in a separate process,
// with one native event loop and no reference to an Activity.
public class PageService extends Service {
    public static final class Second extends PageService {}
    public static final class Third extends PageService {}
    public static final class Fourth extends PageService {}
    static final int HELLO=20, STATE=21, FRAME=22, HIDE=23, SAVE=24, SAVED=25, VISIBILITY=26;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final Messenger inbox=new Messenger(new Handler(Looper.getMainLooper(),this::receive));
    private Messenger host;
    private boolean foreground,stopping;

    @Override public IBinder onBind(Intent intent) { return inbox.getBinder(); }

    private void terminate() {
        // This service is the sole component in this process. MiniBlink may
        // initialize once per process, including after a rapid close/reopen.
        android.os.Process.killProcess(android.os.Process.myPid());
    }
    @Override public void onDestroy() {
        stopping=true;
        ui.removeCallbacks(pump);
        Browser.dispatch(15,0,0,0,null);
        ui.postDelayed(this::terminate,1500);
        super.onDestroy();
    }
    private final Runnable pump=new Runnable() {
        @Override public void run() {
            if (stopping) return;
            byte[][] state=Browser.status();
            if (state!=null) {
                Message update=Message.obtain(null,STATE,state.length,0);
                for (int i=0;i<state.length;i++) update.getData().putByteArray("s"+i,state[i]);
                try { host.send(update); } catch (RemoteException e) { terminate(); return; }
            }
            if (foreground) Browser.copy(null);
            ui.postDelayed(this,foreground?32:100);
        }
    };
    private boolean receive(Message msg) {
        if (stopping || msg.sendingUid!=android.os.Process.myUid()) return true;
        Bundle data=msg.getData();
        switch(msg.what) {
        case HELLO:
            if (host!=null) break;
            host=msg.replyTo;
            new Thread(null,()->{
                try {
                    Browser.start(getFilesDir().getAbsolutePath().getBytes(UTF_8),
                                  getCacheDir().getAbsolutePath().getBytes(UTF_8));
                } finally { terminate(); }
            },"MiniBlink",16*1024*1024).start();
            ui.post(pump);
            break;
        case FRAME:
            try (ParcelFileDescriptor fd=data.getParcelable("fd")) {
                if (fd==null || Browser.frame(fd.getFd(),msg.arg1,msg.arg2)<0) { terminate(); break; }
                foreground=true;
                Browser.dispatch(0,msg.arg1,msg.arg2,0,null);
            } catch (IOException e) { terminate(); }
            break;
        case VISIBILITY:
            Browser.dispatch(17,msg.arg1,0,0,null);
            break;
        case HIDE:
            foreground=false;
            Browser.frame(-2,0,0);
            Browser.dispatch(14,0,0,0,null);
            break;
        case SAVE: {
            long id=data.getLong("offer");
            ParcelFileDescriptor output=data.getParcelable("fd");
            Messenger receiver=msg.replyTo;
            if (output==null) { Browser.attachment(id,-1); break; }
            new Thread(()->{
                boolean ok=false;
                try (ParcelFileDescriptor fd=output) {
                    ok=Browser.attachment(id,fd.getFd());
                } catch (IOException e) { ok=false; }
                try { receiver.send(Message.obtain(null,SAVED,ok?1:0,0)); }
                catch (RemoteException ignored) {}
            },"SaveAttachment").start();
            break;
        }
        default:
            if ((msg.what>=1 && msg.what<=13) || msg.what==16)
                Browser.dispatch(msg.what,msg.arg1,msg.arg2,data.getInt("arg"),data.getByteArray("text"));
        }
        return true;
    }
}
