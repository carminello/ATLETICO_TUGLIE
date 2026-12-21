"""
Rifinitura completa della colorazione di tutte le 51 teste:
1. Uniforma il colore carnagione a #d6a27b su tutti i personaggi (tranne Faty Mamady,
   Badjie Modou Lamin e Seba Douma che mantengono la loro carnagione scura).
2. Elimina materiali segnaposto residui viola/rossi dello slicer.
3. Pulisce i ritagli/sbavature di colore (speckle e bordi frastagliati) tramite
   majority-vote sui triangoli adiacenti.
4. Rifinisce gli occhi (nero lucido + punto luce bianco, bordo pulito, occhiali intatti;
   Giorgio Cacciapaglia mantiene gli occhi azzurri).
5. Genera una griglia renderizzata di verifica di tutte le 51 teste.
"""

import os
import math
import json
from collections import Counter
import bpy
import bmesh

BASE_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public"
TESTE_DIR = os.path.join(BASE_DIR, "models", "teste")
JSON_PATH = os.path.join(BASE_DIR, "data", "squadra.json")
CHECK_IMG = r"C:\Users\User\.gemini\antigravity\brain\b23f5b23-25a5-4e8e-8b6c-fb0e245ca643\scratch\polished_51_heads.png"

UNIFORM_SKIN_HEX = "#d6a27b"
KEEP_DARK_SKIN = {"faty-mamady21.glb", "badjie-modou-lamin22.glb", "seba-douma.glb"}
SKIP_EYE_REPAINT = {"giorgio-cacciapaglia14.glb", "davidepisanello20.glb"}

KNOWN_GLASSES = {
    "antonio-carteni25.glb",
    "salvatore-ancora31.glb",
    "sponsor-gaetano-falco.glb",
    "sponsor-gianluca-donadei.glb",
    "staff-andrea-stamerra.glb",
    "staff-angelo-camisa.glb",
    "staff-cosimo-rizzo.glb",
    "staff-paolo-greco.glb",
    "staff-roberto-malecore.glb",
}

# Indice materiale pelle verificato dall'audit per i casi con barba/occhiali fitti
SKIN_INDEX_OVERRIDE = {
    "giorgio-cacciapaglia14.glb": 1,
    "staff-andrea-longo.glb": 1,
    "staff-biagio-deblasi.glb": 2,
    "staff-cosimo-rizzo.glb": 1,
    "staff-roberto-malecore.glb": 2,
}

# Sostituzioni mirate per colori segnaposto viola/rossi residui (filename -> {hex_lower: new_hex})
STRAY_COLOR_FIXES = {
    "albertopisanello2.glb": {"#8000ff": "#141414"},
    "seba-douma.glb": {"#563776": "#433c41", "#746985": "#433c41"},
    "antonio-pisanello.glb": {"#604678": "#3d3534"},
    "gianluigi-palumbo10.glb": {"#473460": "#141414"},
    "gabriele-provenzano.glb": {"#533351": "#4d3e3a"},
    "andrea-chirivi16.glb": {"#633c65": "#3a2318"},
    "michele-tundo.glb": {"#ef210f": UNIFORM_SKIN_HEX},
    "staff-cosimo-rizzo.glb": {"#bb0f15": UNIFORM_SKIN_HEX},
    "staffmarco-stefanelli.glb": {"#d71212": UNIFORM_SKIN_HEX},
    "sponsor-gaetano-falco.glb": {"#c93730": UNIFORM_SKIN_HEX},
    "lorenzo-capra17.glb": {"#8d1c19": UNIFORM_SKIN_HEX},
    "staff-andrea-stamerra.glb": {"#8e2c29": UNIFORM_SKIN_HEX},
    "amerigo-falco27.glb": {"#4e2026": "#2b1e19"},
}


def srgb_to_linear(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_rgba_linear(hex_str):
    h = hex_str.strip().lstrip("#")
    r = int(h[0:2], 16) / 255.0
    g = int(h[2:4], 16) / 255.0
    b = int(h[4:6], 16) / 255.0
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), 1.0)


def lin_to_hex(rgba):
    def c(v):
        v = max(0.0, min(1.0, v))
        s = v * 12.92 if v <= 0.0031308 else 1.055 * (v ** (1.0 / 2.4)) - 0.055
        return int(round(max(0.0, min(1.0, s)) * 255))
    return f"#{c(rgba[0]):02x}{c(rgba[1]):02x}{c(rgba[2]):02x}"


def set_mat_color(mat, hex_str, roughness=None):
    rgba = hex_to_rgba_linear(hex_str)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat and mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        if roughness is not None:
            bsdf.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = rgba


def make_mat(name, rgba, roughness=0.12):
    mat = bpy.data.materials.new(name=name)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = 0.05
    mat.diffuse_color = rgba
    return mat


def detect_skin_index(obj, fname):
    if fname in SKIN_INDEX_OVERRIDE:
        return SKIN_INDEX_OVERRIDE[fname]
    mw = obj.matrix_world
    counts = Counter()
    for poly in obj.data.polygons:
        c = mw @ poly.center
        # Naso + guance
        if abs(c.x) < 0.14 and 0.30 < c.z < 0.45 and c.y < -0.35:
            counts[poly.material_index] += 1
    return counts.most_common(1)[0][0] if counts else 0


def smooth_color_speckles(obj, protected_mat_indices, passes=2):
    """Pulisce i triangoli isolati / ritagli frastagliati tramite majority vote sui vicini."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # glTF separa i vertici sui bordi di materiale: saldali prima per trovare i veri triangoli adiacenti
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
    bm.faces.ensure_lookup_table()
    changed_total = 0

    for _ in range(passes):
        updates = []
        for f in bm.faces:
            if f.material_index in protected_mat_indices:
                continue
            nbrs = []
            for e in f.edges:
                for lf in e.link_faces:
                    if lf is not f:
                        nbrs.append(lf.material_index)
            if not nbrs:
                continue
            mc_mat, mc_count = Counter(nbrs).most_common(1)[0]
            if mc_mat != f.material_index and mc_mat not in protected_mat_indices and mc_count >= 2:
                updates.append((f, mc_mat))
        for f, new_m in updates:
            f.material_index = new_m
        changed_total += len(updates)

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return changed_total


def polish_head(fname):
    path = os.path.join(TESTE_DIR, fname)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)

    obj = next(o for o in bpy.data.objects if o.type == "MESH")
    mesh = obj.data
    mw = obj.matrix_world

    # 1. Rileva indice materiale pelle
    skin_idx = detect_skin_index(obj, fname)

    # 2. Uniforma carnagione a #d6a27b (eccetto Faty Mamady, Lamin e Seba Douma)
    if fname not in KEEP_DARK_SKIN and 0 <= skin_idx < len(mesh.materials):
        set_mat_color(mesh.materials[skin_idx], UNIFORM_SKIN_HEX, roughness=0.50)

    # 3. Correggi eventuali materiali viola/rossi residui dello slicer
    fixes = STRAY_COLOR_FIXES.get(fname, {})
    if fixes:
        for mat in mesh.materials:
            bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat and mat.node_tree else None
            if bsdf:
                cur_hex = lin_to_hex(bsdf.inputs["Base Color"].default_value).lower()
                if cur_hex in fixes:
                    set_mat_color(mat, fixes[cur_hex], roughness=0.50)

    # 4. Individua/crea materiali occhi (nero lucido + punto luce bianco)
    black_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name.startswith("Eye_Black_Gloss")), None)
    glint_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name.startswith("Eye_White_Glint")), None)

    if fname not in SKIP_EYE_REPAINT:
        if black_idx is None:
            black_idx = len(mesh.materials)
            mesh.materials.append(make_mat("Eye_Black_Gloss", (0.005, 0.005, 0.007, 1.0), roughness=0.12))
        else:
            set_mat_color(mesh.materials[black_idx], "#0d0d12", roughness=0.12)

        if glint_idx is None:
            glint_idx = len(mesh.materials)
            mesh.materials.append(make_mat("Eye_White_Glint", (0.98, 0.98, 1.0, 1.0), roughness=0.08))
        else:
            set_mat_color(mesh.materials[glint_idx], "#ffffff", roughness=0.08)

    # 5. Pulizia ritagli / sbavature di colore (2 passate di smoothing sui bordi)
    protected = {i for i in (black_idx, glint_idx) if i is not None}
    cleaned = smooth_color_speckles(obj, protected, passes=2)

    # 6. Rifinitura pulita degli occhi (tranne Giorgio e Davide)
    if fname not in SKIP_EYE_REPAINT:
        nose_pts = [
            mw @ p.center
            for p in mesh.polygons
            if abs((mw @ p.center).x) < 0.05 and 0.32 < (mw @ p.center).z < 0.54 and (mw @ p.center).y < -0.35
        ]
        nose_tip = min(nose_pts, key=lambda p: p.y)
        nose_y = nose_tip.y
        nose_z = nose_tip.z

        has_glasses = fname in KNOWN_GLASSES
        x_eye = 0.225
        cz = nose_z + 0.115
        radius = 0.082 if has_glasses else 0.089

        eye_y_samples = []
        for p in mesh.polygons:
            c = mw @ p.center
            if abs(abs(c.x) - x_eye) < 0.035 and abs(c.z - cz) < 0.035 and c.y < -0.35:
                if has_glasses and c.y < nose_y + 0.02:
                    continue
                eye_y_samples.append(c.y)
        eye_y = min(eye_y_samples) if eye_y_samples else nose_y + 0.06

        rx = radius
        rz = radius * 1.04

        for p in mesh.polygons:
            c = mw @ p.center
            if c.y > eye_y + 0.075:
                continue
            if has_glasses and c.y < eye_y - 0.025:
                continue
            for cx in (-x_eye, x_eye):
                dx = c.x - cx
                dz = c.z - cz
                dist_sq = (dx / rx) ** 2 + (dz / rz) ** 2
                if dist_sq <= 1.0:
                    gx = dx - radius * 0.30
                    gz = dz - radius * 0.30
                    if gx * gx + gz * gz <= (radius * 0.25) ** 2:
                        p.material_index = glint_idx
                    else:
                        p.material_index = black_idx
                    break
                elif dist_sq <= 1.25 and p.material_index in (black_idx, glint_idx):
                    # Ripulisce eventuali residui di occhio fuori dal cerchio perfetto
                    p.material_index = skin_idx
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
    print(f"POLISHED | {fname:36s} | skin_idx={skin_idx} | cleaned_tris={cleaned:4d}")


def render_all_grid(head_files):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x = 2200
    scene.render.resolution_y = 1600
    scene.render.filepath = CHECK_IMG

    cols = 9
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
    cam_data.ortho_scale = 12.6
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = (0, -10, 0.55)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.camera = cam
    bpy.ops.render.render(write_still=True)
    print("Saved 51-head verification grid:", CHECK_IMG)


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
        polish_head(fname)

    render_all_grid(head_files)
