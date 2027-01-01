"""Preserve the pinned build inventories and separate them from license evidence."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from subprocess import check_output, SubprocessError
from zipfile import ZipFile
from kernel_inputs import CACHE, key, read_lock
from kernel_store import restore
import csv
import json
import os
import re
import sys
import tarfile
import time

out = Path("review")
engine = "191f82c33fc0ff9ddaeedab90e6406a54a8e76c6"
# The corresponding tagged binary distributions have not been released.
builds = {
    "windows": (52982905263, "c78c94cb6f328e39ef2367538c196bf1ffe2b1b9", "windows-x64-development", "MyMiniBrowser.exe"),
    "linux": (52979201414, "3d8cd132811883346531e850968d92605d1ec4bd", "linux-x64-development", "mmb"),
    "android": (53003809479, "6d6a872580864d5f0c66df0b6040f5f6d68deff2", "android-arm64-development", "MiniBrowser-dev.apk"),
}
# Comparison sources only. Chromium's DEPS and README.chromium provide the
# first two revisions. The pinned libuv version header specifies 1.50.0.
references = {
    "v8": ("v8/v8", "625e932f21c984db3f9fba8b56b9afa4e977994c"),
    "third_party/abseil-cpp": ("abseil/abseil-cpp", "4794821d8b081c66829b40a6b3608616b35be9d2"),
    "third_party/libuv": ("libuv/libuv", "8fb9cb919489a48880680a56efecff6a7dfb4504"),
}

# Manually reviewed path candidates in the pinned trees. The local platform
# wrapper has neither a matching path nor a source notice; keep it unresolved.
alternates = {
    "v8/src/codegen/assembler-codegen.cc": "v8/src/codegen/assembler.cc",
    **{f"v8/src/heap/base/asm/{arch}/push_registers_asm_{arch}.cc":
       f"v8/src/heap/base/asm/{arch}/push_registers_asm.cc" for arch in ("arm64", "x64")},
    **{f"v8/src/heap/cppgc/{name}-cppgc.cc": f"v8/src/heap/cppgc/{name}.cc"
       for name in ("free-list", "heap", "sweeper", "testing")},
    "v8/src/libplatform/tracing/recorder-empty.cc": "v8/src/libplatform/tracing/recorder-win.cc",
    "v8/src/torque/utils-torque.cc": "v8/src/torque/utils.cc",
    "third_party/abseil-cpp/absl/hash/internal/hash_absl.cc": "third_party/abseil-cpp/absl/hash/internal/hash.cc",
}


def api(path):
    for i in range(3):
        try:
            return check_output(["gh", "api", "repos/"+os.environ["GITHUB_REPOSITORY"]+"/"+path],
                                timeout=150)
        except (OSError, SubprocessError):
            if i == 2:
                raise
            time.sleep(3)


@cache
def artifacts(run):
    prefix = f"actions/runs/{run}"
    info = json.loads(api(prefix))
    repo = os.environ["GITHUB_REPOSITORY"]
    if (info["head_repository"]["full_name"] != repo or info["head_branch"] != "main"
            or info["status"] != "completed"):
        raise ValueError(f"Unexpected build provenance {run}")
    result = {}
    for item in json.loads(api(prefix+"/artifacts?per_page=100"))["artifacts"]:
        result[item["name"]] = dict(run=run, commit=info["head_sha"], workflow=info["path"],
                                    conclusion=info["conclusion"], artifact=item["id"], name=item["name"],
                                    digest=item["digest"], expired=item["expired"])
    return result


def read_member(item, member, *, standalone=False, retained=None):
    if retained is not None:
        data = retained.read_bytes()
    elif item["expired"]:
        raise ValueError(f"Expired artifact {item}")
    else:
        data = api("actions/artifacts/"+str(item["artifact"])+"/zip")
    if "sha256:"+sha256(data).hexdigest() != item["digest"]:
        raise ValueError(f"ZIP digest mismatch {item}")
    with ZipFile(BytesIO(data)) as archive:
        if standalone and archive.namelist() != [member]:
            raise ValueError(f"Unexpected files in {item['name']}")
        path, = [p for p in archive.namelist() if PurePosixPath(p).name == member]
        return archive.read(path)


def read_inventory(task):
    target, source, item, member = task
    retained = Path("retained") / target / (item["name"] + ".zip") if "baseline" in item else None
    text = read_member(item, member, retained=retained)
    relative = f"inputs/{target}/{source}/{member}"
    dest = out/relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text)
    print("Verified", target, source, member, len(text.splitlines()), flush=True)
    return dict(item, target=target, group=source, path=relative, sha256=sha256(text).hexdigest())


def symbol_evidence(platform, run):
    # Only the ELF builds archived their pre-strip listings. Retain a digest
    # and occurrence counts, not the symbol tables or any executable bytes.
    name, member = (("cli-symbols", "linux-symbols.txt") if platform == "linux"
                    else ("diagnostics", "native-symbols.txt"))
    item = artifacts(run)[name]
    listing = read_member(item, member)
    markers = ["mbCreateWebView", "DefaultPlatformWrap", "nodeCreateDefaultPlatform", "mmbPageVisible"]
    counts = {marker: listing.count(marker.encode("ascii")) for marker in markers}
    for symbol in ("mmbScroll", "mmbPinch", "mmbEdit", "mmbTrimHiddenHeap", "mmbCookieProfile", "mmbStorageStatus", "mmbRetryStorage",
                   "mmbWatchStorage", "mmbRefreshStorage", "mmbStorageChannel", "mmbPageSocketPolicy", "mmbConfigurePageSocket",
                   "mmbPendingForm", "mmbAnswerForm", "mmbPendingFiles", "mmbAnswerFiles", "mmbInvalidateFiles",
                   "mmbTakeTabLink", "mmbLoadCrossSiteLink", "mmbClipboardText",
                   "mmbPendingDocument", "mmbStopDocument",
                   "mmb_net_compress2", "mmb_net_uncompress", "mmbPageTrust"):
        # Count defined C functions only, excluding local lambdas and imports.
        counts[symbol] = len(re.findall(rb"(?m)^[0-9a-fA-F]+ [tT] " + symbol.encode("ascii") + rb"$", listing))
    # Match the start of the defined function name, excluding references in
    # nested lambdas. Both ELF toolchains use the Itanium C++ ABI.
    for key, prefix in (("mini::sites::list", b"_ZN4mini5sites4list"),
                        ("mini::sites::erase", b"_ZN4mini5sites5erase"),
                        ("mini::sites::cookieScopes", b"_ZN4mini5sites12cookieScopes"),
                        ("mini::sites::cookieChannel", b"_ZN4mini5sites13cookieChannelE"),
                        ("mini::sites::storageChannel", b"_ZN4mini5sites14storageChannelE"),
                        ("mini::sites::cookieStore", b"_ZN4mini5sites11cookieStoreE"),
                        ("mini::sites::eraseCookieScope", b"_ZN4mini5sites16eraseCookieScope"),
                        ("WebCookieJarImpl::setCookiesFromDOM", b"_ZN5mbnet16WebCookieJarImpl17setCookiesFromDOM"),
                        ("mbnet::attachCookieTransfer", b"_ZN5mbnet20attachCookieTransferE"),
                        ("content::markHostNavigation", b"_ZN7content18markHostNavigationE"),
                        ("BodyLoaderClient::WillFollowRedirect", b"_ZN5mbnet16BodyLoaderClient18WillFollowRedirectE"),
                        ("BodyLoaderClient::DidStartLoadingResponseBody", b"_ZN5mbnet16BodyLoaderClient27DidStartLoadingResponseBodyE"),
                        ("CrossSiteDocument::Clone", b"_ZN5mbnet17CrossSiteDocument5CloneEv"),
                        ("RestrictedCookieManagerImpl::GetCookiesString", b"_ZN7content27RestrictedCookieManagerImpl16GetCookiesStringE"),
                        ("WebSocketChannelCurl::BlobLoader::DidFinishLoading",
                         b"_ZN5mbnet20WebSocketChannelCurl10BlobLoader16DidFinishLoadingE"),
                        ("BlobEntry::read", b"_ZN7content9BlobEntry4readE"),
                        ("StorageNamespace::GetCachedArea", b"_ZN5blink16StorageNamespace13GetCachedAreaE"),
                        ("content::observeStoragePartition", b"_ZN7content23observeStoragePartitionE"),
                        ("Browser.createPageProbe", b"Java_org_minibrowser_mmb_dev_Browser_createPageProbe"),
                        ("Browser.readPageProbe", b"Java_org_minibrowser_mmb_dev_Browser_readPageProbe"),
                        ("Browser.shareReadOnly", b"Java_org_minibrowser_mmb_dev_Browser_shareReadOnly"),
                        ("Browser.receiveUpload", b"Java_org_minibrowser_mmb_dev_Browser_receiveUpload"),
                        ("Browser.serveCookies", b"Java_org_minibrowser_mmb_dev_Browser_serveCookies"),
                        ("Browser.serveStorage", b"Java_org_minibrowser_mmb_dev_Browser_serveStorage"),
                        ("Browser.siteData", b"Java_org_minibrowser_mmb_dev_Browser_siteData")):
        counts[key] = listing.count(b" " + prefix)
    # The return type is std::string. libstdc++ marks this method with
    # [abi:cxx11], whereas the NDK's libc++ does not. Check the full const
    # no-argument signature for each toolchain and keep the observed name.
    handshake = re.findall(rb"(?m)^[0-9a-fA-F]+ [tT] (_ZNK5mbnet18WebSocketHandshake22clientHandshakeMessage(?:B5cxx11)?Ev)$",
                           listing)
    counts["WebSocketHandshake::clientHandshakeMessage"] = len(handshake)
    print("WebSocket handshake definition", platform, handshake, flush=True)
    print("Linked ELF symbol matches", platform, counts, flush=True)
    return dict(item, member=member, sha256=sha256(listing).hexdigest(), matches=counts)


def android_evidence(binary):
    # The temporary lifecycle and attachment APKs share the ordinary native library
    # but have different Java code. Review the actual shipped DEX separately.
    parts = {}
    with ZipFile(BytesIO(binary)) as apk:
        members = [name for name in apk.namelist()
                   if name.endswith((".dex", ".so")) or name == "AndroidManifest.xml"]
        if sorted(members) != ["AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libmmb.so"]:
            raise ValueError(f"Review Android executable inventory: {members}")
        for member in members:
            data = apk.read(member)
            parts[member] = dict(size=len(data), sha256=sha256(data).hexdigest())
            if member == "classes.dex":
                markers = ("Lorg/minibrowser/mmb/dev/DavCertificate;", "Lorg/minibrowser/mmb/dev/AttachmentTransfer;",
                           "Lorg/minibrowser/mmb/dev/Browser$SaveState;", "Lorg/minibrowser/mmb/dev/DocumentOutput;",
                           "取消保存", "closeWithError",
                           "Lorg/minibrowser/mmb/dev/Browser$DocumentPicker;", "Lorg/minibrowser/mmb/dev/Browser$DocumentAccess;",
                           "Lorg/minibrowser/mmb/dev/Browser$DocumentGrant;", "Lorg/minibrowser/mmb/dev/Browser$UploadAccess;",
                           "Lorg/minibrowser/mmb/dev/Browser$SettingsAccess;", "Lorg/minibrowser/mmb/dev/Browser$SettingsRead;",
                           "Lorg/minibrowser/mmb/dev/DocumentInput;", "无法完整读取配置，已保留原配置",
                           "stopSelfResult", "takePersistableUriPermission",
                           "Lorg/minibrowser/mmb/dev/UploadSelection;", "Lorg/minibrowser/mmb/dev/Pages$Selection;",
                           "Lorg/minibrowser/mmb/dev/Browser$SystemRoots;", "pageTrust", "loadRoots",
                           "Lorg/minibrowser/mmb/dev/Pages$EditorState;", "updateSelection",
                           "initialSelStart", "initialSelEnd", "beginBatchEdit", "endBatchEdit",
                           "performContextMenuAction", "clipboardShortcut", "getPrimaryClip", "setPrimaryClip", "编辑网页文字",
                           "stopDocument", "停止加载",
                           "pageCookies", "createSocketPair", "serveCookies", "PageCookies",
                           "pageStorage", "serveStorage", "PageStorage",
                           "shareReadOnly", "receiveUpload", "选择文件上传",
                           "Lorg/minibrowser/mmb/dev/Pages$DocumentRead;", "取消读取", "org/minibrowser/mmb/testdocs/",
                           "acquireUnstableContentProviderClient", "openAssetFile",
                           "Lorg/minibrowser/mmb/dev/Pages$LeavePlan;", "requestNavigation", "navigationRevision",
                           "Lorg/minibrowser/mmb/dev/Pages$SleepPlan;", "后台标签状态已变化，请重新确认",
                           "confirmForm", "answerForm", "重新提交表单？",
                           "Restarting page slot ", "createPageProbe", "readPageProbe", "最后阶段为",
                           "MiniBrowserFrames", "MiniBrowserHeap", "重试保存",
                           "仍然关闭", "仍然退出", "Test exit ", "Holding retired second page", "Test attachment channel ",
                           "MMBTestFrame", "org/minibrowser/mmb/testime/")
                parts[member]["markers"] = {text: text.encode("utf-8") in data for text in markers}
            if member == "lib/arm64-v8a/libmmb.so":
                parts[member]["markers"] = {text: text.encode("ascii") in data
                                             for text in ("MMB_CA_FILE", "roots.pem", "mini-readonly")}
            print("APK member", member, parts[member], flush=True)
    return parts


def inputs():
    out.mkdir()
    packages = {}
    tasks = []
    for platform, (run, rev, name, member) in builds.items():
        package = artifacts(run)[name]
        if package["conclusion"] != "success" or package["commit"] != rev:
            raise ValueError(f"Wrong development package {package}")
        binary = read_member(package, member, standalone=True)
        packages[platform] = dict(package, member=member, size=len(binary), sha256=sha256(binary).hexdigest())
        print("Verified package", platform, member, len(binary), packages[platform]["sha256"], flush=True)
        if platform == "android":
            packages[platform]["apk"] = android_evidence(binary)
        del binary
        if platform != "windows":
            packages[platform]["symbols"] = symbol_evidence(platform, run)
    # The original Actions runs may already have expired. The repository lock
    # still binds each ZIP to the exact inputs used by the three builds.
    Path("retained").mkdir()
    for target in builds:
        restore(target, "auto")
        CACHE.rename(Path("retained") / target)
        lock = read_lock(target)
        def original(name):
            row = lock[name]
            return dict(name=name, run=int(row["run"]), commit=row["commit"], artifact=int(row["artifact"]),
                        workflow=".github/workflows/" + row["workflow"] + ".yml",
                        baseline=key(target), digest="sha256:" + row["sha256"])
        if target == "windows":
            for i in range(20):
                tasks.append((target, "kernel", original(f"kernel-part-{i}"), f"kernel{i}.txt"))
            for i in range(12):
                tasks.append((target, "v8", original(f"v8-part-{i}"), f"part{i}.txt"))
            continue
        for i in range(20):
            tasks.append((target, "kernel", original(f"kernel-{target}-{i}"), f"part{i}.txt"))
        tasks.append((target, "recompiled", artifacts(builds[target][0])["diagnostics"], "part20.txt"))
        tasks.append((target, "v8", original("libminiv8-"+target), "members.tsv"))
    with ThreadPoolExecutor(4) as workers:
        rows = list(workers.map(read_inventory, tasks))
    (out/"provenance.json").write_text(json.dumps(dict(packages=packages, inventories=rows), indent=2)+"\n")


def fetch(url):
    return check_output(["curl", "-fsSL", "--retry", "3", "--retry-all-errors", "--max-time", "180", url])


def record(rows, repo, rev, path, text):
    # Preserve the original notice bytes, including non-UTF-8 license files.
    if not text.strip() or b"\0" in text or not re.fullmatch("[0-9a-f]{40}", rev):
        raise ValueError(path)
    dest = out/"texts"/repo/path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text)
    rows.append(dict(repository=repo, revision=rev, path=path, sha256=sha256(text).hexdigest(),
                     url=f"https://github.com/{repo}/blob/{rev}/{path}"))


def component(path):
    parts = path.split("/")
    if parts[0] == "third_party" and len(parts) >= 3:
        return "/".join(parts[:2])
    if parts[0] == "v8" and len(parts) >= 4 and parts[1] == "third_party":
        return "/".join(parts[:3])
    if path.startswith("v8/src/third_party/") and len(parts) >= 5:
        return "/".join(parts[:4])
    return parts[0]


def sources(inventory, target):
    result = set()
    for item in inventory["inventories"]:
        if item["target"] != target:
            continue
        for line in (out/item["path"]).read_text().splitlines():
            path = line.split("\t")[-1].replace("\\", "/")
            if path.startswith(("third_party/", "v8/")):
                result.add(path)
    return result


def source_evidence(data):
    # Keep only the opening comment if it contains a notice. Never bundle a
    # full implementation file. Hash the unmodified source separately.
    head = data.removeprefix(b"\xef\xbb\xbf").lstrip()
    match = re.match(rb"(?:[ \t]*//[^\n]*(?:\n|$))+|/\*.*?\*/", head, re.S)
    excerpt = match[0] if match else b""
    key = ""
    if re.search(rb"copyright|licen[cs]e|permission is hereby granted", excerpt, re.I):
        key = sha256(excerpt).hexdigest()
        dest = out/"headers"/(key+".txt")
        dest.parent.mkdir(exist_ok=True)
        if not dest.exists():
            dest.write_bytes(excerpt)
    return sha256(data).hexdigest(), key


def compare(rows, paths, embedded):
    # Comparisons are by original bytes, before platform-specific patches.
    # Matching a version number or a notice filename is not sufficient.
    with (out/"comparison.tsv").open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["component", "path", "reference", "miniblink_sha256", "reference_sha256", "result",
                         "miniblink_header", "reference_header", "header_result", "reference_path", "path_match"])
        for prefix, (repo, rev) in references.items():
            selected = {p for p in paths if component(p) == prefix}
            wanted = selected | {alternates[p] for p in selected if p in alternates}
            other = {}
            archive = fetch(f"https://codeload.github.com/{repo}/tar.gz/{rev}")
            with tarfile.open(fileobj=BytesIO(archive), mode="r|gz") as tree:
                for entry in tree:
                    if not entry.isfile():
                        continue
                    name = entry.name.partition("/")[2]
                    if re.fullmatch(r"LICENSE([.-][a-zA-Z0-9]+)?", name):
                        record(rows, repo, rev, name, tree.extractfile(entry).read())
                        rows[-1]["comparison_only"] = True
                    elif prefix+"/"+name in wanted:
                        other[prefix+"/"+name] = source_evidence(tree.extractfile(entry).read())
            count = Counter()
            headers = Counter()
            matches = Counter()
            for path in sorted(selected):
                a, h = embedded.get(path, ("", ""))
                target = path if path in other else alternates.get(path, "")
                b, k = other.get(target, ("", ""))
                match = "same_path" if path == target else "candidate" if b else "unresolved"
                matches[match] += 1
                label = "missing" if not a or not b else "identical" if a == b else "different"
                header = ("not_collected" if not h else "no_reference_notice" if not k
                          else "identical" if h == k else "different")
                headers[header] += 1
                count[label] += 1
                writer.writerow([prefix, path, repo+"@"+rev, a, b, label, h, k, header, target, match])
            print("Comparison", prefix, dict(count), flush=True)
            print("Opening notices", prefix, dict(headers), flush=True)
            print("Path matches", prefix, dict(matches), flush=True)


def notices():
    origin = "weolar/miniblink132"
    inventory = json.loads((out/"provenance.json").read_text())
    rows = []
    direct = set()
    by_platform = {target: sources(inventory, target) for target in builds}
    paths = set().union(*by_platform.values())
    embedded = {}
    pattern = re.compile(r"(license|licence|notice|copying|copyright)([._-](txt|md|html|apache|boost|mit|bsd|lgpl|gpl|for_about_credits))?", re.I)
    # Stream the pristine source tree. Do not extract links, code archives,
    # toolchains or executable files from the tarball.
    archive = Path("source.tar.gz")
    archive.write_bytes(fetch(f"https://codeload.github.com/{origin}/tar.gz/{engine}"))
    with tarfile.open(archive, "r|gz") as tree:
        for entry in tree:
            path = PurePosixPath(entry.name)
            if not entry.isfile() or path.is_absolute() or ".." in path.parts or len(path.parts) < 2:
                continue
            name = "/".join(path.parts[1:])
            if name in paths and component(name) in references:
                embedded[name] = source_evidence(tree.extractfile(entry).read())
                continue
            if not pattern.fullmatch(path.name):
                if name not in ("third_party/libuv/include/uv/version.h", "v8/include/v8-version.h"):
                    continue
                data = tree.extractfile(entry).read().split(b"#ifndef")[0].strip()+b"\n"
                record(rows, origin, engine, name, data)
                rows[-1]["excerpt"] = "file header before #ifndef"
                continue
            if entry.size and entry.size < 2_000_000:
                record(rows, origin, engine, name, tree.extractfile(entry).read())
                if (name.startswith(("third_party/", "v8/")) and
                        (component(name) != "v8" or name.count("/") == 1)):
                    direct.add(component(name))
    archive.unlink()
    compare(rows, paths, embedded)
    pins = dict(re.findall(r"^(\w+)=([0-9a-f]{40})$", Path("ci/elf-network.sh").read_text(), re.M))
    for repo, rev, file in (
        ("curl/curl", pins["http"], "COPYING"),
        ("openssl/openssl", pins["tls"], "LICENSE.txt"),
        ("madler/zlib", pins["zlib"], "LICENSE"),
        ("google/brotli", pins["brotli"], "LICENSE"),
        ("freetype/freetype", "37515cf56ba3349656049edbed89ffc6f6466f2d", "docs/FTL.TXT"),
        ("unicode-org/icu", "c205e7ee49a7086a28b9c275fcfdac9ca3dc815d", "icu4c/LICENSE"),
        ("chromium/chromium", "c252d6a429e2ccfd21d062e643983b145e8bf0a7", "LICENSE"),
        ("Chuyu-Team/YY-Thunks", "6214e558dcbd9f21c78b51e45787d290701aa4b8", "LICENSE"),
    ):
        record(rows, repo, rev, file, fetch(f"https://raw.githubusercontent.com/{repo}/{rev}/{file}"))
    (out/"notices.json").write_text(json.dumps(rows, indent=2)+"\n")
    counters = {target: Counter(map(component, paths)) for target, paths in by_platform.items()}
    lines = ["component\twindows\tlinux\tandroid\tstandalone_notice_in_subtree"]
    for key in sorted(set().union(*counters.values())):
        counts = [str(counters[target][key]) for target in builds]
        lines.append("\t".join([key, *counts, "found" if key in direct else "review"]))
    (out/"components.tsv").write_text("\n".join(lines)+"\n")
    (out/"README.md").write_text("""# 开发构建的许可复核材料

provenance.json 记录开发包及源码清单的构建来源。inputs 保存内核分片、V8 清单和 ELF 重编清单。components.tsv 按 third_party 和 v8 下的路径去重计数，包含可能未进入最终程序的编译输入。review 表示在该组件目录中未收集到单独的许可文件，需要人工查证。found 也可能只覆盖嵌套组件。

notices.json 记录固定来源、修订和文本摘要。texts 保存候选许可文件和标明来源的文件头摘录，包括未启用的上游组件。外部网络库、FreeType、ICU、Chromium 补充源码、YY-Thunks 的文本单列。FreeType 的声明见项目 DEPENDENCIES.md。

comparison.tsv 对照 MiniBlink 源码与 Chromium 132 所指 V8、Abseil 以及 libuv 1.50.0，比较应用补丁前的原始字节。path_match 区分相同路径、显式指定的异名候选和未找到参照的文件。reference_path 是加组件前缀的对照路径。异名候选只用于复核，不能证明源流关系。只要有一侧缺失就标记为 missing。comparison_only 标记的文本只供参考，不能直接认定适用于内含版本。

headers 按原始字节摘要保存上述三组源文件开头的许可或版权注释。comparison.tsv 的 miniblink_header 和 reference_header 对应 headers/<摘要>.txt。header_result 为 not_collected 表示没取到内含声明，no_reference_notice 表示只取到内含声明。只比较首段注释，不覆盖后文、其他文件或全部权利人。声明相同不表示实现相同。

清单不能判断最终链接成员、头文件、运行库和生成数据的全部义务。发布前仍需复核嵌套依赖、修改记录、对应源码和必要的重新链接材料。
""")
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    {"inputs": inputs, "notices": notices}[sys.argv[1]]()
