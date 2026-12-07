"""
Corregge con precisione il colore degli occhi (nero lucido + punto luce bianco)
sui 12 volti in cui la colorazione nello slicer risultava incompleta o asimmetrica,
usando il centro esatto delle orbite oculari e preservando eventuali occhiali.
"""

import os
import math
import bpy
from mathutils import Vector

TESTE_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public\models\teste"
CHECK_IMG = r"C:\Users\User\.gemini\antigravity\brain\b23f5b23-25a5-4e8e-8b6c-fb0e245ca643\scratch\fix_eyes_check.png"

# (filename, has_glasses, x_eye, z_offset_above_nose, radius)
TARGETS = [
    ("antonio-carteni25.glb", True, 0.225, 0.118, 0.086),
    ("badjie-modou-lamin22.glb", False, 0.225, 0.112, 0.086),
    ("blandini-samuele-24.glb", False, 0.225, 0.115, 0.088),
    ("lorenzo-capra17.glb", False, 0.225, 0.118, 0.086),
    ("pasquale-nassisi25.glb", False, 0.225, 0.115, 0.086),
    ("staff-angelo-camisa.glb", True, 0.225, 0.118, 0.086),
    ("staff-fernando-rizzo.glb", False, 0.225, 0.115, 0.086),
    ("staff-francesco-solida.glb", False, 0.225, 0.115, 0.086),
    ("staff-paolo-greco.glb", True, 0.225, 0.118, 0.086),
    ("staffmarco-stefanelli.glb", False, 0.225, 0.115, 0.086),
    ("vicepresidente-gianluca-marrella.glb", False, 0.225, 0.115, 0.086),
    ("seba-douma.glb", False, 0.225, 0.112, 0.086),
]


def make_mat(name, rgba, roughness=0.16):
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = 0.05
    mat.diffuse_color = rgba
    return mat


def fix_head_eyes(fname, has_glasses, x_eye, z_off, radius):
    path = os.path.join(TESTE_DIR, fname)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)

    obj = next(o for o in bpy.data.objects if o.type == "MESH")
    mesh = obj.data
    mw = obj.matrix_world

    # Trova la punta del naso (|x| < 0.05, z in [0.32, 0.54])
    nose_pts = [
        mw @ p.center
        for p in mesh.polygons
        if abs((mw @ p.center).x) < 0.05 and 0.32 < (mw @ p.center).z < 0.54 and (mw @ p.center).y < -0.35
    ]
    nose_tip = min(nose_pts, key=lambda p: p.y)
    nose_y = nose_tip.y
    nose_z = nose_tip.z

    cz = nose_z + z_off
    # Trova la profondità y della superficie dell'occhio attorno a (±x_eye, cz)
    eye_y_samples = []
    for p in mesh.polygons:
        c = mw @ p.center
        if abs(abs(c.x) - x_eye) < 0.035 and abs(c.z - cz) < 0.035 and c.y < -0.35:
            if has_glasses and c.y < nose_y + 0.02:
                continue
            eye_y_samples.append(c.y)
    eye_y = min(eye_y_samples) if eye_y_samples else nose_y + 0.06

    eye_black = make_mat("Eye_Black_Gloss", (0.008, 0.008, 0.011, 1.0), roughness=0.14)
    eye_glint = make_mat("Eye_White_Glint", (0.96, 0.96, 0.99, 1.0), roughness=0.10)
    black_idx = len(mesh.materials)
    mesh.materials.append(eye_black)
    glint_idx = len(mesh.materials)
    mesh.materials.append(eye_glint)

    rx = radius
    rz = radius * 1.04

    painted_black = 0
    painted_glint = 0
    for p in mesh.polygons:
        c = mw @ p.center
        if c.y > eye_y + 0.075:
            continue
        if has_glasses and c.y < eye_y - 0.025:
            continue
        for cx in (-x_eye, x_eye):
            dx = c.x - cx
            dz = c.z - cz
            if (dx / rx) ** 2 + (dz / rz) ** 2 <= 1.0:
                gx = dx - radius * 0.30
                gz = dz - radius * 0.30
                if gx * gx + gz * gz <= (radius * 0.24) ** 2:
                    p.material_index = glint_idx
                    painted_glint += 1
                else:
                    p.material_index = black_idx
                    painted_black += 1
                break

    mesh.update()

    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )
    print(f"EYES FIXED | {fname:36s} | nose_z={nose_z:.3f} eye_z={cz:.3f} eye_y={eye_y:.3f} | blk={painted_black} wht={painted_glint}")


def render_check_grid():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 1800
    scene.render.resolution_y = 700
    scene.render.filepath = CHECK_IMG

    cols = 6
    for idx, (fname, _, _, _, _) in enumerate(TARGETS):
        r = idx // cols
        c = idx % cols
        x = (c - (cols - 1) / 2.0) * 1.35
        z = (0.5 - r) * 1.45
        bpy.ops.import_scene.gltf(filepath=os.path.join(TESTE_DIR, fname))
        for o in [o for o in bpy.context.selected_objects if o.type == "MESH"]:
            o.location.x += x
            o.location.z += z
            for mat in o.data.materials:
                if mat and mat.node_tree:
                    bsdf = mat.node_tree.nodes.get("Principled BSDF")
                    if bsdf:
                        col = bsdf.inputs["Base Color"].default_value
                        mat.diffuse_color = (col[0], col[1], col[2], 1.0)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 8.8
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = (0, -8, 0.55)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.camera = cam
    bpy.ops.render.render(write_still=True)
    print("Saved check image:", CHECK_IMG)


if __name__ == "__main__":
    for fname, has_glasses, x_eye, z_off, rad in TARGETS:
        fix_head_eyes(fname, has_glasses, x_eye, z_off, rad)
    render_check_grid()
