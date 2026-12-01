# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a 3D file's metadata and work out import + export settings that
round-trip it as closely as Blender allows.

Every detector returns a Plan:
    fmt            short format id ("FBX", "OBJ", ...)
    import_op      bpy.ops path of the importer
    import_params  kwargs for the importer
    export_op      bpy.ops path of the exporter
    export_params  kwargs for the exporter
    scene_setup    dict applied to the scene before import (units)
    info           list of (label, value) facts read from the file
    notes          list of human readable warnings / limits
"""

import json
import os
import struct


class Unsupported(Exception):
    """args: (template, *values) so the message can be translated."""


def _note(notes, template, *args):
    notes.append([template, list(args)])


def _plan(fmt, import_op, export_op):
    return {
        "fmt": fmt,
        "import_op": import_op,
        "import_params": {},
        "export_op": export_op,
        "export_params": {},
        "scene_setup": {},
        "info": [],
        "notes": [],
        "post_import": [],
        "post_export": {},
        "extra_files": [],
    }


EXTENSIONS = {
    ".fbx": "FBX",
    ".obj": "OBJ",
    ".gltf": "GLTF",
    ".glb": "GLTF",
    ".usd": "USD",
    ".usda": "USD",
    ".usdc": "USD",
    ".usdz": "USD",
    ".stl": "STL",
    ".ply": "PLY",
    ".abc": "ABC",
}


def detect(path):
    ext = os.path.splitext(path)[1].lower()
    fmt = EXTENSIONS.get(ext)
    if fmt is None:
        raise Unsupported("Format %s is not supported", ext)
    return {
        "FBX": detect_fbx,
        "OBJ": detect_obj,
        "GLTF": detect_gltf,
        "USD": detect_usd,
        "STL": detect_stl,
        "PLY": detect_ply,
        "ABC": detect_abc,
    }[fmt](path)


# --------------------------------------------------------------------------
# FBX
# --------------------------------------------------------------------------

def _child(elem, name):
    for c in elem.elems:
        if c.id == name:
            return c
    return None


def _children(elem, name):
    return [c for c in elem.elems if c.id == name]


def _p70(elem):
    """Properties70 -> {name: (type, flags, values)}"""
    out = {}
    if elem is None:
        return out
    props = _child(elem, b"Properties70")
    if props is None:
        return out
    for p in props.elems:
        if p.id != b"P" or len(p.props) < 4:
            continue
        out[p.props[0]] = (p.props[1], p.props[3], p.props[4:])
    return out


def _s(v):
    if isinstance(v, bytes):
        return v.split(b"\x00\x01")[0].decode("utf-8", "replace")
    return str(v)


def _fbx_first_value(p70, key, default=None):
    v = p70.get(key)
    if v is None or not v[2]:
        return default
    return v[2][0]


def detect_fbx(path):
    with open(path, "rb") as f:
        head = f.read(32)
    if not head.startswith(b"Kaydara FBX Binary"):
        raise Unsupported(
            "This is an ASCII FBX. Blender's importer reads binary FBX only, "
            "so this file cannot be opened."
        )

    from io_scene_fbx import parse_fbx
    from io_scene_fbx.fbx_utils import RIGHT_HAND_AXES

    root, version = parse_fbx.parse(path)
    plan = _plan("FBX", "import_scene.fbx", "export_scene.fbx")
    info, notes = plan["info"], plan["notes"]

    # ---- header / creator
    creator = _child(root, b"Creator")
    creator = _s(creator.props[0]) if creator is not None and creator.props else "?"
    app = ""
    hdr = _child(root, b"FBXHeaderExtension")
    if hdr is not None:
        si = _child(hdr, b"SceneInfo")
        sp = _p70(si)
        app_name = _fbx_first_value(sp, b"Original|ApplicationName")
        app_ver = _fbx_first_value(sp, b"Original|ApplicationVersion")
        if app_name:
            app = "%s %s" % (_s(app_name), _s(app_ver or ""))
    info.append(("FBX version", str(version)))
    info.append(("Created with", app.strip() or creator))
    if version != 7400:
        _note(notes,
            "Blender writes FBX 7.4 (7400) only, the source is version %d. "
            "Most engines read both.", version
        )

    # ---- axes + units
    gs = _p70(_child(root, b"GlobalSettings"))

    def gi(key, default):
        return int(_fbx_first_value(gs, key, default))

    up = (gi(b"UpAxis", 2), gi(b"UpAxisSign", 1))
    front = (gi(b"FrontAxis", 1), gi(b"FrontAxisSign", 1))
    coord = (gi(b"CoordAxis", 0), gi(b"CoordAxisSign", 1))
    inv = {v: k for k, v in RIGHT_HAND_AXES.items()}
    axes = inv.get((up, front, coord))
    if axes is None:
        axes = ("Z", "Y")
        _note(notes,
            "File axes (up=%s, front=%s, coord=%s) are left-handed or unusual. "
            "Blender's importer falls back to Z-up, the export does the same "
            "so coordinates still match.", str(up), str(front), str(coord)
        )
    axis_up, axis_forward = axes
    unit = float(_fbx_first_value(gs, b"UnitScaleFactor", 1.0))
    unit_org = float(_fbx_first_value(gs, b"OriginalUnitScaleFactor", unit))
    info.append(("Up / Forward", "%s / %s" % (axis_up, axis_forward)))
    info.append(("UnitScaleFactor (cm per unit)", "%g" % unit))
    if abs(unit_org - unit) > 1e-9:
        _note(notes,
            "OriginalUnitScaleFactor=%g differs from UnitScaleFactor=%g, "
            "Blender writes both as %g.", unit_org, unit, unit
        )

    # Scene units chosen so 1 Blender unit == 1 file unit: the importer then
    # does not rescale anything, and the exporter writes the same
    # UnitScaleFactor back with geometry untouched (FBX_SCALE_ALL).
    plan["scene_setup"].update({"unit_system": "METRIC", "scale_length": unit / 100.0})

    # ---- objects
    objs = _child(root, b"Objects")
    model_types = set()
    leaf_bones = False
    custom_props = False
    tris_only = True
    any_poly = False
    smoothing = "OFF"
    tangents = False
    colors = False
    embedded = False
    n_geom = 0
    has_skin = False
    if objs is not None:
        for e in objs.elems:
            if e.id == b"Model" and len(e.props) >= 3:
                t = _s(e.props[2])
                name = _s(e.props[1])
                model_types.add(t)
                if t in ("LimbNode", "Limb", "Root") and name.lower().endswith("_end"):
                    leaf_bones = True
                for _k, (_t, flags, _v) in _p70(e).items():
                    if b"U" in flags:
                        custom_props = True
            elif e.id == b"Geometry" and len(e.props) >= 3 and _s(e.props[2]) == "Mesh":
                n_geom += 1
                pvi = _child(e, b"PolygonVertexIndex")
                if pvi is not None and pvi.props:
                    arr = pvi.props[0]
                    count = 0
                    for idx in arr:
                        count += 1
                        if idx < 0:
                            any_poly = True
                            if count != 3:
                                tris_only = False
                                break
                            count = 0
                for le in _children(e, b"LayerElementSmoothing"):
                    mit = _child(le, b"MappingInformationType")
                    mit = _s(mit.props[0]) if mit is not None else ""
                    data = _child(le, b"Smoothing")
                    vals = data.props[0] if data is not None and data.props else []
                    if mit == "ByEdge":
                        smoothing = "EDGE"
                    elif mit == "ByPolygon":
                        big = any(v > 1 for v in vals)
                        smoothing = "SMOOTH_GROUP" if big else ("FACE" if smoothing == "OFF" else smoothing)
                if _children(e, b"LayerElementTangent") or _children(e, b"LayerElementBinormal"):
                    tangents = True
                if _children(e, b"LayerElementColor"):
                    colors = True
            elif e.id == b"Video":
                c = _child(e, b"Content")
                if c is not None and c.props and c.props[0]:
                    embedded = True
            elif e.id == b"Deformer" and len(e.props) >= 3 and _s(e.props[2]) == "Skin":
                has_skin = True

    anim_curves = 0
    stacks = 0
    stack_names = []
    if objs is not None:
        anim_curves = len(_children(objs, b"AnimationCurve"))
        stack_names = [_s(e.props[1]) for e in _children(objs, b"AnimationStack") if len(e.props) > 1]
        stacks = len(stack_names)
    if anim_curves and stacks == 1:
        # A single take is written under the scene's name: keep the take name.
        plan["scene_setup"]["scene_name"] = stack_names[0]

    type_map = {
        "Mesh": "MESH",
        "LimbNode": "ARMATURE",
        "Limb": "ARMATURE",
        "Root": "ARMATURE",
        "Null": "EMPTY",
        "Camera": "CAMERA",
        "Light": "LIGHT",
    }
    object_types = {type_map.get(t, "OTHER") for t in model_types} or {"MESH"}

    info.append(("Meshes", str(n_geom)))
    info.append(("Object types", ", ".join(sorted(model_types)) or "-"))
    info.append(("Smoothing", smoothing))
    info.append(("Triangles only", "yes" if (tris_only and any_poly) else "no"))
    info.append(("Tangents", "yes" if tangents else "no"))
    info.append(("Vertex colors", "yes" if colors else "no"))
    info.append(("Animation curves", str(anim_curves)))
    info.append(("Takes", ", ".join(stack_names) or "-"))
    info.append(("Skinning", "yes" if has_skin else "no"))
    info.append(("Leaf bones (_end)", "yes" if leaf_bones else "no"))
    info.append(("Embedded textures", "yes" if embedded else "no"))

    plan["import_params"] = {
        "use_manual_orientation": False,
        "global_scale": 1.0,
        "bake_space_transform": False,
        "use_custom_normals": True,
        "colors_type": "SRGB",
        "use_anim": True,
        "use_custom_props": True,
        "ignore_leaf_bones": leaf_bones,
        "automatic_bone_orientation": False,
        "primary_bone_axis": "Y",
        "secondary_bone_axis": "X",
    }
    ep = {
        "use_selection": False,
        "global_scale": 1.0,
        "apply_unit_scale": True,
        "apply_scale_options": "FBX_SCALE_ALL",
        "use_space_transform": True,
        "bake_space_transform": False,
        "axis_forward": axis_forward,
        "axis_up": axis_up,
        "object_types": object_types,
        "use_mesh_modifiers": True,
        "mesh_smooth_type": smoothing,
        "colors_type": "SRGB" if colors else "NONE",
        "use_tspace": tangents,
        "use_triangles": bool(tris_only and any_poly),
        "use_custom_props": custom_props,
        "add_leaf_bones": leaf_bones,
        "primary_bone_axis": "Y",
        "secondary_bone_axis": "X",
        "armature_nodetype": "NULL",
        "bake_anim": anim_curves > 0,
        "bake_anim_use_all_actions": stacks > 1,
        "bake_anim_use_nla_strips": False,
        "path_mode": "COPY" if embedded else "AUTO",
        "embed_textures": embedded,
    }
    plan["export_params"] = ep

    if tris_only and any_poly:
        _note(notes,
            "With triangulation Blender adds a .001/.002 suffix to Geometry node "
            "names (object names stay the same)."
        )
    if stacks > 1:
        _note(notes, "Several takes: Blender names them 'Object|Action', take names may change.")
    if "ARMATURE" in object_types:
        _note(notes,
            "The file has a skeleton. Blender adds an armature object, so an "
            "extra root node may appear in the hierarchy (Blender limitation)."
        )
    _note(notes,
        "Maya/Max pivots (RotationPivot/ScalingPivot, pre/post rotation) are baked "
        "into plain transforms: world-space vertex positions stay the same, "
        "but the pivot fields in the file become zero."
    )
    return plan


# --------------------------------------------------------------------------
# OBJ
# --------------------------------------------------------------------------

def _decimals(tok):
    if "e" in tok or "E" in tok:
        return None
    return len(tok.split(".", 1)[1]) if "." in tok else 0


def detect_obj(path):
    plan = _plan("OBJ", "wm.obj_import", "wm.obj_export")
    info, notes = plan["info"], plan["notes"]
    header = []
    in_header = True
    has_vn = has_vt = has_mtl = has_o = has_g = has_colors = has_usemtl = False
    smooth_vals = set()
    tris_only = True
    n_v = n_f = 0
    mtllibs = []
    o_to_g = {}
    o_order, g_order = [], []
    obj_s = {}
    cur_g = None
    cur_o = None
    prec = {"v": set(), "vt": set(), "vn": set()}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line or line[0] in "\n\r":
                continue
            c = line[0]
            if c == "#":
                if in_header and len(header) < 200:
                    header.append(line.rstrip("\r\n"))
                continue
            in_header = False
            if c == "v":
                parts = line.split()
                key = parts[0]
                if key in prec and len(prec[key]) < 8 and len(parts) > 1:
                    for tok in parts[1:4]:
                        prec[key].add(_decimals(tok))
                if key == "v":
                    n_v += 1
                    if n_v < 50 and len(parts) >= 7:
                        has_colors = True
                elif key == "vn":
                    has_vn = True
                elif key == "vt":
                    has_vt = True
            elif c == "f":
                n_f += 1
                if tris_only and len(line.split()) != 4:
                    tris_only = False
            elif c == "s":
                parts = line.split()
                if len(parts) > 1:
                    smooth_vals.add(parts[1].lower())
                    owner = cur_g if (cur_o is None) else cur_o
                    if owner is not None:
                        obj_s.setdefault(owner, parts[1])
            elif c == "o" and line[1] in " \t":
                has_o = True
                cur_o = line[2:].strip()
                o_order.append(cur_o)
            elif c == "g" and line[1] in " \t":
                has_g = True
                cur_g = line[2:].strip()
                if line[2:].strip() not in g_order:
                    g_order.append(line[2:].strip())
                if cur_o is not None and cur_o not in o_to_g:
                    o_to_g[cur_o] = line[2:].strip()
            elif line.startswith("mtllib"):
                has_mtl = True
                mtllibs.append(line.split(None, 1)[1].strip())
            elif line.startswith("usemtl"):
                has_usemtl = True

    # "s 0"/"s 1" only = plain flat/smooth flags, which Blender writes on its
    # own; real smoothing groups only when other numbers appear.
    smooth_on = bool(smooth_vals - {"off", "0", "1", "on"})
    bitflags = False
    try:
        nums = [int(v) for v in smooth_vals if v not in ("off",)]
        bitflags = any(n > 1 for n in nums) and all(n & (n - 1) == 0 for n in nums if n)
    except ValueError:
        pass

    def one_prec(k):
        vals = prec[k]
        return next(iter(vals)) if len(vals) == 1 and None not in vals else None

    precs = {k: one_prec(k) for k in prec}

    gen = " / ".join(h.lstrip("# ") for h in header[:2]) if header else "-"
    info += [
        ("Header", gen[:80]),
        ("Vertices / faces", "%d / %d" % (n_v, n_f)),
        ("Normals (vn)", "yes" if has_vn else "no"),
        ("UV (vt)", "yes" if has_vt else "no"),
        ("Vertex colors", "yes" if has_colors else "no"),
        ("Materials", ("mtllib: " + ", ".join(mtllibs)) if mtllibs else ("usemtl only" if has_usemtl else "no")),
        ("Smoothing groups", "yes" if smooth_on else ("s 0/off" if smooth_vals else "no")),
        ("Objects (o)", "yes" if has_o else "no"),
        ("Groups (g)", "yes" if has_g else "no"),
        ("Decimals v / vt / vn", " / ".join(str(precs[k]) if prec[k] else "-" for k in ("v", "vt", "vn"))),
        ("Triangles only", "yes" if tris_only and n_f else "no"),
    ]
    split_groups = has_g and not has_o
    plan["import_params"] = {
        "forward_axis": "NEGATIVE_Z",
        "up_axis": "Y",
        "global_scale": 1.0,
        "use_split_objects": True,
        "use_split_groups": split_groups,
        "import_vertex_groups": False,
        "validate_meshes": False,
    }
    plan["export_params"] = {
        "forward_axis": "NEGATIVE_Z",
        "up_axis": "Y",
        "global_scale": 1.0,
        "apply_modifiers": True,
        "apply_transform": True,
        "export_selected_objects": False,
        "export_uv": has_vt,
        "export_normals": has_vn,
        "export_colors": has_colors,
        "export_materials": has_mtl or has_usemtl,
        "path_mode": "AUTO",
        "export_triangulated_mesh": bool(tris_only and n_f),
        "export_object_groups": False,
        "export_smooth_groups": smooth_on,
        "smooth_group_bitflags": bitflags,
    }
    # Blender's OBJ writer differs from most others in layout; this spec lets
    # obj_fix.py make the written file look like the original again.
    plan["post_export"] = {
        "obj": {
            "header": header,
            "o_to_g": o_to_g,
            "g_only": split_groups,
            "keep_s": bool(smooth_vals),
            "strip_mtllib": has_usemtl and not has_mtl,
            "precision": precs,
            "order": g_order if split_groups else o_order,
            "obj_s": obj_s if not smooth_on else {},
        }
    }
    plan["extra_files"] = [os.path.join(os.path.dirname(path), m) for m in mtllibs]
    _note(notes,
        "OBJ has no axes or units. Import and export use the same axes "
        "(-Z forward, Y up) and scale 1, so coordinates come back unchanged."
    )
    _note(notes,
        "After export the file is rewritten to match the original: header comments, "
        "o/g, s and mtllib lines, object order, number formatting."
    )
    _note(notes, "vt/vn numbering may change: Blender merges identical UVs and normals.")
    if has_mtl:
        _note(notes, "The .mtl is rewritten together with the .obj (original copied to .orig.mtl~).")
    return plan


# --------------------------------------------------------------------------
# glTF / GLB
# --------------------------------------------------------------------------

def _read_gltf_json(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"glTF":
        _magic, _ver, _length = struct.unpack_from("<4sII", data, 0)
        clen, ctype = struct.unpack_from("<II", data, 12)
        return json.loads(data[20:20 + clen].decode("utf-8")), True
    return json.loads(data.decode("utf-8")), False


def detect_gltf(path):
    plan = _plan("GLTF", "import_scene.gltf", "export_scene.gltf")
    info, notes = plan["info"], plan["notes"]
    j, is_glb = _read_gltf_json(path)
    asset = j.get("asset", {})
    used = set(j.get("extensionsUsed", []))
    meshes = j.get("meshes", [])
    attrs = set()
    has_targets = False
    modes = set()
    for m in meshes:
        for p in m.get("primitives", []):
            attrs.update(p.get("attributes", {}).keys())
            if p.get("targets"):
                has_targets = True
            modes.add(p.get("mode", 4))
    has_uv = any(a.startswith("TEXCOORD_") for a in attrs)
    has_col = any(a.startswith("COLOR_") for a in attrs)
    custom_attrs = any(a.startswith("_") for a in attrs)
    buffers = j.get("buffers", [])
    if is_glb:
        fmt = "GLB"
    elif buffers and all(str(b.get("uri", "")).startswith("data:") for b in buffers):
        fmt = "GLTF_EMBEDDED"
    else:
        fmt = "GLTF_SEPARATE"
    images = j.get("images", [])
    mimes = {i.get("mimeType") or os.path.splitext(i.get("uri", ""))[1] for i in images}

    def has_extras():
        for key in ("nodes", "meshes", "materials", "scenes"):
            for it in j.get(key, []):
                if it.get("extras"):
                    return True
        return False

    info += [
        ("Generator", asset.get("generator", "?")),
        ("Format", fmt),
        ("Axes / units", "Y-up, meters (glTF standard)"),
        ("Vertex attributes", ", ".join(sorted(attrs)) or "-"),
        ("Extensions", ", ".join(sorted(used)) or "-"),
        ("Animations", str(len(j.get("animations", [])))),
        ("Skins", str(len(j.get("skins", [])))),
        ("Morph targets", "yes" if has_targets else "no"),
        ("Images", "%d (%s)" % (len(images), ", ".join(sorted(m for m in mimes if m)) or "-")),
    ]

    plan["import_params"] = {
        "merge_vertices": False,
        "import_shading": "NORMALS",
        "import_pack_images": fmt != "GLTF_SEPARATE",
        "guess_original_bind_pose": True,
        "import_scene_extras": True,
    }
    ep = {
        "export_format": fmt,
        "export_yup": True,
        "use_selection": False,
        "export_texcoords": has_uv,
        "export_normals": "NORMAL" in attrs,
        "export_tangents": "TANGENT" in attrs,
        "export_vertex_color": "ACTIVE" if has_col else "NONE",
        "export_attributes": custom_attrs,
        "export_materials": "EXPORT" if j.get("materials") else "NONE",
        "export_image_format": "AUTO",
        "export_keep_originals": fmt == "GLTF_SEPARATE",
        "export_draco_mesh_compression_enable": "KHR_draco_mesh_compression" in used,
        "export_animations": bool(j.get("animations")),
        "export_skins": bool(j.get("skins")),
        "export_morph": has_targets,
        "export_cameras": bool(j.get("cameras")),
        "export_lights": "KHR_lights_punctual" in used,
        "export_extras": has_extras(),
        "export_gpu_instances": "EXT_mesh_gpu_instancing" in used,
        "use_mesh_edges": 1 in modes,
        "use_mesh_vertices": 0 in modes,
        "export_copyright": asset.get("copyright", ""),
        "export_apply": False,
    }
    if "EXT_texture_webp" in used:
        ep["export_image_format"] = "WEBP"
    plan["export_params"] = ep
    if "KHR_mesh_quantization" in used or "EXT_meshopt_compression" in used:
        _note(notes, "Quantization/meshopt from the source is not reproduced: the file will be float32.")
    _note(notes,
        "glTF is always Y-up in meters, so axes and scale match. "
        "Blender may change vertex order and primitive splitting."
    )
    return plan


# --------------------------------------------------------------------------
# USD
# --------------------------------------------------------------------------

_USD_UNITS = {
    1.0: "METERS",
    1000.0: "KILOMETERS",
    0.01: "CENTIMETERS",
    0.001: "MILLIMETERS",
    0.0254: "INCHES",
    0.3048: "FEET",
    0.9144: "YARDS",
}


def detect_usd(path):
    plan = _plan("USD", "wm.usd_import", "wm.usd_export")
    info, notes = plan["info"], plan["notes"]
    from pxr import Usd, UsdGeom, UsdShade

    stage = Usd.Stage.Open(path)
    up = UsdGeom.GetStageUpAxis(stage)
    mpu = float(UsdGeom.GetStageMetersPerUnit(stage))
    dp = stage.GetDefaultPrim()
    layer = stage.GetRootLayer()
    try:
        fmt_id = layer.GetFileFormat().formatId
    except Exception:
        fmt_id = os.path.splitext(path)[1][1:]
    has_anim = stage.HasAuthoredTimeCodeRange()
    tris_only = True
    any_mesh = False
    has_normals = False
    uv_names = set()
    has_mat = False
    xform_kinds = set()
    for prim in stage.Traverse():
        if prim.IsA(UsdGeom.Mesh):
            any_mesh = True
            mesh = UsdGeom.Mesh(prim)
            counts = mesh.GetFaceVertexCountsAttr().Get()
            if counts and any(c != 3 for c in counts):
                tris_only = False
            if mesh.GetNormalsAttr().HasAuthoredValue():
                has_normals = True
            pv = UsdGeom.PrimvarsAPI(prim)
            for p in pv.GetPrimvars():
                if p.GetTypeName().role == "TextureCoordinate" or str(p.GetTypeName()) == "texCoord2f[]":
                    uv_names.add(p.GetPrimvarName())
                if p.GetPrimvarName() == "normals":
                    has_normals = True
        if prim.IsA(UsdShade.Material):
            has_mat = True
        if prim.IsA(UsdGeom.Xformable) and len(xform_kinds) < 50:
            ops = UsdGeom.Xformable(prim).GetOrderedXformOps()
            if ops:
                names = tuple(o.GetOpType() for o in ops)
                xform_kinds.add(names)

    T = UsdGeom.XformOp
    xform_mode = "TRS"
    flat = {t for k in xform_kinds for t in k}
    if flat == {T.TypeTransform}:
        xform_mode = "MAT"
    elif T.TypeOrient in flat:
        xform_mode = "TOS"

    unit_enum = "CUSTOM"
    for k, v in _USD_UNITS.items():
        if abs(k - mpu) < 1e-9:
            unit_enum = v

    info += [
        ("File", fmt_id),
        ("upAxis", up),
        ("metersPerUnit", "%g" % mpu),
        ("defaultPrim", dp.GetPath().pathString if dp else "-"),
        ("Animation", "yes" if has_anim else "no"),
        ("UV primvars", ", ".join(sorted(uv_names)) or "-"),
        ("Normals", "yes" if has_normals else "no"),
        ("Materials", "yes" if has_mat else "no"),
        ("xformOps", xform_mode),
        ("Triangles only", "yes" if (tris_only and any_mesh) else "no"),
    ]

    plan["import_params"] = {
        "scale": 1.0,
        "apply_unit_conversion_scale": True,
        "import_materials": True,
        "merge_parent_xform": True,
        "import_all_materials": False,
    }
    ep = {
        "selected_objects_only": False,
        "export_animation": bool(has_anim),
        "export_uvmaps": bool(uv_names),
        "rename_uvmaps": "st" in uv_names,
        "export_normals": has_normals,
        "export_materials": has_mat,
        "evaluation_mode": "VIEWPORT",
        "convert_orientation": up == "Y",
        "export_global_forward_selection": "NEGATIVE_Z",
        "export_global_up_selection": "Y",
        "xform_op_mode": xform_mode,
        "root_prim_path": dp.GetPath().pathString if dp else "",
        "convert_scene_units": unit_enum,
        "meters_per_unit": mpu,
        "triangulate_meshes": bool(tris_only and any_mesh),
        "merge_parent_xform": True,
        "author_blender_name": False,
    }
    plan["export_params"] = ep
    if fmt_id == "usda" and path.lower().endswith(".usd"):
        _note(notes, "The source is text (usda) with a .usd extension, Blender will write binary usdc.")
    _note(notes,
        "USD composition (references, payloads, variants, layers) is "
        "flattened into a single layer by Blender."
    )
    return plan


# --------------------------------------------------------------------------
# STL / PLY / ABC
# --------------------------------------------------------------------------

def detect_stl(path):
    plan = _plan("STL", "wm.stl_import", "wm.stl_export")
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        head = f.read(84)
    is_binary = True
    if len(head) >= 84:
        n = struct.unpack_from("<I", head, 80)[0]
        is_binary = (84 + 50 * n) == size
    else:
        is_binary = False
    if not is_binary and not head.lstrip().lower().startswith(b"solid"):
        is_binary = True
    plan["info"] += [("Encoding", "binary" if is_binary else "ASCII")]
    plan["import_params"] = {"forward_axis": "Y", "up_axis": "Z", "global_scale": 1.0, "use_scene_unit": False}
    plan["export_params"] = {
        "forward_axis": "Y",
        "up_axis": "Z",
        "global_scale": 1.0,
        "use_scene_unit": False,
        "ascii_format": not is_binary,
        "apply_modifiers": True,
        "use_batch": False,
    }
    _note(plan["notes"], "STL has no axes or units: import and export use the same axes, coordinates are kept.")
    return plan


def detect_ply(path):
    plan = _plan("PLY", "wm.ply_import", "wm.ply_export")
    with open(path, "rb") as f:
        head = b""
        while b"end_header" not in head and len(head) < 65536:
            chunk = f.readline()
            if not chunk:
                break
            head += chunk
    lines = head.decode("ascii", "replace").splitlines()
    fmt = "ascii"
    vprops = []
    element = None
    for ln in lines:
        p = ln.split()
        if not p:
            continue
        if p[0] == "format":
            fmt = p[1]
        elif p[0] == "element":
            element = p[1]
        elif p[0] == "property" and element == "vertex":
            vprops.append(p[-1])
    known = {"x", "y", "z", "nx", "ny", "nz", "s", "t", "u", "v", "texture_u", "texture_v",
             "red", "green", "blue", "alpha"}
    has_n = "nx" in vprops
    has_uv = bool({"s", "u", "texture_u"} & set(vprops))
    has_col = "red" in vprops
    extra = [p for p in vprops if p not in known]
    plan["info"] += [
        ("Encoding", fmt),
        ("Vertex properties", ", ".join(vprops)),
    ]
    plan["import_params"] = {"forward_axis": "Y", "up_axis": "Z", "global_scale": 1.0,
                             "merge_verts": False, "import_colors": "SRGB", "import_attributes": True}
    plan["export_params"] = {
        "forward_axis": "Y",
        "up_axis": "Z",
        "global_scale": 1.0,
        "apply_modifiers": True,
        "export_selected_objects": False,
        "export_uv": has_uv,
        "export_normals": has_n,
        "export_colors": "SRGB" if has_col else "NONE",
        "export_attributes": bool(extra),
        "export_triangulated_mesh": False,
        "ascii_format": fmt == "ascii",
    }
    plan["post_import"].append("tris_only:export_triangulated_mesh")
    return plan


def detect_abc(path):
    plan = _plan("ABC", "wm.alembic_import", "wm.alembic_export")
    plan["import_params"] = {}
    plan["export_params"] = {"selected": False}
    _note(plan["notes"], "Alembic: Blender always writes Y-up meters. Minimal settings detection.")
    return plan
