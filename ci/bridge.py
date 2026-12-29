"""Build the current browser boundary even when reusing older source shards."""
from pathlib import Path
from shutil import copyfile
from build132 import compile_file, root
from view_defaults import remove_debug_bridge, restrict_defaults
from tls_defaults import secure_sources

restrict_defaults(root)
secure_sources(root, windows=True)
for index, name in enumerate(remove_debug_bridge(root)):
    obj = compile_file(("miniblink108/miniblink108", Path(name)))
    if not obj:
        raise SystemExit("Cannot build " + name)
    copyfile(obj, f"combined/boundary-{index}.obj")
