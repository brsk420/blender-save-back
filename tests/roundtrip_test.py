# blender -b --factory-startup --python roundtrip_test.py -- ADDON_PARENT IN_DIR OUT_DIR
# For every file in IN_DIR: open via the add-on, save back to OUT_DIR with the
# detected settings, then compare original vs result.
#   FBX: raw parse (GlobalSettings, Lcl TRS of every model, vertex arrays).
#   others: header metadata + "import both with identical fixed settings and
#   compare world-space vertices" (the importer is a pure function of the file,
#   so equal results mean equal coordinates in the files).
import json
import os
import sys
import traceback

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, args[0])
IN, OUT = args[1], args[2]
os.makedirs(OUT, exist_ok=True)

import save_back
save_back.register()
from save_back import detect as D

TOL = 1e-4


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------- FBX raw compare
def fbx_dump(path):
    from io_scene_fbx import parse_fbx
    root, ver = parse_fbx.parse(path)
    gs = D._p70(D._child(root, b"GlobalSettings"))
    g = {k.decode(): (v[2][0] if v[2] else None) for k, v in gs.items()
         if k in (b"UpAxis", b"UpAxisSign", b"FrontAxis", b"FrontAxisSign", b"CoordAxis",
                  b"CoordAxisSign", b"UnitScaleFactor")}
    models, geoms = {}, {}
    g["stacks"] = None
    objs = D._child(root, b"Objects")
    for e in objs.elems:
        if e.id == b"Model":
            p = D._p70(e)
            trs = []
            for key, dflt in ((b"Lcl Translation", (0, 0, 0)), (b"Lcl Rotation", (0, 0, 0)),
                              (b"Lcl Scaling", (1, 1, 1))):
                v = p.get(key)
                trs.append(tuple(v[2]) if v else dflt)
            models[D._s(e.props[1])] = (D._s(e.props[2]), trs)
        elif e.id == b"Geometry":
            v = D._child(e, b"Vertices")
            arr = list(v.props[0]) if v is not None else []
            geoms[D._s(e.props[1]).rsplit(".", 1)[0] if D._s(e.props[1])[-4:-3] == "." else D._s(e.props[1])] = sorted(tuple(round(x, 3) for x in arr[i:i + 3]) for i in range(0, len(arr), 3))
    return g, models, geoms


def close(a, b, tol):
    return all(abs(x - y) <= tol * max(1.0, abs(x), abs(y)) for x, y in zip(a, b)) and len(a) == len(b)


def cmp_fbx(a, b):
    ga, ma, xa = fbx_dump(a)
    gb, mb, xb = fbx_dump(b)
    errs = []
    if ga.pop("stacks") != gb.pop("stacks"):
        pass
    sa = sorted(D._s(e.props[1]) for e in D._children(D._child(__import__("io_scene_fbx.parse_fbx", fromlist=["x"]).parse(a)[0], b"Objects"), b"AnimationStack"))
    sb = sorted(D._s(e.props[1]) for e in D._children(D._child(__import__("io_scene_fbx.parse_fbx", fromlist=["x"]).parse(b)[0], b"Objects"), b"AnimationStack"))
    if sa != sb:
        errs.append("anim stacks %s -> %s" % (sa, sb))
    for k in ga:
        if abs(float(ga[k]) - float(gb.get(k, 1e9))) > 1e-6:
            errs.append("GlobalSettings %s: %s -> %s" % (k, ga[k], gb.get(k)))
    for name, (t, trs) in ma.items():
        if name not in mb:
            errs.append("model %s missing" % name)
            continue
        for lbl, va, vb in zip(("T", "R", "S"), trs, mb[name][1]):
            if not close(va, vb, 1e-3):
                errs.append("model %s %s: %s -> %s" % (name, lbl, va, vb))
    extra = set(mb) - set(ma)
    if extra:
        errs.append("extra models: %s" % sorted(extra))
    for name, va in xa.items():
        vb = xb.get(name)
        if vb is None:
            errs.append("geometry %s missing" % name)
        elif len(va) != len(vb) or any(not close(p, q, 1e-3) for p, q in zip(va, vb)):
            errs.append("geometry %s vertices differ (%d vs %d)" % (name, len(va), len(vb)))
    return errs


# ---------------- generic compare via fixed import
FIXED = {
    "OBJ": ("wm.obj_import", {"forward_axis": "Y", "up_axis": "Z", "validate_meshes": False}),
    "STL": ("wm.stl_import", {"forward_axis": "Y", "up_axis": "Z"}),
    "PLY": ("wm.ply_import", {"forward_axis": "Y", "up_axis": "Z"}),
    "GLTF": ("import_scene.gltf", {}),
    "USD": ("wm.usd_import", {"apply_unit_conversion_scale": False}),
}


def world_verts(path, fmt):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    opname, params = FIXED[fmt]
    save_back._op(opname)(filepath=path, **params)
    pts = []
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH":
            mw = ob.matrix_world
            pts += [tuple(round(c, 3) for c in (mw @ v.co)) for v in ob.data.vertices]
    return sorted(set(pts))


def usd_meta(path):
    from pxr import Usd, UsdGeom
    st = Usd.Stage.Open(path)
    return UsdGeom.GetStageUpAxis(st), round(UsdGeom.GetStageMetersPerUnit(st), 6), st.GetRootLayer().GetFileFormat().formatId


def cmp_generic(a, b, fmt):
    errs = []
    va, vb = world_verts(a, fmt), world_verts(b, fmt)
    if len(va) != len(vb):
        errs.append("vertex count %d -> %d" % (len(va), len(vb)))
    else:
        bad = sum(1 for p, q in zip(va, vb) if not close(p, q, 2e-3))
        if bad:
            errs.append("%d/%d vertices moved, e.g. %s -> %s" % (bad, len(va), va[0], vb[0]))
    if fmt == "USD":
        ma, mb = usd_meta(a), usd_meta(b)
        if ma != mb:
            errs.append("USD meta %s -> %s" % (ma, mb))
    if fmt == "OBJ":
        def struct(pth):
            with open(pth, encoding="utf-8", errors="replace") as fh:
                return [l.rstrip() for l in fh if l.strip() and not l.startswith(("vt ", "vn ", "f "))]
        sa, sb = struct(a), struct(b)
        if sa != sb and sorted(sa) == sorted(sb):
            print("NOTE %s: same lines, different order" % os.path.basename(a))
        elif sa != sb:
            import difflib
            d = [x for x in difflib.unified_diff(sa, sb, lineterm="", n=0) if not x.startswith(("---", "+++", "@@"))]
            errs.append("text differs (%d lines): %s" % (len(d), " | ".join(d[:6])))
    if fmt in ("STL", "PLY"):
        da, db = D.detect(a)["info"][0], D.detect(b)["info"][0]
        if da != db:
            errs.append("encoding %s -> %s" % (da, db))
    if fmt == "GLTF":
        ja, _ = D._read_gltf_json(a)
        jb, _ = D._read_gltf_json(b)
        attrs = lambda j: sorted({k for m in j.get("meshes", []) for p in m["primitives"] for k in p["attributes"]})
        if attrs(ja) != attrs(jb):
            errs.append("attributes %s -> %s" % (attrs(ja), attrs(jb)))
    return errs


results = {}
for fn in sorted(os.listdir(IN)):
    src = os.path.join(IN, fn)
    ext = os.path.splitext(fn)[1].lower()
    if ext not in D.EXTENSIONS or ".orig." in fn:
        continue
    fmt = D.EXTENSIONS[ext]
    dst = os.path.join(OUT, fn)
    try:
        fresh()
        plan = save_back.roundtrip_open(bpy.context, src)
        save_back.roundtrip_export(bpy.context, filepath=dst, backup=False)
        errs = cmp_fbx(src, dst) if fmt == "FBX" else cmp_generic(src, dst, fmt)
        results[fn] = {"ok": not errs, "errors": errs, "info": plan["info"]}
    except Exception as e:
        results[fn] = {"ok": False, "errors": ["EXC " + repr(e), traceback.format_exc()[-1500:]]}

print("RESULTS_JSON " + json.dumps(results, ensure_ascii=False))


# ---------------- edit scenario: delete vertices, save back in place
import shutil
import bmesh
edit = {}
for fn in ("maya_cm_yup.fbx", "plain.obj", "model.glb", "yup_cm.usda"):
    src = os.path.join(IN, fn)
    work = os.path.join(OUT, "edit_" + fn)
    shutil.copy2(src, work)
    if fn.endswith(".obj"):
        shutil.copy2(os.path.join(IN, "plain.mtl"), os.path.join(OUT, "plain.mtl"))
    try:
        before = len(world_verts(src, D.EXTENSIONS[os.path.splitext(fn)[1]])) if not fn.endswith(".fbx") else None
        fresh()
        save_back.roundtrip_open(bpy.context, work)
        ob = next(o for o in bpy.context.scene.objects if o.type == "MESH" and "Floor" in o.name)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=bm.verts[:3], context="VERTS")
        bmesh.update_edit_mesh(ob.data)
        save_back.roundtrip_export(bpy.context)
        root, ext = os.path.splitext(work)
        has_bak = os.path.exists(root + ".orig" + ext + "~")
        if fn.endswith(".fbx"):
            g0, _, x0 = fbx_dump(src)
            g1, _, x1 = fbx_dump(work)
            g0.pop("stacks"); g1.pop("stacks")
            n0 = sum(len(v) for v in x0.values()); n1 = sum(len(v) for v in x1.values())
            edit[fn] = {"ok": has_bak and g0 == g1 and n1 == n0 - 3, "verts": (n0, n1), "bak": has_bak, "gs_same": g0 == g1}
        else:
            after = len(world_verts(work, D.EXTENSIONS[os.path.splitext(fn)[1]]))
            edit[fn] = {"ok": has_bak and after == before - 3, "verts": (before, after), "bak": has_bak}
    except Exception as e:
        edit[fn] = {"ok": False, "err": traceback.format_exc()[-800:]}
print("EDIT_JSON " + json.dumps(edit))
