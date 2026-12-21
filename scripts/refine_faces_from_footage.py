"""
Applica rifiniture cromatiche mirate SOLO sui file delle teste (public/models/teste/*.glb)
in base all'analisi visiva delle foto reali in footage, senza toccare alcun file dei corpi.
"""

import os
import math
import bpy
import bmesh

TESTE_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public\models\teste"
CHECK_IMG = r"C:\Users\User\.gemini\antigravity\brain\b23f5b23-25a5-4e8e-8b6c-fb0e245ca643\scratch\check_refined_9.png"


def s2l(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def h2rgba(hx):
    h = hx.strip().lstrip("#")
    return (s2l(int(h[0:2], 16) / 255.0), s2l(int(h[2:4], 16) / 255.0), s2l(int(h[4:6], 16) / 255.0), 1.0)


def set_col(mat, hx, rough=0.52, metallic=0.02):
    rgba = h2rgba(hx)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat and mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
    mat.diffuse_color = rgba


def make_mat(name, hx, rough=0.52, metallic=0.02):
    mat = bpy.data.materials.new(name=name)
    set_col(mat, hx, rough, metallic)
    return mat


def load_head(fname):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = os.path.join(TESTE_DIR, fname)
    bpy.ops.import_scene.gltf(filepath=path)
    obj = next(o for o in bpy.data.objects if o.type == "MESH")
    return obj, path


def save_head(obj, path):
    obj.data.update()
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )
    print("SAVED:", os.path.basename(path))


def separate_hair_and_glasses(obj, skin_idx, hair_hex, glasses_hex=None, glasses_metal=0.08, glasses_rough=0.22, beard_hex=None, front_min_z=0.80):
    mesh = obj.data
    mw = obj.matrix_world
    mats = mesh.materials

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
    bm.faces.ensure_lookup_table()

    nose_pts = [
        mw @ f.calc_center_median()
        for f in bm.faces
        if abs((mw @ f.calc_center_median()).x) < 0.05
        and 0.30 < (mw @ f.calc_center_median()).z < 0.54
        and (mw @ f.calc_center_median()).y < -0.35
    ]
    nose_y = min(p.y for p in nose_pts) if nose_pts else -0.58
    nose_z = min(nose_pts, key=lambda p: p.y).z if nose_pts else 0.40

    # 1. Occhiali sporgenti davanti al piano del viso (se richiesto)
    if glasses_hex:
        gl_idx = len(mats)
        mats.append(make_mat("Glasses_Refined", glasses_hex, rough=glasses_rough, metallic=glasses_metal))
        for f in bm.faces:
            if f.material_index != skin_idx:
                continue
            c = mw @ f.calc_center_median()
            # Montatura frontale attorno agli occhi + stanghette laterali
            in_front_rim = (
                abs(c.x) < 0.44
                and (nose_z + 0.01) < c.z < (nose_z + 0.21)
                and c.y < nose_y - 0.005
            )
            in_temple = (
                abs(c.x) > 0.39
                and (nose_z + 0.08) < c.z < (nose_z + 0.17)
                and -0.48 < c.y < -0.05
            )
            if in_front_rim or in_temple:
                f.material_index = gl_idx

    # 2. Capelli (se richiesto)
    if hair_hex:
        hair_idx = len(mats)
        mats.append(make_mat("Hair_Refined", hair_hex, rough=0.54))
        # Rileva gradino inferiore capelli sopra le sopracciglia
        bins = {}
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            if c.y < -0.10 and front_min_z < c.z < 1.12 and abs(c.x) < 0.52:
                n = (mw.to_3x3() @ f.normal).normalized()
                if n.z < -0.18:
                    bx = round(c.x * 24)
                    if bx not in bins or c.z < bins[bx]:
                        bins[bx] = c.z

        for f in bm.faces:
            if f.material_index != skin_idx:
                continue
            c = mw @ f.calc_center_median()
            bx = max(-14, min(14, round(c.x * 24)))
            if bx in bins:
                z_line = bins[bx]
            elif bins:
                near = min(bins.keys(), key=lambda k: abs(k - bx))
                z_line = bins[near]
            else:
                z_line = 0.88 - 0.60 * (c.x ** 2)

            is_ear = abs(c.x) > 0.48 and c.z < 0.64 and -0.22 < c.y < 0.14
            if not is_ear:
                if c.z >= z_line or (c.y > 0.08 and c.z > 0.22) or (c.y > -0.12 and c.z > 0.64):
                    f.material_index = hair_idx

    # 3. Barba bionda/chiara (es. Antonio Carteni)
    if beard_hex:
        beard_idx = len(mats)
        mats.append(make_mat("Beard_Refined", beard_hex, rough=0.56))
        for f in bm.faces:
            if f.material_index != skin_idx:
                continue
            c = mw @ f.calc_center_median()
            if c.y < -0.10 and 0.06 < c.z < (nose_z - 0.04) and abs(c.x) < 0.42:
                # Escludi il collo centrale sotto il mento
                if c.z > 0.14 or c.y < -0.28:
                    f.material_index = beard_idx

    bm.to_mesh(mesh)
    bm.free()


# 1. Antonio Carteni: capelli e barba biondo chiaro + montatura occhiali chiara/argento
obj, p = load_head("antonio-carteni25.glb")
separate_hair_and_glasses(obj, skin_idx=0, hair_hex="#d4b483", glasses_hex="#d9d7d2", glasses_metal=0.20, glasses_rough=0.22, beard_hex="#c8a474", front_min_z=0.84)
save_head(obj, p)

# 2. Angelo Camisa: capelli brizzolati chiari separati dalla carnagione (occhiali neri già separati)
obj, p = load_head("staff-angelo-camisa.glb")
separate_hair_and_glasses(obj, skin_idx=0, hair_hex="#a8a092", front_min_z=0.78)
save_head(obj, p)

# 3. Gaetano Falco: occhiali aviator oro/bronzo metallico + capelli nero/brizzolato scuro
obj, p = load_head("sponsor-gaetano-falco.glb")
set_col(obj.data.materials[0], "#262528", rough=0.50)
separate_hair_and_glasses(obj, skin_idx=1, hair_hex=None, glasses_hex="#b89b6a", glasses_metal=0.55, glasses_rough=0.26)
save_head(obj, p)

# 4. Paolo Greco: capelli argento/bianco naturale + occhiali neri lucidi
obj, p = load_head("staff-paolo-greco.glb")
set_col(obj.data.materials[0], "#18181c", rough=0.25)
set_col(obj.data.materials[2], "#dad8d4", rough=0.52)
set_col(obj.data.materials[3], "#18181c", rough=0.25)
save_head(obj, p)

# 5. Roberto Malecore: capelli/barba brizzolati grigio-ferro + occhiali neri
obj, p = load_head("staff-roberto-malecore.glb")
set_col(obj.data.materials[0], "#18181c", rough=0.25)
set_col(obj.data.materials[1], "#6b6b6e", rough=0.54)
save_head(obj, p)

# 6. Gianluca Marrella: capelli/barba brizzolati grigio argento
obj, p = load_head("vicepresidente-gianluca-marrella.glb")
set_col(obj.data.materials[0], "#8e8c8c", rough=0.54)
save_head(obj, p)

# 7. Fernando Rizzo: capelli/barba grigio argento freddo
obj, p = load_head("staff-fernando-rizzo.glb")
set_col(obj.data.materials[1], "#a8a8aa", rough=0.54)
save_head(obj, p)

# 8. Lidia Cataldi: capelli bianco-argento luminoso
obj, p = load_head("staff-lidia-cataldi.glb")
set_col(obj.data.materials[2], "#d0d2d6", rough=0.50)
save_head(obj, p)

# 9. Gianluca Epifani: capelli brizzolati scuri + occhiali scuri lucidi
obj, p = load_head("sponsor-gianluca-donadei.glb")
set_col(obj.data.materials[0], "#1e1c20", rough=0.24)
set_col(obj.data.materials[1], "#4c4a4e", rough=0.52)
save_head(obj, p)

# Render di verifica dei 9 volti rifiniti
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x = 1800
scene.render.resolution_y = 650
scene.render.filepath = CHECK_IMG

refined = [
    "antonio-carteni25.glb",
    "staff-angelo-camisa.glb",
    "sponsor-gaetano-falco.glb",
    "staff-paolo-greco.glb",
    "staff-roberto-malecore.glb",
    "vicepresidente-gianluca-marrella.glb",
    "staff-fernando-rizzo.glb",
    "staff-lidia-cataldi.glb",
    "sponsor-gianluca-donadei.glb",
]
for idx, fname in enumerate(refined):
    r, c = idx // 5, idx % 5
    x = (c - 2.0) * 1.38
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
cam_data.ortho_scale = 7.4
cam = bpy.data.objects.new("Cam", cam_data)
bpy.context.collection.objects.link(cam)
cam.location = (0, -8, 0.55)
cam.rotation_euler = (math.pi / 2, 0, 0)
scene.camera = cam
bpy.ops.render.render(write_still=True)
print("SAVED CHECK:", CHECK_IMG)
