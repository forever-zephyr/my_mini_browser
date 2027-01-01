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
    static final int DELETE_CODE_POINTS=18, PINCH=19;
    static final int HELLO=20, STATE=21, FRAME=22, HIDE=23, SAVE=24, SAVED=25, VISIBILITY=26, RETRY_STORAGE=27;
    static final int ANSWER_FORM=28, UPLOAD=29, STATE_FIELDS=25;
    static final int SET_SELECTION=30, SELECT_ALL=31;
    static final int COPY_TEXT=32, CUT_TEXT=33, PASTE_TEXT=34, FINISH_CUT=35;
    static final int CTRL_COPY=36, CTRL_CUT=37, CTRL_PASTE=38, CTRL_SHIFT_PASTE=39;
    static final int STOP_DOCUMENT=40;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final Messenger inbox=new Messenger(new Handler(Looper.getMainLooper(),this::receive));
    private Messenger host;
    // A new Service instance can be created in the same Linux process.
    // MiniBlink can be started only once there, even if the host restarts.
    private static boolean engineStarted;
    private boolean foreground,hidden,stopping;
    // Ignore brief detaches during rotation or fast tab switches. The
    // compression itself runs on the engine queue, away from both loopers.
    private final Runnable compact=()->{
        if (!stopping && !foreground)
            Browser.dispatch(20,0,0,android.util.Log.isLoggable("MiniBrowserFrames",android.util.Log.DEBUG)?1:0,null);
    };
    // A paused Activity can still be visible. Only an explicit document
    // visibility change starts the timer, never a surface detach alone.
    private final Runnable idleHeap=()->trimHeap(false);
    private void trimHeap(boolean pressure) {
        if (stopping || foreground || !hidden || host==null) return;
        ui.removeCallbacks(idleHeap);
        Browser.dispatch(21,pressure?1:0,0,
            android.util.Log.isLoggable("MiniBrowserHeap",android.util.Log.DEBUG)?1:0,null);
    }

    @Override public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        // UI_HIDDEN by itself is a visibility change, not memory pressure.
        // Android 14+ no longer issues the legacy RUNNING_* levels.
        if (level>=TRIM_MEMORY_BACKGROUND || (level>=TRIM_MEMORY_RUNNING_LOW && level<TRIM_MEMORY_UI_HIDDEN))
            trimHeap(true);
    }

    @Override public IBinder onBind(Intent intent) { return inbox.getBinder(); }

    private void terminate() {
        android.os.Process.killProcess(android.os.Process.myPid());
    }
    @Override public void onDestroy() {
        stopping=true;
        // A binding cancelled before HELLO never owned an engine. A delayed
        // kill from such a service could terminate its successor.
        if (host!=null) {
            ui.removeCallbacks(pump);
            ui.removeCallbacks(compact);
            ui.removeCallbacks(idleHeap);
            Browser.dispatch(15,0,0,0,null);
            ui.postDelayed(this::terminate,1500);
        }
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
        if (msg.sendingUid!=android.os.Process.myUid()) return true;
        if (stopping) {
            // The host sent HELLO and is waiting for this Binder to die,
            // but Android delivered onDestroy before the queued message.
            if (msg.what==HELLO && !engineStarted) terminate();
            return true;
        }
        Bundle data=msg.getData();
        switch(msg.what) {
        case HELLO:
            if (host!=null) break;
            if (engineStarted) { terminate(); break; }
            engineStarted=true;
            host=msg.replyTo;
            new Thread(null,()->{
                try (ParcelFileDescriptor probe=data.getParcelable("probe");
                     ParcelFileDescriptor trust=data.getParcelable("trust");
                     ParcelFileDescriptor cookies=data.getParcelable("cookies");
                     ParcelFileDescriptor storage=data.getParcelable("storage")) {
                    if (probe==null || trust==null || cookies==null || storage==null) return;
                    Browser.start(getCacheDir().getAbsolutePath().getBytes(UTF_8),
                                  trust.getFd(),cookies.getFd(),storage.getFd(),probe.getFd());
                } catch (IOException ignored) {
                    // No renderer may outlive a failed startup or shutdown.
                } finally { terminate(); }
            },"MiniBlink",16*1024*1024).start();
            ui.post(pump);
            break;
        case FRAME:
            ui.removeCallbacks(compact);
            try (ParcelFileDescriptor fd=data.getParcelable("fd")) {
                if (fd==null || Browser.frame(fd.getFd(),msg.arg1,msg.arg2)<0) { terminate(); break; }
                foreground=true;
                Browser.dispatch(0,msg.arg1,msg.arg2,0,null);
            } catch (IOException e) { terminate(); }
            break;
        case VISIBILITY:
            hidden=msg.arg1==0;
            Browser.dispatch(17,msg.arg1,0,0,null);
            ui.removeCallbacks(idleHeap);
            if (hidden) ui.postDelayed(idleHeap,15000);
            break;
        case RETRY_STORAGE:
            Browser.dispatch(RETRY_STORAGE,0,0,0,null);
            break;
        case ANSWER_FORM:
            Browser.dispatch(ANSWER_FORM,msg.arg1,foreground?msg.arg2:0,0,null);
            break;
        case UPLOAD: {
            int number=msg.arg1;
            ParcelFileDescriptor selected=data.getParcelable("fd");
            if (selected==null) { Browser.receiveUpload(number,-1); break; }
            new Thread(()->{
                try (ParcelFileDescriptor fd=selected) {
                    Browser.receiveUpload(number,fd.getFd());
                } catch (IOException ignored) {}
            },"ReceiveUpload").start();
            break;
        }
        case HIDE:
            foreground=false;
            Browser.frame(-2,0,0);
            Browser.dispatch(14,0,0,0,null);
            ui.removeCallbacks(compact);
            ui.postDelayed(compact,1000);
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
        case STOP_DOCUMENT:
        case SET_SELECTION:
        case SELECT_ALL:
        case COPY_TEXT:
        case CUT_TEXT:
        case PASTE_TEXT:
        case FINISH_CUT:
        case CTRL_COPY:
        case CTRL_CUT:
        case CTRL_PASTE:
        case CTRL_SHIFT_PASTE:
            if (foreground && !hidden)
                Browser.dispatch(msg.what,msg.arg1,msg.arg2,0,data.getByteArray("text"));
            break;
        default:
            if ((msg.what>=1 && msg.what<=13) || msg.what==16 || msg.what==DELETE_CODE_POINTS || msg.what==PINCH)
                Browser.dispatch(msg.what,msg.arg1,msg.arg2,data.getInt("arg"),data.getByteArray("text"));
        }
        return true;
    }
}
