"""Apply the same least-privilege view defaults on every target."""


def restrict_defaults(root):
    path = root / "content/browser/MbWebview.cpp"
    data = path.read_bytes()
    for setting in (
        b"allow_universal_access_from_file_urls = true",
        b"allow_file_access_from_file_urls = true",
        b"SetAllowScriptsToCloseWindows(true)",
        b"SetJavaScriptCanAccessClipboard(true)",
        b"SetDOMPasteAllowed(true)",
    ):
        if data.count(setting) != 1:
            raise ValueError("Review upstream preference: " + setting.decode())
        data = data.replace(setting, setting.replace(b"true", b"false"))
    path.write_bytes(data)


def remove_debug_bridge(root):
    path = root / "content/common/BindJsQuery.cpp"
    src = path.read_bytes().replace(b"\r\n", b"\n")
    start = src.index(b"static void mbConsoleLog(")
    src = src[:start] + src[src.index(b"void BindJsQuery::jsCallback2(", start):]
    src = src.replace(b"    if (!g_isElectronMode)\n        bindGlobalFunction(context, \"mbConsoleLog\", mbConsoleLog);", b"")
    src = src.replace(b'    bindGlobalFunction(context, "mbConsoleLog", mbConsoleLog);', b"")
    if b"mbConsoleLog" in src or b"__writre__" in src:
        raise RuntimeError("Review debug JS bridge")
    path.write_bytes(src)
