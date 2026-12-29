"""Adapt a clean pinned checkout in Actions. Never modify local ref/ trees."""
from pathlib import Path
import difflib
import re

root = Path("upstream")
patch = []

def change(name, *steps):
    path = root / name
    # Latin-1 maps bytes one-to-one for ASCII-only edits in mixed GBK and UTF-8 files.
    original = path.read_text(encoding="latin-1")
    text = original
    for pattern, replacement, count in steps:
        text, actual = re.subn(pattern, replacement, text, flags=re.MULTILINE)
        if actual != count:
            raise RuntimeError(f"{name}: expected {count} matches for {pattern}, got {actual}")
    patch.extend(difflib.unified_diff(original.splitlines(True), text.splitlines(True), "a/" + name, "b/" + name))
    path.write_text(text, encoding="latin-1", newline="\n")

change("base/WindowsVersion.cpp", (r'^.*#pragma comment\(lib, "../../3rdlib/libcurl_a.lib"\)\n', '', 2))
change("orig_chrome/content/OrigChromeMgr.cpp",
       (r'^#ifdef _WIN32\n#ifdef _WIN64\n#pragma comment\(lib, "../../3rdlib/ffmpeg_x64.dll.lib"\)[\s\S]*?^#endif // _WIN32\n', '', 1),
       (r'^    m_hFfmpeg = nullptr;\n', '', 1),
       (r'^    std::vector<WCHAR> fullpath;[\s\S]*?^    if \(!m_hFfmpeg\)\n        return;\n', '', 1),
       (r'^    if \(!m_inst->m_hFfmpeg\)\n        return nullptr;\n', '', 2))
change("orig_chrome/content/OrigChromeMgr.h", (r'^    void\* m_hFfmpeg;\n', '', 1))
change("build/miniblink/miniblink.vcxproj",
       (r'InjectTool\.lib;', '', 1),
       (r'\$\(SolutionDir\)\.\.\\third_party\\GDIPlus\\Lib;', '', 5),
       (r'/FORCE:UNRESOLVED ', '', 6),
       (r'<DelayLoadDLLs>ffmpeg(?:_x64)?\.dll;%\(DelayLoadDLLs\)</DelayLoadDLLs>',
        '', 4),
       ('<AdditionalDependencies>', '<AdditionalDependencies>avformat.lib;avcodec.lib;avutil.lib;advapi32.lib;', 9))
Path("out/mb49-static.diff").write_text("".join(patch), encoding="latin-1", newline="\n")
