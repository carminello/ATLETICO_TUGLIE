"""
Correzioni di precisione per:
1. Giorgio Cacciapaglia (#14): occhi azzurri lucidi.
2. Michele Della Rocca (#8): chiusura eventuali buchi sui lati + eliminazione totale del viola/blu sui capelli.
3. Elia Tramacere (#67): pulizia macchie attorno alla bocca e sorriso omogeneo.
Genera anche un render di controllo (fronte + lati) in scratch/fix3_check.png.
"""

import os
import math
import json
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter

import bpy
import bmesh
from mathutils import Vector

MM_TO_THREE_SCALE = 0.01899
FATTI_DIR = r"C:\Users\User\Desktop\atletico tuglie\fatti"
OUT_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public\models\teste"
CHECK_IMG = r"C:\Users\User\.gemini\antigravity\brain\49602ba0-3241-4e93-b0f2-916039444e12\scratch\fix3_check.png"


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


def decode_paint_color_extruder(paint_str, default_ext=1):
    if not paint_str:
        return default_ext
    if paint_str == "4":
        return 1
    if paint_str == "8":
        return 2
    if len(paint_str) == 2 and paint_str[1] in ("C", "c"):
        return 3 + int(paint_str[0], 16)
    counts = Counter()
    i = len(paint_str) - 1
    while i >= 0:
        n = int(paint_str[i], 16)
        i -= 1
        if (n & 0x3) == 0:
            state = (n >> 2) & 0x3
            if state == 0:
                counts[default_ext] += 1
            elif state == 1:
                counts[1] += 1
            elif state == 2:
                counts[2] += 1
            elif state == 3 and i >= 0:
                ext_extra = int(paint_str[i], 16)
                i -= 1
                counts[3 + ext_extra] += 1
    return counts.most_common(1)[0][0] if counts else default_ext


def load_head_mesh(input_3mf, color_map, roughness_map=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    roughness_map = roughness_map or {}

    with zipfile.ZipFile(input_3mf, "r") as z:
        fils = json.loads(z.read("Metadata/project_settings.config").decode("utf-8", errors="ignore")).get("filament_colour", [])
        head_subs = [n for n in z.namelist() if n.startswith("3D/Objects/") and "head" in n.lower() and n.endswith(".model")]
        if head_subs:
            head_el = ET.fromstring(z.read(head_subs[0])).find(".//m:object", ns)
        else:
            mr = ET.fromstring(z.read("3D/3dmodel.model"))
            head_el = next(o for o in mr.findall(".//m:object", ns) if (o.attrib.get("name") or "").lower() == "head")

        verts_el = head_el.findall(".//m:vertex", ns)
        tris_el = head_el.findall(".//m:triangle", ns)
        verts = [Vector((float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"]))) for v in verts_el]
        xs, ys, zs = [v.x for v in verts], [v.y for v in verts], [v.z for v in verts]
        cx, cy, min_z = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, min(zs)
        verts = [Vector(((v.x - cx) * MM_TO_THREE_SCALE, (v.y - cy) * MM_TO_THREE_SCALE, (v.z - min_z) * MM_TO_THREE_SCALE)) for v in verts]

        materials = []
        for idx, c in enumerate(fils):
            c_low = c.strip().lower()
            final_hex = color_map.get(c_low, c)
            mat = bpy.data.materials.new(name=f"Ext_{idx + 1}_{final_hex}")
            mat.use_backface_culling = False
            bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
            if bsdf:
                rgba = hex_to_rgba_linear(final_hex)
                bsdf.inputs["Base Color"].default_value = rgba
                bsdf.inputs["Roughness"].default_value = roughness_map.get(c_low, 0.50)
                bsdf.inputs["Metallic"].default_value = 0.02
                mat.diffuse_color = rgba
            materials.append(mat)

        faces, face_mats = [], []
        for t in tris_el:
            v1, v2, v3 = int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])
            if v1 == v2 or v2 == v3 or v1 == v3:
                continue
            faces.append((v1, v2, v3))
            ext = decode_paint_color_extruder(t.attrib.get("paint_color", ""), 1)
            face_mats.append(max(0, min(len(materials) - 1, ext - 1)))

        mesh = bpy.data.meshes.new("Head")
        mesh.from_pydata(verts, [], faces)
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", face_mats)
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()

        obj = bpy.data.objects.new("Head", mesh)
        bpy.context.collection.objects.link(obj)
        return obj, fils


def export_glb(output_glb):
    bpy.ops.export_scene.gltf(
        filepath=output_glb,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )
    print(f"Exported {os.path.basename(output_glb)} ({os.path.getsize(output_glb)/1024:.0f} KB)")


# 1. GIORGIO CACCIAPAGLIA (#14) — Occhi azzurri
obj, _ = load_head_mesh(
    os.path.join(FATTI_DIR, "testa giorgio cacciapaglia14.3mf"),
    color_map={"#ffffff": "#3898ec"},
    roughness_map={"#ffffff": 0.22},
)
mod = obj.modifiers.new("Decimate", "DECIMATE")
mod.ratio = 0.45
bpy.context.view_layer.objects.active = obj
bpy.ops.object.modifier_apply(modifier=mod.name)
export_glb(os.path.join(OUT_DIR, "giorgio-cacciapaglia14.glb"))


# 2. MICHELE DELLA ROCCA (#8) — Chiudi eventuali buchi sui lati + ZERO viola/blu
obj, _ = load_head_mesh(
    os.path.join(FATTI_DIR, "michele della rocca8.3mf"),
    color_map={"#4f3566": "#3e3639", "#3b4252": "#3e3639"},
)
bm = bmesh.new()
bm.from_mesh(obj.data)
boundary_edges = [e for e in bm.edges if e.is_boundary]
print(f"Michele boundary edges before fill: {len(boundary_edges)}")
if boundary_edges:
    bmesh.ops.holes_fill(bm, edges=boundary_edges, sides=20)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(obj.data)
bm.free()
# Decimazione molto leggera (0.70) per non creare buchi sui lati sottili
mod = obj.modifiers.new("Decimate", "DECIMATE")
mod.ratio = 0.70
bpy.context.view_layer.objects.active = obj
bpy.ops.object.modifier_apply(modifier=mod.name)
export_glb(os.path.join(OUT_DIR, "michele-della-rocca.glb"))


# 3. ELIA TRAMACERE (#67) — Pulizia macchie attorno alla bocca e sorriso omogeneo
# fils=['#4F2D1B' (0: hair/mouth), '#FFFFFF' (1: eye shine), '#3b4252' (2: stray grey), '#d19c77' (3: skin)]
obj, _ = load_head_mesh(
    os.path.join(FATTI_DIR, "testa elia tramacere67.3mf"),
    color_map={"#3b4252": "#d19c77"},
)
# Prima puliamo i puntini scuri sparsi attorno a bocca/mento mantenendo solo il solco del sorriso
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.faces.ensure_lookup_table()
# Nella fascia frontale bassa della bocca (sotto il naso, sopra la base del collo):
# z tra 0.14 e 0.42, y < -0.25, |x| < 0.34
mouth_faces = []
for f in bm.faces:
    c = f.calc_center_median()
    if c.y < -0.22 and abs(c.x) < 0.34 and 0.12 < c.z < 0.40:
        mouth_faces.append(f)

# Rimetti a pelle (idx 3) le macchioline scure sul mento/guance che NON sono dentro la fessura del sorriso
# (il solco del sorriso è incavato -> normale con componente Z significativa o al centro tra z=0.22 e 0.31)
for f in mouth_faces:
    c = f.calc_center_median()
    n = f.normal
    in_smile_arc = (abs(c.x) < 0.15) and (0.21 < c.z < 0.30) and (abs(n.z) > 0.32 or n.y > -0.78)
    if in_smile_arc:
        f.material_index = 0  # marrone scuro omogeneo del sorriso
    else:
        # Pulisci eventuali puntini marroni sparsi fuori dalla linea del sorriso
        if f.material_index == 0 and c.z > 0.14:
            f.material_index = 3  # pelle uniforme

bm.to_mesh(obj.data)
bm.free()

mod = obj.modifiers.new("Decimate", "DECIMATE")
mod.ratio = 0.55
bpy.context.view_layer.objects.active = obj
bpy.ops.object.modifier_apply(modifier=mod.name)
export_glb(os.path.join(OUT_DIR, "elia-tramacere67.glb"))


# 4. Render di controllo ravvicinato (Elia fronte, Michele fronte + sx + dx, Giorgio fronte)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.render.resolution_x = 1600
scene.render.resolution_y = 480
scene.render.filepath = CHECK_IMG

views = [
    ("elia-tramacere67.glb", -3.2, 0.0),
    ("michele-della-rocca.glb", -1.6, 0.0),
    ("michele-della-rocca.glb", 0.0, math.pi / 2),
    ("michele-della-rocca.glb", 1.6, -math.pi / 2),
    ("giorgio-cacciapaglia14.glb", 3.2, 0.0),
]

for fname, x_pos, rot_z in views:
    bpy.ops.import_scene.gltf(filepath=os.path.join(OUT_DIR, fname))
    for o in [o for o in bpy.context.selected_objects if o.type == "MESH"]:
        o.location.x += x_pos
        o.rotation_euler.z += rot_z
        for mat in o.data.materials:
            if mat and mat.node_tree:
                bsdf = mat.node_tree.nodes.get("Principled BSDF")
                if bsdf:
                    col = bsdf.inputs["Base Color"].default_value
                    mat.diffuse_color = (col[0], col[1], col[2], 1.0)

cam_data = bpy.data.cameras.new("Cam")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 8.4
cam = bpy.data.objects.new("Cam", cam_data)
bpy.context.collection.objects.link(cam)
cam.location = (0, -8, 0.62)
cam.rotation_euler = (math.pi / 2, 0, 0)
scene.camera = cam
bpy.ops.render.render(write_still=True)
print("Saved check render:", CHECK_IMG)
