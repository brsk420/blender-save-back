# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import shutil
import time

import bpy
from bpy.props import StringProperty

from . import detect as _detect
from . import obj_fix as _obj_fix  # noqa: F401  (reload together)
from . import translations as _translations

from bpy.app.translations import pgettext_iface as iface_
from bpy.app.translations import pgettext_rpt as rpt_


def _note_text(n):
    """Notes are [template, args]; translate the template, then format."""
    if isinstance(n, str):
        return iface_(n)
    tpl, args = n
    try:
        return iface_(tpl) % tuple(args)
    except (TypeError, ValueError):
        return tpl


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _op(path):
    mod, name = path.split(".")
    return getattr(getattr(bpy.ops, mod), name)


def _jsonable(params):
    out = {}
    for k, v in params.items():
        out[k] = sorted(v) if isinstance(v, set) else v
    return out


def _from_json(fmt, params):
    p = dict(params)
    if fmt == "FBX" and "object_types" in p:
        p["object_types"] = set(p["object_types"])
    return p


def _store(scene, path, plan):
    scene["rt_source"] = path
    scene["rt_format"] = plan["fmt"]
    scene["rt_export_op"] = plan["export_op"]
    scene["rt_export_params"] = json.dumps(_jsonable(plan["export_params"]))
    scene["rt_info"] = json.dumps(plan["info"], ensure_ascii=False)
    scene["rt_notes"] = json.dumps(plan["notes"], ensure_ascii=False)
    scene["rt_extra_files"] = json.dumps(plan.get("extra_files", []))
    scene["rt_post_export"] = json.dumps(plan.get("post_export", {}), ensure_ascii=False)


def _load(scene):
    if "rt_source" not in scene:
        return None
    return {
        "source": scene["rt_source"],
        "fmt": scene["rt_format"],
        "export_op": scene["rt_export_op"],
        "export_params": _from_json(scene["rt_format"], json.loads(scene["rt_export_params"])),
        "info": json.loads(scene.get("rt_info", "[]")),
        "notes": json.loads(scene.get("rt_notes", "[]")),
        "extra_files": json.loads(scene.get("rt_extra_files", "[]")),
        "post_export": json.loads(scene.get("rt_post_export", "{}")),
    }


def _filter_params(op, params):
    """Drop keys the running Blender's operator does not know."""
    known = {p.identifier for p in op.get_rna_type().properties}
    return {k: v for k, v in params.items() if k in known}


def _ensure_gltf_embedded(params):
    if params.get("export_format") == "GLTF_EMBEDDED":
        try:
            prefs = bpy.context.preferences.addons["io_scene_gltf2"].preferences
            prefs.allow_embedded_format = True
        except Exception:
            params["export_format"] = "GLTF_SEPARATE"


def _clear_scene(scene):
    for ob in list(scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures,
                 bpy.data.cameras, bpy.data.lights, bpy.data.actions, bpy.data.images):
        for block in list(coll):
            if block.users == 0:
                coll.remove(block)


def _frame_all(context):
    wm = context.window_manager
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type != "VIEW_3D":
                continue
            region = next((r for r in area.regions if r.type == "WINDOW"), None)
            if region is None:
                continue
            space = area.spaces.active
            space.clip_end = max(space.clip_end, 100000.0)
            space.clip_start = min(space.clip_start, 0.01)
            try:
                with context.temp_override(window=win, area=area, region=region):
                    bpy.ops.view3d.view_all(center=False)
            except Exception:
                pass


def roundtrip_open(context, path):
    """Detect, set up the scene, import. Returns the plan."""
    path = os.path.abspath(path)
    plan = _detect.detect(path)
    scene = context.scene
    _clear_scene(scene)

    setup = plan.get("scene_setup", {})
    if setup.get("scene_name"):
        scene.name = setup["scene_name"]
    us = scene.unit_settings
    if "unit_system" in setup:
        us.system = setup["unit_system"]
        us.scale_length = setup["scale_length"]
        # Show lengths in the file's own unit when it is a common one.
        names = {1.0: "METERS", 0.01: "CENTIMETERS", 0.001: "MILLIMETERS", 0.0254: "ADAPTIVE"}
        us.length_unit = names.get(round(setup["scale_length"], 6), "ADAPTIVE")
    else:
        us.system = "METRIC"
        us.scale_length = 1.0

    op = _op(plan["import_op"])
    params = _filter_params(op, plan["import_params"])
    res = op(filepath=path, **params)
    if "FINISHED" not in res:
        raise RuntimeError(rpt_("Import failed: %s") % res)

    # Post-import detection from Blender data.
    for rule in plan.get("post_import", []):
        if rule.startswith("tris_only:"):
            key = rule.split(":", 1)[1]
            meshes = [o.data for o in scene.objects if o.type == "MESH"]
            polys = [len(p.vertices) for m in meshes for p in m.polygons]
            plan["export_params"][key] = bool(polys) and all(n == 3 for n in polys)
            plan["info"].append(("Triangles only", "yes" if plan["export_params"][key] else "no"))

    for ob in scene.objects:
        ob.select_set(False)
    _store(scene, path, plan)
    return plan


def roundtrip_export(context, filepath=None, backup=True):
    data = _load(context.scene)
    if data is None:
        raise RuntimeError(rpt_("This scene was not opened with Save Back: no source file."))
    target = filepath or data["source"]

    # Edit-mode changes live in BMesh until we leave edit mode.
    prev_mode = None
    obj = context.view_layer.objects.active
    if obj is not None and obj.mode != "OBJECT":
        prev_mode = obj.mode
        bpy.ops.object.mode_set(mode="OBJECT")

    try:
        if backup and os.path.exists(target):
            for f in [target] + (data["extra_files"] if target == data["source"] else []):
                if os.path.exists(f):
                    root, ext = os.path.splitext(f)
                    # Trailing "~" makes Unity (and most asset pipelines) ignore the backup.
                    bak = root + ".orig" + ext + "~"
                    if not os.path.exists(bak):
                        shutil.copy2(f, bak)
        op = _op(data["export_op"])
        params = dict(data["export_params"])
        _ensure_gltf_embedded(params)
        params = _filter_params(op, params)
        if data["fmt"] == "FBX":
            params["check_existing"] = False
        mtl_path = os.path.splitext(target)[0] + ".mtl"
        mtl_existed = os.path.exists(mtl_path)
        orig_lines = None
        if data["post_export"].get("obj"):
            src_txt = target if os.path.exists(target) else data["source"]
            with open(src_txt, "r", encoding="utf-8", errors="replace") as fh:
                orig_lines = fh.read().splitlines()
        res = op(filepath=target, **params)
        if "FINISHED" not in res:
            raise RuntimeError(rpt_("Export failed: %s") % res)
        spec = data["post_export"].get("obj")
        if spec:
            from .obj_fix import fix_obj
            fix_obj(target, spec, mtl_existed, orig_lines)
    finally:
        if prev_mode:
            try:
                bpy.ops.object.mode_set(mode=prev_mode)
            except Exception:
                pass
    return target


# --------------------------------------------------------------------------
# operators
# --------------------------------------------------------------------------

class RT_OT_open(bpy.types.Operator):
    bl_idname = "saveback.open_file"
    bl_label = "Open 3D File (Save Back)"
    bl_description = "Open a 3D file and remember the export settings needed to save it back"
    bl_options = {"REGISTER", "UNDO"}

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(
        default="*.fbx;*.obj;*.gltf;*.glb;*.usd;*.usda;*.usdc;*.usdz;*.stl;*.ply;*.abc",
        options={"HIDDEN"},
    )

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            plan = roundtrip_open(context, self.filepath)
        except _detect.Unsupported as e:
            self.report({"ERROR"}, _note_text([e.args[0], list(e.args[1:])]))
            return {"CANCELLED"}
        except Exception as e:
            self.report({"ERROR"}, rpt_("Could not open: %s") % e)
            return {"CANCELLED"}
        if context.window is not None:
            _frame_all(context)
        self.report({"INFO"}, rpt_("Opened %s (%s). Export settings are ready.") % (
            os.path.basename(self.filepath), plan["fmt"]))
        return {"FINISHED"}


class RT_OT_save_back(bpy.types.Operator):
    bl_idname = "saveback.save_back"
    bl_label = "Save Back"
    bl_description = "Overwrite the source file with the same export settings (the original is copied to *.orig.*~ once)"

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene

    def execute(self, context):
        try:
            target = roundtrip_export(context)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, rpt_("Saved: %s  (%s)") % (target, time.strftime("%H:%M:%S")))
        return {"FINISHED"}


class RT_OT_export_dialog(bpy.types.Operator):
    bl_idname = "saveback.export_dialog"
    bl_label = "Export with Detected Settings..."
    bl_description = "Open the regular export dialog pre-filled with the settings of the source file"

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene

    def execute(self, context):
        data = _load(context.scene)
        op = _op(data["export_op"])
        params = dict(data["export_params"])
        _ensure_gltf_embedded(params)
        params = _filter_params(op, params)
        if context.object is not None and context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        op("INVOKE_DEFAULT", filepath=data["source"], **params)
        return {"FINISHED"}


class RT_OT_reveal(bpy.types.Operator):
    bl_idname = "saveback.reveal"
    bl_label = "Show Folder"
    bl_description = "Open the folder that contains the source file"

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene

    def execute(self, context):
        bpy.ops.wm.path_open(filepath=os.path.dirname(context.scene["rt_source"]))
        return {"FINISHED"}


# --------------------------------------------------------------------------
# UI
# --------------------------------------------------------------------------

class RT_PT_panel(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Save Back"
    bl_label = "Save Back"

    def draw(self, context):
        layout = self.layout
        data = _load(context.scene)
        if data is None:
            layout.label(text="Scene was not opened with Save Back")
            layout.operator(RT_OT_open.bl_idname, icon="FILE_FOLDER")
            return
        box = layout.box()
        box.label(text=os.path.basename(data["source"]), icon="FILE_3D", translate=False)
        box.label(text=iface_("Format: %s") % data["fmt"], translate=False)
        row = layout.row()
        row.scale_y = 1.8
        row.operator(RT_OT_save_back.bl_idname, icon="FILE_TICK")
        layout.operator(RT_OT_export_dialog.bl_idname, icon="EXPORT")
        layout.operator(RT_OT_reveal.bl_idname, icon="VIEWZOOM")


class RT_PT_info(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Save Back"
    bl_label = "Read from File"
    bl_parent_id = "RT_PT_panel"

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene

    def draw(self, context):
        data = _load(context.scene)
        col = self.layout.column(align=True)
        for k, v in data["info"]:
            row = col.row()
            row.label(text=str(k))
            row.label(text=iface_(str(v)), translate=False)


class RT_PT_params(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Save Back"
    bl_label = "Export Settings"
    bl_parent_id = "RT_PT_panel"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene

    def draw(self, context):
        data = _load(context.scene)
        col = self.layout.column(align=True)
        col.label(text=data["export_op"], translate=False)
        for k, v in sorted(data["export_params"].items()):
            if isinstance(v, (set, list)):
                v = ", ".join(sorted(v))
            row = col.row()
            row.label(text=k, translate=False)
            row.label(text=str(v), translate=False)


class RT_PT_notes(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Save Back"
    bl_label = "Limitations"
    bl_parent_id = "RT_PT_panel"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return "rt_source" in context.scene and json.loads(context.scene.get("rt_notes", "[]"))

    def draw(self, context):
        import textwrap
        data = _load(context.scene)
        width = max(20, int(context.region.width / 7))
        for n in data["notes"]:
            col = self.layout.column(align=True)
            for i, line in enumerate(textwrap.wrap(_note_text(n), width)):
                col.label(text=line, icon="INFO" if i == 0 else "BLANK1", translate=False)


def _menu_file(self, context):
    layout = self.layout
    layout.separator()
    layout.operator(RT_OT_open.bl_idname, icon="FILE_FOLDER")
    if "rt_source" in context.scene:
        layout.operator(RT_OT_save_back.bl_idname, text="Save Back to Source File", icon="FILE_TICK")


_classes = (RT_OT_open, RT_OT_save_back, RT_OT_export_dialog, RT_OT_reveal,
            RT_PT_panel, RT_PT_info, RT_PT_params, RT_PT_notes)
_keymaps = []


def register():
    bpy.app.translations.register(__package__, _translations.translations_dict)
    for c in _classes:
        bpy.utils.register_class(c)
    bpy.types.TOPBAR_MT_file.append(_menu_file)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Window", space_type="EMPTY")
        kmi = km.keymap_items.new(RT_OT_save_back.bl_idname, "S", "PRESS", ctrl=True, shift=True, alt=True)
        _keymaps.append((km, kmi))


def unregister():
    for km, kmi in _keymaps:
        km.keymap_items.remove(kmi)
    _keymaps.clear()
    bpy.types.TOPBAR_MT_file.remove(_menu_file)
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
    bpy.app.translations.unregister(__package__)
