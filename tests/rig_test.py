# blender -b --factory-startup --python rig_test.py -- REPO_ROOT OUT_DIR
# Skinned + animated + shape-keyed character: export in several "DCC" flavours,
# open with Save Back, save back, compare skeleton, weights, morphs, animation.
import json
import math
import os
import sys
import traceback

import bpy

args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, args[0])
OUT = args[1]
os.makedirs(OUT, exist_ok=True)

import save_back
save_back.register()
from save_back import detect as D


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.3, depth=3, location=(0, 0, 1.5))
    body = bpy.context.object
    body.name = "Body"
    body.data.name = "BodyMesh"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.loopcut_slide(MESH_OT_loopcut={"number_cuts": 8, "edge_index": 1})
    bpy.ops.object.mode_set(mode="OBJECT")
    body.shape_key_add(name="Basis")
    sk = body.shape_key_add(name="Bulge")
    for i, v in enumerate(sk.data):
        if 1.0 < v.co.z < 2.0:
            v.co.x *= 1.5
    bpy.ops.object.armature_add(location=(0, 0, 0))
    arm = bpy.context.object
    arm.name = "Rig"
    arm.data.name = "RigData"
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    b0 = eb[0]
    b0.name = "Root"
    b0.head, b0.tail = (0, 0, 0), (0, 0, 1)
    b1 = eb.new("Spine")
    b1.head, b1.tail, b1.parent, b1.use_connect = (0, 0, 1), (0, 0, 2), b0, True
    b2 = eb.new("Head")
    b2.head, b2.tail, b2.parent, b2.use_connect = (0, 0, 2), (0, 0, 3), b1, True
    bpy.ops.object.mode_set(mode="OBJECT")
    body.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    # animation
    bpy.ops.object.mode_set(mode="POSE")
    pb = arm.pose.bones["Spine"]
    pb.rotation_mode = "XYZ"
    for f, ang in ((1, 0), (10, 30), (20, 0)):
        pb.rotation_euler = (math.radians(ang), 0, 0)
        pb.keyframe_insert("rotation_euler", frame=f)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.animation_data.action.name = "Bend"
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 20
    bpy.context.scene.frame_set(1)
    return arm, body


def export_variants():
    files = []
    build()
    bpy.context.scene.unit_settings.scale_length = 0.01
    p = os.path.join(OUT, "rig_maya_cm.fbx")
    bpy.ops.export_scene.fbx(filepath=p, axis_up="Y", axis_forward="-Z", apply_scale_options="FBX_SCALE_ALL",
                             add_leaf_bones=True, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False)
    files.append(p)
    build()
    p = os.path.join(OUT, "rig_unity.fbx")
    bpy.ops.export_scene.fbx(filepath=p, axis_up="Y", axis_forward="-Z", apply_scale_options="FBX_SCALE_ALL",
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, mesh_smooth_type="FACE")
    files.append(p)
    build()
    p = os.path.join(OUT, "rig.glb")
    bpy.ops.export_scene.gltf(filepath=p, export_format="GLB")
    files.append(p)
    return files


# ---------------- FBX dump
def fbx_dump(path):
    from io_scene_fbx import parse_fbx
    root, _ = parse_fbx.parse(path)
    objs = D._child(root, b"Objects")
    models, clusters, shapes, stacks, curves = {}, {}, [], [], 0
    id2name = {}
    for e in objs.elems:
        nm = D._s(e.props[1]) if len(e.props) > 1 else ""
        id2name[e.props[0]] = (e.id, nm)
        if e.id == b"Model":
            models[nm] = D._s(e.props[2])
        elif e.id == b"Deformer" and D._s(e.props[2]) == "Cluster":
            idx = D._child(e, b"Indexes")
            w = D._child(e, b"Weights")
            clusters[e.props[0]] = (list(idx.props[0]) if idx is not None else [],
                                    list(w.props[0]) if w is not None else [])
        elif e.id == b"Deformer" and D._s(e.props[2]) == "BlendShapeChannel":
            shapes.append(nm)
        elif e.id == b"AnimationStack":
            stacks.append(nm)
        elif e.id == b"AnimationCurve":
            curves += 1
    # cluster -> bone name via connections (bone Model OO-connected to cluster)
    conns = D._child(root, b"Connections")
    by_bone = {}
    for c in conns.elems:
        if c.props[0] == "OO" or c.props[0] == b"OO":
            src, dst = c.props[1], c.props[2]
            if dst in clusters and id2name.get(src, (None,))[0] == b"Model":
                idx, w = clusters[dst]
                by_bone[id2name[src][1]] = sorted(zip(idx, [round(x, 3) for x in w]))
    return {"models": models, "weights": by_bone, "shapes": sorted(shapes),
            "stacks": sorted(stacks), "curves": curves}


def cmp_fbx(a, b):
    A, B = fbx_dump(a), fbx_dump(b)
    errs = []
    if A["models"] != B["models"]:
        errs.append("models %s -> %s" % (sorted(A["models"].items()), sorted(B["models"].items())))
    for bone, wa in A["weights"].items():
        wb = B["weights"].get(bone)
        if wb is None:
            errs.append("weights for %s missing" % bone)
        elif wa != wb:
            diff = sum(1 for x, y in zip(wa, wb) if x != y) + abs(len(wa) - len(wb))
            errs.append("weights %s differ (%d of %d)" % (bone, diff, len(wa)))
    if set(B["weights"]) - set(A["weights"]):
        errs.append("extra clusters %s" % sorted(set(B["weights"]) - set(A["weights"])))
    for k in ("shapes", "stacks"):
        if A[k] != B[k]:
            errs.append("%s %s -> %s" % (k, A[k], B[k]))
    if (A["curves"] > 0) != (B["curves"] > 0):
        errs.append("anim curves %d -> %d" % (A["curves"], B["curves"]))
    return errs, {k: (len(A[k]) if hasattr(A[k], "__len__") else A[k]) for k in A}


def cmp_gltf(a, b):
    ja, _ = D._read_gltf_json(a)
    jb, _ = D._read_gltf_json(b)
    errs = []
    names = lambda j: sorted(n.get("name", "") for n in j.get("nodes", []))
    if names(ja) != names(jb):
        errs.append("nodes %s -> %s" % (names(ja), names(jb)))
    joints = lambda j: [sorted(j["nodes"][i].get("name", "") for i in s["joints"]) for s in j.get("skins", [])]
    if joints(ja) != joints(jb):
        errs.append("skins %s -> %s" % (joints(ja), joints(jb)))
    attrs = lambda j: sorted({k for m in j.get("meshes", []) for p in m["primitives"] for k in p["attributes"]})
    if attrs(ja) != attrs(jb):
        errs.append("attributes %s -> %s" % (attrs(ja), attrs(jb)))
    morph = lambda j: [m.get("extras", {}).get("targetNames") for m in j.get("meshes", [])]
    if morph(ja) != morph(jb):
        errs.append("morphs %s -> %s" % (morph(ja), morph(jb)))
    anims = lambda j: sorted((a.get("name"), len(a["channels"])) for a in j.get("animations", []))
    if anims(ja) != anims(jb):
        errs.append("animations %s -> %s" % (anims(ja), anims(jb)))
    return errs, {"nodes": len(ja.get("nodes", [])), "skins": joints(ja), "anims": anims(ja)}


def world_weights(path):
    """Import with the add-on's own import settings; per-vertex weights by world position."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    save_back.roundtrip_open(bpy.context, path)
    out = {}
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        names = {g.index: g.name for g in ob.vertex_groups}
        for v in ob.data.vertices:
            key = tuple(round(c, 3) for c in (ob.matrix_world @ v.co))
            out[key] = sorted((names[g.group], round(g.weight, 2)) for g in v.groups if g.weight > 0.001)
    return out


results = {}
for src in export_variants():
    fn = os.path.basename(src)
    dst = os.path.join(OUT, "rt_" + fn)
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        plan = save_back.roundtrip_open(bpy.context, src)
        save_back.roundtrip_export(bpy.context, filepath=dst, backup=False)
        errs, summary = cmp_fbx(src, dst) if fn.endswith(".fbx") else cmp_gltf(src, dst)
        wa, wb = world_weights(src), world_weights(dst)
        bad = sum(1 for k in wa if wa[k] != wb.get(k))
        if bad:
            errs.append("per-vertex weights differ on %d/%d vertices" % (bad, len(wa)))
        results[fn] = {"ok": not errs, "errors": errs, "summary": summary,
                       "notes": [n[0] if isinstance(n, list) else n for n in plan["notes"]]}
    except Exception:
        results[fn] = {"ok": False, "errors": [traceback.format_exc()[-1200:]]}
print("RIG_JSON " + json.dumps(results, default=str))
