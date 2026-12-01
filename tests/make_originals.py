# blender -b --factory-startup --python make_originals.py -- OUTDIR
# Builds a small test scene and writes it in many formats / export settings,
# imitating files coming from different DCCs (cm Y-up, inch Z-up, Unity m...).
import math
import os
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)


def reset(scale_length=1.0):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.unit_settings.system = "METRIC"
    s.unit_settings.scale_length = scale_length

    # Box with an off-centre pivot and non-trivial transform
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    box = bpy.context.object
    box.name = "Box"
    box.data.name = "BoxMesh"
    for v in box.data.vertices:
        v.co.x += 0.7
        v.co.z += 0.3
    box.location = (1.0, 2.0, 3.0)
    box.rotation_euler = (math.radians(10), math.radians(20), math.radians(30))
    box.scale = (1.5, 1.0, 0.5)

    # Smooth-shaded child sphere with UVs
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=0.6, location=(0, 0, 2))
    sph = bpy.context.object
    sph.name = "Ball"
    sph.data.name = "BallMesh"
    bpy.ops.object.shade_smooth()
    sph.parent = box

    # Plane with a hole
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=4, y_subdivisions=4, size=3, location=(-3, 0, 0))
    pl = bpy.context.object
    pl.name = "Floor"
    pl.data.name = "FloorMesh"
    mat = bpy.data.materials.new("Mat_A")
    for ob in (box, sph, pl):
        ob.data.materials.append(mat)
    return box


def fbx(name, scale_length, up, fwd, **kw):
    reset(scale_length)
    params = dict(axis_up=up, axis_forward=fwd, apply_scale_options="FBX_SCALE_ALL")
    params.update(kw)
    bpy.ops.export_scene.fbx(filepath=os.path.join(out, name), **params)


# Maya-ish: cm, Y-up
fbx("maya_cm_yup.fbx", 0.01, "Y", "-Z", bake_anim=False, mesh_smooth_type="EDGE")
# Unity-ish: meters (UnitScaleFactor 100), Y-up, face smoothing
fbx("unity_m_yup.fbx", 1.0, "Y", "-Z", bake_anim=False, mesh_smooth_type="FACE")
# 3ds Max-ish: inches, Z-up
fbx("max_inch_zup.fbx", 0.0254, "Z", "Y", bake_anim=False, mesh_smooth_type="FACE")
# Blender default export (UnitScaleFactor 1, geometry *100, Y-up)
reset()
bpy.ops.export_scene.fbx(filepath=os.path.join(out, "blender_default.fbx"))
# Game-ready: triangulated, tangents, animation, X-forward
box = reset(1.0)
for ob in bpy.context.scene.objects:
    if ob.type == "MESH":
        m = ob.modifiers.new("tri", "TRIANGULATE")
box.keyframe_insert("location", frame=1)
box.location.x += 2
box.keyframe_insert("location", frame=20)
bpy.context.scene.frame_set(1)
bpy.ops.export_scene.fbx(filepath=os.path.join(out, "game_tris_anim.fbx"), axis_up="Y", axis_forward="X",
                         apply_scale_options="FBX_SCALE_UNITS", use_triangles=True, use_tspace=True,
                         mesh_smooth_type="FACE", bake_anim=True)

# OBJ
reset()
bpy.ops.wm.obj_export(filepath=os.path.join(out, "plain.obj"))
reset()
bpy.ops.wm.obj_export(filepath=os.path.join(out, "zup_groups_smooth.obj"), forward_axis="Y", up_axis="Z",
                      export_object_groups=True, export_smooth_groups=True, export_triangulated_mesh=True,
                      export_normals=False)

# glTF
reset()
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "model.glb"), export_format="GLB")
reset()
bpy.ops.export_scene.gltf(filepath=os.path.join(out, "model_sep.gltf"), export_format="GLTF_SEPARATE",
                          export_tangents=True)

# USD
reset()
bpy.ops.wm.usd_export(filepath=os.path.join(out, "yup_cm.usda"), convert_orientation=True,
                      export_global_up_selection="Y", export_global_forward_selection="NEGATIVE_Z",
                      convert_scene_units="CENTIMETERS")
reset()
bpy.ops.wm.usd_export(filepath=os.path.join(out, "zup_m.usdc"))

# STL / PLY
reset()
bpy.ops.wm.stl_export(filepath=os.path.join(out, "part_bin.stl"))
reset()
bpy.ops.wm.stl_export(filepath=os.path.join(out, "part_ascii.stl"), ascii_format=True)
reset()
bpy.ops.wm.ply_export(filepath=os.path.join(out, "scan_ascii.ply"), ascii_format=True, export_normals=True)
reset()
bpy.ops.wm.ply_export(filepath=os.path.join(out, "scan_bin.ply"), ascii_format=False, export_colors="NONE")
print("ORIGINALS DONE", sorted(os.listdir(out)))
