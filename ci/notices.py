"""Preserve the pinned build inventories and separate them from license evidence."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from subprocess import check_output, SubprocessError
from zipfile import ZipFile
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
    "windows": (52586073629, "cb521b6", "windows-x64-development"),
    "linux": (52589184878, "80625d3", "linux-x64-development"),
    "android": (52591607065, "17932f6", "android-arm64-development"),
}
# Comparison sources only. Chromium's DEPS and README.chromium provide the
# first two revisions. The pinned libuv version header specifies 1.50.0.
references = {
    "v8": ("v8/v8", "625e932f21c984db3f9fba8b56b9afa4e977994c"),
    "third_party/abseil-cpp": ("abseil/abseil-cpp", "4794821d8b081c66829b40a6b3608616b35be9d2"),
    "third_party/libuv": ("libuv/libuv", "8fb9cb919489a48880680a56efecff6a7dfb4504"),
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


def read_inventory(task):
    target, source, item, member = task
    if item["expired"]:
        raise ValueError(f"Expired artifact {item}")
    data = api("actions/artifacts/"+str(item["artifact"])+"/zip")
    if "sha256:"+sha256(data).hexdigest() != item["digest"]:
        raise ValueError(f"ZIP digest mismatch {item}")
    with ZipFile(BytesIO(data)) as archive:
        path, = [p for p in archive.namelist() if PurePosixPath(p).name == member]
        text = archive.read(path)
    relative = f"inputs/{target}/{source}/{member}"
    dest = out/relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(text)
    print("Verified", target, source, member, len(text.splitlines()), flush=True)
    return dict(item, target=target, group=source, path=relative, sha256=sha256(text).hexdigest())


def inputs():
    out.mkdir()
    packages = {}
    tasks = []
    for platform, (run, rev, name) in builds.items():
        package = artifacts(run)[name]
        if package["conclusion"] != "success" or not package["commit"].startswith(rev):
            raise ValueError(f"Wrong development package {package}")
        packages[platform] = package
    for i in range(20):
        # Only the replacement shard was used for part 15 in the tested PE.
        run = 52578536184 if i == 15 else 52573923329
        tasks.append(("windows", "kernel", artifacts(run)[f"kernel-part-{i}"], f"kernel{i}.txt"))
    for i in range(12):
        tasks.append(("windows", "v8", artifacts(52465523458)[f"v8-part-{i}"], f"part{i}.txt"))
    for target, run, v8 in [("linux", 52573145078, 52489036348), ("android", 52573164485, 52489050919)]:
        for i in range(20):
            tasks.append((target, "kernel", artifacts(run)[f"kernel-{target}-{i}"], f"part{i}.txt"))
        tasks.append((target, "recompiled", artifacts(builds[target][0])["diagnostics"], "part20.txt"))
        tasks.append((target, "v8", artifacts(v8)["libminiv8-"+target], "members.tsv"))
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


def compare(rows, paths, embedded):
    # Comparisons are by original bytes, before platform-specific patches.
    # Matching a version number or a notice filename is not sufficient.
    with (out/"comparison.tsv").open("w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["component", "path", "reference", "miniblink_sha256", "reference_sha256", "result"])
        for prefix, (repo, rev) in references.items():
            selected = {p for p in paths if component(p) == prefix}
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
                    elif prefix+"/"+name in selected:
                        other[prefix+"/"+name] = sha256(tree.extractfile(entry).read()).hexdigest()
            count = Counter()
            for path in sorted(selected):
                a, b = embedded.get(path), other.get(path)
                label = "missing" if not a or not b else "identical" if a == b else "different"
                count[label] += 1
                writer.writerow([prefix, path, repo+"@"+rev, a, b, label])
            print("Comparison", prefix, dict(count), flush=True)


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
                embedded[name] = sha256(tree.extractfile(entry).read()).hexdigest()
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

comparison.tsv 对照 MiniBlink 源码与 Chromium 132 所指 V8、Abseil 以及 libuv 1.50.0，比较应用补丁前的同路径原始文件。只要有一侧缺失就标记为 missing。comparison_only 标记的文本只供参考，不能直接认定适用于内含版本。

清单不能判断最终链接成员、头文件、运行库和生成数据的全部义务。发布前仍需复核嵌套依赖、修改记录、对应源码和必要的重新链接材料。
""")
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    {"inputs": inputs, "notices": notices}[sys.argv[1]]()
