"""
Rileva con precisione geometrica il centro esatto e l'intera cupola di ENTRAMBI gli occhi
su ciascuna delle 51 teste (evitando montature di occhiali e solchi palpebrali),
coprendo il 100% della superficie dell'occhio senza decentramenti né bordi scoperti.
- Giorgio Cacciapaglia e Gabriele Tau: occhi azzurri lucidi (#3898ec) + pupilla/riflesso bianco.
- Tutti gli altri: occhi neri lucidi (#0d0d12) + riflesso bianco centrato.
- Antonio Carteni: rimuove le macchie bianche sulle aste laterali degli occhiali.
"""

import os
import math
import json
from collections import deque
import bpy
import bmesh
from mathutils import Vector

BASE_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public"
TESTE_DIR = os.path.join(BASE_DIR, "models", "teste")
JSON_PATH = os.path.join(BASE_DIR, "data", "squadra.json")
OUT_DIR = r"C:\Users\User\.gemini\antigravity\brain\b23f5b23-25a5-4e8e-8b6c-fb0e245ca643\scratch"

BLUE_EYE_HEADS = {"giorgio-cacciapaglia14.glb", "gabriele-tau12-portiere.glb"}
SKIP_EYE_HEADS = {"giorgio-cacciapaglia14.glb", "davidepisanello20.glb"}  # già perfetti e verificati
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
SKIN_INDEX_OVERRIDE = {
    "giorgio-cacciapaglia14.glb": 1,
    "staff-andrea-longo.glb": 1,
    "staff-biagio-deblasi.glb": 2,
    "staff-cosimo-rizzo.glb": 1,
    "staff-roberto-malecore.glb": 2,
}


def s2l(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def h2rgba(hx):
    h = hx.strip().lstrip("#")
    return (s2l(int(h[0:2], 16) / 255.0), s2l(int(h[2:4], 16) / 255.0), s2l(int(h[4:6], 16) / 255.0), 1.0)


def set_col(mat, hx, rough=0.12, metallic=0.04):
    rgba = h2rgba(hx)
    bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat and mat.node_tree else None
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
    mat.diffuse_color = rgba


def get_or_create_mat(mats, prefix, hx, rough=0.12, metallic=0.04):
    idx = next((i for i, m in enumerate(mats) if m and m.name.startswith(prefix)), None)
    if idx is None:
        mat = bpy.data.materials.new(name=prefix)
        set_col(mat, hx, rough, metallic)
        idx = len(mats)
        mats.append(mat)
    else:
        set_col(mats[idx], hx, rough, metallic)
    return idx


def detect_skin_idx(bm, mw, fname):
    if fname in SKIN_INDEX_OVERRIDE:
        return SKIN_INDEX_OVERRIDE[fname]
    from collections import Counter
    counts = Counter()
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        if abs(c.x) < 0.14 and 0.30 < c.z < 0.45 and c.y < -0.35:
            counts[f.material_index] += 1
    return counts.most_common(1)[0][0] if counts else 0


def find_eyeball_dome_faces(bm, mw, sign, nose_y, nose_z, has_glasses, glasses_mat_indices):
    """
    Trova il picco esatto della cupola oculare sul lato `sign` (-1 sx, +1 dx)
    ed espande via flood-fill fino al solco palpebrale (dove la superficie rientra o
    la normale smette di puntare verso l'esterno della sfera oculare).
    """
    # 1. Trova il picco (min_y = punto più sporgente) della cupola dell'occhio
    #    Escludendo la montatura degli occhiali che sporge davanti al naso!
    z_lo = nose_z + 0.045
    z_hi = nose_z + 0.185
    x_lo = 0.15
    x_hi = 0.35

    y_front_limit = (nose_y + 0.018) if has_glasses else (nose_y - 0.12)
    y_back_limit = nose_y + 0.19

    cands = []
    for f in bm.faces:
        if has_glasses and f.material_index in glasses_mat_indices:
            continue
        c = mw @ f.calc_center_median()
        if not (x_lo < sign * c.x < x_hi and z_lo < c.z < z_hi):
            continue
        if c.y < y_front_limit or c.y > y_back_limit:
            continue
        n = (mw.to_3x3() @ f.normal).normalized()
        # Sulla punta della cupola oculare la normale punta quasi dritta in avanti (-Y)
        if n.y < -0.85:
            cands.append((c.y, f, c))

    if not cands:
        # Fallback leggermente più permissivo
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            if x_lo < sign * c.x < x_hi and z_lo < c.z < z_hi and (nose_y - 0.02) < c.y < y_back_limit:
                n = (mw.to_3x3() @ f.normal).normalized()
                if n.y < -0.70:
                    cands.append((c.y, f, c))

    if not cands:
        return set(), Vector((sign * 0.24, nose_y + 0.06, nose_z + 0.11)), 0.095

    cands.sort(key=lambda t: t[0])
    min_y = cands[0][0]
    # Media delle facce più sporgenti della cupola per ottenere il centro esatto (cx, cy, cz)
    peak_band = [t for t in cands if t[0] <= min_y + 0.018]
    peak_center = sum((t[2] for t in peak_band), Vector()) / len(peak_band)
    seed_face = min(peak_band, key=lambda t: (t[2].x - peak_center.x) ** 2 + (t[2].z - peak_center.z) ** 2)[1]

    # 2. Flood-fill dalla faccia seme lungo l'intera cupola convessa dell'occhio
    #    Si ferma automaticamente al solco della palpebra (curvatura / profondità / raggio max)
    visited = {seed_face}
    queue = deque([seed_face])
    max_r = 0.122 if not has_glasses else 0.112
    # Profondità massima del solco rispetto alla punta della cupola oculare
    max_depth = 0.072

    while queue:
        cur = queue.popleft()
        cur_c = mw @ cur.calc_center_median()
        for e in cur.edges:
            for nb in e.link_faces:
                if nb in visited:
                    continue
                if has_glasses and nb.material_index in glasses_mat_indices:
                    continue
                nc = mw @ nb.calc_center_median()
                dx = nc.x - peak_center.x
                dz = nc.z - peak_center.z
                r2d = math.hypot(dx, dz)
                if r2d > max_r:
                    continue
                if nc.y > min_y + max_depth:
                    continue
                if has_glasses and nc.y < min_y - 0.028:
                    continue
                # Non scavalcare il solco della palpebra: fuori dal centro (r > 0.065),
                # la normale dell'occhio punta verso l'esterno (radiale), non verso l'interno!
                nn = (mw.to_3x3() @ nb.normal).normalized()
                if r2d > 0.062:
                    radial_dot = (dx * nn.x + dz * nn.z) / r2d
                    if radial_dot < -0.10:
                        continue
                visited.add(nb)
                queue.append(nb)

    # Calcola centro e raggio reali dell'area trovata
    pts = [mw @ f.calc_center_median() for f in visited]
    xs = [p.x for p in pts]
    zs = [p.z for p in pts]
    cx = (min(xs) + max(xs)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    rad = max((max(xs) - min(xs)) * 0.5, (max(zs) - min(zs)) * 0.5)
    return visited, Vector((cx, min_y, cz)), max(0.08, min(0.12, rad))


def fix_head(fname):
    path = os.path.join(TESTE_DIR, fname)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    obj = next(o for o in bpy.data.objects if o.type == "MESH")
    mesh = obj.data
    mw = obj.matrix_world
    mats = mesh.materials

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0001)
    bm.faces.ensure_lookup_table()

    skin_idx = detect_skin_idx(bm, mw, fname)

    # Fix specifico Antonio Carteni: rimuovi le macchie bianche sulle aste laterali degli occhiali
    if fname == "antonio-carteni25.glb":
        gl_idx = next((i for i, m in enumerate(mats) if m and m.name.startswith("Glasses_Refined")), None)
        hair_idx = next((i for i, m in enumerate(mats) if m and m.name.startswith("Hair_Refined")), None)
        if gl_idx is not None:
            # Rendi la montatura frontale più discreta (champagne-oro caldo) invece di bianco
            set_col(mats[gl_idx], "#bfa98a", rough=0.28, metallic=0.25)
            # Elimina del tutto il materiale occhiali dalle aste laterali / tempie (|x| > 0.38 o y > -0.42)
            for f in bm.faces:
                if f.material_index == gl_idx:
                    c = mw @ f.calc_center_median()
                    if abs(c.x) > 0.37 or c.y > -0.40:
                        f.material_index = hair_idx if (hair_idx is not None and c.z > 0.65) else skin_idx

    if fname in SKIP_EYE_HEADS:
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", export_yup=True,
            export_materials="EXPORT", export_draco_mesh_compression_enable=True,
            export_draco_mesh_compression_level=6,
        )
        print(f"SKIP EYES | {fname}")
        return

    is_blue = fname in BLUE_EYE_HEADS
    has_glasses = fname in KNOWN_GLASSES

    # Trova punta del naso
    nose_pts = [
        mw @ f.calc_center_median()
        for f in bm.faces
        if abs((mw @ f.calc_center_median()).x) < 0.05
        and 0.30 < (mw @ f.calc_center_median()).z < 0.54
        and (mw @ f.calc_center_median()).y < -0.35
    ]
    nose_tip = min(nose_pts, key=lambda p: p.y)
    nose_y, nose_z = nose_tip.y, nose_tip.z

    # Identifica materiali occhiali (per non sovrascriverli mai)
    glasses_mats = set()
    if has_glasses:
        for i, m in enumerate(mats):
            if m and ("glasses" in m.name.lower()):
                glasses_mats.add(i)
        # Trova il materiale prevalente sulla montatura frontale sporgente davanti al naso
        from collections import Counter
        gl_c = Counter()
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            if 0.05 < abs(c.x) < 0.38 and (nose_z + 0.01) < c.z < (nose_z + 0.21) and c.y < nose_y - 0.01:
                gl_c[f.material_index] += 1
        if gl_c:
            top_gl = gl_c.most_common(1)[0][0]
            if top_gl != skin_idx:
                glasses_mats.add(top_gl)

    eye_hex = "#3898ec" if is_blue else "#0d0d12"
    eye_rough = 0.15 if is_blue else 0.12
    eye_mat_idx = get_or_create_mat(mats, "Eye_Black_Gloss", eye_hex, rough=eye_rough)
    white_mat_idx = get_or_create_mat(mats, "Eye_White_Glint", "#ffffff", rough=0.08)

    # Prima ripulisci eventuali vecchi triangoli di occhio decentrati riportandoli a pelle
    for f in bm.faces:
        if f.material_index in (eye_mat_idx, white_mat_idx):
            f.material_index = skin_idx

    # Trova e colora l'intera cupola di ENTRAMBI gli occhi con precisione geometrica
    total_eye = 0
    total_wht = 0
    for sign in (-1.0, 1.0):
        dome_faces, center, rad = find_eyeball_dome_faces(bm, mw, sign, nose_y, nose_z, has_glasses, glasses_mats)
        for f in dome_faces:
            c = mw @ f.calc_center_median()
            dx = c.x - center.x
            dz = c.z - center.z
            # Piccolo punto luce bianco netto in alto a destra rispetto al centro reale dell'occhio
            gx = dx - rad * 0.26
            gz = dz - rad * 0.26
            if gx * gx + gz * gz <= (rad * 0.25) ** 2:
                f.material_index = white_mat_idx
                total_wht += 1
            else:
                f.material_index = eye_mat_idx
                total_eye += 1

    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )
    print(f"EXACT EYES | {fname:36s} | gl={str(has_glasses):5s} | eye={total_eye:4d} wht={total_wht:3d}")


def render_sheets(head_files):
    # 2 griglie grandi ad alta risoluzione (26 + 25 teste) per ispezionare ogni singolo occhio!
    for s_idx, chunk in enumerate([head_files[:26], head_files[26:]], 1):
        out_img = os.path.join(OUT_DIR, f"exact_eyes_sheet_{s_idx}.png")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.render.resolution_x = 2200
        scene.render.resolution_y = 1400
        scene.render.filepath = out_img

        cols = 7
        rows = math.ceil(len(chunk) / cols)
        for idx, fname in enumerate(chunk):
            r, c = idx // cols, idx % cols
            x = (c - (cols - 1) / 2.0) * 1.32
            z = ((rows - 1) / 2.0 - r) * 1.38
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
        cam_data.ortho_scale = 9.8
        cam = bpy.data.objects.new("Cam", cam_data)
        bpy.context.collection.objects.link(cam)
        cam.location = (0, -10, 0.55)
        cam.rotation_euler = (math.pi / 2, 0, 0)
        scene.camera = cam
        bpy.ops.render.render(write_still=True)
        print("SAVED SHEET:", out_img)


if __name__ == "__main__":
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    head_files = []
    seen = set()
    for p in cfg["personaggi"]:
        fn = p["testa"].split("?")[0].split("/")[-1]
        if fn and fn not in seen:
            seen.add(fn)
            head_files.append(fn)

    for fn in head_files:
        fix_head(fn)
    render_sheets(head_files)
