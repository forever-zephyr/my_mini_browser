// The host owns one container per tab. Only the renderer touches its nested
// web control. Keep dispatching window messages while closing children exit.
void selectTab(int index) {
    if (index<0 || size_t(index)>=tabs.size()) return;
    auto* next=tabs[index].get();
    editingAddress=false;
    if (GetForegroundWindow()==window) SetFocus(window);
    if (selected && selected!=next) {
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

void closeCurrentTab() {
    if (tabs.size()<=1) return;
    int index=TabCtrl_GetCurSel(tabBar);
    if (index<0 || size_t(index)>=tabs.size() || tabs[index].get()!=selected) return;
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
    tab->storageTopics.clear();
    tab->pendingStorage.clear();
    tab->checkRemoved=false;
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
