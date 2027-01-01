package org.minibrowser.mmb.dev;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.text.InputType;
import android.text.TextUtils;
import android.util.Base64;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import java.io.*;
import java.nio.file.*;
import java.security.KeyStore;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;
import static java.nio.charset.StandardCharsets.UTF_8;

public final class Browser extends Activity {
    static { System.loadLibrary("mmb"); }
    private static native byte[] version();
    static native int createPageProbe();
    static native int[] readPageProbe(int fd);
    static native void start(byte[] cache,int trustFd,int cookies,int storage,int probe);
    private static native void serveCookies(byte[] dir,int fd);
    private static native void serveStorage(byte[] dir,int fd);
    static native boolean dispatch(int kind,int x,int y,int arg,byte[] text);
    static native int frame(int fd,int w,int h);
    static native boolean copy(Bitmap bitmap);
    static native byte[][] status();
    static native byte[] address(byte[] text);
    static native boolean attachment(long token,int fd);
    static native int shareReadOnly(byte[] data,int size);
    static native void receiveUpload(int number,int fd);
    private static native byte[] settings(byte[] dir,int op,byte[] data,byte[] user,byte[] pass,byte[] ca);
    private static final int LOCAL_STORAGE=0, COOKIE_SCOPES=1, CLEAR_ALL_COOKIES=2;
    private static native byte[] siteData(byte[] dir,byte[] selection,int mode);
    private static final ExecutorService files=Executors.newSingleThreadExecutor();
    private static final AtomicBoolean started=new AtomicBoolean();
    private static volatile String startupError;
    // One immutable snapshot per host process. Binder transfers a duplicate
    // read-only descriptor, never the path of a mutable CA file.
    private static final class SystemRoots {
        final byte[] pem;
        final ParcelFileDescriptor shared;
        SystemRoots(byte[] data) throws IOException {
            if (data.length==0 || data.length>4*1024*1024) throw new IOException("Invalid CA bundle size");
            int fd=shareReadOnly(data,data.length);
            if (fd<0) throw new IOException("Cannot share system roots");
            shared=ParcelFileDescriptor.adoptFd(fd);
            pem=data;
        }
    }
    private static volatile SystemRoots roots;
    static ParcelFileDescriptor pageTrust() throws IOException {
        SystemRoots current=roots;
        if (current==null) throw new IOException("Missing system trust");
        return current.shared.dup();
    }
    // One endpoint lives only for the connected page. This worker must never
    // run on either main looper or the serial profile/WebDAV executor.
    static ParcelFileDescriptor pageCookies(Context context) throws IOException {
        return pageChannel(context,true);
    }
    static ParcelFileDescriptor pageStorage(Context context) throws IOException {
        return pageChannel(context,false);
    }
    private static ParcelFileDescriptor pageChannel(Context context,boolean cookies) throws IOException {
        byte[] directory=context.getFilesDir().getAbsolutePath().getBytes(UTF_8);
        ParcelFileDescriptor[] pair=ParcelFileDescriptor.createSocketPair();
        try {
            new Thread(()->{
                try (ParcelFileDescriptor host=pair[0]) {
                    if (cookies) serveCookies(directory,host.getFd());
                    else serveStorage(directory,host.getFd());
                } catch (IOException ignored) {}
            },cookies?"PageCookies":"PageStorage").start();
            return pair[1];
        } catch (RuntimeException | Error failure) {
            try (ParcelFileDescriptor host=pair[0]; ParcelFileDescriptor page=pair[1]) {
                throw failure;
            }
        }
    }
    private Pages pages;
    private static final int INK=0xff183637, TEAL=0xff00766b, PAPER=0xfff1f6f5;
    private static final int IMPORT=71, EXPORT=72, DOWNLOAD=73, DAV_CA=74, PICK_FILES=75;
    private DavForm dav;
    private SettingsRead importing;
    private AlertDialog importDialog;
    private SaveState saves;
    private Button saveBar;
    private AlertDialog downloadDialog,leaveDialog,formDialog,uploadDialog;
    private final String brand="Mini Browser  "+new String(version(),UTF_8);
    private final Handler ui=new Handler(Looper.getMainLooper());
    private EditText address;
    private TextView heading,problem;
    private FrameLayout content;
    private LinearLayout failure;
    private ProgressBar progress;
    private Button back,next,retry,tabButton,cancelRead,refresh,stop;
    private int document;
    private Button editText,copyText,cutText;
    private LinearLayout navigationBar,editingBar;
    private long activeTab;
    private int selectedTab;
    private String[] tabTitles={};
    private Page page;
    private byte[] dir;
    private String home="",current="";
    private String[] favorites={};
    private boolean loaded,visible,attached,loading,failed;
    private int zoom=100;
    // Configuration changes recreate the Activity, not the tab. Do not put
    // unsubmitted URLs in a saved-state Bundle or a persistent profile.
    private static final class AddressDraft {
        final long tab;
        final String text;
        final int start,end;
        AddressDraft(long tab,EditText field) {
            this.tab=tab;
            text=field.getText().toString();
            start=Math.max(0,field.getSelectionStart());
            end=Math.max(0,field.getSelectionEnd());
        }
    }
    private AddressDraft draft;
    private static final class Retained {
        final Pages pages;
        final AddressDraft draft;
        final SaveState saves;
        Retained(Pages pages,AddressDraft draft,SaveState saves) {
            this.pages=pages;
            this.draft=draft;
            this.saves=saves;
        }
    }

    @Override public Object onRetainNonConfigurationInstance() {
        return new Retained(pages,address.hasFocus()?new AddressDraft(activeTab,address):draft,saves);
    }

    private void restoreAddress() {
        AddressDraft saved=draft;
        draft=null;
        if (saved==null || saved.tab!=activeTab || address.hasFocus()) return;
        address.setText(saved.text);
        if (address.requestFocus()) address.setSelection(saved.start,saved.end);
    }

    private int dp(int value) { return Math.round(value*getResources().getDisplayMetrics().density); }
    private boolean command(int kind,int x,int y,int arg,byte[] text) {
        return pages.command(activeTab,kind,x,y,arg,text);
    }
    private static byte[] utf(String s) { return s.getBytes(UTF_8); }
    private void notice(String s) { Toast.makeText(this,s,Toast.LENGTH_LONG).show(); }
    private Button action(String label,String desc,Runnable task) {
        Button b=new Button(this,null,android.R.attr.borderlessButtonStyle);
        b.setText(label); b.setTextColor(TEAL); b.setTextSize(20); b.setAllCaps(false);
        b.setContentDescription(desc); b.setPadding(0,0,0,0); b.setOnClickListener(v->task.run());
        return b;
    }
    private EditText field(String hint,int type) {
        EditText edit=new EditText(this);
        edit.setSingleLine(); edit.setInputType(type); edit.setTextColor(INK);
        edit.setTextSize(16); edit.setHint(hint); edit.setHintTextColor(0xff526c6b);
        edit.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        edit.setSaveEnabled(false);
        return edit;
    }
    private LinearLayout row() {
        LinearLayout bar=new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL); bar.setPadding(dp(8),0,dp(8),0); return bar;
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        // Only a configuration change inherits the old session. A finishing
        // Activity must never unbind pages belonging to the next launch.
        Retained retained=(Retained)getLastNonConfigurationInstance();
        pages=retained==null?new Pages(getApplicationContext()):retained.pages;
        saves=retained==null?new SaveState():retained.saves;
        draft=retained==null?null:retained.draft;
        dir=utf(getFilesDir().getAbsolutePath());
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL); root.setBackgroundColor(PAPER);
        root.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),
                         i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());
            return i.consumeSystemWindowInsets();
        });
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR |
            View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
            View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        getWindow().setStatusBarColor(PAPER); getWindow().setNavigationBarColor(PAPER);
        heading=new TextView(this); heading.setText(brand); heading.setTextColor(INK);
        heading.setGravity(Gravity.CENTER); heading.setTextSize(13); heading.setSingleLine();
        heading.setEllipsize(TextUtils.TruncateAt.END); root.addView(heading,-1,dp(30));
        LinearLayout top=navigationBar=row();
        address=field("输入网址",InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setSelectAllOnFocus(true); address.setImeOptions(EditorInfo.IME_ACTION_GO);
        address.setOnEditorActionListener((v,id,event)->{
            if (id==EditorInfo.IME_ACTION_GO || (event!=null && event.getKeyCode()==KeyEvent.KEYCODE_ENTER &&
                event.getAction()==KeyEvent.ACTION_DOWN)) { navigate(v.getText().toString()); return true; }
            return false;
        });
        GradientDrawable bg=new GradientDrawable(); bg.setColor(Color.WHITE); bg.setCornerRadius(dp(16));
        address.setBackground(bg); address.setPadding(dp(14),0,dp(10),0);
        top.addView(address,new LinearLayout.LayoutParams(0,dp(44),1));
        editText=action("编辑","编辑网页文字",()->page.showEditing(true));
        editText.setTextSize(15);
        editText.setFocusable(false);
        editText.setVisibility(View.GONE);
        top.addView(editText,dp(52),dp(48));
        top.addView(action("→","访问",()->navigate(address.getText().toString())),dp(48),dp(48));
        root.addView(top,-1,dp(56));
        editingBar=row();
        editingBar.setVisibility(View.GONE);
        copyText=editAction("复制",android.R.id.copy);
        cutText=editAction("剪切",android.R.id.cut);
        for (Button button:new Button[]{editAction("全选",android.R.id.selectAll),copyText,cutText,
                editAction("粘贴",android.R.id.paste),editAction("完成",0)}) {
            button.setTextSize(15);
            button.setFocusable(false);
            editingBar.addView(button,new LinearLayout.LayoutParams(0,dp(48),1));
        }
        root.addView(editingBar,-1,dp(56));
        content=new FrameLayout(this);
        content.setFocusableInTouchMode(true);
        root.addView(content,new LinearLayout.LayoutParams(-1,0,1));
        page=new Page(); content.addView(page,-1,-1);
        progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true); progress.setContentDescription("正在访问网页");
        progress.setVisibility(View.INVISIBLE);
        content.addView(progress,new FrameLayout.LayoutParams(-1,dp(4),Gravity.TOP));
        failure=new LinearLayout(this);
        failure.setOrientation(LinearLayout.VERTICAL); failure.setGravity(Gravity.CENTER);
        failure.setBackgroundColor(Color.WHITE); failure.setPadding(dp(28),0,dp(28),0);
        problem=new TextView(this); problem.setGravity(Gravity.CENTER);
        problem.setTextSize(17); problem.setTextColor(INK);
        problem.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        failure.addView(problem,-1,-2);
        retry=action("重新访问","重新访问",this::retryPage);
        retry.setTextSize(16); failure.addView(retry,-1,dp(56));
        failure.setVisibility(View.GONE); content.addView(failure,-1,-1);
        cancelRead=action("正在读取文件  ·  取消读取","取消读取",pages::cancelRead);
        cancelRead.setTextSize(15);
        cancelRead.setBackgroundColor(PAPER);
        cancelRead.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        cancelRead.setVisibility(View.GONE);
        content.addView(cancelRead,new FrameLayout.LayoutParams(-1,dp(48),Gravity.TOP));
        saveBar=action("","",()->{
            if (saves.current!=null) saves.cancel(false);
            else saves.warning=null;
            showSaveState();
        });
        saveBar.setTextSize(14);
        saveBar.setBackgroundColor(PAPER);
        saveBar.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        saveBar.setVisibility(View.GONE);
        content.addView(saveBar,new FrameLayout.LayoutParams(-1,dp(48),Gravity.BOTTOM));
        LinearLayout bar=row();
        back=action("‹","后退",()->requestNavigation(2,"后退",null));
        next=action("›","前进",()->requestNavigation(3,"前进",null));
        tabButton=action("1","标签页",this::showTabs);
        // Distinct touch targets in the same toolbar slot. A press that
        // outlives its request must never become a click on Refresh.
        stop=action("×","停止加载",this::stopDocument);
        stop.setVisibility(View.GONE);
        refresh=action("↻","刷新",()->{
            if (document>0) return;
            if (failed) retryPage();
            else if (!loading) requestNavigation(4,"刷新",null);
        });
        tabButton.setTextSize(16);
        back.setEnabled(false); next.setEnabled(false);
        for(Button b:new Button[]{back,next,action("⌂","主页",this::openHome),
                refresh,stop,
                tabButton,action("⋯","菜单",this::menu)})
            bar.addView(b,new LinearLayout.LayoutParams(0,dp(52),1));
        root.addView(bar,-1,dp(52));
        setContentView(root); page.requestFocus();
        if (started.compareAndSet(false,true)) {
            File folder=getFilesDir();
            files.execute(()->{
                try { roots=loadRoots(); }
                catch(Exception e) { startupError="启动失败，无法准备系统证书"; return; }
                // Versions through 7 wrote these public CA copies. Never
                // consult them, even when cleanup is not possible.
                for (String name:new String[]{"roots.pem","roots.tmp"}) {
                    java.nio.file.Path old=new File(folder,name).toPath();
                    try {
                        if (Files.isRegularFile(old,LinkOption.NOFOLLOW_LINKS)) Files.deleteIfExists(old);
                    } catch (IOException | SecurityException ignored) {}
                }
            });
        }
        update(0,null,null,null);
    }
    private static SystemRoots loadRoots() throws Exception {
        KeyStore roots=KeyStore.getInstance("AndroidCAStore"); roots.load(null);
        int n=0;
        try(ByteArrayOutputStream out=new ByteArrayOutputStream()) {
            for(Enumeration<String> e=roots.aliases();e.hasMoreElements();) {
                String name=e.nextElement();
                if (!name.startsWith("system:")) continue;
                java.security.cert.Certificate cert=roots.getCertificate(name);
                if (cert==null) continue;
                out.write(utf("-----BEGIN CERTIFICATE-----\n"));
                out.write(Base64.encode(cert.getEncoded(),Base64.DEFAULT));
                out.write(utf("-----END CERTIFICATE-----\n")); n++;
                if (out.size()>4*1024*1024) throw new IOException("System CA bundle too large");
            }
            if (n==0) throw new IOException("Missing Android system roots");
            return new SystemRoots(out.toByteArray());
        }
    }
    @Override protected void onStart() { super.onStart(); pages.setVisible(true); }
    @Override protected void onStop() {
        cancelImport();
        if (dav!=null) dav.cancelRead();
        // A paused Activity may still be visible in a split screen.
        if (!isChangingConfigurations()) pages.setVisible(false);
        super.onStop();
    }
    @Override protected void onResume() { super.onResume(); visible=true; ui.post(pump); }
    @Override protected void onPause() {
        if (uploadDialog!=null && pages.choosing==null) uploadDialog.cancel();
        if (formDialog!=null) formDialog.cancel();
        page.stopScroll();
        page.resetEditing();
        visible=attached=false;
        ui.removeCallbacks(pump);
        pages.pause();
        super.onPause();
    }
    @Override protected void onDestroy() {
        cancelImport();
        if (dav!=null) dav.dialog.dismiss();
        if (downloadDialog!=null) downloadDialog.dismiss();
        if (leaveDialog!=null) leaveDialog.dismiss();
        if (!isChangingConfigurations()) {
            saves.cancel(false);
            pages.close();
        }
        super.onDestroy();
    }
    private void retryPage() {
        if (current.isEmpty()) openHome();
        else navigate(current);
    }
    private void stopDocument() {
        if (document>0) command(PageService.STOP_DOCUMENT,document,0,0,null);
    }
    private final Runnable pump=new Runnable() {
        public void run() {
            if (!visible) return;
            showSaveState();
            if (startupError!=null) { heading.setText(brand+" · "+startupError); return; }
            if (page.bitmap!=null && loaded && roots!=null) {
                if (!attached) {
                    pages.resume(page.bitmap.getWidth(),page.bitmap.getHeight(),zoom,home);
                    attached=true;
                }
                Pages.Tab tab=pages.changed();
                if (tab!=null) showPage(tab);
                if (copy(page.bitmap)) page.invalidate();
            }
            ui.postDelayed(this,attached?32:100);
        }
    };
    private void showPage(Pages.Tab tab) {
        int pending=tab.dead || !tab.ready || !tab.error.isEmpty() ? 0 : tab.document;
        if (activeTab!=tab.id || document!=pending) {
            for (Button button:new Button[]{refresh,stop}) {
                button.cancelPendingInputEvents();
                button.setPressed(false);
            }
            document=pending;
            stop.setVisibility(document>0?View.VISIBLE:View.GONE);
            refresh.setVisibility(document>0?View.GONE:View.VISIBLE);
        }
        if (tab.id!=activeTab || (tab.flags&4)!=0 || !tab.error.isEmpty() || !tab.url.equals(current))
            page.stopScroll();
        if (tab.id!=activeTab) {
            activeTab=tab.id;
            page.setEditor(Pages.EditorState.NONE);
            page.bitmap.eraseColor(Color.WHITE);
            page.invalidate();
        }
        selectedTab=pages.index();
        tabTitles=pages.labels();
        tabButton.setText(Integer.toString(tabTitles.length));
        current=tab.url;
        if (draft!=null) restoreAddress();
        if (!address.hasFocus()) address.setText(current);
        loading=(tab.flags&4)!=0;
        failed=!tab.error.isEmpty();
        refresh.setEnabled(!loading);
        String caption=tab.title;
        if (!tab.dead) {
            if (!tab.ready) caption="正在"+tab.startupPhase()+"…";
            else if (failed) caption="访问失败";
            else if (loading) caption="正在访问…";
        }
        heading.setText(brand+"  ·  "+tab.storageWarning()+caption);
        progress.setVisibility(loading?View.VISIBLE:View.INVISIBLE);
        cancelRead.setVisibility(pages.showingRead()?View.VISIBLE:View.GONE);
        failure.setVisibility(failed?View.VISIBLE:View.GONE);
        if ((failed || loading) && page.hasFocus()) content.requestFocus();
        page.setVisibility(failed || loading?View.INVISIBLE:View.VISIBLE);
        if (!failed && !loading && content.isFocused()) page.requestFocus();
        if (failed) {
            problem.setText(tab.error);
            retry.setEnabled(tab.dead || !current.isEmpty());
        }
        back.setEnabled((tab.flags&1)!=0); next.setEnabled((tab.flags&2)!=0);
        back.setAlpha(back.isEnabled()?1f:.35f); next.setAlpha(next.isEnabled()?1f:.35f);
        page.setEditor(failed || loading?Pages.EditorState.NONE:tab.editor);
        if (tab.copyRequest!=0) page.acceptCopy(tab);
        if (!tab.download.isEmpty()) offerDownload(tab);
        if (tab.formRequest>0 && tab.answeredForm!=tab.formRequest) confirmForm(tab);
        if (tab.uploadRequest>0 && tab.answeredUpload!=tab.uploadRequest) pickFiles(tab);
        if (!tab.linkTarget.isEmpty()) {
            if (!visible || !hasWindowFocus() || address.hasFocus() || formDialog!=null ||
                    leaveDialog!=null || downloadDialog!=null || uploadDialog!=null) tab.linkTarget="";
            else if (!pages.follow(tab)) notice("最多同时打开 4 个标签页");
        }
    }
    private void pickFiles(Pages.Tab tab) {
        Pages.Selection request=pages.new Selection(tab);
        if (!request.current() || !visible || pages.choosing!=null || uploadDialog!=null ||
                formDialog!=null || leaveDialog!=null || downloadDialog!=null) {
            request.finish(null);
            return;
        }
        uploadDialog=new AlertDialog.Builder(this).setTitle("选择文件上传")
            .setMessage(tab.uploadOrigin+"\n网站将能读取所选文件的名称和内容。"+
                (request.multiple?"最多选择 16 个文件，合计不超过 16 MiB。":"请选择一个不超过 16 MiB 的文件。"))
            .setNegativeButton("取消",(d,k)->request.finish(null))
            .setOnCancelListener(d->request.finish(null))
            .setOnDismissListener(d->uploadDialog=null)
            .setPositiveButton("选择文件",(d,k)->{
                if (!visible || !request.current()) { request.finish(null); return; }
                pages.choosing=request;
                Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE,request.multiple);
                try { chooseDocument(picker,PICK_FILES); }
                catch (ActivityNotFoundException e) {
                    pages.choosing=null;
                    request.finish(null);
                    notice("系统没有文件选择器");
                }
            }).show();
    }
    private void confirmForm(Pages.Tab tab) {
        int request=tab.formRequest;
        if (failed || loading || !visible || formDialog!=null || leaveDialog!=null || downloadDialog!=null) {
            if (formDialog==null || request!=displayedForm) tab.answerForm(request,false);
            return;
        }
        Pages.LeavePlan before=pages.planLeave(false);
        displayedForm=request;
        formDialog=new AlertDialog.Builder(this).setTitle("重新提交表单？")
            .setMessage(tab.formOrigin+"\n再次发送表单可能会重复下单或重复发布。取消会保留当前页面。")
            .setNegativeButton("取消",(d,k)->tab.answerForm(request,false))
            .setOnCancelListener(d->tab.answerForm(request,false))
            .setOnDismissListener(d->formDialog=null)
            .setPositiveButton("重新提交",(d,k)->tab.answerForm(request,
                visible && !isFinishing() && !isDestroyed() && !failed && !loading && before.current()))
            .show();
    }
    private int displayedForm;
    private void showTabs() {
        if (tabTitles.length==0) { notice("内核正在启动"); return; }
        AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle("标签页")
            .setSingleChoiceItems(tabTitles,selectedTab,(d,k)->{
                d.dismiss();
                if (k!=selectedTab) switchTab(15,k);
            })
            .setPositiveButton("新建标签页",(d,k)->{
                if (tabTitles.length>=4) notice("最多同时打开 4 个标签页");
                else switchTab(14,0);
            });
        if (tabTitles.length>1) {
            dialog.setNegativeButton("关闭当前页",(d,k)->requestClose(false));
            if (pages.planSleep().count()>0)
                dialog.setNeutralButton("释放内存",(d,k)->confirmSleep());
        }
        dialog.show();
    }
    private void confirmSleep() {
        Pages.SleepPlan plan=pages.planSleep();
        if (plan.count()==0) { notice("没有可休眠的后台网页"); return; }
        new AlertDialog.Builder(this).setTitle("休眠 "+plan.count()+" 个后台标签？")
            .setMessage("只保留这些标签的标题和地址，未保存的表单、脚本状态和前进后退记录会丢失。"
                +"当前标签不受影响。选回休眠标签后，可手动重新访问。")
            .setNegativeButton("取消",null)
            .setPositiveButton("休眠",(d,k)->{
                int count=plan.apply();
                if (count==0) notice("后台标签状态已变化，请重新确认");
                else notice("已休眠 "+count+" 个后台标签"+(count<plan.count()?"，已跳过状态变化的标签":""));
            }).show();
    }
    private void prepareSwitch() {
        page.stopScroll();
        content.requestFocus();
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(content.getWindowToken(),0);
    }
    private void switchTab(int op,int index) {
        prepareSwitch();
        if (!command(op,0,0,index,null)) notice("无法切换标签页");
    }
    private void requestClose(boolean exitAll) {
        if (!exitAll && pages.index()!=selectedTab) { notice("当前标签已变化，请重新确认"); return; }
        Pages.LeavePlan plan=pages.planLeave(exitAll);
        if (!exitAll && plan.count()==0) { finishClose(plan); return; }
        confirmLeave(plan,exitAll?"退出浏览器":"关闭当前页",exitAll?"仍然退出":"仍然关闭",
                     ()->finishClose(plan));
    }
    private void confirmLeave(Pages.LeavePlan plan,String action,String confirm,Runnable proceed) {
        if (leaveDialog!=null) return;
        AlertDialog.Builder dialog=new AlertDialog.Builder(this).setNegativeButton("取消",null);
        if (plan.count()==0) {
            dialog.setMessage("关闭所有标签页并退出？未保存的页面内容会丢失。")
                .setPositiveButton("退出",(d,k)->finishClose(plan));
        } else {
            dialog.setTitle(plan.count()+" 个标签页有未保存的网站数据")
                .setMessage(action+"可能会丢失草稿。"
                    +"重试保存会保留页面。请等未保存提示消失后，再执行刚才的操作。")
                .setNeutralButton("重试保存",(d,k)->{
                    if (!isFinishing() && !isDestroyed() && !plan.retry())
                        notice("页面状态已变化，请重新查看保存状态");
                })
                .setPositiveButton(confirm,(d,k)->{
                    if (isFinishing() || isDestroyed()) return;
                    if (!plan.current()) { notice("页面状态已变化，请重新确认"); return; }
                    proceed.run();
                });
        }
        leaveDialog=dialog.show();
        leaveDialog.setOnDismissListener(d->leaveDialog=null);
    }
    private void finishClose(Pages.LeavePlan plan) {
        if (isFinishing() || isDestroyed()) return;
        if (!plan.closeTabs()) { notice("页面状态已变化，请重新确认"); return; }
        if (plan.exitAll) {
            ui.removeCallbacks(pump);
            finishAndRemoveTask();
        } else prepareSwitch();
    }
    private void openHome() { requestNavigation(home.isEmpty()?10:1,"回主页",home); }
    private void navigate(String url) { requestNavigation(1,"访问",url); }
    private void requestNavigation(int op,String action,String url) {
        if (leaveDialog!=null) return;
        if (!pages.canRetryStorage(activeTab)) { performNavigation(op,url); return; }
        try {
            if (op==1 && address(utf(url)).length==0) throw new IllegalArgumentException();
        } catch(IllegalArgumentException e) { notice("请输入有效的 HTTP 或 HTTPS 网址"); return; }
        // Capture the intended destination. Never resume the navigation from
        // a retry callback or read a changed address field after confirmation.
        confirmLeave(pages.planLeave(false),action,"仍然"+action,()->performNavigation(op,url));
    }
    private void performNavigation(int op,String url) {
        try {
            page.stopScroll();
            if (!command(op,0,0,0,op==1?utf(url):null)) { notice("内核正在启动"); return; }
            if (op!=1) return;
            address.setText(url);
            if (!page.requestFocus()) content.requestFocus();
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(page.getWindowToken(),0);
        } catch(IllegalArgumentException e) { notice("请输入有效的 HTTP 或 HTTPS 网址"); }
    }
    @Override public void onBackPressed() {
        if (address.hasFocus()) { address.setText(current); if (!page.requestFocus()) content.requestFocus(); }
        else if (document>0) stopDocument();
        else if (back.isEnabled()) requestNavigation(2,"后退",null);
        else if (tabTitles.length>1) requestClose(false);
        else if (Build.VERSION.SDK_INT<31 && pages.canRetryStorage(activeTab)) requestClose(true);
        else super.onBackPressed();
    }

    private Button editAction(String label,int id) {
        return action(label,label,()->{
            page.showEditing(false);
            if (id!=0) page.contextAction(id);
        });
    }

    private class Page extends View {
        Bitmap bitmap;
        private Pages.EditorState state=Pages.EditorState.NONE;
        private InputConnection editor;
        private int batchDepth;
        private int pendingCopy,pasteAfterCopy;
        private long copyDeadline;
        private boolean cutting;
        long lastTap=-10000;
        private long firstTapUp=-1;
        private float firstTapX,firstTapY;
        private boolean secondTap;
        final GestureDetector gestures;
        private final OverScroller fling=new OverScroller(Browser.this);
        private final ViewConfiguration touch=ViewConfiguration.get(Browser.this);
        private long gestureTab;
        private int anchorX,anchorY,lastX,lastY;
        private float remainderX,remainderY;
        private float startX,startY,touchX,touchY;
        private boolean scrolling,stopTap,singleDrag;
        private float span,focusX,focusY;
        private boolean pinching;

        // One Blink gesture per drag, including its momentum. Keep the
        // hit-test point fixed and carry fractional bitmap pixels forward.
        private boolean moveBy(float dx,float dy) {
            if (gestureTab==0 || gestureTab!=activeTab || !visible || !attached) return false;
            remainderX+=dx*bitmap.getWidth()/getWidth();
            remainderY+=dy*bitmap.getHeight()/getHeight();
            int x=Math.round(remainderX),y=Math.round(remainderY);
            remainderX-=x;
            remainderY-=y;
            if (x==0 && y==0) return true;
            // Two signed 16-bit offsets. Zero closes the gesture.
            int packed=(Math.max(-32767,Math.min(32767,y))<<16) |
                       (Math.max(-32767,Math.min(32767,x))&0xffff);
            if (!pages.command(gestureTab,6,anchorX,anchorY,packed,null)) return false;
            scrolling=true;
            return true;
        }
        private final Runnable coast=new Runnable() {
            @Override public void run() {
                if (fling.computeScrollOffset()) {
                    int x=fling.getCurrX(),y=fling.getCurrY();
                    if (moveBy(x-lastX,y-lastY) && !fling.isFinished()) {
                        lastX=x;
                        lastY=y;
                        postOnAnimation(this);
                        return;
                    }
                }
                stopScroll();
            }
        };
        private boolean startFling(float vx,float vy) {
            if (!scrolling || gestureTab!=activeTab) return false;
            int limit=touch.getScaledMaximumFlingVelocity();
            lastX=lastY=0;
            fling.fling(0,0,Math.max(-limit,Math.min(limit,Math.round(vx))),
                Math.max(-limit,Math.min(limit,Math.round(vy))),
                Integer.MIN_VALUE,Integer.MAX_VALUE,Integer.MIN_VALUE,Integer.MAX_VALUE);
            postOnAnimation(coast);
            return true;
        }
        void stopScroll() {
            firstTapUp=-1;
            finishScroll();
        }
        private void finishScroll() {
            removeCallbacks(coast);
            fling.forceFinished(true);
            if (scrolling) pages.command(gestureTab,6,anchorX,anchorY,0,null);
            if (pinching) pages.command(gestureTab,PageService.PINCH,0,0,0,null);
            pinching=scrolling=singleDrag=false;
            span=0;
            gestureTab=0;
            remainderX=remainderY=0;
        }
        private boolean pinch(float x,float y,float ratio) {
            // The native compositor expects a point in bitmap pixels and
            // an incremental scale. Zero is reserved for ending the gesture.
            return pages.command(gestureTab,PageService.PINCH,
                Math.round(x*bitmap.getWidth()/getWidth()),Math.round(y*bitmap.getHeight()/getHeight()),
                Math.max(1,Math.round(ratio*65536)),null);
        }
        private void twoFingers(MotionEvent e) {
            int action=e.getActionMasked();
            if (gestureTab==0 || gestureTab!=activeTab || !visible || !attached ||
                    e.getPointerCount()!=2 || action==MotionEvent.ACTION_CANCEL) {
                stopScroll();
                return;
            }
            float x=(e.getX(0)+e.getX(1))/2, y=(e.getY(0)+e.getY(1))/2;
            int slop=touch.getScaledTouchSlop();
            float distance=Math.max(slop,(float)Math.hypot(e.getX(1)-e.getX(0),e.getY(1)-e.getY(0)));
            if (action==MotionEvent.ACTION_POINTER_DOWN) {
                // Cancel the single-finger detector (including its long-press
                // timer) and finish any drag before starting a viewport gesture.
                MotionEvent cancel=MotionEvent.obtain(e);
                cancel.setAction(MotionEvent.ACTION_CANCEL);
                gestures.onTouchEvent(cancel);
                cancel.recycle();
                stopScroll();
                gestureTab=activeTab;
                span=distance;
                focusX=x;
                focusY=y;
                return;
            }
            if (span>0 && (pinching || Math.abs(distance-span)>slop || Math.hypot(x-focusX,y-focusY)>slop)) {
                if (!pinching) pinching=pinch(focusX,focusY,1);
                if (!pinching || !pinch(x,y,distance/span)) { stopScroll(); return; }
                span=distance;
                focusX=x;
                focusY=y;
            }
            if (action==MotionEvent.ACTION_POINTER_UP) stopScroll();
        }
        @Override public void onWindowFocusChanged(boolean focused) {
            super.onWindowFocusChanged(focused);
            if (!focused) { stopScroll(); resetEditing(); }
        }
        @Override protected void onFocusChanged(boolean focused,int direction,Rect previous) {
            super.onFocusChanged(focused,direction,previous);
            resetEditing();
        }
        Page() {
            super(Browser.this); setFocusableInTouchMode(true); setBackgroundColor(Color.WHITE);
            gestures=new GestureDetector(Browser.this,new GestureDetector.SimpleOnGestureListener(){
                @Override public boolean onDown(MotionEvent e) {
                    stopTap=!fling.isFinished();
                    // Use physical input times, before Binder and Blink can
                    // queue both presses together. Keep nearby controls distinct.
                    long gap=e.getEventTime()-firstTapUp;
                    secondTap=firstTapUp>=0 && gap>=0 && gap<=ViewConfiguration.getDoubleTapTimeout() &&
                        Math.hypot(e.getX()-firstTapX,e.getY()-firstTapY)<=touch.getScaledTouchSlop();
                    stopScroll();
                    gestureTab=activeTab;
                    singleDrag=true;
                    startX=touchX=e.getX();
                    startY=touchY=e.getY();
                    anchorX=px(e);
                    anchorY=py(e);
                    return true;
                }
                @Override public boolean onSingleTapUp(MotionEvent e) {
                    if (scrolling || stopTap || gestureTab!=activeTab) return true;
                    requestFocus(); performClick(); lastTap=SystemClock.uptimeMillis();
                    if (!command(5,px(e),py(e),secondTap?2:1,null)) return false;
                    if (!secondTap) {
                        firstTapUp=e.getEventTime();
                        firstTapX=e.getX();
                        firstTapY=e.getY();
                    }
                    return true;
                }
                @Override public boolean onScroll(MotionEvent a,MotionEvent b,float dx,float dy) {
                    touchX=b.getX();
                    touchY=b.getY();
                    return moveBy(-dx,-dy);
                }
                @Override public boolean onFling(MotionEvent a,MotionEvent b,float vx,float vy) {
                    return startFling(vx,vy);
                }
                @Override public void onLongPress(MotionEvent e) {
                    singleDrag=false;
                    if (stopTap || gestureTab!=activeTab) return;
                    requestFocus(); lastTap=SystemClock.uptimeMillis();
                    command(5,px(e),py(e),1,null);
                    if(state.mode!=0) getSystemService(InputMethodManager.class).showSoftInput(Page.this,0);
                }
            });
            // SimpleOnGestureListener also implements OnDoubleTapListener.
            // Disable that path so the second gesture still receives ordinary
            // tap, drag, long-press and cancellation handling.
            gestures.setOnDoubleTapListener(null);
        }
        int px(MotionEvent e){ return (int)(e.getX()*bitmap.getWidth()/getWidth()); }
        int py(MotionEvent e){ return (int)(e.getY()*bitmap.getHeight()/getHeight()); }
        @Override public boolean onTouchEvent(MotionEvent e) {
            if (bitmap==null) return false;
            int action=e.getActionMasked();
            if (e.getPointerCount()>1 || span>0) { twoFingers(e); return true; }
            // A second finger cancelled the original DOWN. Its remaining
            // finger cannot produce a click or fling on this or another tab.
            if (action!=MotionEvent.ACTION_DOWN && gestureTab==0) return true;
            // GestureDetector only calls onScroll for MOVE. A busy device
            // may deliver most (or all) of a swipe in the final UP.
            boolean finish=singleDrag && action==MotionEvent.ACTION_UP;
            float dx=e.getX()-touchX,dy=e.getY()-touchY;
            int slop=touch.getScaledTouchSlop();
            if (finish && (scrolling || Math.hypot(dx,dy)>slop))
                moveBy(dx,dy);
            boolean handled=gestures.onTouchEvent(e);
            if (finish && scrolling && fling.isFinished() && Math.hypot(dx,dy)>slop) {
                // Recover velocity only for short, straight gestures with
                // a large missing tail and no velocity from the system.
                long ms=e.getEventTime()-e.getDownTime();
                float x=e.getX()-startX,y=e.getY()-startY;
                if (ms>=32 && ms<=200 && dx*x+dy*y>=(x*x+y*y)*.25f &&
                    Math.hypot(x,y)*1000>=touch.getScaledMinimumFlingVelocity()*ms)
                    handled|=startFling(x*1000/ms,y*1000/ms);
            }
            if (action==MotionEvent.ACTION_CANCEL) stopScroll();
            else if (action==MotionEvent.ACTION_UP && fling.isFinished()) finishScroll();
            return handled;
        }
        @Override public boolean performClick(){ super.performClick(); return true; }
        private boolean editable() {
            return visible && attached && !failed && !loading && hasFocus() && hasWindowFocus() &&
                isAttachedToWindow() && state.mode!=0 && state.node>0;
        }
        void showEditing(boolean show) {
            show=show && editable();
            navigationBar.setVisibility(show?GONE:VISIBLE);
            editingBar.setVisibility(show?VISIBLE:GONE);
            editText.setVisibility(hasFocus() && state.mode!=0 && state.node>0?VISIBLE:GONE);
            boolean selection=state.mode!=2 && state.start>=0 && state.end>state.start;
            copyText.setEnabled(selection);
            cutText.setEnabled(selection);
            copyText.setAlpha(selection?1f:.4f);
            cutText.setAlpha(selection?1f:.4f);
        }
        void resetEditing() {
            pendingCopy=pasteAfterCopy=0;
            showEditing(false);
        }
        boolean contextAction(int id) {
            if (id==android.R.id.selectAll) return edit(PageService.SELECT_ALL);
            if (id==android.R.id.copy) return edit(PageService.COPY_TEXT);
            if (id==android.R.id.cut) return edit(PageService.CUT_TEXT);
            if (id==android.R.id.paste || id==android.R.id.pasteAsPlainText) return edit(PageService.PASTE_TEXT);
            return false;
        }
        private boolean edit(int op) {
            if (!editable()) return false;
            // The IME can deliver Ctrl+X and Ctrl+V in the same batch.
            // Never read the old system clip while awaiting the selection.
            if ((op==PageService.CTRL_PASTE || op==PageService.CTRL_SHIFT_PASTE) &&
                    pendingCopy!=0 && SystemClock.uptimeMillis()<=copyDeadline) {
                pasteAfterCopy=op;
                return true;
            }
            pendingCopy=pasteAfterCopy=0;
            if (op==PageService.SELECT_ALL) return command(op,0,0,0,null);
            if (op==PageService.COPY_TEXT || op==PageService.CUT_TEXT ||
                    op==PageService.CTRL_COPY || op==PageService.CTRL_CUT) {
                if (state.mode==2) return false;
                cutting=op==PageService.CUT_TEXT || op==PageService.CTRL_CUT;
                if (++pages.clipboardSequence<=0) pages.clipboardSequence=1;
                if (!command(op,state.node,pages.clipboardSequence,0,null)) return false;
                pendingCopy=pages.clipboardSequence;
                copyDeadline=SystemClock.uptimeMillis()+3000;
                return true;
            }
            if (op!=PageService.PASTE_TEXT && op!=PageService.CTRL_PASTE && op!=PageService.CTRL_SHIFT_PASTE)
                return false;
            try {
                ClipData data=getSystemService(ClipboardManager.class).getPrimaryClip();
                // Never resolve a URI, launch an Intent or interpret HTML.
                CharSequence raw=data==null || data.getItemCount()!=1?null:data.getItemAt(0).getText();
                if (TextUtils.isEmpty(raw)) { notice("剪贴板中没有可粘贴的文字"); return false; }
                if (raw.length()>65536) { notice("粘贴内容超过 64 KiB"); return false; }
                String value=raw.toString();
                byte[] text=utf(value);
                if (text.length>65536) { notice("粘贴内容超过 64 KiB"); return false; }
                if (value.indexOf(0)>=0 || !value.equals(new String(text,UTF_8))) return false;
                return command(op,state.node,0,0,text);
            } catch (RuntimeException unavailable) {
                notice("无法读取剪贴板");
                return false;
            }
        }
        void acceptCopy(Pages.Tab tab) {
            int request=tab.copyRequest;
            String value=tab.copied;
            tab.copyRequest=0;
            tab.copied="";
            if (request!=pendingCopy) return;
            int queued=pasteAfterCopy;
            pendingCopy=pasteAfterCopy=0;
            if (!editable() || state.mode==2 || SystemClock.uptimeMillis()>copyDeadline ||
                    tab.id!=activeTab || value.isEmpty() || utf(value).length>65536) return;
            try {
                getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("",value));
            } catch (RuntimeException unavailable) {
                notice("无法写入剪贴板");
                return;
            }
            // Delete only after the OS accepted the copy. Blink checks the
            // field, offset and selected text again before applying the cut.
            if (cutting && !command(PageService.FINISH_CUT,state.node,tab.copyStart,0,utf(value))) return;
            if (queued!=0) command(queued,state.node,0,0,utf(value));
        }
        private void reportSelection() {
            if (editor==null || batchDepth!=0 || !visible || !hasFocus() || !isAttachedToWindow() ||
                    state.start<0 || state.end<0) return;
            getSystemService(InputMethodManager.class).updateSelection(this,state.start,state.end,
                state.composingStart,state.composingEnd);
        }
        void setEditor(Pages.EditorState next) {
            Pages.EditorState previous=state;
            state=next;
            if (previous.mode==state.mode && previous.node==state.node) {
                if (editingBar.getVisibility()==VISIBLE) showEditing(true);
                if (previous.start!=state.start || previous.end!=state.end ||
                    previous.composingStart!=state.composingStart || previous.composingEnd!=state.composingEnd)
                    reportSelection();
                return;
            }
            resetEditing();
            // Invalidate the previous field even if the IME has queued edits
            // and the new field requests exactly the same keyboard layout.
            editor=null;
            if (!hasFocus()) return;
            InputMethodManager ime=getSystemService(InputMethodManager.class);
            ime.restartInput(this);
            if (state.mode==0) ime.hideSoftInputFromWindow(getWindowToken(),0);
            else if (SystemClock.uptimeMillis()-lastTap<2000) ime.showSoftInput(this,0);
        }
        private boolean clipboardShortcut(KeyEvent event) {
            if (!event.isCtrlPressed() || event.isAltPressed() || event.isMetaPressed() || !editable()) return false;
            int op;
            switch (event.getKeyCode()) {
            case KeyEvent.KEYCODE_C:
            case KeyEvent.KEYCODE_X:
                if (event.isShiftPressed()) return false;
                op=event.getKeyCode()==KeyEvent.KEYCODE_C?PageService.CTRL_COPY:PageService.CTRL_CUT;
                break;
            case KeyEvent.KEYCODE_V:
                op=event.isShiftPressed()?PageService.CTRL_SHIFT_PASTE:PageService.CTRL_PASTE;
                break;
            default: return false;
            }
            // One user press produces one Blink key pair, including when
            // Android delivers the same shortcut via InputConnection.
            if (event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0) edit(op);
            return true;
        }
        private int webKey(KeyEvent event) {
            if (event.isAltPressed() || event.isMetaPressed()) return 0;
            switch(event.getKeyCode()) {
            case KeyEvent.KEYCODE_DEL: return 8;
            case KeyEvent.KEYCODE_FORWARD_DEL: return 46;
            case KeyEvent.KEYCODE_ENTER: return 13;
            case KeyEvent.KEYCODE_MOVE_END: return 35;
            case KeyEvent.KEYCODE_MOVE_HOME: return 36;
            case KeyEvent.KEYCODE_DPAD_LEFT: return 37;
            case KeyEvent.KEYCODE_DPAD_UP: return 38;
            case KeyEvent.KEYCODE_DPAD_RIGHT: return 39;
            case KeyEvent.KEYCODE_DPAD_DOWN: return 40;
            case KeyEvent.KEYCODE_A: return event.isCtrlPressed() ? 'A' : 0;
            default: return 0;
            }
        }
        private boolean sendWebKey(int key,KeyEvent event) {
            // Pass a snapshot with the key. Blink decides whether the page
            // cancelled it and applies its ordinary selection behavior.
            int modifiers=(event.isShiftPressed()?1:0) | (event.isCtrlPressed()?2:0);
            return command(8,modifiers,0,key,null);
        }
        @Override public boolean onKeyDown(int code,KeyEvent event) {
            if (clipboardShortcut(event)) return true;
            int key=webKey(event);
            if (key!=0) return sendWebKey(key,event);
            int ch=event.getUnicodeChar();
            if (ch>=32 && Character.isValidCodePoint(ch) && !event.isCtrlPressed()) {
                return command(7,1,0,0,utf(new String(Character.toChars(ch))));
            }
            return super.onKeyDown(code,event);
        }
        @Override public boolean onCheckIsTextEditor(){ return true; }
        @Override public InputConnection onCreateInputConnection(EditorInfo info) {
            info.inputType=InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS;
            info.initialSelStart=state.start;
            info.initialSelEnd=state.end;
            switch(state.mode) {
            case 2: info.inputType|=InputType.TYPE_TEXT_VARIATION_PASSWORD; break;
            case 3: info.inputType|=InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS; break;
            case 4: info.inputType=InputType.TYPE_CLASS_PHONE; break;
            case 5: info.inputType=InputType.TYPE_CLASS_NUMBER|InputType.TYPE_NUMBER_FLAG_DECIMAL|InputType.TYPE_NUMBER_FLAG_SIGNED; break;
            case 6: info.inputType|=InputType.TYPE_TEXT_VARIATION_URI; break;
            }
            info.imeOptions=EditorInfo.IME_ACTION_DONE|EditorInfo.IME_FLAG_NO_EXTRACT_UI|EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING;
            final long owner=activeTab;
            batchDepth=0;
            return editor=new BaseInputConnection(this,true) {
                // Android can finish queued edits after a tab switch or
                // restartInput. Only the connection that owns this View may edit.
                private boolean currentEditor() {
                    return editor==this && owner==activeTab && visible && hasFocus() && isAttachedToWindow();
                }
                @Override public boolean beginBatchEdit() {
                    if (!currentEditor()) return false;
                    ++batchDepth;
                    return true;
                }
                @Override public boolean endBatchEdit() {
                    if (editor!=this || batchDepth==0) return false;
                    if (--batchDepth==0) reportSelection();
                    return batchDepth!=0;
                }
                @Override public void closeConnection() {
                    super.closeConnection();
                    if (editor==this) editor=null;
                }
                private boolean sendText(int kind,CharSequence text,int cursor) {
                    if (text==null || text.length()>262144 || !currentEditor()) return false;
                    byte[] bytes=utf(text.toString());
                    if (bytes.length>262144) return false;
                    try { return command(kind,cursor,0,0,bytes); }
                    catch(IllegalArgumentException invalid) { return false; }
                }
                @Override public boolean commitText(CharSequence text,int cursor) {
                    return sendText(7,text,cursor);
                }
                @Override public boolean setComposingText(CharSequence text,int cursor) {
                    return sendText(11,text,cursor);
                }
                @Override public boolean finishComposingText() {
                    return currentEditor() && command(12,0,0,0,null);
                }
                private boolean deleteAround(int kind,int before,int after) {
                    return before>=0 && after>=0 && before<=262144 && after<=262144 &&
                           currentEditor() && command(kind,before,after,0,null);
                }
                @Override public boolean deleteSurroundingText(int before,int after) {
                    return deleteAround(13,before,after);
                }
                @Override public boolean deleteSurroundingTextInCodePoints(int before,int after) {
                    return deleteAround(PageService.DELETE_CODE_POINTS,before,after);
                }
                @Override public boolean setSelection(int start,int end) {
                    // The offsets use UTF-16 units and may arrive in reverse
                    // order. The editable text stays in its page process.
                    return currentEditor() && start>=0 && end>=0 &&
                        command(PageService.SET_SELECTION,Math.min(start,end),Math.max(start,end),0,null);
                }
                @Override public boolean performContextMenuAction(int id) {
                    return currentEditor() && contextAction(id);
                }
                @Override public boolean performEditorAction(int action) {
                    return currentEditor() && command(8,0,0,13,null);
                }
                @Override public boolean sendKeyEvent(KeyEvent event) {
                    if (!currentEditor()) return false;
                    if (clipboardShortcut(event)) return true;
                    int key=webKey(event);
                    if (key==0) return super.sendKeyEvent(event);
                    return event.getAction()!=KeyEvent.ACTION_DOWN || sendWebKey(key,event);
                }
            };
        }
        @Override protected void onSizeChanged(int w,int h,int oldw,int oldh) {
            stopScroll();
            if (w<1 || h<1) return;
            float scale=Math.max(Math.max(w,h)/4096f,Math.max(1f,getResources().getDisplayMetrics().density/1.5f));
            bitmap=Bitmap.createBitmap(Math.max(1,Math.round(w/scale)),Math.max(1,Math.round(h/scale)),Bitmap.Config.ARGB_8888);
            attached=false;
        }
        @Override protected void onDraw(Canvas canvas) {
            if (bitmap!=null) canvas.drawBitmap(bitmap,null,new Rect(0,0,getWidth(),getHeight()),null);
        }
    }

    private void menu() {
        String[] entries={"添加当前页到书签","打开或删除书签","最近访问","缩放 · "+zoom+"%",
            "从文件导入配置","导出配置到文件","从 WebDAV 拉取","推送到 WebDAV","打开网页键盘","将当前页设为主页"};
        long owner=activeTab;
        AlertDialog.Builder menu=new AlertDialog.Builder(this).setTitle(brand).setItems(entries,(dialog,i)->{
            switch (i) {
            case 0: case 9:
                if (current.isEmpty() || failed || loading) notice("请先打开网页");
                else update(i==0?4:5,utf(current),null,null);
                break;
            case 1:
                if (favorites.length==0) { notice("暂无书签"); break; }
                String[] urls=favorites;
                new AlertDialog.Builder(this).setTitle("书签").setItems(urls,(d,k)->
                    new AlertDialog.Builder(this).setMessage(urls[k])
                        .setPositiveButton("访问",(a,b)->navigate(urls[k]))
                        .setNegativeButton("删除",(a,b)->update(7,utf(urls[k]),null,null)).show()).show();
                break;
            case 2:
                if (pages.recent.isEmpty()) {
                    new AlertDialog.Builder(this).setMessage("本次会话暂无访问记录")
                        .setPositiveButton("关闭",null).show();
                    break;
                }
                String[] items=pages.recent.toArray(new String[0]);
                new AlertDialog.Builder(this).setTitle("最近访问 · 仅本次会话")
                    .setItems(items,(d,k)->navigate(items[k]))
                    .setNegativeButton("关闭",null)
                    .setNeutralButton("清空列表",(d,k)->pages.recent.clear()).show();
                break;
            case 3:
                String[] levels={"50","75","90","100","110","125","150","175","200","250","300"};
                new AlertDialog.Builder(this).setTitle("缩放百分比").setItems(levels,
                    (d,k)->update(6,utf(levels[k]),null,null)).show();
                break;
            case 4:
                confirm(()->document(IMPORT)); break;
            case 5: document(EXPORT); break;
            case 6: confirm(()->sync(2)); break;
            case 7: sync(3); break;
            case 8: page.requestFocus(); getSystemService(InputMethodManager.class).showSoftInput(page,0); break;
            }
        }).setNeutralButton("网站数据",(dialog,i)->websiteData(null,LOCAL_STORAGE))
          .setNegativeButton("退出浏览器",(dialog,i)->requestClose(true));
        if (pages.canRetryStorage(owner))
            menu.setPositiveButton("重试保存",(dialog,i)->{
                if (!pages.canRetryStorage(owner) || !pages.command(owner,PageService.RETRY_STORAGE,0,0,0,null))
                    notice("当前标签已变化，请重新查看保存状态");
            });
        menu.show();
    }
    private void confirmCookieCleanup(String scope) {
        String target=scope==null?"所有网站":scope+(scope.startsWith(".")?"（含子域）":"（仅此主机）");
        new AlertDialog.Builder(this)
            .setTitle(scope==null?"清除所有网站的持久 Cookie？":"清除所选范围的持久 Cookie？")
            .setMessage(target+"\n\n将清除所有路径的持久 Cookie，可能需要重新登录。"
                +"页面内的会话 Cookie、localStorage 和书签会保留。打开的页面可以再次保存数据。")
            .setNegativeButton("取消",null)
            .setPositiveButton("清除数据",(a,b)->websiteData(scope,scope==null?CLEAR_ALL_COOKIES:COOKIE_SCOPES))
            .show();
    }
    private void websiteData(String remove,int mode) {
        boolean cookies=mode!=LOCAL_STORAGE;
        files.execute(()->{
            try {
                if (mode==CLEAR_ALL_COOKIES) {
                    siteData(dir,null,CLEAR_ALL_COOKIES);
                } else if (remove!=null) {
                    siteData(dir,utf(remove),mode);
                    // A rotation can replace the Activity while the same pages survive.
                    if (!cookies) ui.post(pages::storageCleared);
                }
                String summary=new String(siteData(dir,null,cookies?COOKIE_SCOPES:LOCAL_STORAGE),UTF_8);
                ui.post(()->{
                    if (isDestroyed() || isFinishing()) return;
                    if (mode==CLEAR_ALL_COOKIES) notice("已清除所有网站的持久 Cookie");
                    else if (cookies && remove!=null) notice("已清除所选范围的持久 Cookie");
                    AlertDialog.Builder dialog=new AlertDialog.Builder(this)
                        .setTitle(cookies?"网站数据 · 持久 Cookie":"网站数据 · 本机存储")
                        .setNeutralButton(cookies?"本地存储":"持久 Cookie",(d,k)->
                            websiteData(null,cookies?LOCAL_STORAGE:COOKIE_SCOPES))
                        .setNegativeButton("关闭",null);
                    if (cookies) dialog.setPositiveButton("全部清除…",(d,k)->confirmCookieCleanup(null));
                    if (summary.isEmpty()) dialog.setMessage(cookies?"暂无持久 Cookie":"暂无网站本地存储数据");
                    else {
                        String[] rows=summary.split("\n");
                        String[] origins=new String[rows.length];
                        for (int i=0;i<rows.length;i++) {
                            int split=rows[i].indexOf('\t');
                            origins[i]=rows[i].substring(0,split);
                            String unit=cookies?(origins[i].startsWith(".")?" 条（含子域）":" 条（仅此主机）"):" 字节";
                            rows[i]=origins[i]+"  ·  "+rows[i].substring(split+1)+unit;
                        }
                        if (cookies) dialog.setItems(rows,(d,k)->confirmCookieCleanup(origins[k]));
                        else dialog.setItems(rows,(d,k)->new AlertDialog.Builder(this)
                            .setTitle("清除此网站的本地存储？")
                            .setMessage(origins[k]+"\n\n此来源各分区的 localStorage（包括已保存的草稿）将被删除。"
                                +"书签和当前会话不受影响。打开的页面可以再次保存数据。")
                            .setNegativeButton("取消",null)
                            .setPositiveButton("清除数据",(a,b)->websiteData(origins[k],LOCAL_STORAGE)).show());
                    }
                    dialog.show();
                });
            } catch (Exception e) {
                ui.post(()->{
                    if (isDestroyed() || isFinishing()) return;
                    if (mode==COOKIE_SCOPES && remove==null) {
                        new AlertDialog.Builder(this).setTitle("无法读取持久 Cookie")
                            .setMessage("文件可能正在使用或格式异常。可以稍后重试，或清除所有网站的持久 Cookie。")
                            .setNegativeButton("关闭",null)
                            .setPositiveButton("全部清除…",(d,k)->confirmCookieCleanup(null)).show();
                    } else notice("网站数据可能正在使用或已变更，请重新查看");
                });
            }
        });
    }
    private void confirm(Runnable task) {
        new AlertDialog.Builder(this).setMessage("将替换本机主页、书签和缩放设置。继续吗？")
            .setNegativeButton("取消",null).setPositiveButton("继续",(d,i)->task.run()).show();
    }
    private void offerDownload(Pages.Tab tab) {
        long token=tab.offer;
        if (pages.pickerOffer!=0 || tab.answeredOffer==token || downloadDialog!=null) return;
        // The page reports the same offer until its asynchronous save or
        // discard arrives. A recreated Activity must not prompt for it again.
        Runnable discard=()->{ tab.answeredOffer=token; pages.discard(token); };
        String size=tab.size;
        int expected;
        try { expected=Integer.parseInt(size); }
        catch (NumberFormatException e) { expected=-1; }
        if (expected<0 || expected>AttachmentTransfer.LIMIT) {
            discard.run();
            notice("附件大小异常，无法保存");
            return;
        }
        final int length=expected;
        Uri uri=Uri.parse(tab.download);
        String source=uri.getScheme()+"://"+uri.getEncodedAuthority();
        downloadDialog=new AlertDialog.Builder(this).setTitle("保存附件")
            .setMessage(source+"\n"+size+" 字节，保存后不会自动打开。")
            .setNegativeButton("放弃",(d,i)->discard.run())
            .setOnCancelListener(d->discard.run())
            .setOnDismissListener(d->downloadDialog=null)
            .setPositiveButton("选择保存位置",(d,i)->{
                tab.answeredOffer=token;
                pages.pickerOffer=token;
                pages.pickerBytes=length;
                document(DOWNLOAD);
            }).show();
    }
    private void document(int op) {
        if ((op==EXPORT || op==DOWNLOAD) && SaveState.busy) {
            if (op==DOWNLOAD) { pages.discard(pages.pickerOffer); pages.pickerOffer=0; }
            notice("上次保存尚未结束，请稍后重试");
            return;
        }
        Intent intent=new Intent(op==IMPORT?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_CREATE_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType(op==IMPORT?"*/*":"application/octet-stream");
        if (op==EXPORT) intent.putExtra(Intent.EXTRA_TITLE,"profile.mmb");
        if (op==DOWNLOAD) intent.putExtra(Intent.EXTRA_TITLE,"download.bin");
        try { chooseDocument(intent,op); } catch(ActivityNotFoundException e) {
            if (op==DOWNLOAD) { pages.discard(pages.pickerOffer); pages.pickerOffer=0; }
            notice("系统没有文件选择器");
        }
    }
    // DocumentsUI grants access to the receiving Activity until it finishes.
    // Give that role to a short-lived Activity, never the browser window.
    private void chooseDocument(Intent picker,int op) {
        startActivityForResult(new Intent(this,DocumentPicker.class)
            .putExtra("picker",picker).putExtra("op",op),op);
    }
    public static final class DocumentPicker extends Activity {
        private String pending;
        private final Handler main=new Handler(Looper.getMainLooper());
        private final Runnable abort=this::finish;
        @Override protected void onCreate(Bundle saved) {
            super.onCreate(saved);
            if (saved!=null) {
                if (saved.getBoolean("delivering")) finish();
                return;
            }
            Intent picker=getIntent().getParcelableExtra("picker");
            try { startActivityForResult(picker,1); }
            catch (ActivityNotFoundException e) {
                Toast.makeText(this,"系统没有文件选择器",Toast.LENGTH_LONG).show();
                finish();
            }
        }
        @Override protected void onSaveInstanceState(Bundle state) {
            state.putBoolean("delivering",pending!=null);
            super.onSaveInstanceState(state);
        }
        @Override protected void onDestroy() {
            main.removeCallbacks(abort);
            if (pending!=null) DocumentAccess.waiting.remove(pending);
            super.onDestroy();
        }
        @Override protected void onActivityResult(int request,int result,Intent data) {
            super.onActivityResult(request,result,data);
            if (request!=1 || result!=RESULT_OK || data==null) { finish(); return; }
            int op=getIntent().getIntExtra("op",0);
            boolean writing=op==DOWNLOAD || op==EXPORT;
            ClipData selection=op==PICK_FILES?data.getClipData():null;
            int count=selection==null?1:selection.getItemCount();
            if (count<1 || count>16) { finish(); return; }
            // Copy just the selected URIs. Do not propagate flags, embedded
            // intents, persistable access or the provider's other extras.
            ClipData documents=null;
            for (int i=0;i<count;i++) {
                Uri uri=selection==null?data.getData():selection.getItemAt(i).getUri();
                if (uri==null || !"content".equals(uri.getScheme())) { finish(); return; }
                if (documents==null) documents=ClipData.newRawUri("",uri);
                else documents.addItem(new ClipData.Item(uri));
            }
            pending=UUID.randomUUID().toString();
            DocumentAccess.waiting.put(pending,this);
            Class<?> service=op==PICK_FILES?UploadAccess.class:writing?DocumentAccess.class:SettingsAccess.class;
            Intent work=new Intent(this,service).putExtra("id",pending)
                .addFlags(writing?Intent.FLAG_GRANT_WRITE_URI_PERMISSION:Intent.FLAG_GRANT_READ_URI_PERMISSION);
            work.setClipData(documents);
            main.postDelayed(abort,10000);
            try { if (startService(work)==null) finish(); }
            catch (IllegalStateException | SecurityException e) { finish(); }
        }
        void deliver() {
            // No Uri or grant-bearing ClipData goes into the Activity result.
            setResult(RESULT_OK,new Intent().putExtra("id",pending));
            finish();
        }
    }
    static final class DocumentGrant implements AutoCloseable {
        private final DocumentAccess owner;
        private final String id;
        private final int start;
        private boolean closed;
        final ClipData documents;
        private final Runnable timeout=this::close;
        DocumentGrant(DocumentAccess service,String key,int number,ClipData files) {
            owner=service; id=key; start=number; documents=files;
        }
        Uri first() { return documents.getItemAt(0).getUri(); }
        @Override public void close() {
            if (Looper.myLooper()!=Looper.getMainLooper()) { owner.main.post(this::close); return; }
            if (closed) return;
            closed=true;
            owner.main.removeCallbacks(timeout);
            DocumentAccess.ready.remove(id,this);
            owner.release();
        }
    }
    // The system ties the narrower grant to a specific service start.
    // Keep the start only until its operation ends. Never replay an old
    // selection after process loss, even if Android redelivers its intent.
    // Independent workers need separate start IDs so a pending save
    // cannot retain access to a finished upload, profile or certificate.
    public static final class UploadAccess extends DocumentAccess {}
    public static final class SettingsAccess extends DocumentAccess {}
    public static class DocumentAccess extends Service {
        private static final Map<String,DocumentPicker> waiting=new HashMap<>();
        private static final Map<String,DocumentGrant> ready=new HashMap<>();
        private final ArrayDeque<DocumentGrant> grants=new ArrayDeque<>();
        private final Handler main=new Handler(Looper.getMainLooper());
        @Override public IBinder onBind(Intent intent) { return null; }
        @Override public int onStartCommand(Intent intent,int flags,int startId) {
            String id=intent==null?null:intent.getStringExtra("id");
            DocumentPicker picker=waiting.remove(id);
            DocumentGrant grant=new DocumentGrant(this,id,startId,intent==null?null:intent.getClipData());
            grants.add(grant);
            if (picker==null || picker.isFinishing() || picker.isDestroyed() || flags!=0 || grant.documents==null) {
                grant.close();
            } else {
                ready.put(id,grant);
                main.postDelayed(grant.timeout,90000);
                picker.deliver();
            }
            // Retain the start ID for explicit stopSelfResult and revocation.
            return START_REDELIVER_INTENT;
        }
        private void release() {
            // stopSelfResult also releases earlier start IDs. Do not remove
            // a slower operation's access when a later one finishes first.
            while (!grants.isEmpty() && grants.peek().closed)
                stopSelfResult(grants.remove().start);
        }
        @Override public void onDestroy() {
            while (!grants.isEmpty()) grants.peek().close();
            super.onDestroy();
        }
    }
    // Session state survives rotation without keeping the old Activity.
    // A provider ignoring cancellation may occupy the one output worker,
    // but must never queue more grants or hold the profile/WebDAV executor.
    private static final class SaveState {
        interface Task { void run(DocumentOutput output,Uri uri) throws Exception; }
        private static final ExecutorService worker=Executors.newSingleThreadExecutor();
        private static boolean busy;
        private final Handler main=new Handler(Looper.getMainLooper());
        private final Runnable timeout=this::checkTime;
        private DocumentOutput current;
        private DocumentGrant grant;
        private boolean attachment;
        private String result,warning;

        void start(DocumentGrant access,boolean download,Task task) {
            DocumentOutput output=new DocumentOutput(download);
            current=output;
            grant=access;
            attachment=download;
            busy=true;
            warning=result=null;
            checkTime();
            worker.execute(()->{
                try {
                    task.run(output,access.first());
                    main.post(()->complete(output,true));
                } catch (Exception e) {
                    main.post(()->complete(output,false));
                }
            });
        }
        private void checkTime() {
            long left=current.remaining();
            if (left<=0) cancel(true);
            else main.postDelayed(timeout,Math.min(left,500));
        }
        private void finish(String message,boolean success) {
            main.removeCallbacks(timeout);
            current=null;
            grant.close();
            grant=null;
            result=message;
            warning=success?null:message;
        }
        void cancel(boolean expired) {
            DocumentOutput output=current;
            if (output==null) return;
            finish(expired?"保存超时，文件可能不完整":"已取消保存，文件可能不完整",false);
            output.cancel();
        }
        private void complete(DocumentOutput output,boolean ok) {
            busy=false;
            if (current!=output) return;
            if (output.remaining()<=0) { cancel(true); return; }
            if (ok) finish(attachment?"附件已保存":"已导出配置",true);
            else finish(attachment?"附件保存失败，文件可能不完整":"导出配置失败，文件可能不完整",false);
        }
    }
    private void showSaveState() {
        if (saves.result!=null) {
            notice(saves.result);
            saves.result=null;
        }
        DocumentOutput output=saves.current;
        String label=saves.warning;
        if (output!=null && SystemClock.elapsedRealtime()-output.started>=300)
            label=saves.attachment?"正在保存附件  ·  取消保存":"正在导出配置  ·  取消保存";
        if (label==null) {
            saveBar.setVisibility(View.GONE);
            return;
        }
        if (!label.contentEquals(saveBar.getText())) {
            saveBar.cancelPendingInputEvents();
            saveBar.setPressed(false);
            saveBar.setText(label);
            saveBar.setContentDescription(output!=null?"取消保存":"关闭保存提示");
        }
        saveBar.setVisibility(View.VISIBLE);
    }
    // A slow provider must not hold the serial profile/WebDAV executor.
    // Keep at most one worker even if a provider ignores cancellation.
    // Only the main looper changes busy, the callback and the URI grant.
    private static final class SettingsRead {
        interface Result { void accept(byte[] profile,DavCertificate ca,boolean timedOut); }
        private static final ExecutorService worker=Executors.newSingleThreadExecutor();
        private static final Handler main=new Handler(Looper.getMainLooper());
        static boolean busy;
        private final DocumentInput input=new DocumentInput();
        private final DocumentGrant grant;
        private Result callback;
        private final Runnable timeout=this::expire;

        SettingsRead(ContentResolver resolver,DocumentGrant grant,boolean certificate,Result result) {
            this.grant=grant;
            callback=result;
            busy=true;
            main.postDelayed(timeout,DocumentInput.TIMEOUT_MS);
            worker.execute(()->{
                try {
                    byte[] bytes=input.read(resolver,grant.first(),certificate?65536:262144);
                    DavCertificate ca=certificate?DavCertificate.read(new ByteArrayInputStream(bytes)):null;
                    main.post(()->complete(certificate?null:bytes,ca));
                } catch (Exception e) {
                    main.post(()->complete(null,null));
                }
            });
        }
        private Result detach() {
            main.removeCallbacks(timeout);
            grant.close();
            Result result=callback;
            callback=null;  // Never retain a dismissed form while waiting for a provider.
            return result;
        }
        void cancel() {
            if (callback==null) return;
            detach();
            input.signal.cancel();
        }
        private void expire() {
            Result result=callback;
            if (result==null) return;
            cancel();
            result.accept(null,null,true);
        }
        private void complete(byte[] profile,DavCertificate ca) {
            busy=false;
            if (callback==null) return;
            if (SystemClock.elapsedRealtime()>=input.deadline) { expire(); return; }
            detach().accept(profile,ca,false);
        }
    }
    private boolean canReadSettings(DocumentGrant grant) {
        if (!isFinishing() && !isDestroyed() && !SettingsRead.busy) return true;
        grant.close();
        if (SettingsRead.busy) notice("上次配置或证书读取尚未结束，请稍后重试");
        return false;
    }
    private void cancelImport() {
        if (importing==null) return;
        importing.cancel();
        importing=null;
        importDialog.dismiss();
        importDialog=null;
    }
    private void importProfile(DocumentGrant grant) {
        if (!canReadSettings(grant)) return;
        importDialog=new AlertDialog.Builder(this).setTitle("正在读取配置")
            .setMessage("读取完成后将替换本机配置。超过 30 秒会自动取消。")
            .setNegativeButton("取消读取",(d,i)->cancelImport())
            .setOnCancelListener(d->cancelImport()).show();
        importing=new SettingsRead(getApplicationContext().getContentResolver(),grant,false,(bytes,ca,timedOut)->{
            boolean accept=importDialog.isShowing() && !isFinishing() && !isDestroyed();
            importing=null;
            importDialog.dismiss();
            importDialog=null;
            if (!accept) return;
            if (timedOut) notice("读取配置超时，已保留原配置");
            else if (bytes==null) notice("无法完整读取配置，已保留原配置");
            else update(1,bytes,null,null);
        });
    }
    private void sync(int op) {
        if (!attached) { notice("内核正在启动"); return; }
        if (dav==null) dav=new DavForm(op);
    }
    // This form owns the selected public CA. No saved state, persisted URI
    // permission, page service or global root file receives it.
    private final class DavForm {
        final AlertDialog dialog;
        final TextView source=new TextView(Browser.this);
        final Button choose,submit;
        AlertDialog preview;
        DavCertificate selected;
        SettingsRead reading;
        boolean picking;

        DavForm(int op) {
            LinearLayout form=new LinearLayout(Browser.this);
            form.setOrientation(LinearLayout.VERTICAL);
            form.setPadding(dp(20),dp(8),dp(20),dp(8));
            EditText url=field("https://…/profile.mmb",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
            EditText user=field("用户名",InputType.TYPE_CLASS_TEXT);
            EditText pass=field("密码，仅本次使用",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
            form.addView(url); form.addView(user); form.addView(pass);
            source.setTextSize(14); source.setTextColor(TEAL);
            source.setPadding(dp(4),dp(10),dp(4),dp(4));
            form.addView(source);
            ScrollView scroll=new ScrollView(Browser.this);
            scroll.addView(form);
            dialog=new AlertDialog.Builder(Browser.this).setTitle(op==2?"拉取 WebDAV 配置":"推送 WebDAV 配置")
                .setView(scroll).setNegativeButton("取消",null).setNeutralButton("选择 CA 证书",null)
                .setPositiveButton("同步",(d,k)->{
                    byte[] secret=utf(pass.getText().toString());
                    pass.getText().clear();
                    update(op,utf(url.getText().toString()),utf(user.getText().toString()),secret,
                           selected==null?null:selected.pem);
                }).create();
            dialog.setOnDismissListener(d->{
                cancelRead();
                pass.getText().clear();
                if(preview!=null) preview.dismiss();
                selected=null;
                if(dav==this) dav=null;
            });
            dialog.show();
            choose=dialog.getButton(AlertDialog.BUTTON_NEUTRAL);
            submit=dialog.getButton(AlertDialog.BUTTON_POSITIVE);
            choose.setOnClickListener(v->{
                if(reading!=null) { cancelRead(); return; }
                if(selected!=null) { select(null); return; }
                Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                picking=true;
                try { chooseDocument(intent,DAV_CA); }
                catch(ActivityNotFoundException e) {
                    picking=false;
                    notice("系统没有文件选择器");
                }
            });
            select(null);
        }
        void select(DavCertificate ca) {
            selected=ca;
            choose.setText(ca==null?"选择 CA 证书":"恢复系统证书");
            source.setText(ca==null?"使用系统证书":"仅本次使用所选 CA · "+ca.fingerprint.substring(0,8));
        }
        void picked(DocumentGrant grant) {
            if(!picking) { if (grant!=null) grant.close(); return; }
            picking=false;
            if(grant==null || !canReadSettings(grant)) return;
            choose.setText("取消读取"); submit.setEnabled(false);
            source.setText("正在读取证书…");
            reading=new SettingsRead(getApplicationContext().getContentResolver(),grant,true,(bytes,ca,timedOut)->{
                reading=null;
                if (timedOut) {
                    select(null);
                    submit.setEnabled(true);
                    notice("读取证书超时，请重新选择");
                } else confirmCertificate(ca);
            });
        }
        void cancelRead() {
            if (reading==null) return;
            reading.cancel();
            reading=null;
            select(null);
            submit.setEnabled(true);
        }
        void confirmCertificate(DavCertificate ca) {
            if(isDestroyed() || isFinishing() || dav!=this || !dialog.isShowing()) return;
            select(null);
            choose.setEnabled(true); submit.setEnabled(true);
            AlertDialog.Builder prompt=new AlertDialog.Builder(Browser.this);
            if(ca==null) {
                prompt.setTitle("无法使用此证书")
                    .setMessage("请选择单张有效的 X.509 CA 证书，支持 PEM 或 DER 格式，最大 64 KiB。")
                    .setPositiveButton("返回",null);
            } else {
                prompt.setTitle("核对 WebDAV 证书")
                    .setMessage("请向服务管理员核对 SHA-256 指纹。\n\n"+ca.fingerprint+
                        "\n\n本次同步只信任此 CA。网页和以后的同步仍使用系统证书。")
                    .setNegativeButton("取消",null)
                    .setPositiveButton("仅本次使用",(d,k)->select(ca));
            }
            preview=prompt.show();
            preview.setOnDismissListener(d->preview=null);
        }
    }
    private void update(int op,byte[] input,byte[] user,byte[] password) {
        update(op,input,user,password,null);
    }
    private void update(int op,byte[] input,byte[] user,byte[] password,byte[] ca) {
        files.execute(()->{
            try {
                byte[] trust=ca;
                if ((op==2 || op==3) && trust==null) {
                    if (roots==null) throw new IllegalArgumentException("无法读取系统证书");
                    trust=roots.pem;
                }
                apply(op,settings(dir,op,input,user,password,trust));
            }
            catch(Exception e) {
                if(op==2 || op==3) ui.post(()->syncError(e));
                else report(e);
            }
            finally { if(password!=null) Arrays.fill(password,(byte)0); }
        });
    }
    private void syncError(Exception e) {
        if(isDestroyed() || isFinishing()) return;
        String reason=e instanceof IllegalArgumentException?e.getMessage():"文件读写失败";
        if("WebDAV: TLS certificate verification failed".equals(reason))
            reason="服务器证书验证失败。请检查网址、服务器证书和本次选择的 CA。";
        else if(reason!=null && reason.startsWith("WebDAV conflict"))
            reason="远端配置已变化。请先导出本机配置，再拉取远端版本。";
        new AlertDialog.Builder(this).setTitle("WebDAV 同步失败").setMessage(reason)
            .setPositiveButton("关闭",null).show();
    }
    private void apply(int op,byte[] data) {
        String[] lines=new String(data,UTF_8).split("\n");
        ui.post(()->{
            if (isDestroyed()) return;
            home=lines[1].substring(5); zoom=Integer.parseInt(lines[2].substring(5));
            favorites=new String[lines.length-3];
            for(int i=3;i<lines.length;i++) favorites[i-3]=lines[i].substring(9);
            loaded=true;
            if (attached) command(9,0,0,zoom,null);
            if (op!=0) notice("配置已更新");
        });
    }
    private void report(Exception e) {
        ui.post(()->{
            if (isDestroyed()) return;
            loaded=true;
            notice(e instanceof IllegalArgumentException?e.getMessage():"文件读写失败");
        });
    }
    @Override protected void onActivityResult(int op,int result,Intent intent) {
        super.onActivityResult(op,result,intent);
        DocumentGrant grant=result==RESULT_OK && intent!=null ?
            DocumentAccess.ready.remove(intent.getStringExtra("id")):null;
        if (op==PICK_FILES) {
            Pages.Selection selection=pages.choosing;
            pages.choosing=null;
            if (selection==null || grant==null || !selection.current()) {
                if (result==RESULT_OK) android.util.Log.w("MiniBrowser","Discarded stale document result");
                if (grant!=null) grant.close();
                if (selection!=null) selection.finish(null);
                return;
            }
            pages.readDocuments(selection,grant);
            return;
        }
        if (op==DAV_CA) {
            if(dav!=null) dav.picked(grant);
            else if (grant!=null) grant.close();
            return;
        }
        if ((op==DOWNLOAD || op==EXPORT) && grant!=null && (SaveState.busy || isFinishing() || isDestroyed())) {
            grant.close();
            if (op==DOWNLOAD) { pages.discard(pages.pickerOffer); pages.pickerOffer=0; }
            if (SaveState.busy) notice("上次保存尚未结束，请稍后重试");
            return;
        }
        Context app=getApplicationContext();
        if (op==DOWNLOAD) {
            long token=pages.pickerOffer;
            int expected=pages.pickerBytes;
            pages.pickerOffer=0;
            if (token==0) {
                if (grant!=null) grant.close();
                if (result==RESULT_OK) notice("附件保存失败，原页面已关闭");
                return;
            }
            if (grant==null) {
                pages.discard(token); return;
            }
            Pages source=pages;
            saves.start(grant,true,(output,uri)->{
                try {
                    AttachmentTransfer.save(app,source,token,expected,uri,output);
                } catch (Exception e) {
                    source.discard(token);
                    throw e;
                }
            });
            return;
        }
        if (grant==null) return;
        if (op==IMPORT) { importProfile(grant); return; }
        if (op!=EXPORT) { grant.close(); return; }
        // Queue only the snapshot behind earlier local edits. Never call an
        // external provider on the executor that owns the local profile.
        byte[] folder=dir;
        Future<byte[]> snapshot=files.submit(()->settings(folder,0,null,null,null,null));
        saves.start(grant,false,(output,uri)->{
            try {
                byte[] profile;
                for (;;) {
                    output.check();
                    try { profile=snapshot.get(200,TimeUnit.MILLISECONDS); break; }
                    catch (TimeoutException waiting) { /* Recheck cancellation. */ }
                }
                output.write(app,uri,new ByteArrayInputStream(profile)::read,profile.length);
            } finally { snapshot.cancel(false); }
        });
    }
}
