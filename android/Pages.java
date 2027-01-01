package org.minibrowser.mmb.dev;

import android.content.*;
import android.os.*;
import java.io.IOException;
import java.util.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;
import static java.nio.charset.StandardCharsets.UTF_8;
import static org.minibrowser.mmb.dev.PageService.*;

// All mutable state is confined to the Activity process's main thread.
// Connections use the application context so rotation keeps the live tabs.
final class Pages {
    private static final Class<?>[] slots={PageService.class,Second.class,Third.class,Fourth.class};
    private static final int MAX_STORAGE_TOPICS=64;
    // A slot belongs to a process, even across closing and reopening the
    // Activity. Do not start another engine in a process that is exiting.
    private static final IBinder[] retiring=new IBinder[slots.length];
    private final Context context;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ArrayList<Tab> tabs=new ArrayList<>();
    // A frame may load while another process commits. Replay the latest
    // notice on registration, then let Blink compare the actual file.
    private final LinkedHashMap<String,String> lastEmbedded=new LinkedHashMap<>();
    final ArrayList<String> recent=new ArrayList<>();
    private long generation;
    private Tab selected;
    // The picker and its response belong to this live session. Never apply
    // saved Activity state to a new process that could reuse a tab number.
    long pickerOffer;
    int pickerBytes;
    Selection choosing;
    int clipboardSequence;
    // One outstanding read in the entire host, including across Activity
    // restarts. A provider ignoring cancellation cannot build up a queue.
    private static final Executor reader=Executors.newSingleThreadExecutor();
    private static boolean readerBusy;
    private DocumentRead reading;
    private int width,height,zoom=100;
    private boolean dirty,visible;
    Pages(Context app) { context=app; }

    // These are committed, canonical HTTP(S) addresses from the engine.
    private static String origin(String url) {
        if (!url.startsWith("https://") && !url.startsWith("http://")) return "";
        int start=url.indexOf("://")+3;
        for (int i=start;i<url.length();i++)
            if ("/?#".indexOf(url.charAt(i))>=0) return url.substring(0,i);
        return url;
    }

    static final class EditorState {
        static final EditorState NONE=new EditorState(null);
        final int mode,node,start,end,composingStart,composingEnd;
        EditorState(String[] values) {
            mode=values==null?0:Integer.parseInt(values[4]);
            node=values==null?0:Integer.parseInt(values[14]);
            start=values==null?-1:Integer.parseInt(values[15]);
            end=values==null?-1:Integer.parseInt(values[16]);
            composingStart=values==null?-1:Integer.parseInt(values[17]);
            composingEnd=values==null?-1:Integer.parseInt(values[18]);
        }
    }
    final class Tab implements ServiceConnection, IBinder.DeathRecipient {
        final int slot;
        final long id;
        final boolean secondAttempt;
        final Messenger inbox=new Messenger(new Handler(Looper.getMainLooper(),this::receive));
        final Runnable timeout=this::expired;
        final long created=SystemClock.elapsedRealtime();
        private Messenger service;
        private IBinder previous;
        private ParcelFileDescriptor probe;
        boolean bound,ready,dead;
        final Set<CompletableFuture<Boolean>> writes=new HashSet<>();
        final Set<String> storageTopics=new HashSet<>();
        String title="",url="",error="",pending;
        int pendingKind, linkKind, document;
        String linkTarget="";
        int copyRequest,copyStart;
        String copied="";
        long navigationRevision;
        int flags=4;
        EditorState editor=EditorState.NONE;
        int formRequest,answeredForm;
        String formOrigin="";
        int uploadRequest,answeredUpload;
        boolean multiple;
        String uploadOrigin="";
        String download="",size="";
        long offer,answeredOffer;

        Tab(int index,String target) {
            slot=index;
            id=++generation;
            secondAttempt=false;
            pending=url=target;
        }
        // No navigation, input or attachment has reached the first engine.
        // Keep the UI identity and latest target, but use a new connection,
        // inbox and timeout so late callbacks cannot complete this attempt.
        private Tab(Tab first) {
            slot=first.slot;
            id=first.id;
            secondAttempt=true;
            pending=url=first.pending;
            pendingKind=first.pendingKind;
        }
        void bind() {
            int probeFd=Browser.createPageProbe();
            if (probeFd<0) {
                failed("页面启动失败","无法创建页面生命周期记录，请重新访问。");
                return;
            }
            probe=ParcelFileDescriptor.adoptFd(probeFd);
            ui.postDelayed(timeout,45000);
            previous=retiring[slot];
            if (previous!=null) {
                try {
                    previous.linkToDeath(this,0);
                    android.util.Log.i("MiniBrowser","Waiting for previous page in slot "+slot);
                    return;
                } catch (RemoteException alreadyExited) { /* Safe to reuse now. */ }
            }
            connect();
        }
        @Override public void binderDied() {
            // A close or timeout may have cancelled this tab while the death
            // notification was in transit from a Binder thread.
            ui.post(()->{ if (previous!=null) connect(); });
        }
        private void connect() {
            previous=retiring[slot]=null;
            dirty=true;
            Intent intent=new Intent(context,slots[slot]);
            android.util.Log.i("MiniBrowser","Binding page slot "+slot);
            bound=context.bindService(intent,this,Context.BIND_AUTO_CREATE);
            if (!bound) lost();
        }
        String startupPhase() {
            if (previous!=null) return "等待上一页退出";
            if (ready) return "加载内置首页";
            return (secondAttempt?"重新":"")+(service==null?"连接页面服务":"启动浏览内核");
        }
        void expired() {
            String phase=startupPhase();
            String diagnosis=probeDiagnosis();
            android.util.Log.w("MiniBrowser","Page timeout in slot "+slot+" after "+
                (SystemClock.elapsedRealtime()-created)+" ms, phase "+phase+diagnosis);
            failed("页面启动超时",phase+"超时，请重新访问。"+diagnosis);
        }
        void release() {
            if (reading!=null && reading.request.tab==this) reading.stop(false);
            storageTopics.clear();
            ui.removeCallbacks(timeout);
            for (CompletableFuture<Boolean> transfer:writes) transfer.complete(false);
            writes.clear();
            if (previous!=null) {
                previous.unlinkToDeath(this,0);
                previous=null;
            }
            if (bound) {
                android.util.Log.i("MiniBrowser","Releasing page slot "+slot);
                if (service!=null) retiring[slot]=service.getBinder();
                bound=false;
                context.unbindService(this);
            }
            service=null;
            ready=false;
            if (probe!=null) {
                try { probe.close(); } catch (IOException ignored) {}
                probe=null;
            }
        }
        private String probeDiagnosis() {
            if (probe==null) return "";
            int[] state=Browser.readPageProbe(probe.getFd());
            if (state==null || state.length!=4) return "";
            String phase=probePhase(state[1]);
            StringBuilder text=new StringBuilder(" 诊断：");
            if (state[0]>0) text.append("页面 PID ").append(state[0]).append("，");
            else text.append("页面进程尚未进入原生入口，");
            text.append("最后阶段为").append(phase);
            if (state[2]>0) text.append("，失败阶段为").append(probePhase(state[2]));
            if (state[3]!=0) text.append("，原生引擎已正常退出");
            return text.append('。').toString();
        }
        private String probePhase(int phase) {
            switch (phase) {
            case 1: return "宿主创建记录";
            case 2: return "进入原生启动";
            case 3: return "映射系统证书";
            case 4: return "接入网站数据通道";
            case 5: return "初始化浏览内核";
            case 6: return "创建网页视图";
            case 7: return "运行消息循环";
            case 8: return "退出消息循环";
            case 9: return "销毁网页视图";
            case 10: return "卸载浏览内核";
            default: return "未知阶段";
            }
        }
        void lost() {
            int index=tabs.indexOf(this);
            if (dead || index<0) return;
            String diagnosis=probeDiagnosis();
            // The first STATE enables navigation. Never replay a request
            // after that point, even if the reply to a send was lost.
            if (!ready && bound && service!=null && !secondAttempt) {
                android.util.Log.w("MiniBrowser","Restarting page slot "+slot+" before ready after "+
                    (SystemClock.elapsedRealtime()-created)+" ms"+diagnosis);
                release();
                Tab next=new Tab(this);
                tabs.set(index,next);
                if (selected==this) selected=next;
                dirty=true;
                next.bind();
                return;
            }
            if (!ready && secondAttempt) {
                failed("页面已退出","浏览内核连续两次启动失败，请重新访问。"+diagnosis);
                return;
            }
            failed("页面已退出","页面进程已退出，请重新访问。未保存的页面内容已丢失。"+diagnosis);
        }
        boolean canRetryStorage() { return ready && !dead && (flags&8)!=0; }
        String storageWarning() {
            if ((flags&24)==24) return "网站数据未保存，重试失败  ·  ";
            if ((flags&8)!=0) return "网站数据未保存  ·  ";
            return (flags&16)!=0 ? "曾有网站数据未保存  ·  " : "";
        }
        boolean canSleep() {
            return this!=selected && ready && bound && !dead && (flags&(4|8))==0 && error.isEmpty() &&
                   !origin(url).isEmpty() && download.isEmpty() && writes.isEmpty();
        }
        void sleepPage() {
            // Keep the tab identity and its committed address. Selecting it
            // must not issue a network request or replay the prior navigation.
            release();
            dead=true;
            flags=0;
            editor=EditorState.NONE;
            title="已休眠 · "+(title.isEmpty()?url:title);
            error="此标签已释放内存。选择“重新访问”可重新加载上方地址，之前的页面状态无法恢复。";
            dirty=true;
        }
        private void failed(String heading,String message) {
            if (dead || !tabs.contains(this)) return;
            release();
            dead=true;
            if (this==selected) Browser.frame(-2,0,0);
            title=heading;
            error=message;
            flags=0;
            editor=EditorState.NONE;
            download="";
            dirty=true;
        }
        @Override public void onServiceDisconnected(ComponentName name) { lost(); }
        @Override public void onBindingDied(ComponentName name) { lost(); }
        @Override public void onNullBinding(ComponentName name) { lost(); }
        @Override public void onServiceConnected(ComponentName name,IBinder binder) {
            if (!bound || dead) return;
            ui.removeCallbacks(timeout);
            service=new Messenger(binder);
            Message hello=Message.obtain(null,HELLO);
            hello.replyTo=inbox;
            try (ParcelFileDescriptor pageProbe=probe.dup();
                 ParcelFileDescriptor trust=Browser.pageTrust();
                 ParcelFileDescriptor cookies=Browser.pageCookies(context);
                 ParcelFileDescriptor storage=Browser.pageStorage(context)) {
                hello.getData().putParcelable("probe",pageProbe);
                hello.getData().putParcelable("trust",trust);
                hello.getData().putParcelable("cookies",cookies);
                hello.getData().putParcelable("storage",storage);
                if (!send(hello)) return;
                // Loading the native library and starting Blink can be much
                // slower than connecting to the bound service on a cold boot.
                ui.postDelayed(timeout,90000);
                dirty=true;
                android.util.Log.i("MiniBrowser","Connected page slot "+slot+" after "+
                    (SystemClock.elapsedRealtime()-created)+" ms");
            } catch (IOException e) { failed("页面启动失败","无法传递系统证书或连接网站数据服务，请重新访问。"); }
        }
        boolean send(Message msg) {
            if (service==null) return false;
            try { service.send(msg); return true; }
            catch (RemoteException e) { lost(); return false; }
        }
        boolean command(int op,int x,int y,int value,byte[] text) {
            Message msg=Message.obtain(null,op,x,y);
            msg.getData().putInt("arg",value);
            msg.getData().putByteArray("text",text);
            return send(msg);
        }
        void visibility(boolean shown) {
            if (!shown) { linkTarget=""; copied=""; copyRequest=0; }
            if (ready) send(Message.obtain(null,VISIBILITY,shown?1:0,0));
        }
        void attach() {
            if (!ready || width<=0 || height<=0) return;
            int fd=Browser.frame(-1,width,height);
            if (fd<0) { lost(); return; }
            try (ParcelFileDescriptor file=ParcelFileDescriptor.adoptFd(fd)) {
                Message size=Message.obtain(null,FRAME,width,height);
                size.getData().putParcelable("fd",file);
                if (send(size)) command(9,0,0,zoom,null);
            } catch (IOException e) { lost(); }
        }
        private boolean receive(Message msg) {
            if (msg.sendingUid!=android.os.Process.myUid() || !bound || msg.what!=STATE ||
                    msg.arg1<STATE_FIELDS || msg.arg1>STATE_FIELDS+32) return true;
            String[] values=new String[msg.arg1];
            for (int i=0;i<values.length;i++) values[i]=new String(msg.getData().getByteArray("s"+i),UTF_8);
            for (int i=STATE_FIELDS;i<values.length;i++) {
                recent.remove(values[i]);
                recent.add(0,values[i]);
                if (recent.size()>32) recent.remove(32);
            }
            if (!ready) {
                ready=true;
                ui.removeCallbacks(timeout);
                dirty=true;
                android.util.Log.i("MiniBrowser","Engine ready in slot "+slot+" after "+
                    (SystemClock.elapsedRealtime()-created)+" ms");
                if (this!=selected || !visible) visibility(false);
                if (this==selected) attach();
                if (dead) return true;
                if (pending.isEmpty()) {
                    if (command(10,0,0,0,null)) ui.postDelayed(timeout,30000);
                } else command(1,0,0,pendingKind,pending.getBytes(UTF_8));
                pending=null;
                pendingKind=0;
                return true;
            }
            title=values[0];
            // The service includes fresh history entries even if a page
            // navigates away and returns to the same URL between updates.
            if (values.length>STATE_FIELDS || !url.equals(values[1])) {
                ++navigationRevision;
                linkTarget="";
            }
            url=values[1];
            if (!title.isEmpty() || !url.isEmpty()) ui.removeCallbacks(timeout);
            flags=Integer.parseInt(values[2]);
            document=Integer.parseInt(values[24]);
            error=values[3];
            editor=new EditorState(values);
            download=values[5];
            offer=(id<<32)|(Long.parseLong(values[6])&0xffffffffL);
            size=values[7];
            storageUpdate(values[8]);
            formRequest=Integer.parseInt(values[9]);
            formOrigin=values[10];
            if (formRequest>0 && (this!=selected || !visible || formOrigin.isEmpty() ||
                !formOrigin.equals(origin(formOrigin)))) answerForm(formRequest,false);
            uploadRequest=Integer.parseInt(values[11]);
            uploadOrigin=values[12];
            multiple="1".equals(values[13]);
            if (this==selected && visible && !values[20].isEmpty()) {
                linkKind=Integer.parseInt(values[19]);
                linkTarget=values[20];
            }
            // A cancelled copy replies with its request number and no text.
            if (this==selected && visible && !"0".equals(values[21])) {
                copyRequest=Integer.parseInt(values[21]);
                copyStart=Integer.parseInt(values[22]);
                copied=values[23];
            }
            if (reading!=null && reading.request.tab==this && !reading.request.current()) cancelRead();
            if (uploadRequest>0 && answeredUpload!=uploadRequest &&
                    (this!=selected || !visible || uploadOrigin.isEmpty() || !uploadOrigin.equals(origin(url))))
                new Selection(this).finish(null);
            dirty=true;
            return true;
        }
        void answerForm(int request,boolean accept) {
            if (!ready || dead || request!=formRequest || request==answeredForm) return;
            answeredForm=request;
            command(ANSWER_FORM,request,accept && this==selected && visible?1:0,0,null);
        }
        private void storageUpdate(String update) {
            if (update.length()<2 || update.length()>8192) return;
            char action=update.charAt(0);
            String topic=null;
            int offset=1;
            if (update.charAt(1)=='@') {
                if (update.length()<66) return;
                topic=update.substring(1,66);
                if (!topic.matches("@[0-9a-f]{64}")) return;
                if (update.length()==66) {
                    if (action=='~') storageTopics.remove(topic);
                    if (action=='?' && storageTopics.size()<MAX_STORAGE_TOPICS && storageTopics.add(topic)) {
                        String recent=lastEmbedded.get(topic);
                        if (recent!=null) command(16,0,0,0,recent.getBytes(UTF_8));
                    }
                    return;
                }
                if (!storageTopics.contains(topic)) return;
                offset=66;
            }
            if (action!='+' && action!='-') return;
            String site=origin(update.substring(offset));
            if (site.isEmpty() || (topic==null && !site.equals(origin(url)))) return;
            byte[] signal=update.getBytes(UTF_8);
            if (signal.length>8192) return;
            if (topic!=null) {
                lastEmbedded.remove(topic);
                lastEmbedded.put(topic,update);
                if (lastEmbedded.size()>MAX_STORAGE_TOPICS)
                    lastEmbedded.remove(lastEmbedded.keySet().iterator().next());
            }
            for (Tab other:tabs)
                if (other!=this && other.ready &&
                        (topic==null ? site.equals(origin(other.url)) : other.storageTopics.contains(topic)))
                    other.command(16,0,0,0,signal);
        }
    }
    void setVisible(boolean shown) {
        if (visible==shown) return;
        visible=shown;
        if (!shown) cancelRead();
        if (selected!=null) selected.visibility(shown);
    }
    private void select(Tab next) {
        if (selected==next) return;
        cancelRead();
        if (selected!=null && selected.ready) {
            selected.send(Message.obtain(null,HIDE));
            selected.visibility(false);
        }
        Browser.frame(-2,0,0);
        selected=next;
        dirty=true;
        if (next.ready) {
            next.visibility(visible);
            next.attach();
        }
    }
    boolean follow(Tab source) {
        String target=source.linkTarget;
        source.linkTarget="";
        if (!visible || source!=selected || !source.ready || source.dead || source.url.isEmpty() ||
            !source.error.isEmpty() || (source.flags&4)!=0 || (source.linkKind!=1 && source.linkKind!=2) ||
            target.isEmpty() || !target.equals(new String(Browser.address(target.getBytes(UTF_8)),UTF_8)))
            return true;
        return add(target,source.linkKind);
    }
    private boolean add(String url) { return add(url,0); }
    private boolean add(String url,int kind) {
        boolean[] used=new boolean[slots.length];
        for (Tab tab:tabs) used[tab.slot]=true;
        for (int i=0;i<slots.length;i++) if (!used[i]) {
            Tab tab=new Tab(i,url);
            tab.pendingKind=kind;
            tabs.add(tab);
            select(tab);
            tab.bind();
            return true;
        }
        return false;
    }
    void resume(int w,int h,int factor,String home) {
        width=w;
        height=h;
        zoom=factor;
        if (selected==null) add(home);
        else selected.attach();
        dirty=true;
    }
    void pause() {
        width=height=0;
        if (selected!=null && selected.ready) selected.send(Message.obtain(null,HIDE));
        Browser.frame(-2,0,0);
    }
    void close() {
        for (Tab tab:tabs) tab.release();
        tabs.clear();
        recent.clear();
        selected=null;
    }
    boolean command(long from,int op,int x,int y,int value,byte[] text) {
        if (op==9) zoom=value;
        Tab tab=selected;
        if (tab==null || (op!=9 && from!=tab.id)) return false;
        if (op==STOP_DOCUMENT)
            return visible && tab.ready && !tab.dead && x>0 && x==tab.document &&
                   tab.command(op,x,0,0,null);
        if (op==14) return add("");
        if (op==15) {
            if (value<0 || value>=tabs.size()) return false;
            select(tabs.get(value));
            return true;
        }
        if (op==1 || op==10) {
            String url="";
            if (op==1) {
                text=Browser.address(text);
                if (text.length==0) throw new IllegalArgumentException();
                url=new String(text,UTF_8);
            }
            if (tab.dead) {
                Tab replacement=new Tab(tab.slot,url);
                tabs.set(tabs.indexOf(tab),replacement);
                select(replacement);
                replacement.bind();
                return true;
            }
            ++tab.navigationRevision;
            tab.document=0;
            tab.linkTarget="";
            if (!tab.ready) { tab.pending=tab.url=url; tab.pendingKind=0; dirty=true; return true; }
            ui.removeCallbacks(tab.timeout);
            tab.url=url;
        }
        if ((op>=1 && op<=4) || op==10) cancelRead();
        return tab.ready && tab.command(op,x,y,value,text);
    }
    Tab changed() {
        if (!dirty) return null;
        dirty=false;
        return selected;
    }
    int index() { return tabs.indexOf(selected); }
    boolean canRetryStorage(long owner) {
        return selected!=null && selected.id==owner && selected.canRetryStorage();
    }
    // The picker can stay open across service callbacks. An old confirmation
    // must never discard edits from a new page or an additional unsaved tab.
    final class LeavePlan {
        private final Tab active=selected;
        private final Map<Tab,Long> targets=new LinkedHashMap<>();
        private final Set<Tab> unsaved=new LinkedHashSet<>();
        final boolean exitAll;
        LeavePlan(boolean all) {
            exitAll=all;
            for (Tab tab:tabs) if (all || tab==active) {
                targets.put(tab,tab.navigationRevision);
                if (tab.canRetryStorage()) unsaved.add(tab);
            }
        }
        int count() { return unsaved.size(); }
        boolean current() {
            if (active!=selected || (!exitAll && active==null)) return false;
            if (exitAll && tabs.size()!=targets.size()) return false;
            for (Tab tab:tabs) if (exitAll || tab==active)
                if (!Long.valueOf(tab.navigationRevision).equals(targets.get(tab)) ||
                        tab.canRetryStorage()!=unsaved.contains(tab))
                    return false;
            return true;
        }
        boolean retry() {
            if (!current()) return false;
            boolean sent=true;
            for (Tab tab:unsaved) if (!tab.command(RETRY_STORAGE,0,0,0,null)) sent=false;
            return sent;
        }
        boolean closeTabs() {
            if (!current() || (!exitAll && tabs.size()<2)) return false;
            if (exitAll) close();
            else {
                int index=tabs.indexOf(active);
                tabs.remove(index);
                active.release();
                select(tabs.get(Math.min(index,tabs.size()-1)));
            }
            return true;
        }
    }
    LeavePlan planLeave(boolean all) { return new LeavePlan(all); }
    // A background document can reload at the same address while the
    // confirmation dialog is open. Recheck each tab independently.
    final class SleepPlan {
        private final Tab keep=selected;
        private final Map<Tab,Long> targets=new LinkedHashMap<>();
        SleepPlan() {
            if (keep!=null && keep.ready)
                for (Tab tab:tabs) if (tab.canSleep()) targets.put(tab,tab.navigationRevision);
        }
        int count() { return targets.size(); }
        int apply() {
            if (selected!=keep || keep==null || !keep.ready) return 0;
            int count=0;
            for (Tab tab:tabs) if (tab.canSleep() && Long.valueOf(tab.navigationRevision).equals(targets.get(tab))) {
                tab.sleepPage();
                ++count;
            }
            return count;
        }
    }
    SleepPlan planSleep() { return new SleepPlan(); }
    void storageCleared() {
        lastEmbedded.clear();
        // A loaded frame may be embedded by a different top-level site.
        byte[] signal="!".getBytes(UTF_8);
        for (Tab tab:tabs) if (tab.ready)
            tab.command(16,0,0,0,signal);
    }
    String[] labels() {
        String[] out=new String[tabs.size()];
        for (int i=0;i<tabs.size();i++) {
            Tab tab=tabs.get(i);
            String name=tab.title.isEmpty()?tab.url:tab.title;
            out[i]=(i+1)+"  ·  "+tab.storageWarning()+
                (name.isEmpty()?"新标签页":name.replace('\n',' ').replace('\r',' '));
        }
        return out;
    }
    // Keep the request tied to this live connection, not the reusable
    // process slot. Opening the system picker temporarily hides the page.
    final class Selection {
        final Tab tab;
        final int number;
        final long revision;
        final boolean multiple;
        private boolean finished;
        Selection(Tab source) {
            tab=source;
            number=tab.answeredUpload=tab.uploadRequest;
            revision=tab.navigationRevision;
            multiple=tab.multiple;
        }
        boolean current() {
            return selected==tab && tab.ready && !tab.dead && number==tab.uploadRequest &&
                revision==tab.navigationRevision && !tab.uploadOrigin.isEmpty() &&
                tab.uploadOrigin.equals(origin(tab.url)) && (tab.flags&4)==0 && tab.error.isEmpty();
        }
        void finish(ParcelFileDescriptor payload) {
            try (ParcelFileDescriptor file=payload) {
                if (finished || !tab.ready || tab.dead || number!=tab.uploadRequest) return;
                finished=true;
                Message message=Message.obtain(null,UPLOAD,number,0);
                if (file!=null && current()) message.getData().putParcelable("fd",file);
                else if (file!=null) android.util.Log.w("MiniBrowser","Page changed while reading documents");
                tab.send(message);
            } catch (IOException ignored) {}
        }
    }
    private void notice(String text) {
        android.widget.Toast.makeText(context,text,android.widget.Toast.LENGTH_LONG).show();
    }
    boolean showingRead() { return reading!=null && reading.show; }
    void cancelRead() { if (reading!=null) reading.stop(true); }
    void readDocuments(Selection request,Browser.DocumentGrant grant) {
        if (readerBusy) {
            grant.close();
            request.finish(null);
            notice("上次文件读取尚未结束，请稍后重试");
            return;
        }
        readerBusy=true;
        reading=new DocumentRead(request,grant);
        reading.start();
    }
    // Owned by the retained session, never by the Activity that launched
    // DocumentsUI. Only the reader touches the packet contents.
    private final class DocumentRead {
        final Selection request;
        final Browser.DocumentGrant grant;
        final UploadSelection packet=new UploadSelection();
        boolean show;
        final Runnable reveal=()->{ show=true; dirty=true; };
        final Runnable timeout=()->{
            if (reading==this) {
                stop(true);
                android.util.Log.w("MiniBrowser","Document read timed out");
                notice("读取文件超时，已取消本次选择");
            }
        };
        DocumentRead(Selection selection,Browser.DocumentGrant access) { request=selection; grant=access; }
        void start() {
            ui.postDelayed(reveal,300);
            ui.postDelayed(timeout,DocumentInput.TIMEOUT_MS);
            reader.execute(()->{
                try {
                    ParcelFileDescriptor file=packet.read(context.getContentResolver(),grant.documents,request.multiple);
                    ui.post(()->complete(file));
                } catch (Exception e) {
                    if (!packet.input.signal.isCanceled())
                        android.util.Log.w("MiniBrowser","Upload document read failed: "+e.getClass().getSimpleName());
                    ui.post(()->complete(null));
                }
            });
        }
        void detach() {
            ui.removeCallbacks(reveal);
            ui.removeCallbacks(timeout);
            grant.close();
            reading=null;
            dirty=true;
        }
        void stop(boolean answer) {
            detach();
            packet.input.signal.cancel();
            if (answer) request.finish(null);
        }
        void complete(ParcelFileDescriptor file) {
            readerBusy=false;
            if (SystemClock.elapsedRealtime()>=packet.input.deadline) timeout.run();
            if (reading!=this) {
                if (file!=null) try { file.close(); } catch (IOException ignored) {}
                return;
            }
            detach();
            if (file==null && request.current())
                notice("未上传，请检查文件是否可读，最多 16 个文件，合计不超过 16 MiB");
            request.finish(file);
        }
    }
    void discard(long token) { sendAttachment(token,null,0); }

    // The service gets only an anonymous pipe writer. Closing the local
    // copy on all paths lets the reader observe EOF even on a page exit.
    CompletableFuture<Boolean> sendAttachment(long token,ParcelFileDescriptor writer,int expected) {
        CompletableFuture<Boolean> result=new CompletableFuture<>();
        ui.post(()->{
            try (ParcelFileDescriptor output=writer) {
                for (Tab tab:tabs) if (tab.ready && token==tab.offer && !tab.download.isEmpty()) {
                    Message msg=Message.obtain(null,SAVE);
                    msg.getData().putLong("offer",token&0xffffffffL);
                    if (output!=null) {
                        if (result.isDone() || !tab.size.equals(Integer.toString(expected))) break;
                        tab.writes.add(result);
                        result.whenComplete((ok,error)->ui.post(()->tab.writes.remove(result)));
                        msg.getData().putParcelable("fd",output);
                        msg.replyTo=new Messenger(new Handler(Looper.getMainLooper(),reply->{
                            result.complete(reply.sendingUid==android.os.Process.myUid() &&
                                            reply.what==SAVED && reply.arg1==1);
                            return true;
                        }));
                    }
                    if (!tab.send(msg)) result.complete(false);
                    else if (output==null) result.complete(true);
                    return;
                }
            } catch (IOException e) { /* No valid handoff. */ }
            result.complete(false);
        });
        return result;
    }
}
