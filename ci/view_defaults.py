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
