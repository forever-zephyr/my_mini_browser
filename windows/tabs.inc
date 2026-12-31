// The host owns one container per tab. Only the renderer touches its nested
// web control. Keep dispatching window messages while closing children exit.
void selectTab(int index) {
    if (index<0 || size_t(index)>=tabs.size()) return;
    auto* next=tabs[index].get();
    editingAddress=false;
    if (GetForegroundWindow()==window) SetFocus(window);
    if (selected && selected!=next) {
        cancelUpload(selected);
        selected->worker.visible(false);
        ShowWindow(selected->child,SW_HIDE);
    }
    selected=next;
    next->worker.visible(!IsIconic(window));
    page=next->child;
    TabCtrl_SetCurSel(tabBar,index);
    EnableWindow(closeButton,tabs.size()>1);
    EnableWindow(addButton,tabs.size()<8);
    SetWindowTextW(field,wide(next->nav.display().c_str()).c_str());
    zoomPage(settings.zoom);
    layout();
    reflectNavigation();
    if (!next->nav.loading && next->nav.error.empty()) next->worker.send(ipc::Op::focus);
}

bool createTab() {
    if (tabs.size()>=8) return false;
    auto tab=std::make_unique<DesktopTab>();
    RECT client{};
    if (!GetClientRect(window,&client)) return false;
    tab->child=CreateWindowW(L"STATIC",L"",WS_CHILD|WS_CLIPCHILDREN|WS_CLIPSIBLINGS,
        0,px(90),std::max(1L,client.right),std::max(1L,client.bottom-px(90)),
        window,nullptr,GetModuleHandleW(nullptr),nullptr);
    if (!tab->child) return false;
    int index=int(tabs.size());
    TCITEMW item{};
    wchar_t name[]=L"新标签页";
    item.mask=TCIF_TEXT;
    item.pszText=name;
    if (TabCtrl_InsertItem(tabBar,index,&item)<0) {
        DestroyWindow(tab->child);
        return false;
    }
    if (!tab->worker.start(tab->child)) {
        TabCtrl_DeleteItem(tabBar,index);
        DestroyWindow(tab->child);
        return false;
    }
    tabs.push_back(std::move(tab));
    selectTab(index);
    return true;
}

// A native dialog pumps messages. Keep polling page state, and discard the
// decision if the target processes, addresses or unsaved tabs have changed.
bool allowLeave(const wchar_t* action,bool exitAll) {
    if (!exitAll && !selected) return false;
    struct Target {
        HWND child;
        DWORD process;
        std::uint64_t navigationRevision;
        std::string url,requested;
        bool unsaved;
        bool operator==(const Target&) const = default;
    };
    auto snapshot=[exitAll] {
        std::vector<Target> targets;
        for (const auto& tab:tabs) if (exitAll || tab.get()==selected) {
            auto process=tab->worker.process;
            targets.push_back({tab->child,process?GetProcessId(process):0,tab->navigationRevision,tab->nav.current,
                               tab->nav.requested,tab->canRetryStorage()});
        }
        return targets;
    };
    const auto before=snapshot();
    size_t count=0;
    for (const auto& item:before) if (item.unsaved) ++count;
    if (!count) return true;
    const auto title=std::to_wstring(count)+L" 个标签页有未保存的网站数据";
    const auto instruction=exitAll ? std::wstring(L"退出浏览器可能会丢失草稿") :
        std::wstring(action)+L"可能会丢失当前页的草稿";
    const auto proceed=std::wstring(L"仍然")+action;
    constexpr int retryId=101, discardId=102;
    const TASKDIALOG_BUTTON choices[]={{IDCANCEL,L"取消"},{retryId,L"重试保存"},
                                      {discardId,proceed.c_str()}};
    TASKDIALOGCONFIG dialog{};
    dialog.cbSize=sizeof(dialog);
    dialog.hwndParent=window;
    dialog.dwFlags=TDF_ALLOW_DIALOG_CANCELLATION;
    dialog.pszWindowTitle=title.c_str();
    dialog.pszMainIcon=TD_WARNING_ICON;
    dialog.pszMainInstruction=instruction.c_str();
    dialog.pszContent=L"重试保存会保留页面。请等未保存提示消失后，再执行刚才的操作。";
    dialog.cButtons=3;
    dialog.pButtons=choices;
    dialog.nDefaultButton=IDCANCEL;
    int choice=IDCANCEL;
    confirmingLeave=true;
    HRESULT result=TaskDialogIndirect(&dialog,&choice,nullptr,nullptr);
    confirmingLeave=false;
    if (FAILED(result) || choice==IDCANCEL) return false;
    if (before!=snapshot()) { MessageBeep(MB_ICONWARNING); return false; }
    if (choice==discardId) return true;
    if (choice==retryId) {
        // PageProcess::send stops the process on overflow. A failed retry
        // request must keep the document alive instead.
        for (auto& tab:tabs)
            if ((exitAll || tab.get()==selected) && tab->canRetryStorage() &&
                    !tab->worker.link->commands.push(ipc::Op::retryStorage))
                MessageBeep(MB_ICONWARNING);
    }
    return false;
}

void closeCurrentTab() {
    if (tabs.size()<=1 || !allowLeave(L"关闭")) return;
    int index=TabCtrl_GetCurSel(tabBar);
    if (index<0 || size_t(index)>=tabs.size() || tabs[index].get()!=selected) return;
    cancelUpload(selected);
    auto closing=std::move(tabs[index]);
    tabs.erase(tabs.begin()+index);
    selected=nullptr;
    ShowWindow(closing->child,SW_HIDE);
    closing->worker.stop();
    retiring.push_back(std::move(closing));
    TabCtrl_DeleteItem(tabBar,index);
    selectTab(std::min(index,int(tabs.size())-1));
}

void pageExited(DesktopTab* tab) {
    cancelUpload(tab);
    tab->document=tab->stopping=0;
    tab->storageTopics.clear();
    tab->pendingStorage.clear();
    tab->checkRemoved=tab->rescanStorage=false;
    DWORD status=0;
    GetExitCodeProcess(tab->worker.process,&status);
    if (checking) std::fprintf(stderr,"Renderer %lu exited: %#lx, startup %ld\n",
        GetProcessId(tab->worker.process),status,ipc::read(tab->worker.link->startup));
    if (tab->worker.reopen(tab->child,settings.zoom)) {
        if (tab==selected) {
            layout();
            if (!editingAddress && GetForegroundWindow()==window && GetFocus()==window)
                tab->worker.send(ipc::Op::focus);
        }
        return;
    }
    tab->worker.release();
    auto& nav=tab->nav;
    if (nav.requested.empty()) nav.requested=nav.current;
    nav.current.clear();
    nav.back=nav.forward=nav.loading=false;
    nav.error="页面进程已退出，请重新访问。未保存的页面内容已丢失。";
    tab->caption.clear();
    labelTab(tab);
    if (tab==selected) reflectNavigation();
    if (checking) PostMessageW(window,WM_CLOSE,0,0);
}

void confirmForm(DesktopTab* tab,LONG number,const std::string& origin) {
    if (number<=0) return;
    auto* link=tab->worker.link;
    if (tab!=selected || confirmingLeave || !IsWindowEnabled(window) || IsIconic(window) ||
        tab->nav.loading || !tab->nav.error.empty() || origin.empty() || origin.size()>=512 ||
        mini::address(origin)!=origin || origin.find_first_of("/?#",origin.find("://")+3)!=origin.npos) {
        link->commands.push(ipc::Op::form,{},-number);
        return;
    }
    const auto revision=tab->navigationRevision;
    const auto unsaved=tab->canRetryStorage();
    const DWORD process=GetProcessId(tab->worker.process);
    const auto description=wide(origin.c_str())+
        L"\n再次发送表单可能会重复下单或重复发布。取消会保留当前页面。";
    constexpr int submit=101;
    const TASKDIALOG_BUTTON buttons[]={{IDCANCEL,L"取消"},{submit,L"重新提交"}};
    TASKDIALOGCONFIG dialog{};
    dialog.cbSize=sizeof(dialog);
    dialog.hwndParent=window;
    dialog.dwFlags=TDF_ALLOW_DIALOG_CANCELLATION;
    dialog.pszWindowTitle=L"重新提交表单？";
    dialog.pszMainIcon=TD_WARNING_ICON;
    dialog.pszMainInstruction=L"要再次向这个网站发送表单吗？";
    dialog.pszContent=description.c_str();
    dialog.cButtons=2;
    dialog.pButtons=buttons;
    dialog.nDefaultButton=IDCANCEL;
    int choice=IDCANCEL;
    confirmingLeave=true;
    const auto result=TaskDialogIndirect(&dialog,&choice,nullptr,nullptr);
    confirmingLeave=false;
    if (selected!=tab || !tab->worker.process || GetProcessId(tab->worker.process)!=process ||
        tab->worker.link!=link) return;
    const bool accept=SUCCEEDED(result) && choice==submit && revision==tab->navigationRevision &&
        !tab->nav.loading && tab->nav.error.empty() && unsaved==tab->canRetryStorage();
    if (!link->commands.push(ipc::Op::form,{},accept?number:-number)) MessageBeep(MB_ICONWARNING);
}

void pollPages() {
    std::erase_if(retiring,[](const auto& tab) {
        if (!tab->worker.exited()) return false;
        DestroyWindow(tab->child);
        return true;
    });
    if (quitting) {
        if (retiring.empty()) PostQuitMessage(0);
        return;
    }
    for (auto& entry:tabs) {
        auto* tab=entry.get();
        auto& worker=tab->worker;
        if (!worker.process) continue;
        if (worker.exited()) { pageExited(tab); continue; }
        auto* link=worker.link;
        const LONG status=ipc::read(link->storageStatus);
        if (status!=tab->storageStatus) {
            tab->storageStatus=status;
            labelTab(tab);
            if (tab==selected) refreshCaption();
        }
        ipc::Packet p;
        for (DWORD i=0;i<ipc::Queue::count && link->events.pop(p);++i) {
            if (p.bytes>sizeof(p.data)) { worker.stop(); break; }
            std::string data(p.data,p.bytes);
            switch (p.op) {
            case ipc::Op::ready: {
                if (!ipc::attach(*link,tab->child,worker.process,L"_WebWindow_")) {
                    if (checking) std::fprintf(stderr,"Cannot attach renderer control: %lu\n",GetLastError());
                    worker.stop();
                    break;
                }
                worker.mounted();
                if (checking) std::fprintf(stderr,"Renderer %lu owns the web control\n",GetProcessId(worker.process));
                break;
            }
            case ipc::Op::tabLink:
                if (tab!=selected || !worker.ready || confirmingLeave || editingAddress ||
                    !IsWindowEnabled(window) || IsIconic(window) || GetForegroundWindow()!=window ||
                    tab->nav.loading || !tab->nav.error.empty() || tab->nav.current.empty() ||
                    (p.argument!=1 && p.argument!=2) || data.empty() || data!=mini::address(data)) break;
                if (tabs.size()>=8) report("最多同时打开 8 个标签页");
                else if (createTab()) visit(std::move(data),L"访问",p.argument);
                else report("无法新建标签页");
                return; // createTab can invalidate the tabs iterator.
            case ipc::Op::document:
                if (p.argument<0) break;
                tab->document=p.argument;
                if (p.argument && tab->stopping!=p.argument) tab->stopping=0;
                if (tab==selected) reflectDocument();
                break;
            case ipc::Op::stopDocument:
                if (tab==selected && GetForegroundWindow()==window && IsWindowEnabled(window) &&
                    GetFocus()==GetWindow(tab->child,GW_CHILD))
                    requestStop(p.argument);
                break;
            case ipc::Op::stopped:
                // A newer address, committed document or replacement renderer
                // invalidates the acknowledgement for the previous operation.
                if (p.argument<=0 || tab->stopping!=p.argument) break;
                tab->document=tab->stopping=0;
                if (tab->nav.loading) tab->nav.dismiss();
                if (tab==selected) {
                    reflectNavigation();
                    if (!editingAddress && GetFocus()==window) worker.send(ipc::Op::focus);
                }
                break;
            case ipc::Op::addressKey: case ipc::Op::newTabKey:
            case ipc::Op::closeTabKey: case ipc::Op::nextTabKey:
                if (tab==selected && worker.ready && GetForegroundWindow()==window &&
                        GetFocus()==GetWindow(tab->child,GW_CHILD)) {
                    if (p.op==ipc::Op::addressKey) PostMessageW(window,focusAddress,0,0);
                    else PostMessageW(window,WM_COMMAND,p.op==ipc::Op::newTabKey?addTab:
                        p.op==ipc::Op::closeTabKey?closeTab:cycleTab,0);
                }
                break;
            case ipc::Op::title:
                if (!data.empty()) worker.cancelOpening();
                title(tab,data.c_str());
                break;
            case ipc::Op::address:
                if (!data.empty()) worker.cancelOpening();
                changed(tab,data.c_str(),p.argument&1,p.argument&2);
                break;
            case ipc::Op::failure:
                worker.cancelOpening();
                failed(tab,data.c_str(),p.argument);
                break;
            case ipc::Op::storage:
                localStorageChanged(data,tab);
                break;
            case ipc::Op::form:
                confirmForm(tab,p.argument,data);
                return; // The modal dialog dispatches host timers.
            case ipc::Op::pick:
            case ipc::Op::pickMany:
                pickFiles(tab,p.argument,data,p.op==ipc::Op::pickMany);
                return;
            case ipc::Op::fileError:
            case ipc::Op::file: {
                mini::Attachment file;
                if (p.op==ipc::Op::fileError) file.error=data.c_str();
                else {
                    file.url=mini::address(data);
                    if (file.url.empty() || p.argument<0 || size_t(p.argument)>sizeof(link->attachment) ||
                        ipc::read(link->filePending)!=1) { worker.stop(); return; }
                    file.data.assign(link->attachment,size_t(p.argument));
                    InterlockedExchange(&link->filePending,0);
                }
                // The file picker runs a nested message loop. Do not touch
                // the tab, queue or iterators after opening a dialog.
                attachment(tab,std::move(file));
                return;
            }
            default: worker.stop(); return;
            }
        }
        worker.checkOpening();
    }
}
