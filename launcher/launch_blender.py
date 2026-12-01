# Run by the OS launcher:
#   Blender --python launch_blender.py -- /path/to/file.fbx
# Makes sure the Save Back add-on is enabled (extension or legacy
# install), then opens the file through it.
import sys

import addon_utils
import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def _ensure_enabled():
    if hasattr(bpy.types, "SAVEBACK_OT_open_file"):
        return True
    for mod in addon_utils.modules():
        name = mod.__name__
        if name == "save_back" or name.endswith(".save_back"):
            addon_utils.enable(name, default_set=True, persistent=True)
            return hasattr(bpy.types, "SAVEBACK_OT_open_file")
    print("Save Back: add-on not installed", flush=True)
    return False


def _run():
    if argv and _ensure_enabled():
        try:
            bpy.ops.saveback.open_file(filepath=argv[0])
            sc = bpy.context.scene
            print("Save Back: opened %s as %s, objects=%d" % (
                sc.get("rt_source"), sc.get("rt_format"), len(sc.objects)), flush=True)
        except Exception as e:
            print("Save Back: FAILED", e, flush=True)
    return None


bpy.app.timers.register(_run, first_interval=0.2)
