"""Build the current browser boundary even when reusing older source shards."""
from pathlib import Path
from shutil import copyfile
from build132 import compile_file, root
from view_defaults import prepare_browser_sources, restrict_defaults
from tls_defaults import secure_sources
from windows_kernel_network import prepare, verify_shards
from windows_menu import prepare_menu
from windows_keyboard import prepare_keyboard
from site_data import prepare_keys
from cookie_adapter import prepare_context
from file_picker import prepare as prepare_picker
from auxiliary_links import prepare as prepare_links

verify_shards(prepare(root))
restrict_defaults(root)
secure_sources(root, windows=True)
prepare_keyboard(root)
browser_sources = prepare_browser_sources(root)
initial_navigation = "third_party/blink/renderer/core/frame/web_local_frame_impl.cc"
if browser_sources[-1] != initial_navigation:
    raise ValueError("Keep the initial navigation boundary after the stable Windows bridge objects")
for index, name in enumerate((*browser_sources[:-1], prepare_menu(root), prepare_keys(root),
                              *prepare_context(root), prepare_picker(root), prepare_links(root),
                              initial_navigation)):
    project = "mb_platform" if name.startswith("third_party/blink/") else "miniblink108"
    obj = compile_file(("miniblink108/" + project, Path(name)))
    if not obj:
        raise SystemExit("Cannot build " + name)
    copyfile(obj, f"combined/boundary-{index}.obj")

# Compile the pipe fixture against the same headers as the implementation.
# Only page-check links this object.
fixture = compile_file(("miniblink108/miniblink108", Path("../ci/windows-pipe.cpp")))
if not fixture:
    raise SystemExit("Cannot build Windows data pipe check")
copyfile(fixture, "combined/pipe-check.obj")

# This GUI-only V8 check lives in the host tree. Rebuild it with the same
# project flags as the V8 shard instead of inheriting an older host revision.
memory = compile_file(("v8/v8_2", Path("windows/v8-memory.cpp").resolve()))
if not memory:
    raise SystemExit("Cannot build the GUI V8 memory check")
copyfile(memory, "combined/v8-memory.obj")
