"""Report the Windows Release x64 translation units selected by mb132 maindll."""
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

root = Path("upstream").resolve()
build = root / "build"
ns = "{http://schemas.microsoft.com/developer/msbuild/2003}"
projects = dict(re.findall(r'^Project\("[^"]+"\) = "([^"]+)", "([^"]+\.vcxproj)"',
                           (build / "miniblink132.sln").read_text(encoding="utf-8-sig"), re.M))
dll = ET.parse(build / projects["maindll"])
link = next(group.find(f"{ns}Link/{ns}AdditionalDependencies").text
            for group in dll.iter(ns + "ItemDefinitionGroup")
            if "Release|x64" in group.get("Condition", ""))
libs = re.findall(r'\$\(OutDir\)([^;]+)\.lib', link)
assert len(libs) == 16, libs
report = {"original_link": link, "projects": {}}
for name in [*libs, "maindll"]:
    path = build / projects[name]
    project = ET.parse(path)
    missing, generated = [], []
    selected = 0
    for unit in project.iter(ns + "ClCompile"):
        if not unit.get("Include"):
            continue
        if any((not e.get("Condition") or "Release|x64" in e.get("Condition"))
               and e.text.lower() == "true" for e in unit.findall(ns + "ExcludedFromBuild")):
            continue
        f = (path.parent / unit.get("Include").replace("$(SolutionDir)", str(build) + "/")).resolve()
        rel = str(f.relative_to(root))
        selected += 1
        if not f.is_file():
            missing.append(rel)
        if re.search(r'(embedded_win|snapshotblobbin|icudtl\.cpp)', rel, re.I):
            generated.append(rel)
    report["projects"][name] = dict(units=selected, missing=missing, generated=generated)
    print(name, selected, "missing:", len(missing), missing[:4], "generated:", generated)
Path("out/inputs.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
if any(info["missing"] for info in report["projects"].values()):
    raise SystemExit("Missing Release x64 sources. See inputs.json.")
