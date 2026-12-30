// Modal owner for the native list. The normal host message loop continues
// polling page events while the list and its confirmation are open.
struct SiteDialog {
    static constexpr int rows=301, clear=302, caption=303, cookies=304, switchList=305;
    bool showCookies=false;
    std::vector<std::string> origins;
    mini::fs::path directory=config.parent_path()/L"LocalStorage";

    static HWND control(HWND dialog,const wchar_t* kind,const wchar_t* label,DWORD style,
                        int id,int x,int y,int w,int h) {
        auto child=CreateWindowExW(0,kind,label,WS_CHILD|WS_VISIBLE|style,x,y,w,h,dialog,
            reinterpret_cast<HMENU>(INT_PTR(id)),GetModuleHandleW(nullptr),nullptr);
        if (!child) throw std::runtime_error("Could not create website data controls");
        SendMessageW(child,WM_SETFONT,reinterpret_cast<WPARAM>(font),TRUE);
        return child;
    }
    void populate(HWND dialog) {
        HWND list=GetDlgItem(dialog,rows);
        SendMessageW(list,LB_RESETCONTENT,0,0);
        LONG widest=0;
        origins.clear();
        auto data=showCookies?mini::sites::cookieScopes(directory):mini::sites::list(directory);
        for (const auto& [origin,amount]:data) {
            auto label=wide(origin.c_str())+L"  ·  "+std::to_wstring(amount);
            if (showCookies) label+=origin.starts_with('.')?L" 条（含子域）":L" 条（仅此主机）";
            else label+=L" 字节";
            auto index=SendMessageW(list,LB_ADDSTRING,0,reinterpret_cast<LPARAM>(label.c_str()));
            if (index!=static_cast<LRESULT>(origins.size())) throw std::runtime_error("Could not display website data");
            origins.push_back(origin);
            HDC dc=GetDC(list);
            auto old=SelectObject(dc,font);
            SIZE bounds{};
            if (GetTextExtentPoint32W(dc,label.c_str(),int(label.size()),&bounds))
                widest=std::max(widest,bounds.cx);
            SelectObject(dc,old);
            ReleaseDC(list,dc);
        }
        SendMessageW(list,LB_SETHORIZONTALEXTENT,widest+px(10),0);
        SetDlgItemTextW(dialog,switchList,showCookies?L"查看本地存储":L"查看持久 Cookie");
        auto captionText=showCookies?
            (origins.empty()?L"暂无持久 Cookie":L"选择要清除的 Cookie 范围。"):
            (origins.empty()?L"暂无网站本地存储数据":L"选择要清除本地存储的网站。");
        SetDlgItemTextW(dialog,caption,captionText);
        EnableWindow(GetDlgItem(dialog,clear),!origins.empty());
        if (!origins.empty()) SendMessageW(list,LB_SETCURSEL,0,0);
        SetWindowTextW(dialog,showCookies?L"网站数据 · 持久 Cookie":L"网站数据 · 本机存储");
    }
    void removeSelected(HWND dialog) {
        auto i=SendDlgItemMessageW(dialog,rows,LB_GETCURSEL,0,0);
        if (i<0 || size_t(i)>=origins.size()) return;
        auto origin=origins[i];
        if (showCookies) {
            auto prompt=wide(origin.c_str())+(origin.starts_with('.')?L"（含子域）":L"（仅此主机）");
            prompt+=L"\n\n将清除该范围所有路径的持久 Cookie，可能需要重新登录。\n"
                    L"其他范围、会话 Cookie 和本地存储会保留。打开的页面可以再次保存数据。";
            if (MessageBoxW(dialog,prompt.c_str(),L"清除所选范围的持久 Cookie？",
                            MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)!=IDYES) return;
            mini::sites::eraseCookieScope(directory,origin);
            populate(dialog);
            return;
        }
        auto prompt=wide(origin.c_str())+
            L"\n\n此来源各分区的 localStorage（包括已保存的草稿）将被删除。\n"
            L"书签和当前会话不受影响。打开的页面可以再次保存数据。";
        if (MessageBoxW(dialog,prompt.c_str(),L"清除此网站的本地存储？",
                        MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)!=IDYES) return;
        mini::sites::erase(directory,origin);
        auto signal="-"+origin+"/";
        for (auto& tab:tabs)
            if (mini::sites::matches(signal,tab->nav.current))
                tab->worker.send(ipc::Op::storage,signal);
        populate(dialog);
    }
    static INT_PTR CALLBACK handle(HWND dialog,UINT msg,WPARAM w,LPARAM data) try {
        if (msg==WM_INITDIALOG) {
            SetWindowLongPtrW(dialog,DWLP_USER,data);
            RECT bounds{};
            GetClientRect(dialog,&bounds);
            const int gap=px(14),width=bounds.right-2*gap,bottom=bounds.bottom-gap-px(34);
            control(dialog,L"STATIC",L"",SS_CENTERIMAGE,caption,gap,gap,width-px(180),px(34));
            control(dialog,L"BUTTON",L"",WS_TABSTOP,switchList,bounds.right-gap-px(168),gap,px(168),px(34));
            control(dialog,L"LISTBOX",L"",WS_BORDER|WS_TABSTOP|WS_VSCROLL|WS_HSCROLL|
                LBS_NOINTEGRALHEIGHT|LBS_NOTIFY,rows,gap,gap+px(44),width,bottom-px(44)-2*gap);
            control(dialog,L"BUTTON",L"清除所选…",WS_TABSTOP,clear,gap,bottom,px(128),px(34));
            control(dialog,L"BUTTON",L"清除全部持久 Cookie…",WS_TABSTOP,cookies,gap+px(138),bottom,px(200),px(34));
            control(dialog,L"BUTTON",L"关闭",WS_TABSTOP|BS_DEFPUSHBUTTON,IDCANCEL,
                    bounds.right-gap-px(88),bottom,px(88),px(34));
            reinterpret_cast<SiteDialog*>(data)->populate(dialog);
            SetFocus(GetDlgItem(dialog,IDCANCEL));
            return FALSE;
        }
        if (msg==WM_CLOSE || (msg==WM_COMMAND && LOWORD(w)==IDCANCEL)) {
            EndDialog(dialog,0);
            return TRUE;
        }
        if (msg==WM_COMMAND && LOWORD(w)==switchList) {
            auto* owner=reinterpret_cast<SiteDialog*>(GetWindowLongPtrW(dialog,DWLP_USER));
            owner->showCookies=!owner->showCookies;
            owner->populate(dialog);
            return TRUE;
        }
        if (msg==WM_COMMAND && LOWORD(w)==cookies) {
            auto* owner=reinterpret_cast<SiteDialog*>(GetWindowLongPtrW(dialog,DWLP_USER));
            if (MessageBoxW(dialog,L"这会清除当前配置中所有网站的持久 Cookie，可能需要重新登录。\n"
                            L"保留页面内的会话 Cookie、localStorage 和书签。打开的页面可以再次保存数据。",
                            L"清除所有网站的持久 Cookie？",MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)==IDYES) {
                mini::sites::erasePersistentCookies(owner->directory);
                if (owner->showCookies) owner->populate(dialog);
                else SetDlgItemTextW(dialog,caption,L"已清除所有网站的持久 Cookie。");
            }
            return TRUE;
        }
        if (msg==WM_COMMAND && LOWORD(w)==clear) {
            auto* owner=reinterpret_cast<SiteDialog*>(GetWindowLongPtrW(dialog,DWLP_USER));
            owner->removeSelected(dialog);
            return TRUE;
        }
        return FALSE;
    } catch (const std::exception&) {
        MessageBoxW(dialog,L"网站数据可能正在使用或已变更，请重新查看。",L"网站数据",MB_OK|MB_ICONWARNING);
        EndDialog(dialog,0);
        return TRUE;
    }
    void show() {
        struct alignas(DWORD) Blank { DLGTEMPLATE frame; WORD menu,kind,title; } layout{};
        layout.frame.style=WS_POPUP|WS_CAPTION|WS_SYSMENU|DS_MODALFRAME|DS_CENTER;
        layout.frame.cx=340;
        layout.frame.cy=176;
        if (DialogBoxIndirectParamW(GetModuleHandleW(nullptr),&layout.frame,window,handle,
                                    reinterpret_cast<LPARAM>(this))==-1)
            throw std::runtime_error("Could not open website data");
    }
};
