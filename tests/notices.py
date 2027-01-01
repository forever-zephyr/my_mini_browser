"""Validate the actual evidence collected by the notices workflow."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import csv
import json
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
from kernel_inputs import key, read_lock
from upgrade.apk import BUILDS, PACKAGE

root = Path("review")
evidence = json.loads((root/"provenance.json").read_text())
assert set(evidence["packages"]) == {"windows", "linux", "android"}
readme = Path("README.md").read_text(encoding="utf-8")
current = readme.split("## 0.1.0-dev 开发包", 1)[1].split("### 早期开发包", 1)[0]
for target, package in evidence["packages"].items():
    link = f"/actions/runs/{package['run']}/artifacts/{package['artifact']}"
    row, = [line for line in current.splitlines() if link in line]
    assert package["digest"].removeprefix("sha256:") in row and package["commit"][:7] in row
    assert package["size"] > 0 and package["member"] in row
    file_row = f'| `{package["member"]}` | {package["size"]:,} | `{package["sha256"]}` |'
    assert current.splitlines().count(file_row) == 1, (target, file_row)
    if target == "android":
        manifest = ET.parse("android/AndroidManifest.xml").getroot()
        assert manifest.attrib["package"] == PACKAGE
        code = int(manifest.attrib["{http://schemas.android.com/apk/res/android}versionCode"])
        assert (code, package["run"], package["commit"], package["sha256"]) == BUILDS["after"]
        assert BUILDS["legacy"][0] < BUILDS["previous"][0] < code
        print("Matched approved Android upgrade source and versionCode", code)
        apk = package["apk"]
        assert set(apk) == {"AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libmmb.so"}
        documented = Path("DEPENDENCIES.md").read_text(encoding="utf-8").splitlines()
        for member, part in apk.items():
            assert part["size"] > 0 and len(bytes.fromhex(part["sha256"])) == 32
            rows = [line for line in documented if line.startswith(f'| `{member}` |')]
            expected = f'| `{member}` | {part["size"]:,} | `{part["sha256"]}` |'
            assert rows == [expected], (member, rows, expected)
        print("Verified manifest, DEX and native library against DEPENDENCIES.md")
        assert apk["classes.dex"]["markers"] == {
            "Lorg/minibrowser/mmb/dev/DavCertificate;": True,
            "Lorg/minibrowser/mmb/dev/AttachmentTransfer;": True,
            "Lorg/minibrowser/mmb/dev/Browser$SaveState;": True, "Lorg/minibrowser/mmb/dev/DocumentOutput;": True,
            "取消保存": True, "closeWithError": True,
            "Lorg/minibrowser/mmb/dev/Browser$DocumentPicker;": True,
            "Lorg/minibrowser/mmb/dev/Browser$DocumentAccess;": True,
            "Lorg/minibrowser/mmb/dev/Browser$DocumentGrant;": True,
            "Lorg/minibrowser/mmb/dev/Browser$UploadAccess;": True,
            "Lorg/minibrowser/mmb/dev/Browser$SettingsAccess;": True,
            "Lorg/minibrowser/mmb/dev/Browser$SettingsRead;": True,
            "Lorg/minibrowser/mmb/dev/DocumentInput;": True, "无法完整读取配置，已保留原配置": True,
            "stopSelfResult": True, "takePersistableUriPermission": False,
            "Lorg/minibrowser/mmb/dev/UploadSelection;": True, "Lorg/minibrowser/mmb/dev/Pages$Selection;": True,
            "Lorg/minibrowser/mmb/dev/Browser$SystemRoots;": True, "pageTrust": True, "loadRoots": True,
            "Lorg/minibrowser/mmb/dev/Pages$EditorState;": True, "updateSelection": True,
            "initialSelStart": True, "initialSelEnd": True, "beginBatchEdit": True, "endBatchEdit": True,
            "performContextMenuAction": True, "clipboardShortcut": True, "getPrimaryClip": True, "setPrimaryClip": True, "编辑网页文字": True,
            "stopDocument": True, "停止加载": True,
            "pageCookies": True, "createSocketPair": True, "serveCookies": True, "PageCookies": True,
            "pageStorage": True, "serveStorage": True, "PageStorage": True,
            "shareReadOnly": True, "receiveUpload": True, "选择文件上传": True,
            "Lorg/minibrowser/mmb/dev/Pages$DocumentRead;": True, "取消读取": True,
            "acquireUnstableContentProviderClient": True, "openAssetFile": True,
            "org/minibrowser/mmb/testdocs/": False,
            "Lorg/minibrowser/mmb/dev/Pages$LeavePlan;": True, "requestNavigation": True, "navigationRevision": True,
            "Lorg/minibrowser/mmb/dev/Pages$SleepPlan;": True, "后台标签状态已变化，请重新确认": True,
            "confirmForm": True, "answerForm": True, "重新提交表单？": True,
            "Restarting page slot ": True, "createPageProbe": False, "readPageProbe": False,
            "最后阶段为": False, "MiniBrowserFrames": True, "MiniBrowserHeap": True, "重试保存": True,
            "仍然关闭": True, "仍然退出": True, "Test exit ": False,
            "Holding retired second page": False, "Test attachment channel ": False,
            "MMBTestFrame": False, "org/minibrowser/mmb/testime/": False}
        assert apk["lib/arm64-v8a/libmmb.so"]["markers"] == {
            "MMB_CA_FILE": False, "roots.pem": False, "mini-readonly": True}
    if target != "windows":
        symbols = package["symbols"]
        assert symbols["run"] == package["run"] and symbols["commit"] == package["commit"]
        assert symbols["matches"]["mbCreateWebView"] > 0
        assert (symbols["matches"]["mmbPageVisible"] > 0) == (target == "android")
        assert symbols["matches"]["mini::sites::list"] > 0
        assert symbols["matches"]["mini::sites::erase"] > 0
        for function in ("mini::sites::cookieScopes", "mini::sites::eraseCookieScope"):
            assert symbols["matches"][function] > 0, (target, function)
        assert symbols["matches"]["WebCookieJarImpl::setCookiesFromDOM"] > 0
        assert symbols["matches"]["mbnet::attachCookieTransfer"] == 1
        assert symbols["matches"]["content::markHostNavigation"] == 1
        for function in ("BodyLoaderClient::WillFollowRedirect", "BodyLoaderClient::DidStartLoadingResponseBody",
                         "CrossSiteDocument::Clone"):
            assert symbols["matches"][function] == 1, (target, function, symbols["matches"])
        assert symbols["matches"]["RestrictedCookieManagerImpl::GetCookiesString"] == 2
        assert symbols["matches"]["WebSocketHandshake::clientHandshakeMessage"] == 1
        assert symbols["matches"]["StorageNamespace::GetCachedArea"] > 0
        assert symbols["matches"]["content::observeStoragePartition"] == 1, (target, symbols["matches"])
        for function in ("WebSocketChannelCurl::BlobLoader::DidFinishLoading", "BlobEntry::read"):
            assert symbols["matches"][function] > 0, (target, function)
        assert symbols["matches"]["mmbCookieProfile"] == 1
        assert symbols["matches"]["mmbStorageStatus"] == 1
        assert symbols["matches"]["mmbPendingForm"] == 1
        assert symbols["matches"]["mmbAnswerForm"] == int(target == "android")
        for function in ("mmbPendingFiles", "mmbAnswerFiles", "mmbInvalidateFiles",
                         "mmbTakeTabLink", "mmbLoadCrossSiteLink", "mmbClipboardText",
                         "mmbPendingDocument", "mmbStopDocument",
                         "Browser.shareReadOnly", "Browser.receiveUpload", "mmbPageTrust"):
            assert symbols["matches"][function] == int(target == "android"), (target, function, symbols["matches"])
        for function in ("mmbRetryStorage", "mmbWatchStorage", "mmbRefreshStorage",
                         "mmbStorageChannel", "Browser.serveStorage", "mini::sites::storageChannel"):
            assert symbols["matches"][function] == int(target == "android"), (target, function, symbols["matches"])
        assert symbols["matches"]["Browser.siteData"] == int(target == "android")
        assert symbols["matches"]["Browser.serveCookies"] == int(target == "android")
        for function, platform in (("mini::sites::cookieChannel", "android"), ("mini::sites::cookieStore", "linux")):
            assert (symbols["matches"][function] > 0) == (target == platform), (target, function, symbols["matches"])
        for function in ("mmbPageSocketPolicy", "mmbConfigurePageSocket"):
            assert symbols["matches"][function] == int(target == "linux"), symbols
        for function in ("mmbScroll", "mmbPinch", "mmbEdit", "mmbTrimHiddenHeap"):
            assert symbols["matches"][function] == int(target == "android"), symbols
        if target == "android":
            for function in ("mmb_net_compress2", "mmb_net_uncompress"):
                assert symbols["matches"][function] == 1, (target, function, symbols["matches"])
        assert not symbols["matches"]["DefaultPlatformWrap"]
        assert not symbols["matches"]["nodeCreateDefaultPlatform"]
print("Verified package links, commit IDs, member sizes, ZIP and executable hashes against README")
counts = Counter()
for row in evidence["inventories"]:
    path = root/row["path"]
    assert path.is_file() and path.stat().st_size and sha256(path.read_bytes()).hexdigest() == row["sha256"]
    counts[row["target"], row["group"]] += 1
    if row["group"] in ("v8", "kernel"):
        original = read_lock(row["target"])[row["name"]]
        assert row["baseline"] == key(row["target"])
        assert row["digest"] == "sha256:" + original["sha256"]
        assert row["commit"] == original["commit"] and row["run"] == int(original["run"])
        assert row["artifact"] == int(original["artifact"])
    if path.name == "kernel15.txt":
        assert row["run"] == 52578536184
    if row["group"] == "recompiled":
        assert row["run"] == evidence["packages"][row["target"]]["run"]
        assert {"content/browser/MbWebview.cpp", "content/browser/DomStorageProviderImpl.cpp", "mojo/public/cpp/mojo_lite.cc",
                "third_party/blink/renderer/modules/storage/storage_namespace.cc",
                "mojo/public/cpp/system/wait.cc", "mbnet/WebURLLoaderManager.cpp",
                "mbnet/cookies/WebCookieJarCurlImpl.cpp", "content/browser/RestrictedCookieManagerImpl.cpp",
                "content/renderer/WebLocalFrameClientImpl.cpp", "content/browser/PageNavController.cpp",
                "mbnet/websocket/WebSocketHandshake.cpp",
                "content/renderer/BlobRegistryImpl.cpp", "mbnet/LoaderFactoryImpl.cpp",
                "mbnet/websocket/WebSocketChannelCurl.cpp"} <= set(path.read_text().splitlines())
        assert {"mbnet/WebURLLoaderManagerUtil.cpp", "mbnet/websocket/SocketStreamHandleCurl.cpp"} <= set(path.read_text().splitlines())
        if row["target"] == "android":
            assert {"mbvip/core/mb.cpp", "content/renderer/PlatformEventHandler.cpp",
                        "third_party/blink/renderer/core/page/chrome_client_impl.cc",
                    "third_party/blink/renderer/core/html/forms/file_input_type.cc",
                    "content/viz/OffscreenDisplayClient.cpp",
                    "third_party/blink/common/input/web_gesture_event.cc",
                    "third_party/blink/renderer/core/frame/visual_viewport.cc"} <= set(path.read_text().splitlines())
for target in evidence["packages"]:
    assert counts[target, "kernel"] == 20
    assert counts[target, "v8"] == (12 if target == "windows" else 1)
    assert counts[target, "recompiled"] == (0 if target == "windows" else 1)
texts = json.loads((root/"notices.json").read_text())
seen = set()
for item in texts:
    file = root/"texts"/item["repository"]/item["path"]
    assert file.is_file() and file not in seen
    assert sha256(file.read_bytes()).hexdigest() == item["sha256"]
    assert item["revision"] in item["url"]
    seen.add(file)
assert len({t["repository"] for t in texts if not t.get("comparison_only")}) == 9
assert {t["repository"] for t in texts if t.get("comparison_only") and t["path"] == "LICENSE"} == {
    "v8/v8", "abseil/abseil-cpp", "libuv/libuv"}
with (root/"comparison.tsv").open() as f:
    compared = list(csv.DictReader(f, delimiter="\t"))
assert len(compared) > 900
assert {row["component"] for row in compared} == {"v8", "third_party/libuv", "third_party/abseil-cpp"}
headers = set()
covered = set()
assert Counter(row["path_match"] for row in compared) == {
    "same_path": 1050, "candidate": 10, "unresolved": 1}
for item in compared:
    a, b = item["miniblink_sha256"], item["reference_sha256"]
    if item["path_match"] == "unresolved":
        assert not b and item["path"] == "v8/src/libplatform/default-platform-wrap.cc"
    else:
        assert b and item["reference_path"].startswith(item["component"]+"/")
        assert (item["path"] == item["reference_path"]) == (item["path_match"] == "same_path")
    assert item["result"] == ("missing" if not a or not b else "identical" if a == b else "different")
    h, k = item["miniblink_header"], item["reference_header"]
    assert item["header_result"] == ("not_collected" if not h else "no_reference_notice" if not k
                                     else "identical" if h == k else "different")
    if h:
        assert a
        covered.add(item["component"])
    if k:
        assert b
    if a and a == b:
        assert h == k
    headers.update({h, k} - {""})
assert covered == {row["component"] for row in compared}
assert {p.name for p in (root/"headers").iterdir()} == {key+".txt" for key in headers}
for key in headers:
    data = (root/"headers"/(key+".txt")).read_bytes()
    assert sha256(data).hexdigest() == key
    assert (data.startswith(b"/*") and data.endswith(b"*/")) or all(
        line.lstrip().startswith(b"//") for line in data.splitlines())
print("Verified opening notice excerpts", len(headers))
for name in ("LICENSE", "third_party/blink/LICENSE_FOR_ABOUT_CREDITS", "third_party/icu/LICENSE",
             "third_party/skia/LICENSE", "third_party/libuv/include/uv/version.h", "v8/include/v8-version.h"):
    assert root/"texts/weolar/miniblink132"/name in seen, name
with (root/"components.tsv").open() as f:
    rows = {row["component"]: row for row in csv.DictReader(f, delimiter="\t")}
for name in ("third_party/blink", "third_party/skia", "v8"):
    assert all(int(rows[name][target]) > 0 for target in evidence["packages"]), name
assert rows["v8"]["standalone_notice_in_subtree"] == "review"
for path in root.rglob("*"):
    if path.is_file():
        assert path in seen or path.suffix in (".json", ".tsv", ".txt", ".md"), path
print("Reviewed inventory and notice digests", len(evidence["inventories"]), len(seen))
print("Subtrees to review", [key for key, row in rows.items() if row["standalone_notice_in_subtree"] == "review"])
