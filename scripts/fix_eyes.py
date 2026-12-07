"""
Applica occhi neri lucidi con piccolo punto luce bianco a tutte le teste in squadra.json
(tranne Giorgio Cacciapaglia che mantiene gli occhi azzurri), preservando automaticamente
eventuali montature di occhiali davanti agli occhi.
"""

import os
import math
import json
import bpy
from mathutils import Vector

BASE_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public"
TESTE_DIR = os.path.join(BASE_DIR, "models", "teste")
JSON_PATH = os.path.join(BASE_DIR, "data", "squadra.json")
CHECK_IMG = r"C:\Users\User\.gemini\antigravity\brain\b23f5b23-25a5-4e8e-8b6c-fb0e245ca643\scratch\all_heads_eyes_check.png"

SKIP_HEADS = {"giorgio-cacciapaglia14.glb"}
KNOWN_GLASSES = {
    "antonio-carteni25.glb",
    "staff-angelo-camisa.glb",
    "staff-paolo-greco.glb",
    "staff-roberto-malecore.glb",
    "staff-cosimo-rizzo.glb",
}


def make_mat(name, rgba, roughness=0.14):
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = 0.05
    mat.diffuse_color = rgba
    return mat


def fix_head_eyes(fname):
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

    x_eye = 0.225
    cz = nose_z + 0.115
    radius = 0.086

    # Rileva occhiali se noti o se c'è geometria sporgente davanti al naso nella zona occhi
    has_glasses = fname in KNOWN_GLASSES
    if not has_glasses:
        front_rim = [
            mw @ p.center
            for p in mesh.polygons
            if 0.10 < abs((mw @ p.center).x) < 0.34
            and abs((mw @ p.center).z - cz) < 0.10
            and (mw @ p.center).y < nose_y - 0.02
        ]
        if len(front_rim) > 30:
            has_glasses = True

    eye_y_samples = []
    for p in mesh.polygons:
        c = mw @ p.center
        if abs(abs(c.x) - x_eye) < 0.035 and abs(c.z - cz) < 0.035 and c.y < -0.35:
            if has_glasses and c.y < nose_y + 0.02:
                continue
            eye_y_samples.append(c.y)
    eye_y = min(eye_y_samples) if eye_y_samples else nose_y + 0.06

    # Riutilizza materiali Eye_Black_Gloss / Eye_White_Glint se già presenti
    black_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name.startswith("Eye_Black_Gloss")), None)
    if black_idx is None:
        black_idx = len(mesh.materials)
        mesh.materials.append(make_mat("Eye_Black_Gloss", (0.008, 0.008, 0.011, 1.0), roughness=0.14))

    glint_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name.startswith("Eye_White_Glint")), None)
    if glint_idx is None:
        glint_idx = len(mesh.materials)
        mesh.materials.append(make_mat("Eye_White_Glint", (0.96, 0.96, 0.99, 1.0), roughness=0.10))

    rx = radius
    rz = radius * 1.04

    blk, wht = 0, 0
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
                if gx * gx + gz * gz <= (radius * 0.25) ** 2:
                    p.material_index = glint_idx
                    wht += 1
                else:
                    p.material_index = black_idx
                    blk += 1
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
    print(f"OK | {fname:36s} | glasses={str(has_glasses):5s} | blk={blk:4d} wht={wht:3d}")


def render_all_grid(head_files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 2000
    scene.render.resolution_y = 1400
    scene.render.filepath = CHECK_IMG

    cols = 8
    rows = math.ceil(len(head_files) / cols)
    for idx, fname in enumerate(head_files):
        r = idx // cols
        c = idx % cols
        x = (c - (cols - 1) / 2.0) * 1.32
        z = ((rows - 1) / 2.0 - r) * 1.40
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
    cam_data.ortho_scale = 11.4
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = (0, -10, 0.55)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.camera = cam
    bpy.ops.render.render(write_still=True)
    print("Saved full verification grid:", CHECK_IMG)


if __name__ == "__main__":
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    head_files = []
    seen = set()
    for p in cfg["personaggi"]:
        t = p.get("testa", "")
        fname = t.split("?")[0].split("/")[-1]
        if fname and fname not in seen:
            seen.add(fname)
            head_files.append(fname)

    for fname in head_files:
        if fname in SKIP_HEADS:
            print(f"SKIP (blue eyes) | {fname}")
            continue
        fix_head_eyes(fname)

    render_all_grid(head_files)
