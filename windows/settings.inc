// Included in the window's private namespace so all UI access stays on the owner thread.
mini::Settings settings;
mini::fs::path config;
constexpr UINT syncDone = WM_APP + 3;
std::thread transfer;
std::string transferError;
bool downloading;
enum Action : UINT { saveHome = 200, resetHome, bookmark, zoomIn, zoomOut, zoomReset,
                     importFile, exportFile, pull, push, clearBookmarks, clearRecent,
                     manageSites = 250, retryStorage, firstLink = 1000, firstRecent = 2000 };
#include "site_files.inc"

std::wstring environment(const wchar_t* name) {
    DWORD size = GetEnvironmentVariableW(name, nullptr, 0);
    if (!size) return {};
    std::wstring value(size, 0);
    DWORD count = GetEnvironmentVariableW(name, value.data(), size);
    if (count >= size) throw std::runtime_error("Environment variable changed");
    value.resize(count);
    return value;
}

std::string utf8Text(const std::wstring& text) {
    if (text.empty()) return {};
    int count = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (!count) throw std::runtime_error("Invalid Unicode");
    std::string out(count, 0);
    WideCharToMultiByte(CP_UTF8, 0, text.c_str(), -1, out.data(), count, nullptr, nullptr);
    out.pop_back();
    return out;
}

void report(const char* reason) {
    MessageBoxW(window, wide(reason).c_str(), L"My Mini Browser", MB_OK | MB_ICONWARNING);
}
bool confirm(const wchar_t* message) {
    return MessageBoxW(window,message,L"My Mini Browser",MB_YESNO|MB_DEFBUTTON2|MB_ICONQUESTION)==IDYES;
}

mini::fs::path choose(bool save,bool download=false) {
    std::wstring name(32768, 0);
    if (save) wcscpy_s(name.data(), name.size(), download ? L"download.bin" : L"my-mini-browser.mmb");
    OPENFILENAMEW file{sizeof(file)};
    file.hwndOwner=window;
    file.lpstrFilter=download ? L"所有文件\0*.*\0" : L"My Mini Browser (*.mmb)\0*.mmb\0所有文件\0*.*\0";
    file.lpstrDefExt=download ? L"bin" : L"mmb";
    if (download) file.lpstrTitle=L"保存附件，请使用新文件名";
    file.lpstrFile=name.data();
    file.nMaxFile=static_cast<DWORD>(name.size());
    file.Flags=OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|OFN_EXPLORER|
        (download ? 0 : save ? OFN_OVERWRITEPROMPT : OFN_FILEMUSTEXIST);
    if (save ? GetSaveFileNameW(&file) : GetOpenFileNameW(&file)) return name.c_str();
    if (CommDlgExtendedError()) throw std::runtime_error("Cannot open file chooser");
    return {};
}

void startTransfer(bool download) {
    auto server = mini::DavEndpoint{
        utf8Text(environment(L"MMB_DAV_URL")), utf8Text(environment(L"MMB_DAV_USER")),
        utf8Text(environment(L"MMB_DAV_PASSWORD")), utf8Text(environment(L"MMB_CA_FILE"))};
    if (server.url.empty()) {
        report("Set MMB_DAV_URL to an HTTPS file URL. Set MMB_DAV_USER and MMB_DAV_PASSWORD for Basic authentication.");
        return;
    }
    if (download && !confirm(L"下载会替换本地配置。已导出需要保留的修改并继续吗？")) return;
    downloading=download;
    transferError.clear();
    transfer=std::thread([server=std::move(server),download] {
        try {
            if (download) mini::pull_profile(config,server);
            else mini::push_profile(config,server);
        } catch (const std::exception& e) { transferError=e.what(); }
        PostMessageW(window,syncDone,0,0);
    });
    EnableWindow(buttons[5],FALSE);
}

void applySettings() {
    settings=mini::load_profile(config);
    zoomPage(settings.zoom);
}

void action(UINT id) {
    if (!id || transfer.joinable()) return;
    if (id>=firstLink && id-firstLink<settings.favorites.size()) {
        visit(settings.favorites[id-firstLink]);
        return;
    }
    auto updated=settings;
    switch (id) {
    case manageSites: SiteDialog{}.show(); return;
    case bookmark: case saveHome: {
        if (selected->nav.loading || !selected->nav.error.empty()) throw std::runtime_error("Open an HTTP or HTTPS page first");
        auto url=mini::address(selected->nav.current);
        if (url.empty()) throw std::runtime_error("Open an HTTP or HTTPS page first");
        if (id==bookmark) updated.add(url);
        else updated.home=url;
        break;
    }
    case resetHome: updated.home.clear(); break;
    case clearRecent: selected->nav.recent.clear(); return;
    case clearBookmarks:
        if (!confirm(L"清空所有书签吗？")) return;
        updated.favorites.clear(); break;
    case zoomIn: updated.zoom=std::min(300,settings.zoom+10); break;
    case zoomOut: updated.zoom=std::max(50,settings.zoom-10); break;
    case zoomReset: updated.zoom=100; break;
    case importFile: {
        auto path=choose(false);
        if (path.empty()) return;
        updated=mini::Settings::decode(mini::read_file(path));
        if (!confirm(L"使用导入的主页、缩放和书签替换本地配置吗？")) return;
        break;
    }
    case exportFile: {
        auto path=choose(true);
        if (!path.empty()) mini::replace_file(path,settings.encode());
        return;
    }
    case pull: case push: startTransfer(id==pull); return;
    default: return;
    }
    mini::replace_file(config,updated.encode());
    settings=std::move(updated);
    zoomPage(settings.zoom);
}

void showMenu() {
    HMENU menu=CreatePopupMenu(), links=CreatePopupMenu();
    const DWORD retryOwner=selected->canRetryStorage() ? GetProcessId(selected->worker.process) : 0;
    if (retryOwner) AppendMenuW(menu,MF_STRING,retryStorage,L"重试保存网站数据");
    AppendMenuW(menu,MF_STRING,bookmark,L"添加当前页到书签");
    for (UINT i=0; i<settings.favorites.size(); ++i) {
        auto label=wide(settings.favorites[i].c_str()).substr(0,72);
        for (std::size_t j=0; (j=label.find(L'&',j))!=label.npos; j+=2) label.insert(j,1,L'&');
        AppendMenuW(links,MF_STRING,firstLink+i,label.c_str());
    }
    AppendMenuW(links,MF_SEPARATOR,0,nullptr);
    AppendMenuW(links,MF_STRING,clearBookmarks,L"清空书签…");
    AppendMenuW(menu,MF_POPUP|(settings.favorites.empty()?MF_GRAYED:0),reinterpret_cast<UINT_PTR>(links),L"我的书签");
    const auto recent=selected->nav.recent;
    HMENU history=CreatePopupMenu();
    for (UINT i=0;i<recent.size();++i) {
        auto label=wide(recent[i].c_str()).substr(0,80);
        for (std::size_t j=0;(j=label.find(L'&',j))!=label.npos;j+=2) label.insert(j,1,L'&');
        AppendMenuW(history,MF_STRING,firstRecent+i,label.c_str());
    }
    AppendMenuW(history,MF_SEPARATOR,0,nullptr);
    AppendMenuW(history,MF_STRING,clearRecent,L"清空列表");
    AppendMenuW(menu,MF_POPUP|(recent.empty()?MF_GRAYED:0),reinterpret_cast<UINT_PTR>(history),L"最近访问 · 仅本次会话");
    AppendMenuW(menu,MF_STRING,manageSites,L"网站数据…");
    AppendMenuW(menu,MF_STRING,saveHome,L"将当前页设为主页");
    AppendMenuW(menu,MF_STRING,resetHome,L"恢复内置主页");
    AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
    AppendMenuW(menu,MF_STRING,zoomIn,L"放大");
    AppendMenuW(menu,MF_STRING,zoomReset,(L"重置缩放  ·  "+std::to_wstring(settings.zoom)+L"%").c_str());
    AppendMenuW(menu,MF_STRING,zoomOut,L"缩小");
    AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
    AppendMenuW(menu,MF_STRING,importFile,L"导入配置…");
    AppendMenuW(menu,MF_STRING,exportFile,L"导出配置…");
    AppendMenuW(menu,MF_STRING,pull,L"从 WebDAV 下载…");
    AppendMenuW(menu,MF_STRING,push,L"上传到 WebDAV");
    RECT rect{};
    GetWindowRect(buttons[5],&rect);
    UINT id=TrackPopupMenu(menu,TPM_RETURNCMD|TPM_RIGHTALIGN|TPM_RIGHTBUTTON,rect.right,rect.bottom,0,window,nullptr);
    DestroyMenu(menu);
    if (id==retryStorage) {
        // A modal menu runs a nested message loop. Never retry another tab
        // or stop a renderer with unsaved data when its command queue is full.
        if (!selected || !selected->canRetryStorage() || GetProcessId(selected->worker.process)!=retryOwner ||
            !selected->worker.link->commands.push(ipc::Op::retryStorage))
            MessageBeep(MB_ICONWARNING);
    }
    else if (id>=firstRecent && id-firstRecent<recent.size()) visit(recent[id-firstRecent]);
    else if (id==manageSites) PostMessageW(window,WM_COMMAND,manageSites,0);
    else action(id);
}
