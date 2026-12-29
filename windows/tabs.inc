// UI thread only. The selected child owns input. Hidden children retain their
// documents and can continue receiving title and navigation notifications.
void selectTab(int index) {
    if (index<0 || size_t(index)>=tabs.size()) return;
    auto* next=tabs[index].get();
    if (selected && selected!=next) {
        mbKillFocus(selected->id);
        ShowWindow(selected->child,SW_HIDE);
    }
    selected=next;
    view=next->id;
    page=next->child;
    TabCtrl_SetCurSel(tabBar,index);
    EnableWindow(closeButton,tabs.size()>1);
    EnableWindow(addButton,tabs.size()<8);
    SetWindowTextW(field,wide(next->nav.display().c_str()).c_str());
    mbSetZoomFactor(view,settings.zoom/100.f);
    layout();
    reflectNavigation();
    if (!next->nav.loading && next->nav.error.empty()) SetFocus(page);
}

bool createTab() {
    if (tabs.size()>=8) return false;
    auto tab=std::make_unique<DesktopTab>();
    auto id=mbCreateWebWindow(MB_WINDOW_TYPE_CONTROL,window,0,px(90),900,650);
    if (!id) return false;
    tab->id=id;
    tab->child=mbGetHostHWND(id);
    if (!tab->child || !SetWindowSubclass(tab->child,edit,1,0)) {
        mbDestroyWebView(id);
        return false;
    }
    int index=int(tabs.size());
    TCITEMW item{};
    wchar_t name[]=L"新标签页";
    item.mask=TCIF_TEXT;
    item.pszText=name;
    if (TabCtrl_InsertItem(tabBar,index,&item)<0) {
        RemoveWindowSubclass(tab->child,edit,1);
        mbDestroyWebView(id);
        return false;
    }
    tabs.push_back(std::move(tab));
    mbOnTitleChanged(id,title,nullptr);
    mbOnURLChanged(id,changed,nullptr);
    mbOnLoadUrlFail(id,failed,nullptr);
    downloads.listen(id,attachment);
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
    RemoveWindowSubclass(closing->child,edit,1);
    TabCtrl_DeleteItem(tabBar,index);
    selectTab(std::min(index,int(tabs.size())-1));
    mbDestroyWebView(closing->id);
}
