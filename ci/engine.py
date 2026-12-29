"""Compile real MiniBlink 132 entry points without upstream binaries (Actions, x64)."""
from pathlib import Path
from xml.etree import ElementTree as ET
import concurrent.futures
import subprocess
from embed132 import prepare_renderer

root = Path('upstream').resolve()
prepare_renderer(root)
out = Path('out').resolve()
ns = '{http://schemas.microsoft.com/developer/msbuild/2003}'
sources = {
    'v8/v8_2': ['v8/src/snapshot/mksnapshot.cc', 'v8/src/snapshot/snapshot-empty.cc',
                'v8/src/snapshot/embedded/embedded-empty.cc', 'v8/src/snapshot/embedded/embedded-file-writer.cc'],
    'miniblink108/mb_platform': ['third_party/blink/renderer/core/editing/element_inner_text.cc',
                               'third_party/blink/renderer/core/html/parser/html_document_parser.cc'],
    'miniblink108/miniblink108': ['mbvip/core/mb.cpp', 'content/renderer/RenderThreadImpl.cpp'],
}

def compile_unit(item):
    project, source = item
    xml = ET.parse(root / 'build' / (project + '.vcxproj'))
    opts = next(e.find(ns + 'ClCompile') for e in xml.iter(ns + 'ItemDefinitionGroup')
                if 'Release|x64' in e.get('Condition', ''))
    args = ['clang-cl', '/nologo', '/c', '/std:c++20', '/MT', '/DUNICODE', '/D_UNICODE', '/bigobj', '/O1', '/Gy', '/w', '-mno-avx']
    for value in opts.findtext(ns + 'PreprocessorDefinitions').split(';'):
        if value and not value.startswith('%'):
            args.append('/D' + value)
    for value in opts.findtext(ns + 'AdditionalIncludeDirectories').split(';'):
        if value and not value.startswith('%'):
            args.append('/I' + value.replace('$(SolutionDir)', str(root / 'build') + '/'))
    obj = out / (Path(source).stem + '.obj')
    result = subprocess.run([*args, '/Fo' + str(obj), str(root / source)], capture_output=True)
    log = result.stdout + result.stderr
    (out / (obj.stem + '.log')).write_bytes(log)
    print(source, result.returncode, log.decode('utf-8', 'replace')[:2500], flush=True)
    return result.returncode == 0 and obj.is_file()

with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    status = list(pool.map(compile_unit, [(p, f) for p, files in sources.items() for f in files]))
if not all(status):
    raise SystemExit('A required translation unit failed. See the individual logs.')
