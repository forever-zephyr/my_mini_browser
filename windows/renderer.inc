// MiniBlink is loaded and run only in a page process. The UI subclasses the
// real web control here so mouse, keyboard and IME stay on its owning thread.
extern "C" void mmbPageTrust(const void*,size_t);
extern "C" int mmbTakeTabLink(char*,size_t);
extern "C" void mmbLoadCrossSiteLink(mbWebView,const char*);
extern "C" int mmbPendingDocument();
extern "C" void mmbStopDocument(mbWebView,int,void (*)(int));
namespace renderer {
ipc::Channel* channel;
mbWebView view;
HWND control,staging;
LONG extent;
mini::Attachments downloads;

void notify(ipc::Op op,std::string_view value={},LONG argument=0) {
    if (!channel->events.push(op,value,argument)) mbExitMessageLoop();
}
void stopped(int request) {
    notify(ipc::Op::stopped,{},request);
}
int publishDocument() {
    static int previous=0;
    const int current=mmbPendingDocument();
    if (current!=previous) notify(ipc::Op::document,{},current);
    previous=current;
    return current;
}
void MB_CALL_TYPE title(mbWebView,void*,const char* value) {
    notify(ipc::Op::title,std::string_view(value ? value : "").substr(0,768));
}
void MB_CALL_TYPE changed(mbWebView,void*,const char* url,BOOL back,BOOL forward) {
    notify(ipc::Op::address,mini::address(url ? url : ""),(back ? 1 : 0)|(forward ? 2 : 0));
}
void MB_CALL_TYPE failed(mbWebView,void*,const char* url,void*) {
    int reason=mmbNavigationError();
    if (reason!=-3) notify(ipc::Op::failure,mini::address(url ? url : ""),reason);
}
void attachment(mini::Attachment file,void*) {
    if (file.error) { notify(ipc::Op::fileError,file.error); return; }
    if (file.data.size()>sizeof(channel->attachment) ||
        InterlockedCompareExchange(&channel->filePending,1,0)!=0) {
        notify(ipc::Op::fileError,"附件暂时无法接收，请稍后重试");
        return;
    }
    std::memcpy(channel->attachment,file.data.data(),file.data.size());
    notify(ipc::Op::file,file.url,static_cast<LONG>(file.data.size()));
}

void CALLBACK pump(HWND,UINT,UINT_PTR,DWORD) {
    if (ipc::read(channel->stopping)) { mbExitMessageLoop(); return; }
    if (!ipc::read(channel->attached)) return;
    if (staging) {
        if (GetParent(control)!=reinterpret_cast<HWND>(channel->container)) {
            mbExitMessageLoop();
            return;
        }
        DestroyWindow(staging);
        staging=nullptr;
        ShowWindow(control,SW_SHOWNOACTIVATE);
    }
    const LONG status=mmbStorageStatus();
    if (ipc::read(channel->storageStatus)!=status)
        InterlockedExchange(&channel->storageStatus,status);
    publishDocument();
    static int shownForm=0;
    char origin[512]{};
    const int pending=mmbPendingForm(origin,sizeof(origin));
    if (pending && pending!=shownForm) notify(ipc::Op::form,origin,pending);
    shownForm=pending;
    static int shownPicker=0;
    bool multiple=false;
    const int picker=mmbPendingFiles(origin,sizeof(origin),&multiple);
    if (picker && picker!=shownPicker) notify(multiple?ipc::Op::pickMany:ipc::Op::pick,origin,picker);
    shownPicker=picker;
    char target[8193];
    if (const int kind=mmbTakeTabLink(target,sizeof(target)))
        notify(ipc::Op::tabLink,target,kind);
    auto update=mini::sites::take();
    if (!update.empty()) notify(ipc::Op::storage,update);
    LONG size=ipc::read(channel->extent);
    if (size && size!=extent) {
        extent=size;
        MoveWindow(control,0,0,LOWORD(size),HIWORD(size),TRUE);
    }
    ipc::Packet p;
    for (DWORD i=0;i<ipc::Queue::count && channel->commands.pop(p);++i) {
        if (p.bytes>sizeof(p.data)) { mbExitMessageLoop(); return; }
        std::string value(p.data,p.bytes);
        switch (p.op) {
        case ipc::Op::stopDocument:
            if (p.argument>0 && p.argument==mmbPendingDocument())
                mmbStopDocument(view,p.argument,stopped);
            break;
        case ipc::Op::picked: {
            ipc::Picked reply{};
            if (value.size()==sizeof(reply)) std::memcpy(&reply,value.data(),sizeof(reply));
            PageHandle mapping;
            mapping.value=reinterpret_cast<HANDLE>(reply.mapping);
            const void* data=nullptr;
            if (mapping.value && reply.size && reply.size<=mini::picked::packetLimit && p.argument==picker)
                data=MapViewOfFile(mapping.value,FILE_MAP_READ,0,0,reply.size);
            if (p.argument==picker && picker) mmbAnswerFiles(picker,data,data?reply.size:0);
            if (data) UnmapViewOfFile(data);
            break;
        }
        case ipc::Op::visibility: mmbPageVisible(view,p.argument!=0); break;
        case ipc::Op::storage: mini::sites::receive(value); break;
        case ipc::Op::retryStorage: mmbRetryStorage(); break;
        case ipc::Op::form:
            if (pending && (p.argument==pending || p.argument==-pending))
                mmbAnswerForm(pending,p.argument>0);
            break;
        case ipc::Op::load:
            if (!value.empty() && value==mini::address(value)) {
                if (p.argument==2) mmbLoadCrossSiteLink(view,value.c_str());
                else mbLoadURL(view,value.c_str());
            }
            break;
        case ipc::Op::html: mbLoadHtmlWithBaseUrl(view,value.c_str(),"about:blank"); break;
        case ipc::Op::back: mbGoBack(view); break;
        case ipc::Op::forward: mbGoForward(view); break;
        case ipc::Op::reload: mbReload(view); break;
        case ipc::Op::zoom: mbSetZoomFactor(view,std::clamp<LONG>(p.argument,50,300)/100.f); break;
        case ipc::Op::focus:
            // The host can move on to the address bar while this request
            // is queued. Never take focus away from a different control.
            if (IsWindowVisible(control) && GetForegroundWindow()==window && GetFocus()==window)
                SetFocus(control);
            break;
        case ipc::Op::click:
            mbSetFocus(view);
            mbFireMouseEvent(view,MB_MSG_MOUSEMOVE,120,100,0);
            mbFireMouseEvent(view,MB_MSG_LBUTTONDOWN,120,100,MB_LBUTTON);
            mbFireMouseEvent(view,MB_MSG_LBUTTONUP,120,100,0);
            break;
        default: mbExitMessageLoop(); return;
        }
    }
}

int run(std::wstring_view arg) {
    if (arg.empty() || arg.size()>20 || arg.find_first_not_of(L"0123456789")!=arg.npos) return 20;
    HANDLE handle=reinterpret_cast<HANDLE>(_wcstoui64(arg.data(),nullptr,10));
    channel=ipc::map(handle);
    if (!channel) return 21;
    CloseHandle(handle);
    HWND container=reinterpret_cast<HWND>(channel->container);
    DWORD owner{};
    if (!GetWindowThreadProcessId(container,&owner) || owner!=channel->host ||
        owner==GetCurrentProcessId() || !(window=GetParent(container))) return 22;
    const DWORD bytes=channel->trustBytes;
    if (bytes>sizeof(channel->attachment)) return 30;
    // This buffer outlives all curl handles and is immutable during mbInit.
    const std::string trust(channel->attachment,bytes);
    if (bytes) {
        SecureZeroMemory(channel->attachment,bytes);
        mmbPageTrust(trust.data(),trust.size());
    }
    if (!checkFlagPages(false,false)) return 11;
    InterlockedExchange(&channel->startup,1);
    // Website data belongs to this user even when the executable is shared.
    auto folder=mini::fs::path(environment(L"LOCALAPPDATA"));
    if (!folder.is_absolute()) return 25;
    auto storage=folder/L"MyMiniBrowser"/L"LocalStorage";
    mmbCookieProfile(mini::sites::cookieStore(storage));
    mmbWatchStorage(mini::sites::changed);
    InterlockedExchange(&channel->startup,2);
    mbInit(nullptr);
    if (!checkFlagPages(true,false)) return 12;
    InterlockedExchange(&channel->startup,3);
    // The first document can report its viewport before a later WM_SIZE
    // reaches Blink. Start at the actual tab size, including on recovery.
    RECT client{};
    if (!GetClientRect(container,&client)) return 26;
    staging=ipc::stagingWindow(std::max(1L,client.right),std::max(1L,client.bottom));
    if (!staging) return 29;
    view=mbCreateWebWindow(MB_WINDOW_TYPE_CONTROL,staging,0,0,
                           std::max(1L,client.right),std::max(1L,client.bottom));
    if (!view) return 23;
    if (!(control=mbGetHostHWND(view))) return 27;
    // Only the page control routes shortcuts through the renderer's channel.
    if (!SetWindowSubclass(control,edit,1,1)) return 28;
    InterlockedExchange(&channel->startup,4);
    mbSetLocalStorageFullPath(view,storage.c_str());
    mbOnTitleChanged(view,title,nullptr);
    mbOnURLChanged(view,changed,nullptr);
    mbOnLoadUrlFail(view,failed,nullptr);
    downloads.listen(view,attachment);
    channel->control=reinterpret_cast<UINT_PTR>(control);
    auto timer=SetTimer(nullptr,0,16,pump);
    if (!timer) return 24;
    InterlockedExchange(&channel->startup,5);
    notify(ipc::Op::ready);
    mbRunMessageLoop();
    KillTimer(nullptr,timer);
    RemoveWindowSubclass(control,edit,1);
    mbDestroyWebView(view);
    if (staging) DestroyWindow(staging);
    mbUninit();
    UnmapViewOfFile(channel);
    return 0;
}
}
