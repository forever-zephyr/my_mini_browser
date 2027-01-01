#include <jni.h>
#include <android/bitmap.h>
#include <android/log.h>
#include <android/sharedmem.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include "page-frame.hpp"
#include "page_probe.hpp"
#include "../core/navigation.hpp"
#include "../core/picked_files.hpp"
#include "../core/site_updates.hpp"
#include "../core/site_files.hpp"
#include "../core/webdav.hpp"
#include <array>
#include <atomic>
#include <cerrno>
#include <unistd.h>
#include <cstdlib>
#include <utility>
#include "mbvip/core/mb.h"
#include "../core/attachment.hpp"
extern "C" void mmbEdit(mbWebView, int, int, int, const char*);
extern "C" void mmbScroll(mbWebView, int, int, int, bool);
extern "C" void mmbPinch(mbWebView, int, int, int, bool);
extern "C" void mmbPageVisible(mbWebView, bool);
extern "C" int mmbTakeTabLink(char*,size_t);
extern "C" void mmbLoadCrossSiteLink(mbWebView,const char*);
extern "C" void mmbSetPageSharedMemoryCallbacks(int (*)(size_t), bool (*)(int), size_t (*)(int));
extern "C" int mmbPendingDocument();
extern "C" void mmbStopDocument(mbWebView,int,void (*)(int));
extern "C" void mmbPageTrust(const void*,size_t);
using HeapReport = void (*)(bool, bool, size_t, size_t, size_t, size_t, int64_t);
extern "C" void mmbTrimHiddenHeap(mbWebView, bool, HeapReport);

// Each bound page service owns one view for its entire lifetime. Only the
// Activity handles profiles and combines the committed navigation lists.
namespace {
std::mutex metadata;
std::vector<std::string> visits;
using EditorState=std::array<int,6>;
constexpr EditorState noEditor{0,0,-1,-1,-1,-1};
struct Tab {
    mini::Navigation nav{visits};
    std::string title;
    EditorState editor=noEditor;
    std::string copied;
    int copyRequest=0, copyStart=0;
    int storageStatus=0;
    int formRequest=0;
    int uploadRequest=0;
    int document=0, stopping=0;
    mini::PageFrame frames;
} page;
mini::Attachments downloads;
mini::Attachment offered;
jlong offerId=0;
bool dirty;
std::atomic<bool> running;
mbWebView view{};

std::atomic<unsigned> sharedMemoryAllocations;
int allocateSharedMemory(size_t size) {
    int fd=ASharedMemory_create("mmb-page-engine",size);
    if (fd>=0) {
        unsigned count=sharedMemoryAllocations.fetch_add(1,std::memory_order_relaxed)+1;
        if (count==1)
            __android_log_print(ANDROID_LOG_INFO,"MiniBrowser",
                                "Page shared memory allocator active count=1 size=%zu",size);
    }
    return fd;
}
bool protectSharedMemory(int fd) { return ASharedMemory_setProt(fd,PROT_READ)==0; }
size_t sharedMemorySize(int fd) { return ASharedMemory_getSize(fd); }


constexpr jsize maxTrustBytes=4*1024*1024;
class PageProbe {
    mini::page_probe::Record* record_{};
    mini::page_probe::Phase attempted_=mini::page_probe::Phase::native_entered;
public:
    ~PageProbe() {
        if (record_) munmap(record_,sizeof(*record_));
    }
    void open(int fd) {
        if (fd<0 || ASharedMemory_getSize(fd)!=sizeof(*record_))
            throw std::runtime_error("Missing page lifecycle probe");
        void* shared=mmap(nullptr,sizeof(*record_),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
        if (shared==MAP_FAILED) throw std::runtime_error("Cannot map page lifecycle probe");
        record_=static_cast<mini::page_probe::Record*>(shared);
        if (!mini::page_probe::set_pid(record_,static_cast<std::uint32_t>(getpid())) ||
            !mini::page_probe::advance(record_,mini::page_probe::Phase::native_entered))
            throw std::runtime_error("Invalid page lifecycle probe");
    }
    void attempting(mini::page_probe::Phase phase) { attempted_=phase; }
    void reached(mini::page_probe::Phase phase) {
        if (!mini::page_probe::advance(record_,phase))
            throw std::runtime_error("Cannot update page lifecycle probe");
    }
    void failed() { if (record_) mini::page_probe::fail(record_,attempted_); }
    void clean() {
        if (!mini::page_probe::finish(record_))
            throw std::runtime_error("Cannot complete page lifecycle probe");
    }
};
std::string from(JNIEnv* env, jbyteArray bytes, jsize limit=mini::max_profile_size) {
    if (!bytes) return {};
    jsize n = env->GetArrayLength(bytes);
    if (n > limit) throw std::runtime_error("Input too large");
    std::string data(n, '\0');
    if (n) env->GetByteArrayRegion(bytes, 0, n, reinterpret_cast<jbyte*>(data.data()));
    if (!mini::valid_utf8(data) || data.find('\0') != data.npos) throw std::runtime_error("Invalid text");
    return data;
}
jbyteArray bytes(JNIEnv* env, const std::string& text) {
    auto result = env->NewByteArray(text.size());
    if (result && !text.empty())
        env->SetByteArrayRegion(result, 0, text.size(), reinterpret_cast<const jbyte*>(text.data()));
    return result;
}
void fail(JNIEnv* env, const std::exception& ex) {
    if (!env->ExceptionCheck()) env->ThrowNew(env->FindClass("java/lang/IllegalArgumentException"), ex.what());
}
void MB_CALL_TYPE paint(mbWebView id, void*, const void* data, const mbRect* damage, int w, int h) {
    if (!damage) return;
    page.frames.submit(static_cast<const unsigned char*>(data), w, h,
                                damage->x, damage->y, damage->w, damage->h);
}
void MB_CALL_TYPE named(mbWebView id, void*, const utf8* text) {
    std::lock_guard guard(metadata);
    page.title=text ? std::string(text).substr(0,512) : "";
    dirty=true;
}
void MB_CALL_TYPE moved(mbWebView id, void*, const utf8* url, BOOL canBack, BOOL canForward) {
    std::lock_guard guard(metadata);
    page.nav.commit(url,canBack,canForward);
    dirty=true;
}
void beginNavigation(std::string_view url) {
    std::lock_guard guard(metadata);
    page.stopping=0;
    page.nav.begin(url);
    dirty=true;
}
void stopped(int request) {
    std::lock_guard guard(metadata);
    if (page.stopping!=request) return;
    page.stopping=0;
    if (page.nav.loading) page.nav.dismiss();
    dirty=true;
}
void offer(mini::Attachment file,void*) {
    std::lock_guard guard(metadata);
    auto& nav=page.nav;
    if (nav.loading) nav.dismiss();
    if (file.error) {
        nav.fail(file.url.c_str(),-2);
        nav.error=file.error;
    } else if (offered.url.empty()) {
        ++offerId;
        offered=std::move(file);
    }
    dirty=true;
}
bool createTab() {
    auto id=mbCreateWebView();
    if (!id) return false;
    view=id;
    mbOnPaintBitUpdated(id,paint,nullptr);
    mbOnTitleChanged(id,named,nullptr);
    mbOnURLChanged(id,moved,nullptr);
    downloads.listen(id,offer);
    mbOnLoadUrlFail(id,[](mbWebView id,void*,const char* url,void*) {
        std::lock_guard guard(metadata);
        page.nav.fail(url,mmbNavigationError());
        dirty=true;
    },nullptr);
    return true;
}
struct Command { int kind, x, y, value; std::string text; };
void reportHeap(bool pressure, bool collected, size_t used, size_t remaining,
                size_t committed, size_t retained, int64_t micros) {
    __android_log_print(ANDROID_LOG_INFO,"MiniBrowser",
        "Hidden V8 heap pressure=%d collected=%d used=%zu/%zu physical=%zu/%zu us=%lld",
        pressure, collected, used, remaining, committed, retained, static_cast<long long>(micros));
}
void MB_CALL_TYPE execute(void* ptr, void*) {
    // Only this page's MiniBlink UI thread owns the current scroll sequence.
    static bool scrolling=false,pinching=false;
    static bool detached=true;
    static int focusX,focusY;
    std::unique_ptr<Command> cmd(static_cast<Command*>(ptr));
    const auto& [kind,x,y,value,text]=*cmd;
    const bool interrupt=kind<=4 || kind==9 || kind==10 || kind==14 || kind==15 || (kind==17 && !x);
    if (scrolling && (interrupt || kind==19)) {
        mmbScroll(view,0,0,0,false);
        scrolling=false;
    }
    if (pinching && (interrupt || kind==6 || (kind==19 && !value))) {
        mmbPinch(view,focusX,focusY,0,false);
        pinching=false;
    }
    switch (kind) {
    case 40: {
        {
            std::lock_guard guard(metadata);
            if (x<=0 || x!=page.document || x!=mmbPendingDocument()) break;
            page.stopping=x;
        }
        mmbStopDocument(view,x,stopped);
        break;
    }
    case 28: if (x>0) mmbAnswerForm(x,y==1); break;
    case 27: mmbRetryStorage(); break;
    case 21:
        if (detached) mmbTrimHiddenHeap(view,x!=0,value?reportHeap:nullptr);
        break;
    case 20:
        if (detached) {
            auto sizes=page.frames.compact();
            if (value && sizes.raw)
                __android_log_print(ANDROID_LOG_INFO,"MiniBrowser","Hidden frame bytes %lu packed %lu",
                                    sizes.raw,sizes.packed);
        }
        break;
    case 17: mmbPageVisible(view,x!=0); break;
    case 16: mini::sites::receive(text); break;
    case 0:
        if (x > 0 && y > 0 && x <= 4096 && y <= 4096) {
            detached=false;
            mbResize(view,x,y);
        }
        break;
    case 1:
        beginNavigation(text);
        if (value==2) mmbLoadCrossSiteLink(view,text.c_str());
        else mbLoadURL(view,text.c_str());
        break;
    case 2: {
        {
            std::lock_guard guard(metadata);
            auto& nav=page.nav;
            if (!nav.error.empty()) { nav.dismiss(); dirty=true; break; }
        }
        mbGoBack(view);
        break;
    }
    case 3: mbGoForward(view); break;
    case 4: mbReload(view); break;
    case 5:
        mbSetFocus(view);
        mbFireMouseEvent(view, MB_MSG_MOUSEMOVE, x, y, 0);
        mbFireMouseEvent(view, value==2 ? MB_MSG_LBUTTONDBLCLK : MB_MSG_LBUTTONDOWN, x, y, MB_LBUTTON);
        mbFireMouseEvent(view, MB_MSG_LBUTTONUP, x, y, 0);
        break;
    case 6:
        if (value || scrolling) mmbScroll(view,x,y,value,!scrolling);
        scrolling=value!=0;
        break;
    case 19: {
        if (value<=0) break;
        if (!pinching) { focusX=x; focusY=y; }
        // Scale around the previous focus, then translate it to the new
        // midpoint. A pan belongs to the existing viewport scroll sequence.
        mmbPinch(view,focusX,focusY,value,!pinching);
        pinching=true;
        if (x!=focusX || y!=focusY) {
            uint32_t delta=(uint32_t(uint16_t(y-focusY))<<16)|uint16_t(x-focusX);
            mmbScroll(view,focusX,focusY,static_cast<int>(delta),false);
            focusX=x;
            focusY=y;
        }
        break;
    }
    case 32: case 33: case 34: case 35:
    case 36: case 37: case 38: case 39:
        if (!detached) mmbEdit(view,kind,x,y,text.c_str());
        break;
    case 7: case 11: case 12: case 13: case 18: case 30: case 31:
        mmbEdit(view, kind, x, y, text.c_str());
        break;
    case 8: {
        if (!x && (value == 8 || value == 46)) {
            mmbEdit(view, kind, value, 0, "");
            break;
        }
        // Same private high word as the Win32 key snapshot. The original
        // repeat and extended-key flags remain in the low word.
        const unsigned flags=(1u<<31) | ((static_cast<unsigned>(x)&3u)<<16);
        mbFireKeyDownEvent(view, value, flags, FALSE);
        if (value == 13) mbFireKeyPressEvent(view, value, flags, FALSE);
        mbFireKeyUpEvent(view, value, flags, FALSE);
        break;
    }
    case 9: mbSetZoomFactor(view,std::clamp(value,50,300)/100.0f); break;
    case 14: detached=true; mbKillFocus(view); break;
    case 15: mbExitMessageLoop(); break;
    case 10:
        // An initial about:blank and the built-in start page can have the
        // same URL. There is no network request to wait on for this document.
        {
            std::lock_guard guard(metadata);
            page.nav.dismiss();
            page.nav.current.clear();
            page.title.clear();
            page.editor=noEditor;
            dirty=true;
        }
        mbLoadHtmlWithBaseUrl(view, "<!doctype html><meta charset=utf-8><title>Mini Browser</title>"
            "<style>body{font:16px sans-serif;margin:15vh 8%;color:#163939}h1{color:#007969}p{line-height:1.65}</style>"
            "<h1>Mini Browser</h1><p>输入网址，或从菜单打开书签。</p>"
            "<p>开发预览版 · 请仅访问可信的测试页面。</p>", "about:blank");
        break;
    }
}
}
// Only a requested selection leaves Blink. Consume the reply once in status().
extern "C" void mmbClipboardText(int request,int start,const char* text,size_t length) {
    if (request<=0 || start<0 || length>65536) return;
    std::lock_guard guard(metadata);
    page.copyRequest=request;
    page.copyStart=start;
    page.copied.assign(text,length);
    dirty=true;
}
// Ordinary input notifications carry no field text.
extern "C" void mmbKeyboardMode(mbWebView,int mode,int node,int start,int end,int composingStart,int composingEnd) {
    const EditorState next{mode,node,start,end,composingStart,composingEnd};
    std::lock_guard guard(metadata);
    if (page.editor!=next) {
        page.editor=next;
        dirty = true;
    }
}
#define API extern "C" JNIEXPORT
#define NAME(method) Java_org_minibrowser_mmb_dev_Browser_##method

API jbyteArray JNICALL NAME(version)(JNIEnv* env, jclass) {
    return bytes(env, mini::version);
}
API jint JNICALL NAME(createPageProbe)(JNIEnv*,jclass) {
    int fd=ASharedMemory_create("mmb-page-probe",sizeof(mini::page_probe::Record));
    if (fd<0) return -1;
    void* shared=mmap(nullptr,sizeof(mini::page_probe::Record),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if (shared==MAP_FAILED) { close(fd); return -1; }
    mini::page_probe::initialize(static_cast<mini::page_probe::Record*>(shared));
    munmap(shared,sizeof(mini::page_probe::Record));
    return fd;
}
API jintArray JNICALL NAME(readPageProbe)(JNIEnv* env,jclass,jint fd) {
    if (fd<0 || ASharedMemory_getSize(fd)!=sizeof(mini::page_probe::Record)) return nullptr;
    void* shared=mmap(nullptr,sizeof(mini::page_probe::Record),PROT_READ,MAP_SHARED,fd,0);
    if (shared==MAP_FAILED) return nullptr;
    mini::page_probe::Snapshot snapshot;
    const bool valid=mini::page_probe::read(static_cast<mini::page_probe::Record*>(shared),snapshot);
    munmap(shared,sizeof(mini::page_probe::Record));
    if (!valid) return nullptr;
    const jint values[]={static_cast<jint>(snapshot.pid),static_cast<jint>(mini::page_probe::number(snapshot.phase)),
                         static_cast<jint>(mini::page_probe::number(snapshot.failure)),snapshot.clean?1:0};
    auto result=env->NewIntArray(4);
    if (result) env->SetIntArrayRegion(result,0,4,values);
    return result;
}
API void JNICALL NAME(serveCookies)(JNIEnv* env,jclass,jbyteArray folder,jint fd) try {
    mini::sites::serveCookies(mini::fs::path(from(env,folder)),fd);
} catch (const std::exception& ex) { fail(env,ex); }

API void JNICALL NAME(serveStorage)(JNIEnv* env,jclass,jbyteArray folder,jint fd) try {
    mini::sites::serveStorage(mini::fs::path(from(env,folder)),fd);
} catch (const std::exception& ex) { fail(env,ex); }

API void JNICALL NAME(start)(JNIEnv* env, jclass, jint trustFd, jint cookies, jint storage, jint probeFd) {
    PageProbe probe;
    try {
        probe.open(probeFd);
        // The service runs exactly one engine and exits when this function returns.
        // Keep both mappings alive through teardown, including outstanding curl handles.
        probe.attempting(mini::page_probe::Phase::trust_mapped);
        size_t size=trustFd<0?0:ASharedMemory_getSize(trustFd);
        if (!size || size>maxTrustBytes) throw std::runtime_error("Missing system roots");
        void* roots=mmap(nullptr,size,PROT_READ,MAP_SHARED,trustFd,0);
        if (roots==MAP_FAILED) throw std::runtime_error("Cannot map system roots");
        mmbPageTrust(roots,size);
        probe.reached(mini::page_probe::Phase::trust_mapped);
        probe.attempting(mini::page_probe::Phase::channels_attached);
        mmbCookieProfile(mini::sites::cookieChannel(cookies));
        mmbStorageChannel(mini::sites::storageChannel(storage));
        mmbWatchStorage(mini::sites::changed);
        probe.reached(mini::page_probe::Phase::channels_attached);
        probe.attempting(mini::page_probe::Phase::engine_initialized);
        mmbSetPageSharedMemoryCallbacks(allocateSharedMemory,protectSharedMemory,sharedMemorySize);
        mbInit(nullptr);
        probe.reached(mini::page_probe::Phase::engine_initialized);
        probe.attempting(mini::page_probe::Phase::web_view_created);
        if (!createTab()) throw std::runtime_error("Engine initialization failed");
        probe.reached(mini::page_probe::Phase::web_view_created);
        running.store(true);
        { std::lock_guard guard(metadata); dirty=true; }
        probe.attempting(mini::page_probe::Phase::message_loop_running);
        probe.reached(mini::page_probe::Phase::message_loop_running);
        probe.attempting(mini::page_probe::Phase::message_loop_exited);
        mbRunMessageLoop();
        probe.reached(mini::page_probe::Phase::message_loop_exited);
        running.store(false);
        probe.attempting(mini::page_probe::Phase::web_view_destroyed);
        mbDestroyWebView(view);
        probe.reached(mini::page_probe::Phase::web_view_destroyed);
        probe.attempting(mini::page_probe::Phase::engine_uninitialized);
        mbUninit();
        probe.reached(mini::page_probe::Phase::engine_uninitialized);
        probe.clean();
    } catch (const std::exception& ex) {
        probe.failed();
        fail(env, ex);
    }
}

API jboolean JNICALL NAME(dispatch)(JNIEnv* env, jclass, jint kind, jint x, jint y, jint value, jbyteArray text) try {
    if (!running.load()) return false;
    auto url = kind == 1 ? mini::address(from(env, text)) : std::string{};
    if (kind == 1 && url.empty()) throw std::runtime_error("Invalid HTTP(S) address");
    if (kind == 7 || kind == 11 || kind == 16) {
        url = from(env, text);
        x = std::clamp(x, -262144, 262144);
    }
    if ((kind == 13 || kind == 18) && (x<0 || y<0 || x>262144 || y>262144)) return false;
    if (kind == 30 && (x<0 || y<x)) return false;
    if (kind>=32 && kind<=39) {
        if (x<=0 || y<0) return false;
        if (kind==34 || kind==35 || kind==38 || kind==39) {
            url=from(env,text,65536);
            if (url.empty()) return false;
        }
    }
    mbCallUiThreadAsync(execute, new Command{kind,x,y,value,std::move(url)}, nullptr);
    return true;
} catch (const std::exception& ex) { fail(env, ex); return false; }

API jbyteArray JNICALL NAME(address)(JNIEnv* env,jclass,jbyteArray text) try {
    return bytes(env,mini::address(from(env,text)));
} catch (const std::exception& ex) { fail(env,ex); return nullptr; }

API jobjectArray JNICALL NAME(status)(JNIEnv* env, jclass) {
    std::lock_guard guard(metadata);
    if (!running.load()) return nullptr;
    auto change=mini::sites::take();
    const int storageStatus=mmbStorageStatus();
    char origin[512]{};
    const int request=mmbPendingForm(origin,sizeof(origin));
    char site[512]{};
    bool multiple=false;
    const int upload=mmbPendingFiles(site,sizeof(site),&multiple);
    char target[8193];
    const int link=mmbTakeTabLink(target,sizeof(target));
    const int document=mmbPendingDocument();
    if (!link && !dirty && change.empty() && storageStatus==page.storageStatus && page.formRequest==request &&
        page.uploadRequest==upload && page.document==document) return nullptr;
    page.document=document;
    page.uploadRequest=upload;
    page.formRequest=request;
    page.storageStatus=storageStatus;
    dirty=false;
    const auto& nav=page.nav;
    auto out=env->NewObjectArray(19+page.editor.size()+visits.size(),env->FindClass("[B"),nullptr);
    if (!out) return nullptr;
    auto flags=std::to_string((nav.back || !nav.error.empty()) + 2*nav.forward +
                              4*nav.loading + 8*storageStatus);
    auto keyboard=std::to_string(page.editor[0]);
    auto token=std::to_string(offerId), length=std::to_string(offered.data.size());
    const std::string form=std::to_string(request), destination=origin;
    const std::string selection=std::to_string(upload), pickerSite=site, many=multiple?"1":"0";
    const std::string* fields[]={&page.title,&nav.display(),&flags,&nav.error,&keyboard,
                                 &offered.url,&token,&length,&change,&form,&destination,
                                 &selection,&pickerSite,&many};
    int index=0;
    auto put=[&](const std::string& value) {
        auto item=bytes(env,value);
        if (!item) return;
        env->SetObjectArrayElement(out,index++,item);
        env->DeleteLocalRef(item);
    };
    for (const auto* value:fields) put(*value);
    for (size_t i=1;i<page.editor.size();++i) put(std::to_string(page.editor[i]));
    put(std::to_string(link));
    put(link?target:"");
    put(std::to_string(page.copyRequest));
    put(std::to_string(page.copyStart));
    put(page.copied);
    put(std::to_string(document));
    page.copyRequest=0;
    page.copied.clear();
    for (auto it=visits.rbegin();it!=visits.rend();++it) put(*it);
    visits.clear();
    return out;
}
// Used for system roots and selected uploads. Remove the writable mapping
// before restricting future mappings and transferring the descriptor.
API jint JNICALL NAME(shareReadOnly)(JNIEnv* env,jclass,jbyteArray data,jint size) {
    if (!data || size<=0 || size_t(size)>mini::picked::packetLimit || env->GetArrayLength(data)<size)
        return -1;
    const int fd=ASharedMemory_create("mini-readonly",size);
    if (fd<0) return -1;
    void* dst=mmap(nullptr,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if (dst!=MAP_FAILED) {
        env->GetByteArrayRegion(data,0,size,static_cast<jbyte*>(dst));
        if (!munmap(dst,size) && !env->ExceptionCheck() && !ASharedMemory_setProt(fd,PROT_READ)) return fd;
    }
    __android_log_print(ANDROID_LOG_WARN,"MiniBrowser","Read-only buffer setup failed, errno %d",errno);
    close(fd);
    return -1;
}
API void JNICALL NAME(receiveUpload)(JNIEnv*,jclass,jint number,jint fd) {
    char site[512]{};
    bool multiple=false;
    if (number<=0 || number!=mmbPendingFiles(site,sizeof(site),&multiple)) return;
    const size_t size=fd<0?0:ASharedMemory_getSize(fd);
    if (size && size<=mini::picked::packetLimit) {
        void* data=mmap(nullptr,size,PROT_READ,MAP_SHARED,fd,0);
        if (data!=MAP_FAILED) {
            __android_log_print(ANDROID_LOG_INFO,"MiniBrowser","Received read-only upload buffer");
            mmbAnswerFiles(number,data,size);
            munmap(data,size);
            return;
        }
    }
    if (fd>=0) __android_log_print(ANDROID_LOG_WARN,"MiniBrowser","Invalid upload buffer, errno %d",errno);
    mmbAnswerFiles(number,nullptr,0);
}
// Only an anonymous pipe writer reaches this process. The host checks the
// transfer and owns the document selected by the user. Java closes the pipe.
API jboolean JNICALL NAME(attachment)(JNIEnv*,jclass,jlong token,jint fd) {
    mini::Attachment file;
    {
        std::lock_guard guard(metadata);
        if (offered.url.empty() || token!=offerId) return false;
        file=std::exchange(offered,mini::Attachment{});
        dirty=true;
    }
    if (fd==-1) return true;
    struct stat info{};
    if (fstat(fd,&info) || !S_ISFIFO(info.st_mode)) return false;
    std::string_view rest(file.data);
    while (!rest.empty()) {
        auto n=write(fd,rest.data(),std::min<size_t>(rest.size(),65536));
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        rest.remove_prefix(size_t(n));
    }
    return true;
}
#include "shared-frame.inc"

API jbyteArray JNICALL NAME(siteData)(JNIEnv* env,jclass,jbyteArray folder,jbyteArray selection,jint mode) try {
    const auto path=mini::fs::path(from(env,folder));
    if (!path.is_absolute()) throw std::runtime_error("Storage unavailable");
    std::string rows;
    if (mode==2 && !selection) mini::sites::erasePersistentCookies(path);
    else if (mode!=0 && mode!=1) throw std::runtime_error("Unknown website data operation");
    else if (selection) {
        if (mode==1) mini::sites::eraseCookieScope(path,from(env,selection));
        else mini::sites::erase(path,from(env,selection));
    } else {
        const auto items=mode==1?mini::sites::cookieScopes(path):mini::sites::list(path);
        for (const auto& [site,size]:items) rows+=site+'\t'+std::to_string(size)+'\n';
    }
    return bytes(env,rows);
} catch (const std::exception& ex) { fail(env,ex); return nullptr; }

API jbyteArray JNICALL NAME(settings)(JNIEnv* env, jclass, jbyteArray folder, jint op, jbyteArray input,
                                      jbyteArray user, jbyteArray password, jbyteArray certificate) try {
    const auto dir = from(env, folder);
    const auto path = mini::fs::path(dir) / "profile.mmb";
    const auto data = from(env, input);
    if (op == 1) mini::import_profile(path, data);
    if (op == 2 || op == 3) {
        mini::DavEndpoint remote{data, from(env, user), from(env, password), {},
                                 from(env,certificate,maxTrustBytes)};
        if (remote.ca_pem.empty()) throw std::runtime_error("WebDAV: empty CA certificate");
        if (op == 2) mini::pull_profile(path, remote);
        else {
            if (!mini::fs::exists(path)) mini::replace_file(path, mini::Settings{}.encode());
            mini::push_profile(path, remote);
        }
    }
    auto profile = mini::load_profile(path);
    if (op >= 4) {
        if (op == 4) profile.add(data);
        else if (op == 5) {
            profile.home = mini::address(data);
            if (profile.home.empty()) throw std::runtime_error("Invalid home URL");
        } else if (op == 6) profile.zoom = std::stoi(data);
        else if (op == 7) std::erase(profile.favorites, data);
        else throw std::runtime_error("Unknown operation");
        mini::replace_file(path, profile.encode());
    }
    return bytes(env, profile.encode());
} catch (const std::exception& ex) { fail(env, ex); return nullptr; }
