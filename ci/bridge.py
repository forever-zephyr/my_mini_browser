"""Rebuild the browser binding before consuming older source archives."""
from pathlib import Path
from shutil import copyfile
from build132 import compile_file, root
from view_defaults import remove_debug_bridge

remove_debug_bridge(root)
obj = compile_file(("miniblink108/miniblink108", Path("content/common/BindJsQuery.cpp")))
if not obj:
    raise SystemExit("Cannot build web bindings")
copyfile(obj, "combined/bridge.obj")
