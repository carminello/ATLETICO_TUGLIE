"""
Converte in blocco le teste .3mf di una cartella in file .glb compressi Draco,
leggendo l'estrusore di default da model_settings.config e correggendo i colori
segnaposto/sfalsati dello slicer (pelle rosa, barba/capelli viola, occhi bianchi).
"""

import sys
import os
import re
import glob
import json
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter

import bpy
from mathutils import Vector

MM_TO_THREE_SCALE = 0.01899
DECIMATE_RATIO = 0.35

# Correzioni mirate sui colori filamento sfalsati/segnaposto dello slicer (slug -> {hex_lower: hex_corretto})
COLOR_FIXES = {
    "francomanco19": {"#ffcee7": "#d6a27b"},
    "davidepisanello20": {"#daa5a5": "#d6a27b"},
    "giorgio-cacciapaglia14": {"#ffffff": "#141414"},
    "mario-linciano": {"#795888": "#473238"},
    "michele-della-rocca": {"#4f3566": "#3e3639"},
    "michele-tundo": {"#405b2b": "#37322e"},
    "staff-biagio-deblasi": {"#573361": "#252121"},
    "staff-cosimo-rizzo": {"#563467": "#2e2624"},
    "stefano-solida": {"#cca99c": "#d6a382", "#533a6e": "#3e2a20"},
    "badjie-modou-lamin22": {"#562a64": "#453d41"},
    "gabriele-tau12-portiere": {"#512b57": "#7d4c28"},
    "pasquale-nassisi25": {"#ac95b4": "#d5a372", "#493865": "#59493a"},
    "riccardo-gnoni28": {"#573360": "#503227"},
    "staff-paolo-greco": {"#502961": "#282224"},
}


def srgb_to_linear(c):
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def hex_to_rgba_linear(hex_str):
    h = hex_str.strip().lstrip("#")
    if len(h) != 6:
        return (0.8, 0.8, 0.8, 1.0)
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


def slugify(filename):
    base = os.path.splitext(os.path.basename(filename))[0].lower()
    base = re.sub(r"^testa\s*", "", base)
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base


def get_default_head_extruder(z):
    """Legge l'estrusore assegnato alla testa in Metadata/model_settings.config (1-based)."""
    if "Metadata/model_settings.config" not in z.namelist():
        return 1
    ms = z.read("Metadata/model_settings.config").decode("utf-8", errors="ignore").replace("slic3rpe:", "")
    root = ET.fromstring(ms)
    for obj in root.findall("object"):
        obj_metas = {m.attrib["key"]: m.attrib["value"] for m in obj.findall("metadata")}
        parts = obj.findall("part")
        for p in parts:
            p_metas = {m.attrib["key"]: m.attrib["value"] for m in p.findall("metadata")}
            if "head" in (p_metas.get("name", "") or "").lower() or len(parts) == 1:
                raw = p_metas.get("extruder") or obj_metas.get("extruder") or "1"
                val = int(raw) if str(raw).isdigit() else 1
                return val if val > 0 else 1
    return 1


def extract_head_element(z, ns):
    main_root = ET.fromstring(z.read("3D/3dmodel.model"))

    head_submodels = [n for n in z.namelist() if n.startswith("3D/Objects/") and "head" in n.lower() and n.endswith(".model")]
    if head_submodels:
        sub_root = ET.fromstring(z.read(head_submodels[0]))
        obj = sub_root.find(".//m:object", ns)
        if obj is not None:
            return obj

    for obj in main_root.findall(".//m:object", ns):
        if (obj.attrib.get("name") or "").strip().lower() == "head":
            return obj

    other_sub = [n for n in z.namelist() if n.startswith("3D/Objects/") and n.endswith(".model")]
    if other_sub:
        sub_root = ET.fromstring(z.read(other_sub[0]))
        obj = sub_root.find(".//m:object", ns)
        if obj is not None:
            return obj

    objs = main_root.findall(".//m:object", ns)
    if objs:
        return max(objs, key=lambda o: len(o.findall(".//m:vertex", ns)))
    return None


def convert_single_head(input_3mf, output_glb, slug):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}

    with zipfile.ZipFile(input_3mf, "r") as z:
        filament_colors = ["#000000", "#d6a27b", "#FFFFFF", "#473460"]
        if "Metadata/project_settings.config" in z.namelist():
            proj = json.loads(z.read("Metadata/project_settings.config").decode("utf-8", errors="ignore"))
            if proj.get("filament_colour"):
                filament_colors = proj["filament_colour"]

        # Applica eventuali correzioni colore per questo slug
        fixes = COLOR_FIXES.get(slug, {})
        fixed_colors = []
        for c in filament_colors:
            fixed_colors.append(fixes.get(c.strip().lower(), c))

        default_ext = get_default_head_extruder(z)

        head_el = extract_head_element(z, ns)
        if head_el is None:
            raise RuntimeError(f"Nessuna testa trovata in {input_3mf}")

        verts_el = head_el.findall(".//m:vertex", ns)
        tris_el = head_el.findall(".//m:triangle", ns)

        verts = [Vector((float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"]))) for v in verts_el]
        xs = [v.x for v in verts]
        ys = [v.y for v in verts]
        zs = [v.z for v in verts]
        cx = (min(xs) + max(xs)) * 0.5
        cy = (min(ys) + max(ys)) * 0.5
        min_z = min(zs)
        verts = [Vector(((v.x - cx) * MM_TO_THREE_SCALE, (v.y - cy) * MM_TO_THREE_SCALE, (v.z - min_z) * MM_TO_THREE_SCALE)) for v in verts]

        materials = []
        for idx, hex_col in enumerate(fixed_colors):
            mat = bpy.data.materials.new(name=f"Ext_{idx + 1}_{hex_col}")
            bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
            if bsdf:
                bsdf.inputs["Base Color"].default_value = hex_to_rgba_linear(hex_col)
                bsdf.inputs["Roughness"].default_value = 0.52
                bsdf.inputs["Metallic"].default_value = 0.02
            materials.append(mat)

        faces = []
        face_mats = []
        for t in tris_el:
            v1, v2, v3 = int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])
            if v1 == v2 or v2 == v3 or v1 == v3:
                continue
            faces.append((v1, v2, v3))
            ext = decode_paint_color_extruder(t.attrib.get("paint_color", ""), default_ext)
            face_mats.append(max(0, min(len(materials) - 1, ext - 1)))

        mesh = bpy.data.meshes.new("Head")
        mesh.from_pydata(verts, [], faces)
        for mat in materials:
            mesh.materials.append(mat)
        if len(mesh.polygons) == len(face_mats):
            mesh.polygons.foreach_set("material_index", face_mats)
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()

        obj = bpy.data.objects.new("Head", mesh)
        bpy.context.collection.objects.link(obj)

        if len(faces) > 60000:
            mod = obj.modifiers.new(name="Decimate", type="DECIMATE")
            mod.ratio = DECIMATE_RATIO
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)

        bpy.ops.export_scene.gltf(
            filepath=output_glb,
            export_format="GLB",
            export_yup=True,
            export_materials="EXPORT",
            export_draco_mesh_compression_enable=True,
            export_draco_mesh_compression_level=6,
        )

        size_kb = os.path.getsize(output_glb) / 1024.0
        print(f"FIXED | {slug:28s} | default_ext={default_ext} | colors={fixed_colors} | {size_kb:.0f} KB")


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    if len(args) < 2:
        sys.exit(1)

    in_dir, out_dir = args[0], args[1]
    only_slugs = set(args[2].split(",")) if len(args) >= 3 and args[2] else None
    os.makedirs(out_dir, exist_ok=True)

    for f in sorted(glob.glob(os.path.join(in_dir, "*.3mf"))):
        slug = slugify(f)
        if only_slugs and slug not in only_slugs:
            continue
        convert_single_head(f, os.path.join(out_dir, f"{slug}.glb"), slug)


if __name__ == "__main__":
    main()
