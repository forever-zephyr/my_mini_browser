#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <commctrl.h>
#include <commdlg.h>
#include <atomic>
#include <thread>
#include <memory>
#include <set>
#include <string>
#include <string_view>
#include <cstdio>
#include <cstdint>
#include "mb.h"
#include "../core/webdav.hpp"
#include "../core/site_files.hpp"
#include "../core/navigation.hpp"
#include "../core/picked_files.hpp"
#include "../core/attachment.hpp"
#include "channel.hpp"
#include "page_integrity.hpp"
#include "page_trust.hpp"
#include "storage_updates.hpp"
#pragma comment(linker, "/manifestdependency:\"type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' processorArchitecture='*' publicKeyToken='6595b64144ccf1df' language='*'\"")

extern "C" bool checkFlagPages(bool initialized, bool verbose);
extern "C" void mmbPageVisible(mbWebView, bool);
namespace {
HWND window, field, page, retryButton, buttons[7], tabBar, addButton, closeButton, cancelReadButton;
HFONT font, icons;
int dpi = 96;
bool checking, verified, quitting, editingAddress, confirmingLeave;
std::string publicTitle,publicUrl;
const auto background = RGB(240, 244, 248);
const auto accent = RGB(0, 105, 99);
const wchar_t* labels[] = {L"后退", L"前进", L"刷新", L"主页", L"前往", L"书签与设置", L"停止加载"};
const wchar_t* glyphs[] = {L"\uE72B", L"\uE72A", L"\uE72C", L"\uE80F", L"\uE974", L"\uE712", L"\uE711"};
constexpr int commands = 100;
constexpr UINT navigate = WM_APP + 1;
constexpr UINT focusAddress = WM_APP + 2;
constexpr UINT retryVisit = 110;
std::vector<std::string> visits;
constexpr UINT addTab=111, closeTab=112, cycleTab=113, cancelRead=114;
#include "process.inc"
struct UploadRead;
struct DesktopTab {
    PageProcess worker;
    std::shared_ptr<UploadRead> reading;
    HWND child{};
    mini::Navigation nav{visits};
    std::uint64_t navigationRevision{};
    std::string caption;
    std::vector<std::string> pendingStorage;
    std::set<std::string,std::less<>> storageTopics;
    bool accepts(std::string_view update) const {
        if (auto id=mini::sites::topic(update); !id.empty())
            return storageTopics.contains(id) && mini::sites::valid(update);
        return mini::sites::matches(update,nav.current);
    }
    bool checkRemoved=false,rescanStorage=false;
    LONG storageStatus{},document{},stopping{};
    bool canRetryStorage() const {
        if (!worker.process || !worker.ready || !worker.link) return false;
        // The latest commit can precede the next caption update.
        LONG status=ipc::read(worker.link->storageStatus);
        return status==1 || status==3;
    }
    const char* storageWarning() const {
        if (!worker.process) return "";
        if (storageStatus==3) return "网站数据未保存，重试失败";
        if (storageStatus==1) return "网站数据未保存";
        return storageStatus==2 ? "曾有网站数据未保存" : "";
    }
};
std::vector<std::unique_ptr<DesktopTab>> tabs,retiring;
DesktopTab* selected{};
void cancelUpload(DesktopTab* tab);
desktop::StorageUpdates storageUpdates;
// Preserve a bounded history only for the race between an iframe's first
// disk read and the host receiving its registration. Blink checks the diff.
std::vector<std::string> lastEmbedded;
void rememberEmbedded(const std::string& signal) {
    auto id=mini::sites::topic(signal);
    if (id.empty()) return;
    std::erase_if(lastEmbedded,[&](const auto& item){ return mini::sites::topic(item)==id; });
    if (lastEmbedded.size()>=mini::sites::maxTopics) lastEmbedded.erase(lastEmbedded.begin());
    lastEmbedded.push_back(signal);
}

void localStorageChanged(const std::string& signal,DesktopTab* writer=nullptr) {
    if (writer) {
        auto id=mini::sites::topic(signal);
        if (!id.empty() && signal.size()==1+id.size()) {
            if (signal.front()=='~') writer->storageTopics.erase(std::string(id));
            if (signal.front()=='?' && writer->storageTopics.size()<mini::sites::maxTopics &&
                    writer->storageTopics.emplace(id).second)
                for (const auto& update:lastEmbedded)
                    if (mini::sites::topic(update)==id)
                        desktop::StorageUpdates::merge(writer->pendingStorage,update);
            return;
        }
        if (!writer->accepts(signal)) return;
        rememberEmbedded(signal);
    } else lastEmbedded.clear();
    for (auto& tab:tabs) {
        if (tab.get()==writer || !tab->worker.ready) continue;
        if (!writer)
            tab->checkRemoved=true;
        else if (tab->accepts(signal))
            desktop::StorageUpdates::merge(tab->pendingStorage,signal);
    }
    if (writer) storageUpdates.publish(signal);
    else storageUpdates.removed();
}

void pollStorage() {
    auto batch=storageUpdates.poll();
    if (batch.removed || batch.missed) lastEmbedded.clear();
    for (const auto& update:batch.changes) rememberEmbedded(update);
    // Do not republish remote events. A temporarily full renderer queue must
    // not terminate a tab just because another window is writing frequently.
    for (auto& tab:tabs) {
        auto& pending=tab->pendingStorage;
        if (!tab->worker.ready) continue;
        if (batch.removed || batch.missed) tab->checkRemoved=true;
        if (batch.missed) tab->rescanStorage=true;
        for (const auto& update:batch.changes)
            if (tab->accepts(update)) desktop::StorageUpdates::merge(pending,update);
        std::erase_if(pending,[&](const auto& signal){
            return !tab->accepts(signal) || tab->worker.link->commands.push(ipc::Op::storage,signal);
        });
        if (tab->checkRemoved && tab->worker.link->commands.push(ipc::Op::storage,"!"))
            tab->checkRemoved=false;
        // Preserve exact source URLs for surviving records before reconciling
        // areas whose notifications fell out of the cross-window journal.
        if (tab->rescanStorage && pending.empty() && !tab->checkRemoved &&
                tab->worker.link->commands.push(ipc::Op::storage,"*"))
            tab->rescanStorage=false;
    }
}
int tabCheck=0;
void zoomPage(int zoom) {
    selected->worker.send(ipc::Op::zoom,{},zoom);
}
void labelTab(DesktopTab* tab) {
    for (size_t i=0;i<tabs.size();++i) if (tabs[i].get()==tab) {
        auto text=!tab->worker.process ? std::string("页面已退出") :
            tab->nav.error.empty() ? tab->caption : std::string("访问失败");
        if (text.empty()) text="新标签页";
        if (const char* warning=tab->storageWarning(); *warning)
            text=std::string(warning)+"  ·  "+text;
        int size=MultiByteToWideChar(CP_UTF8,0,text.c_str(),-1,nullptr,0);
        if (!size) return;
        std::wstring label(size,0);
        MultiByteToWideChar(CP_UTF8,0,text.c_str(),-1,label.data(),size);
        TCITEMW item{};
        item.mask=TCIF_TEXT;
        item.pszText=label.data();
        TabCtrl_SetItem(tabBar,int(i),&item);
        return;
    }
}
bool allowLeave(const wchar_t* action,bool exitAll=false);
void visit(std::string url,const wchar_t* action=L"访问",LONG linkKind=0);

int px(int n) { return MulDiv(n, dpi, 96); }
std::wstring wide(const char* value) {
    if (!value || !*value) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, value, -1, nullptr, 0);
    if (!n) return {};
    std::wstring result(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, value, -1, result.data(), n);
    result.pop_back();
    return result;
}
#include "settings.inc"
std::string typed() {
    std::wstring value(GetWindowTextLengthW(field) + 1, 0);
    int n = GetWindowTextW(field, value.data(), static_cast<int>(value.size()));
    int bytes = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(), n, nullptr, 0, nullptr, nullptr);
    std::string result(bytes, 0);
    if (bytes) WideCharToMultiByte(CP_UTF8, 0, value.data(), n, result.data(), bytes, nullptr, nullptr);
    return mini::address(result);
}
void refreshCaption() {
    auto caption = L"My Mini Browser  " + wide(mini::version);
    if (!selected) { SetWindowTextW(window,caption.c_str()); return; }
    if (const char* warning=selected->storageWarning(); *warning)
        caption += L"    ·    " + wide(warning);
    if (selected->reading && IsWindowVisible(cancelReadButton)) caption += L"    ·    正在读取文件…";
    if (!selected->worker.process) caption += L"    ·    页面已退出";
    else if (!selected->nav.error.empty()) caption += L"    ·    访问失败";
    else if (selected->nav.loading) caption += L"    ·    正在访问…";
    else if (!selected->caption.empty()) caption += L"    ·    " + wide(selected->caption.c_str()).substr(0, 180);
    SetWindowTextW(window, caption.c_str());
}
#include "../ci/win32-shortcut.inc"
void title(DesktopTab* tab,const char* text) {
    tab->caption=text ? std::string(text).substr(0,768) : "";
    labelTab(tab);
    if (tab!=selected) return;
    refreshCaption();
    if (!publicTitle.empty() && tab->caption==publicTitle) {
        wchar_t value[256]{};
        GetWindowTextW(window,value,256);
        verified=tab->nav.current==publicUrl && IsWindowVisible(page)
            && std::wstring_view(value).find(wide(mini::version))!=std::wstring_view::npos
            && std::wstring_view(value).find(wide(publicTitle.c_str()))!=std::wstring_view::npos;
        if (verified) std::fputs("Public HTTPS address and visible title verified\n",stderr);
        PostMessageW(window,WM_CLOSE,0,0);
        return;
    }
    if (tabCheck==1 && tab->caption=="Mini-42") {
        tabCheck=2;
        if (!checkShortcut(tabBar,'T')) PostMessageW(window,WM_CLOSE,0,0);
        return;
    }
    if (tabCheck==2 && tab->caption=="Other-100") {
        tabCheck=3;
        if (!checkShortcut(closeButton,'W')) PostMessageW(window,WM_CLOSE,0,0);
        return;
    }
    if (tabCheck==3 && tab->caption=="Resumed-42" && tabs.size()==1) {
        tabCheck=4;
        std::fputs("Original tab resumed rendering after close\n",stderr);
        tab->worker.send(ipc::Op::click);
        return;
    }
    if (tabCheck==4 && tab->caption=="Retained-43") {
        verified=tabs.size()==1 && TabCtrl_GetItemCount(tabBar)==1 && IsWindowVisible(page);
        if (verified) std::fputs("Live Win32 tab survived close and retained state\n",stderr);
        PostMessageW(window,WM_CLOSE,0,0);
        return;
    }
    if (tabCheck) return;
    if (checking && publicTitle.empty() && text && std::string_view(text) == "Mini-42") {
        wchar_t value[256]{};
        GetWindowTextW(window, value, 256);
        verified = std::wstring_view(value).find(wide(mini::version)) != std::wstring_view::npos
                && IsWindow(page) && GetParent(page) == window;
        PostMessageW(window, WM_CLOSE, 0, 0);
    }
}
void reflectDocument() {
    // The button pressed for a different tab or request must not handle
    // mouse-up on the replacement, even when both occupy the same rectangle.
    static HWND previous{};
    static LONG request{};
    const LONG pending=selected->document;
    if (previous!=page || request!=pending) {
        previous=page;
        request=pending;
        for (HWND button:{buttons[2],buttons[6]}) {
            if (GetCapture()==button) SendMessageW(button,WM_CANCELMODE,0,0);
            if (GetCapture()==button) ReleaseCapture();
            SendMessageW(button,BM_SETSTATE,FALSE,0);
            if (GetFocus()==button) SetFocus(window);
        }
        ShowWindow(buttons[2],pending ? SW_HIDE : SW_SHOWNOACTIVATE);
        ShowWindow(buttons[6],pending ? SW_SHOWNOACTIVATE : SW_HIDE);
    }
    EnableWindow(buttons[2],!pending && !selected->nav.loading);
}
void requestStop(LONG request) {
    if (!selected || request<=0 || selected->document!=request || selected->stopping==request ||
        !selected->worker.ready || !selected->worker.link || confirmingLeave || quitting) return;
    // A busy queue must not tear down the document we want to preserve.
    if (selected->worker.link->commands.push(ipc::Op::stopDocument,{},request))
        selected->stopping=request;
    else MessageBeep(MB_ICONWARNING);
}
void reflectNavigation() {
    reflectDocument();
    bool failed=!selected->nav.error.empty();
    if (!editingAddress) SetWindowTextW(field,wide(selected->nav.display().c_str()).c_str());
    EnableWindow(buttons[0],selected->worker.process && (selected->nav.back || failed));
    EnableWindow(buttons[1],selected->nav.forward && !failed);
    ShowWindow(page,failed || selected->nav.loading ? SW_HIDE : SW_SHOWNOACTIVATE);
    ShowWindow(retryButton,failed && (!selected->worker.process || !selected->nav.requested.empty()) ?
        SW_SHOWNOACTIVATE : SW_HIDE);
    refreshCaption();
    InvalidateRect(window,nullptr,TRUE);
}
void layout();
bool ensurePage() {
    if (selected->worker.process) return true;
    if (!selected->worker.start(page)) { report("无法重新启动页面进程"); return false; }
    zoomPage(settings.zoom);
    layout();
    return true;
}
void visit(std::string url,const wchar_t* action,LONG linkKind) {
    if (url.empty()) return;
    if (!allowLeave(action)) {
        if (selected && !editingAddress) reflectNavigation();
        return;
    }
    if (!ensurePage()) return;
    cancelUpload(selected);
    editingAddress=false;
    // Keep focus on the visible host while the loading page is hidden.
    // Focusing the address field again cancels the pending handoff.
    if (GetForegroundWindow()==window) SetFocus(window);
    selected->document=selected->stopping=0;
    selected->nav.begin(url);
    reflectNavigation();
    selected->worker.send(ipc::Op::load,url,linkKind);
}
void changed(DesktopTab* tab,const char* url,bool back,bool forward) {
    cancelUpload(tab);
    ++tab->navigationRevision;
    bool pending=tab->nav.loading;
    tab->nav.commit(url,back,forward);
    if (!tab->nav.loading) tab->stopping=0;
    labelTab(tab);
    if (tab!=selected) return;
    reflectNavigation();
    if (pending && !tab->nav.loading && !editingAddress && GetFocus()==window)
        tab->worker.send(ipc::Op::focus);
}
void failed(DesktopTab* tab,const char* url,int reason) {
    if (reason==-3) return;
    cancelUpload(tab);
    tab->document=tab->stopping=0;
    tab->nav.fail(url,reason);
    labelTab(tab);
    if (tab!=selected) return;
    reflectNavigation();
    if (checking) {
        if (reason==-207 && IsWindowVisible(retryButton) && !IsWindowVisible(page) &&
            selected->nav.requested==typed() && selected->nav.recent.empty())
            std::fputs("Certificate error panel and retry address verified\n",stderr);
        PostMessageW(window,WM_CLOSE,0,0);
    }
}
void attachment(DesktopTab* tab,mini::Attachment file) {
    if (checking) {
        verified=publicTitle.empty() && !file.error && file.data.size()==131072;
        for (size_t i=0;verified && i<file.data.size();++i)
            verified=static_cast<unsigned char>(file.data[i])==i%256;
        if (verified) std::fputs("Binary attachment verified\n",stderr);
        PostMessageW(window,WM_CLOSE,0,0);
        return;
    }
    if (tab->nav.loading) {
        tab->nav.dismiss();
        if (tab==selected) reflectNavigation();
    }
    if (file.error) { report(file.error); return; }
    auto origin=file.url.substr(0,file.url.find_first_of("/?#",file.url.find("://")+3));
    auto message=wide(origin.c_str())+L" 发来一个附件（"+std::to_wstring(file.data.size())+
        L" 字节）。是否选择保存位置？";
    if (!confirm(message.c_str())) return;
    try {
        auto path=choose(true,true);
        if (!path.empty()) mini::save_attachment(path,file.data);
    } catch (const std::exception& e) { report(e.what()); }
}
void home() {
    if (!settings.home.empty()) {
        visit(settings.home,L"回主页");
        return;
    }
    if (!allowLeave(L"回主页") || !ensurePage()) return;
    cancelUpload(selected);
    SetWindowTextW(field, L"");
    selected->document=selected->stopping=0;
    selected->nav.dismiss();
    reflectNavigation();
    selected->worker.send(ipc::Op::html,R"HTML(<!doctype html><html lang="zh-CN">
<meta charset="utf-8"><title>新标签页</title><style>
body{margin:0;display:grid;place-content:center;height:100vh;background:#f8fafc;color:#162e37;
font:16px "Microsoft YaHei UI",sans-serif;text-align:center}
svg{margin:auto}h1{font:600 36px "Segoe UI";letter-spacing:-1.3px;margin:14px 0 6px}
p{color:#506875;margin:4px}kbd{border:1px solid #cedde1;border-radius:5px;padding:2px 6px;background:white}
</style><svg width="66" height="66" viewBox="0 0 64 64"><rect width="64" height="64" rx="19" fill="#006963"/>
<path d="M15 44V20L32 36L49 20V44" stroke="#fff" stroke-width="5" stroke-linejoin="round" stroke-linecap="round" fill="none"/>
</svg><h1>My Mini Browser</h1><p>按 <kbd>Ctrl + L</kbd> 输入网址，回车访问</p></html>)HTML");
}
void layout() {
    if (!page) return;
    RECT rc{};
    GetClientRect(window, &rc);
    int w = rc.right, h = rc.bottom;
    for (int i=0; i<6; ++i)
        MoveWindow(buttons[i], i>=4 ? w-px(i==4 ? 88 : 46) : px(8 + i*38), px(10), px(36), px(36), TRUE);
    MoveWindow(buttons[6],px(84),px(10),px(36),px(36),TRUE);
    MoveWindow(field, px(178), px(17), std::max(1,w-px(285)), px(24), TRUE);
    MoveWindow(tabBar,px(8),px(55),w-px(IsWindowVisible(cancelReadButton)?207:103),px(34),TRUE);
    MoveWindow(cancelReadButton,w-px(192),px(55),px(98),px(30),TRUE);
    MoveWindow(addButton,w-px(88),px(55),px(36),px(30),TRUE);
    MoveWindow(closeButton,w-px(46),px(55),px(36),px(30),TRUE);
    MoveWindow(page,0,px(90),w,std::max(1,h-px(90)),TRUE);
    if (auto* link=selected->worker.link)
        InterlockedExchange(&link->extent,MAKELONG(w,std::max(1,h-px(90))));
    MoveWindow(retryButton,(w-px(120))/2,h/2+px(46),px(120),px(36),TRUE);
    InvalidateRect(window, nullptr, TRUE);
}
LRESULT CALLBACK edit(HWND,UINT,WPARAM,LPARAM,UINT_PTR,DWORD_PTR);
#include "renderer.inc"
bool shortcut(WPARAM w,bool fromPage) {
    if (w==VK_ESCAPE && !(GetKeyState(VK_CONTROL)&0x8000) && !(GetKeyState(VK_SHIFT)&0x8000)) {
        if (fromPage) {
            const int pending=renderer::publishDocument();
            if (!pending) return false;
            renderer::notify(ipc::Op::stopDocument,{},pending);
        } else {
            if (!selected || !selected->document || editingAddress) return false;
            requestStop(selected->document);
        }
        return true;
    }
    if (!(GetKeyState(VK_CONTROL)&0x8000)) return false;
    if (w=='L') {
        if (!fromPage) PostMessageW(window, focusAddress, 0, 0);
        else renderer::notify(ipc::Op::addressKey);
        return true;
    }
    if (w=='T'||w=='W'||w==VK_TAB) {
        if (!fromPage) PostMessageW(window,WM_COMMAND,w=='T'?addTab:w=='W'?closeTab:cycleTab,0);
        else renderer::notify(w=='T'?ipc::Op::newTabKey:w=='W'?ipc::Op::closeTabKey:ipc::Op::nextTabKey);
        return true;
    }
    return false;
}
LRESULT CALLBACK edit(HWND h, UINT m, WPARAM w, LPARAM l, UINT_PTR, DWORD_PTR fromPage) {
    if (m==WM_KEYDOWN && shortcut(w,fromPage!=0)) return 0;
    if (fromPage && m==WM_SETFOCUS) mbSetFocus(renderer::view);
    if (fromPage && m==WM_KILLFOCUS) mbKillFocus(renderer::view);
    if (h==field && m==WM_SETFOCUS) editingAddress=true;
    // Windows can move focus through the top-level window when minimizing.
    // Only another child, a navigation or a tab change ends address editing.
    if (h==field && m==WM_KILLFOCUS && w && IsChild(window,HWND(w))) editingAddress=false;
    if (h == field && m == WM_KEYDOWN && w == VK_RETURN) {
        PostMessageW(window, navigate, 0, 0);
        return 0;
    }
    if (h == field && m == WM_CHAR && w == VK_RETURN) return 0;
    return DefSubclassProc(h,m,w,l);
}
#include "upload.inc"
#include "tabs.inc"
LRESULT CALLBACK proc(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (quitting && (m==WM_COMMAND || m==WM_CLOSE || m==navigate || m==syncDone || m==WM_NOTIFY)) return 0;
    if (confirmingLeave && (m==WM_COMMAND || m==WM_CLOSE || m==navigate || m==WM_NOTIFY)) return 0;
    switch (m) {
    case WM_ACTIVATE:
        if (!quitting && selected && LOWORD(w)!=WA_INACTIVE && !HIWORD(w)) {
            // Let Windows reactivate the top-level window. Preserve the edit
            // selection on return and never bring a background browser forward.
            auto result=DefWindowProcW(h,m,w,l);
            if (GetFocus()==h) {
                if (editingAddress) SetFocus(field);
                else if (!selected->nav.loading && selected->nav.error.empty())
                    selected->worker.send(ipc::Op::focus);
            }
            return result;
        }
        break;
    case WM_KEYDOWN:
        if (shortcut(w,false)) return 0;
        break;
    case WM_TIMER:
        if (w==1) {
            pollPages();
            pollUpload();
            pollStorage();
        }
        if (w==2 && !quitting) {
            std::fprintf(stderr,"Navigation timeout at check %d, startup %ld\n",tabCheck,
                selected && selected->worker.link ? ipc::read(selected->worker.link->startup) : -1L);
            PostMessageW(window,WM_CLOSE,0,0);
        }
        return 0;
    case WM_GETMINMAXINFO:
        reinterpret_cast<MINMAXINFO*>(l)->ptMinTrackSize = {px(420),px(260)};
        return 0;
    case WM_SIZE:
        if (w==SIZE_MINIMIZED) cancelUpload(selected);
        if (selected) selected->worker.visible(w!=SIZE_MINIMIZED);
        if (w!=SIZE_MINIMIZED) layout();
        return 0;
    case WM_PAINT: {
        PAINTSTRUCT ps{};
        HDC dc=BeginPaint(h,&ps);
        RECT rc{}; GetClientRect(h,&rc);
        HBRUSH b=CreateSolidBrush(background);
        FillRect(dc,&rc,b); DeleteObject(b);
        auto pen=CreatePen(PS_SOLID,1,RGB(207,220,227));
        auto old=SelectObject(dc,pen);
        auto brush=SelectObject(dc,GetStockObject(WHITE_BRUSH));
        RoundRect(dc,px(162),px(9),rc.right-px(96),px(47),px(25),px(25));
        SelectObject(dc,brush); SelectObject(dc,old); DeleteObject(pen);
        if (selected && (selected->nav.loading || !selected->nav.error.empty())) {
            auto message=selected->nav.loading ? std::wstring(L"正在访问网页…") : wide(selected->nav.error.c_str());
            RECT area{px(16),px(56),rc.right-px(16),rc.bottom-px(42)};
            auto previous=SelectObject(dc,font);
            SetBkMode(dc,TRANSPARENT); SetTextColor(dc,RGB(32,60,72));
            DrawTextW(dc,message.c_str(),-1,&area,DT_SINGLELINE|DT_CENTER|DT_VCENTER|DT_END_ELLIPSIS);
            SelectObject(dc,previous);
        }
        EndPaint(h,&ps); return 0;
    }
    case WM_DRAWITEM: {
        auto* item=reinterpret_cast<DRAWITEMSTRUCT*>(l);
        int i=int(item->CtlID)-commands;
        if (i<0 || i>=7) break;
        HDC dc=item->hDC; RECT r=item->rcItem;
        int saved=SaveDC(dc);
        SetDCBrushColor(dc,background);
        FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
        SelectObject(dc,GetStockObject(NULL_PEN));
        SelectObject(dc,GetStockObject(DC_BRUSH));
        SetDCBrushColor(dc, (item->itemState & ODS_SELECTED) ? RGB(179,214,214) : i==4 ? accent : background);
        RoundRect(dc,0,0,r.right,r.bottom,px(21),px(21));
        SetBkMode(dc,TRANSPARENT);
        SetTextColor(dc,(item->itemState & ODS_DISABLED) ? RGB(158,175,184) : i==4 ? RGB(255,255,255) : RGB(32,60,72));
        SelectObject(dc,icons);
        DrawTextW(dc,glyphs[i],-1,&r,DT_SINGLELINE|DT_CENTER|DT_VCENTER);
        if (item->itemState & ODS_FOCUS) DrawFocusRect(dc,&r);
        RestoreDC(dc,saved); return TRUE;
    }
    case WM_NOTIFY:
        if (reinterpret_cast<NMHDR*>(l)->hwndFrom==tabBar &&
            reinterpret_cast<NMHDR*>(l)->code==TCN_SELCHANGE) {
            selectTab(TabCtrl_GetCurSel(tabBar));
            return 0;
        }
        break;
    case WM_COMMAND:
        switch (LOWORD(w)) {
        case cancelRead:
            cancelUpload(selected);
            return 0;
        case addTab:
            if (!createTab()) { MessageBeep(MB_ICONWARNING); return 0; }
            if (tabCheck==2)
                selected->worker.send(ipc::Op::html,"<!doctype html><script>window.n=100;document.title='Other-'+n</script>");
            else { home(); SendMessageW(window,focusAddress,0,0); }
            return 0;
        case closeTab:
            closeCurrentTab();
            return 0;
        case cycleTab:
            if (!tabs.empty()) selectTab((TabCtrl_GetCurSel(tabBar)+1)%int(tabs.size()));
            return 0;
        case commands:
            if (!selected->worker.process) return 0;
            if (!selected->nav.error.empty()) { selected->nav.dismiss(); reflectNavigation(); }
            else if (allowLeave(L"后退")) { cancelUpload(selected); selected->worker.send(ipc::Op::back); }
            return 0;
        case commands+1:
            if (allowLeave(L"前进")) { cancelUpload(selected); selected->worker.send(ipc::Op::forward); }
            return 0;
        case commands+6:
            requestStop(selected->document);
            return 0;
        case retryVisit:
        case commands+2:
            if (selected->document || selected->nav.loading) return 0;
            if (!selected->worker.process && selected->nav.requested.empty()) home();
            else if (!selected->nav.error.empty()) visit(selected->nav.requested);
            else if (allowLeave(L"刷新")) { cancelUpload(selected); selected->worker.send(ipc::Op::reload); }
            return 0;
        case commands+3: home(); return 0;
        case commands+4: PostMessageW(h,navigate,0,0); return 0;
        case manageSites:
            try { action(manageSites); } catch (const std::exception& e) { report(e.what()); }
            return 0;
        case commands+5:
            try { showMenu(); } catch (const std::exception& e) { report(e.what()); }
            return 0;
        }
        break;
    case syncDone:
        if (!transfer.joinable()) return 0;
        transfer.join();
        EnableWindow(buttons[5],TRUE);
        if (!transferError.empty()) report(transferError.c_str());
        else try {
            if (downloading) applySettings();
            MessageBoxW(h,downloading ? L"配置已下载" : L"配置已上传",L"WebDAV",MB_OK);
        } catch (const std::exception& e) { report(e.what()); }
        return 0;
    case focusAddress:
        SetFocus(field); SendMessageW(field,EM_SETSEL,0,-1); return 0;
    case navigate: {
        auto url=typed();
        if (url.empty()) { MessageBeep(MB_ICONWARNING); SendMessageW(h,focusAddress,0,0); return 0; }
        visit(url); return 0;
    }
    case WM_CLOSE:
        if (!allowLeave(L"退出",true)) return 0;
        quitting=true;
        cancelUpload(selected);
        ShowWindow(h,SW_HIDE);
        selected=nullptr;
        page=nullptr;
        for (auto& tab:tabs) {
            tab->worker.stop();
            retiring.push_back(std::move(tab));
        }
        tabs.clear();
        return 0;
    }
    return DefWindowProcW(h,m,w,l);
}
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,PWSTR args,int show) {
    std::wstring_view parameters(args);
    std::string checkUrl;
    if (parameters==L"--check-example") {
        checkUrl=publicUrl="https://example.org/";
        publicTitle="Example Domain";
    } else if (parameters==L"--check-iana") {
        checkUrl=publicUrl="https://www.iana.org/help/example-domains";
        publicTitle="Example Domains";
    }
    if (parameters.starts_with(L"--check-http http://127.0.0.1:") ||
        parameters.starts_with(L"--check-http https://127.0.0.1:")) {
        auto text=parameters.substr(13);
        size_t prefix=text.starts_with(L"https:")?18:17;
        auto port=text.substr(prefix,text.find('/',prefix)-prefix);
        if (!text.ends_with(L"/page") || text.size()!=prefix+port.size()+5 ||
            !mini::valid_port(utf8Text(std::wstring(port)))) return 15;
        checkUrl=utf8Text(std::wstring(text));
    }
    checking = parameters==L"--check" || !checkUrl.empty();
    if (checking) {
        std::freopen("gui-check.log", "w", stderr);
        std::freopen("gui-output.log", "w", stdout);
        std::setvbuf(stderr, nullptr, _IONBF, 0);
        std::setvbuf(stdout, nullptr, _IONBF, 0);
        std::fputs("Starting GUI check\n", stderr);
    }
    SetProcessDPIAware();
    INITCOMMONCONTROLSEX controls{sizeof(controls), ICC_WIN95_CLASSES};
    if (!InitCommonControlsEx(&controls)) return 6;
    constexpr std::wstring_view prefix=L"--renderer ";
    if (parameters.starts_with(prefix)) return renderer::run(parameters.substr(prefix.size()));
    if (!page_trust::load(pageCertificates)) {
        if (checking) std::fputs("Cannot load MMB_CA_FILE before page startup\n",stderr);
        else MessageBoxW(nullptr,L"无法读取 MMB_CA_FILE。请选择只含公开证书的 PEM 文件（最大 16 MiB），"
                         L"或取消设置该变量以使用系统证书。",L"My Mini Browser",MB_OK|MB_ICONERROR);
        return 10;
    }
    try {
        auto folder=mini::fs::path(environment(L"LOCALAPPDATA"));
        if (!folder.is_absolute()) throw std::runtime_error("LOCALAPPDATA unavailable");
        auto profile=folder/L"MyMiniBrowser";
        mini::sites::preparePageStorage(profile);
        config=profile/L"settings.mmb";
        // A filesystem without stable directory IDs still supports local
        // updates and ordinary reads on the next navigation.
        if (!checking) storageUpdates.open(profile.c_str());
    } catch (const page_access::SharedData& error) {
        if (checking) std::fprintf(stderr,"Cannot prepare page storage: %s\n",error.what());
        else {
            auto message=std::wstring(L"无法确认以下位置仅供本账户使用，浏览器已停止启动。\n\n")+
                error.item+L"\n\n请先备份 %LOCALAPPDATA%\\MyMiniBrowser。"
                L"在“属性”中的“安全”选项卡检查所有者和共享授权，恢复为本账户私有后重新打开。"
                L"浏览器不会自动撤销共享权限。";
            MessageBoxW(nullptr,message.c_str(),L"My Mini Browser",MB_OK|MB_ICONERROR);
        }
        return 16;
    } catch (const std::exception& error) {
        if (checking) std::fprintf(stderr,"Cannot prepare page storage: %s (%lu)\n",error.what(),GetLastError());
        else MessageBoxW(nullptr,L"无法为网页准备本机存储。请检查本地应用数据目录的权限和文件类型。",
                         L"My Mini Browser",MB_OK|MB_ICONERROR);
        return 16;
    }
    WNDCLASSW c{};
    c.hInstance=instance; c.lpszClassName=L"MiniBrowserHost"; c.lpfnWndProc=proc;
    c.hCursor=LoadCursorW(nullptr,IDC_ARROW);
    if (!RegisterClassW(&c)) return 1;
    window=CreateWindowExW(0,c.lpszClassName,L"My Mini Browser",WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN,
        CW_USEDEFAULT,CW_USEDEFAULT,1060,760,nullptr,nullptr,instance,nullptr);
    if (!window) return 2;
    HDC dc=GetDC(window); dpi=GetDeviceCaps(dc,LOGPIXELSX); ReleaseDC(window,dc);
    refreshCaption();
    font=CreateFontW(-px(16),0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe UI");
    icons=CreateFontW(-px(16),0,0,0,FW_NORMAL,0,0,0,DEFAULT_CHARSET,0,0,CLEARTYPE_QUALITY,0,L"Segoe MDL2 Assets");
    for (int i=0;i<7;++i)
        buttons[i]=CreateWindowW(L"BUTTON",labels[i],WS_CHILD|(i==6?0:WS_VISIBLE)|BS_OWNERDRAW,0,0,0,0,
            window,reinterpret_cast<HMENU>(INT_PTR(commands+i)),instance,nullptr);
    if (!buttons[6] || !SetWindowSubclass(buttons[6],edit,1,0)) return 7;
    EnableWindow(buttons[0],FALSE); EnableWindow(buttons[1],FALSE);
    retryButton=CreateWindowW(L"BUTTON",L"重新访问",WS_CHILD|WS_TABSTOP|BS_PUSHBUTTON,0,0,0,0,
        window,reinterpret_cast<HMENU>(INT_PTR(retryVisit)),instance,nullptr);
    if (!retryButton) return 7;
    SendMessageW(retryButton,WM_SETFONT,(WPARAM)font,FALSE);
    field=CreateWindowW(L"EDIT",L"",WS_CHILD|WS_VISIBLE|ES_AUTOHSCROLL,0,0,0,0,window,nullptr,instance,nullptr);
    SendMessageW(field,WM_SETFONT,(WPARAM)font,FALSE);
    SendMessageW(field,EM_SETLIMITTEXT,8192,0);
    SendMessageW(field,EM_SETCUEBANNER,TRUE,(LPARAM)L"输入网址");
    if (!field || !SetWindowSubclass(field,edit,1,0)) return 7;
    tabBar=CreateWindowExW(0,WC_TABCONTROLW,L"",WS_CHILD|WS_VISIBLE|WS_TABSTOP|TCS_FIXEDWIDTH,
        0,0,0,0,window,nullptr,instance,nullptr);
    addButton=CreateWindowW(L"BUTTON",L"+",WS_CHILD|WS_VISIBLE|WS_TABSTOP,0,0,0,0,
        window,reinterpret_cast<HMENU>(INT_PTR(addTab)),instance,nullptr);
    closeButton=CreateWindowW(L"BUTTON",L"×",WS_CHILD|WS_VISIBLE|WS_TABSTOP,0,0,0,0,
        window,reinterpret_cast<HMENU>(INT_PTR(closeTab)),instance,nullptr);
    cancelReadButton=CreateWindowW(L"BUTTON",L"取消读取",WS_CHILD|WS_TABSTOP|BS_PUSHBUTTON,0,0,0,0,
        window,reinterpret_cast<HMENU>(INT_PTR(cancelRead)),instance,nullptr);
    if (!tabBar || !addButton || !closeButton || !cancelReadButton) return 8;
    for (HWND control:{tabBar,addButton,closeButton,cancelReadButton}) {
        SendMessageW(control,WM_SETFONT,(WPARAM)font,FALSE);
        if (!SetWindowSubclass(control,edit,1,0)) return 9;
    }
    TabCtrl_SetItemSize(tabBar,px(158),px(30));
    if (!SetTimer(window,1,32,nullptr) || !createTab()) return 10;
    if (checking) std::fputs("Child window ready\n",stderr);
    layout(); ShowWindow(page,SW_SHOW); ShowWindow(window,show);
    if (checking) {
        SetTimer(window,2,publicTitle.empty()?20000:40000,nullptr);
        SetWindowTextW(field,L"example.org");
        if (typed()!="https://example.org" || !mini::address("javascript:alert(1)").empty()) return 4;
        if (checkUrl.empty()) {
            tabCheck=1;
            selected->worker.send(ipc::Op::html,"<!doctype html><p id=x>7</p><script>window.n=6*x.textContent;"
                "let hiddenOnce=false;document.onvisibilitychange=()=>{"
                "if(document.hidden){hiddenOnce=true;return;}if(!hiddenOnce)return;"
                "requestAnimationFrame(()=>requestAnimationFrame(()=>{"
                "if(!document.hidden)document.title='Resumed-'+n;}));};"
                "document.onclick=()=>document.title='Retained-'+(++n);document.title='Mini-'+n</script>");
        } else {
            SetWindowTextW(field,wide(checkUrl.c_str()).c_str());
            PostMessageW(window,navigate,0,0);
        }
        try {
            auto checkDir=mini::fs::temp_directory_path()/(L"mmb-check-"+std::to_wstring(GetCurrentProcessId()));
            if (!mini::fs::create_directory(checkDir)) return 13;
            config=checkDir/L"profile.mmb";
            action(zoomIn);
            applySettings();
            if (settings.zoom!=110) return 13;
            action(zoomReset);
            mini::fs::remove(config);
            mini::fs::remove(checkDir);
        } catch (const std::exception& e) { std::fprintf(stderr,"%s\n",e.what()); return 14; }
    } else {
        try {
            applySettings();
        } catch (const std::exception& e) { report(e.what()); }
        home();
    }
    MSG message{};
    while (GetMessageW(&message,nullptr,0,0)>0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    finishUploadReader();
    if (transfer.joinable()) transfer.join();
    if (checking) std::fputs("Exiting GUI\n", stderr);
    DestroyWindow(window);
    DeleteObject(icons); DeleteObject(font);
    return checking && !verified ? 5 : 0;
}
