#include <jni.h>
#include <android/bitmap.h>
#include "../core/frame.hpp"
#include "../core/navigation.hpp"
#include "../core/webdav.hpp"
#include <atomic>
#include <cerrno>
#include <unistd.h>
#include <cstdlib>
#include <utility>
#include "mbvip/core/mb.h"
#include "../core/attachment.hpp"
extern "C" void mmbEdit(mbWebView, int, int, int, const char*);

// The process owns the engine. A closed view is removed from the registry
// before asynchronous destruction, so late callbacks cannot update another tab.
namespace {
std::mutex metadata;
std::vector<std::string> visits;
struct Tab {
    mbWebView id;
    mini::Navigation nav{visits};
    std::string title;
    int keyboardMode=0;
    mini::Frames frames;
    mini::Frame displayed; // Android main thread only
    bool pending=false;
    explicit Tab(mbWebView value) : id(value) {}
};
std::vector<std::shared_ptr<Tab>> tabs;
std::shared_ptr<Tab> lookup(mbWebView id) { // Hold metadata.
    for (const auto& tab:tabs) if (tab->id==id) return tab;
    return {};
}
mini::Attachments downloads;
mini::Attachment offered;
jlong offerId=0;
bool dirty;
std::atomic<bool> running;
mbWebView view{};
int width=1,height=1,zoom=100;

std::string from(JNIEnv* env, jbyteArray bytes) {
    if (!bytes) return {};
    jsize n = env->GetArrayLength(bytes);
    if (n > static_cast<jsize>(mini::max_profile_size)) throw std::runtime_error("Input too large");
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
    std::shared_ptr<Tab> tab;
    { std::lock_guard guard(metadata); tab=lookup(id); }
    if (tab) tab->frames.submit(static_cast<const unsigned char*>(data), w, h,
                                damage->x, damage->y, damage->w, damage->h);
}
void MB_CALL_TYPE named(mbWebView id, void*, const utf8* text) {
    std::lock_guard guard(metadata);
    if (auto tab=lookup(id)) {
        tab->title=text ? std::string(text).substr(0,512) : "";
        dirty=true;
    }
}
void MB_CALL_TYPE moved(mbWebView id, void*, const utf8* url, BOOL canBack, BOOL canForward) {
    std::lock_guard guard(metadata);
    if (auto tab=lookup(id)) {
        tab->nav.commit(url,canBack,canForward);
        dirty=true;
    }
}
void beginNavigation(std::string_view url) {
    std::lock_guard guard(metadata);
    lookup(view)->nav.begin(url);
    dirty=true;
}
void offer(mini::Attachment file,void*) {
    std::lock_guard guard(metadata);
    auto tab=lookup(file.source);
    if (!tab) return;
    auto& nav=tab->nav;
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
    {
        std::lock_guard guard(metadata);
        tabs.push_back(std::make_shared<Tab>(id));
        view=id;
        dirty=true;
    }
    mbOnPaintBitUpdated(id,paint,nullptr);
    mbOnTitleChanged(id,named,nullptr);
    mbOnURLChanged(id,moved,nullptr);
    downloads.listen(id,offer);
    mbOnLoadUrlFail(id,[](mbWebView id,void*,const char* url,void*) {
        std::lock_guard guard(metadata);
        if (auto tab=lookup(id)) {
            tab->nav.fail(url,mmbNavigationError());
            dirty=true;
        }
    },nullptr);
    return true;
}
void selectTab(int index,bool closing) {
    auto previous=view;
    {
        std::lock_guard guard(metadata);
        if (closing) {
            if (tabs.size()<2) return;
            auto at=std::find(tabs.begin(),tabs.end(),lookup(view));
            index=int(at-tabs.begin());
            tabs.erase(at);
            index=std::min(index,int(tabs.size())-1);
        }
        if (index<0 || size_t(index)>=tabs.size() || tabs[index]->id==previous) return;
        view=tabs[index]->id;
        dirty=true;
    }
    if (closing) mbDestroyWebView(previous);
    else mbKillFocus(previous);
    mbResize(view,width,height);
    mbSetZoomFactor(view,zoom/100.0f);
}
struct Command { int kind, x, y, value; std::string text; mbWebView target; };
void MB_CALL_TYPE execute(void* ptr, void*) {
    std::unique_ptr<Command> cmd(static_cast<Command*>(ptr));
    const auto& [kind,x,y,value,text,target]=*cmd;
    if (target && target!=view) return;
    switch (kind) {
    case 0:
        if (x > 0 && y > 0 && x <= 4096 && y <= 4096) {
            width=x; height=y; mbResize(view,x,y);
        }
        break;
    case 1: beginNavigation(text); mbLoadURL(view, text.c_str()); break;
    case 2: {
        {
            std::lock_guard guard(metadata);
            auto& nav=lookup(view)->nav;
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
        mbFireMouseEvent(view, MB_MSG_LBUTTONDOWN, x, y, MB_LBUTTON);
        mbFireMouseEvent(view, MB_MSG_LBUTTONUP, x, y, 0);
        break;
    case 6: mbFireMouseWheelEvent(view, x, y, value, 0); break;
    case 7: case 11: case 12: case 13:
        mmbEdit(view, kind, x, y, text.c_str());
        break;
    case 8:
        if (value == 8 || value == 46) {
            mmbEdit(view, kind, value, 0, "");
            break;
        }
        mbFireKeyDownEvent(view, value, 0, FALSE);
        if (value == 13) mbFireKeyPressEvent(view, value, 0, FALSE);
        mbFireKeyUpEvent(view, value, 0, FALSE);
        break;
    case 9: zoom=std::clamp(value,50,300); mbSetZoomFactor(view,zoom/100.0f); break;
    case 14: {
        if (tabs.size()>=4) break;
        mbKillFocus(view);
        if (!createTab()) break;
        // mbCreateWebView queues initialization. Defer work until it has
        // entered the Blink queue and bind every command to the new handle.
        mbCallUiThreadAsync(execute,new Command{0,width,height,0,{},view},nullptr);
        mbCallUiThreadAsync(execute,new Command{9,0,0,zoom,{},view},nullptr);
        mbCallUiThreadAsync(execute,new Command{10,0,0,0,{},view},nullptr);
        break;
    }
    case 15: selectTab(value,false); break;
    case 16: selectTab(0,true); break;
    case 10:
        beginNavigation("");
        mbLoadHtmlWithBaseUrl(view, "<!doctype html><meta charset=utf-8><title>Mini Browser</title>"
            "<style>body{font:16px sans-serif;margin:15vh 8%;color:#163939}h1{color:#007969}p{line-height:1.65}</style>"
            "<h1>Mini Browser</h1><p>输入网址，或从菜单打开书签。</p>"
            "<p>开发预览版 · 请仅访问可信的测试页面。</p>", "about:blank");
        break;
    }
}
}
// Called on the Blink thread, without retaining a Java Activity or field text.
extern "C" void mmbKeyboardMode(mbWebView id,int mode) {
    std::lock_guard guard(metadata);
    auto tab=lookup(id);
    if (tab && tab->keyboardMode!=mode) {
        tab->keyboardMode=mode;
        dirty = true;
    }
}
#define API extern "C" JNIEXPORT
#define NAME(method) Java_org_minibrowser_mmb_dev_Browser_##method

API jbyteArray JNICALL NAME(version)(JNIEnv* env, jclass) {
    return bytes(env, mini::version);
}
API void JNICALL NAME(start)(JNIEnv* env, jclass, jbyteArray folder, jbyteArray cache) try {
    auto path = from(env, folder);
    auto temp = from(env, cache);
    if (temp.empty() || temp.front() != '/' || setenv("TMPDIR", temp.c_str(), 1))
        throw std::runtime_error("Application cache unavailable");
    if (path.empty() || path.front() != '/' || setenv("MMB_STORAGE_DIR", path.c_str(), 1) ||
        setenv("MMB_CA_FILE", (path + "/roots.pem").c_str(), 1)) throw std::runtime_error("Storage unavailable");
    mbInit(nullptr);
    if (!createTab()) throw std::runtime_error("Engine initialization failed");
    running.store(true);
    mbRunMessageLoop();
    running.store(false);
    for (const auto& tab:tabs) mbDestroyWebView(tab->id);
    mbUninit();
} catch (const std::exception& ex) { fail(env, ex); }

API jboolean JNICALL NAME(dispatch)(JNIEnv* env, jclass, jint kind, jint x, jint y, jint value, jbyteArray text,jlong target) try {
    if (!running.load()) return false;
    auto url = kind == 1 ? mini::address(from(env, text)) : std::string{};
    if (kind == 1 && url.empty()) throw std::runtime_error("Invalid HTTP(S) address");
    if (kind == 7 || kind == 11) {
        url = from(env, text);
        x = std::clamp(x, -262144, 262144);
    }
    if (kind == 13 && (x<0 || y<0 || x>262144 || y>262144)) return false;
    mbCallUiThreadAsync(execute, new Command{kind,x,y,value,std::move(url),static_cast<mbWebView>(target)}, nullptr);
    return true;
} catch (const std::exception& ex) { fail(env, ex); return false; }

API jobjectArray JNICALL NAME(status)(JNIEnv* env, jclass, jboolean refresh) {
    std::lock_guard guard(metadata);
    if (!dirty && !refresh) return nullptr;
    dirty = false;
    auto tab=lookup(view);
    if (!tab) return nullptr;
    const auto& nav=tab->nav;
    auto out = env->NewObjectArray(10+tabs.size(), env->FindClass("[B"), nullptr);
    if (!out) return nullptr;
    auto flags = std::to_string((nav.back || !nav.error.empty()) + 2 * nav.forward + 4 * nav.loading);
    int index = 0;
    auto keyboard=std::to_string(tab->keyboardMode);
    auto selected=std::to_string(std::find(tabs.begin(),tabs.end(),tab)-tabs.begin());
    auto id=std::to_string(view);
    auto token=std::to_string(offerId), length=std::to_string(offered.data.size());
    const std::string* fields[] = {&tab->title, &nav.display(), &flags, &nav.error, &keyboard,
                                   &offered.url, &token, &length, &id, &selected};
    for (const auto* value : fields) {
        auto item = bytes(env, *value);
        if (!item) return nullptr;
        env->SetObjectArrayElement(out, index++, item);
        env->DeleteLocalRef(item);
    }
    for (const auto& itemTab: tabs) {
        auto item=bytes(env,itemTab->title.empty() ? itemTab->nav.display() : itemTab->title);
        if (!item) return nullptr;
        env->SetObjectArrayElement(out,index++,item);
        env->DeleteLocalRef(item);
    }
    return out;
}
// Java owns the descriptor returned by the system picker and closes it.
// Move the completed transfer out before writing to a potentially slow provider.
API jboolean JNICALL NAME(attachment)(JNIEnv*,jclass,jlong token,jint fd) {
    mini::Attachment file;
    {
        std::lock_guard guard(metadata);
        if (offered.url.empty() || token!=offerId) return false;
        file=std::exchange(offered,mini::Attachment{});
        dirty=true;
    }
    if (fd==-1) return true;
    std::string_view rest(file.data);
    while (!rest.empty()) {
        auto n=write(fd,rest.data(),std::min<size_t>(rest.size(),65536));
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        rest.remove_prefix(size_t(n));
    }
    return true;
}
API jobjectArray JNICALL NAME(recent)(JNIEnv* env, jclass, jboolean clear) {
    std::lock_guard guard(metadata);
    if (clear) visits.clear();
    auto out = env->NewObjectArray(visits.size(),env->FindClass("[B"),nullptr);
    if (!out) return nullptr;
    int index=0;
    for (const auto& url: visits) {
        auto item=bytes(env,url);
        if (!item) return nullptr;
        env->SetObjectArrayElement(out,index++,item);
        env->DeleteLocalRef(item);
    }
    return out;
}
API jboolean JNICALL NAME(copy)(JNIEnv* env, jclass, jobject bitmap, jboolean refresh,jlong selected) {
    // Called exclusively on the Android main thread. On Activity recreation
    // a same-size view may never receive fresh damage from the compositor.
    std::shared_ptr<Tab> tab;
    { std::lock_guard guard(metadata); if (view!=selected) return false; tab=lookup(view); }
    if (!tab) return false;
    auto& frame=tab->displayed;
    auto& pending=tab->pending;
    auto update=tab->frames.take();
    if (update.pixels) {
        frame = std::move(update);
        pending = true;
    }
    if (!pending && !refresh) return false;
    if (!frame.pixels) return false;
    AndroidBitmapInfo info{};
    if (AndroidBitmap_getInfo(env, bitmap, &info) || info.format != ANDROID_BITMAP_FORMAT_RGBA_8888 ||
        info.width != unsigned(frame.width) || info.height != unsigned(frame.height) || info.stride < info.width * 4) return false;
    void* data = nullptr;
    if (AndroidBitmap_lockPixels(env, bitmap, &data)) return false;
    for (unsigned y = 0; y < info.height; ++y)
        std::memcpy(static_cast<unsigned char*>(data) + size_t(y) * info.stride,
                    frame.pixels.get() + size_t(y) * info.width * 4, info.width * 4);
    if (AndroidBitmap_unlockPixels(env, bitmap)) return false;
    pending = false;
    return true;
}

API jbyteArray JNICALL NAME(settings)(JNIEnv* env, jclass, jbyteArray folder, jint op, jbyteArray input,
                                               jbyteArray user, jbyteArray password) try {
    const auto dir = from(env, folder);
    const auto path = mini::fs::path(dir) / "profile.mmb";
    const auto data = from(env, input);
    if (op == 1) mini::import_profile(path, data);
    if (op == 2 || op == 3) {
        mini::DavEndpoint remote{data, from(env, user), from(env, password), dir + "/roots.pem"};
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
