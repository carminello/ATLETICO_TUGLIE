"""
Converte un file .3mf di Snapmaker Orca / Bambu Studio (con colori multi-estrusore
e pittura paint_color) in un file .glb ottimizzato con compressione Draco per Three.js.

Uso con Blender:
  blender --background --python scripts/convert_3mf_to_glb.py -- input.3mf output.glb --target-height 1.38
"""

import sys
import os
import json
import zipfile
import argparse
import xml.etree.ElementTree as ET
from collections import Counter

import bpy
from mathutils import Vector, Matrix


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
    """
    Decodifica l'attributo paint_color di PrusaSlicer / OrcaSlicer / Bambu Studio.
    Restituisce l'indice estrusore 1-based.
    """
    if not paint_str:
        return default_ext

    # Casi comuni foglia singola (triangolo intero di un solo colore)
    if paint_str == "4":
        return 1
    if paint_str == "8":
        return 2
    if len(paint_str) == 2 and paint_str[1] in ("C", "c"):
        hi = int(paint_str[0], 16)
        return 3 + hi

    # Per triangoli suddivisi sui bordi, contiamo i nibble foglia dominanti
    # nella stringa esadecimale (in Orca/Prusa i nibble sono salvati dal fondo).
    counts = Counter()
    i = len(paint_str) - 1
    while i >= 0:
        n = int(paint_str[i], 16)
        i -= 1
        split_sides = n & 0x3
        if split_sides == 0:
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
    if counts:
        return counts.most_common(1)[0][0]
    return default_ext


def parse_3mf_transform(t_str):
    """Converte la matrice 3x4 del formato 3MF (vettori riga) in Matrix 4x4 di Blender."""
    if not t_str:
        return Matrix.Identity(4)
    vals = [float(v) for v in t_str.strip().split()]
    if len(vals) != 12:
        return Matrix.Identity(4)
    m00, m01, m02, m10, m11, m12, m20, m21, m22, tx, ty, tz = vals
    # In 3MF: [x' y' z' 1] = [x y z 1] * M  => in Blender (vettori colonna) è la trasposta
    return Matrix((
        (m00, m10, m20, tx),
        (m01, m11, m21, ty),
        (m02, m12, m22, tz),
        (0.0, 0.0, 0.0, 1.0),
    ))


def load_3mf_into_blender(input_3mf, target_height=1.38, decimate_ratio=1.0, rotate_z_deg=0.0):
    # Pulisci scena Blender
    bpy.ops.wm.read_factory_settings(use_empty=True)

    with zipfile.ZipFile(input_3mf, "r") as z:
        # 1. Colori filamento da project_settings.config
        filament_colors = ["#8000FF", "#FFD5F9", "#000000", "#FFFFFF"]
        if "Metadata/project_settings.config" in z.namelist():
            proj = json.loads(z.read("Metadata/project_settings.config").decode("utf-8", errors="ignore"))
            if proj.get("filament_colour"):
                filament_colors = proj["filament_colour"]
        # Corregge eventuale colore rosa-lilla segnaposto slicer per la pelle (#FFD5F9)
        filament_colors = ["#d6a27b" if c.strip().lower() == "#ffd5f9" else c for c in filament_colors]
        print("Filament colors:", filament_colors)

        # 2. Estrusori per parte da model_settings.config
        part_extruders = {}
        part_names = {}
        if "Metadata/model_settings.config" in z.namelist():
            ms_text = z.read("Metadata/model_settings.config").decode("utf-8", errors="ignore")
            ms_text = ms_text.replace("slic3rpe:", "")
            ms_root = ET.fromstring(ms_text)
            first_obj = ms_root.find("object")
            if first_obj is not None:
                for p in first_obj.findall("part"):
                    pid = p.attrib.get("id")
                    metas = {m.attrib["key"]: m.attrib["value"] for m in p.findall("metadata")}
                    ext_val = int(metas.get("extruder", "1") or "1")
                    if ext_val <= 0:
                        ext_val = 1
                    part_extruders[pid] = ext_val
                    part_names[pid] = metas.get("name", f"part_{pid}")
        print("Part extruders:", part_extruders, "names:", part_names)

        # Crea materiali Blender (1 per estrusore)
        materials = []
        for idx, hex_col in enumerate(filament_colors):
            mat = bpy.data.materials.new(name=f"Extruder_{idx + 1}_{hex_col}")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = hex_to_rgba_linear(hex_col)
                bsdf.inputs["Roughness"].default_value = 0.48
                bsdf.inputs["Metallic"].default_value = 0.04
            materials.append(mat)

        # 3. Leggi 3D/3dmodel.model per prendere solo il PRIMO assemblaggio (evita duplicati sul piatto)
        main_model = ET.fromstring(z.read("3D/3dmodel.model"))
        ns = {
            "m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
            "p": "http://schemas.microsoft.com/3dmanufacturing/production/2015/06",
        }

        resources = main_model.find("m:resources", ns)
        objects_in_main = resources.findall("m:object", ns)
        if not objects_in_main:
            raise RuntimeError("Nessun oggetto trovato in 3D/3dmodel.model")

        # Scegli il primo oggetto con componenti, altrimenti il primo con mesh
        target_obj = None
        for o in objects_in_main:
            if o.find("m:components", ns) is not None:
                target_obj = o
                break
        if target_obj is None:
            target_obj = objects_in_main[0]

        xml_cache = {}

        def get_submodel_object(path_in_zip, obj_id):
            clean_path = path_in_zip.lstrip("/")
            if clean_path not in xml_cache:
                xml_cache[clean_path] = ET.fromstring(z.read(clean_path))
            sub_root = xml_cache[clean_path]
            for o in sub_root.findall(".//m:object", ns):
                if o.attrib.get("id") == obj_id:
                    return o
            return None

        created_objects = []
        comps_el = target_obj.find("m:components", ns)
        if comps_el is not None:
            components = comps_el.findall("m:component", ns)
        else:
            components = [None]

        for comp_idx, comp in enumerate(components):
            if comp is not None:
                c_path = comp.attrib.get(f"{{{ns['p']}}}path") or comp.attrib.get("path")
                c_oid = comp.attrib.get("objectid")
                c_mat = parse_3mf_transform(comp.attrib.get("transform", ""))
                mesh_obj_el = get_submodel_object(c_path, c_oid)
                default_ext = part_extruders.get(c_oid, 1)
                name = part_names.get(c_oid, f"Part_{c_oid}")
            else:
                c_mat = Matrix.Identity(4)
                mesh_obj_el = target_obj
                default_ext = 1
                name = "MainMesh"

            if mesh_obj_el is None:
                continue

            verts_el = mesh_obj_el.findall(".//m:vertex", ns)
            tris_el = mesh_obj_el.findall(".//m:triangle", ns)
            if not verts_el or not tris_el:
                continue

            verts = []
            for v in verts_el:
                vec = Vector((float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"])))
                verts.append(c_mat @ vec)

            faces = []
            face_mat_indices = []
            for t in tris_el:
                v1 = int(t.attrib["v1"])
                v2 = int(t.attrib["v2"])
                v3 = int(t.attrib["v3"])
                if v1 == v2 or v2 == v3 or v1 == v3:
                    continue
                faces.append((v1, v2, v3))
                ext = decode_paint_color_extruder(t.attrib.get("paint_color", ""), default_ext)
                mat_idx = max(0, min(len(materials) - 1, ext - 1))
                face_mat_indices.append(mat_idx)

            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(verts, [], faces)
            for mat in materials:
                mesh.materials.append(mat)

            if len(mesh.polygons) == len(face_mat_indices):
                mesh.polygons.foreach_set("material_index", face_mat_indices)

            # Smooth shading sul corpo principale, flat/sharp sui loghi piccoli
            use_smooth = len(faces) > 25000
            mesh.polygons.foreach_set("use_smooth", [use_smooth] * len(mesh.polygons))
            mesh.update()

            bl_obj = bpy.data.objects.new(name, mesh)
            bpy.context.collection.objects.link(bl_obj)
            created_objects.append(bl_obj)
            print(f"Loaded part '{name}': {len(verts)} verts, {len(faces)} tris (default ext {default_ext})")

            # Decimazione opzionale SOLO su mesh molto dense (> 40k triangoli)
            if decimate_ratio < 0.99 and len(faces) > 40000:
                mod = bl_obj.modifiers.new(name="Decimate", type="DECIMATE")
                mod.ratio = decimate_ratio
                bpy.context.view_layer.objects.active = bl_obj
                bpy.ops.object.modifier_apply(modifier=mod.name)
                print(f"  Decimated '{name}' -> {len(bl_obj.data.polygons)} tris")

        if not created_objects:
            raise RuntimeError("Nessuna mesh creata dal file 3MF.")

        # Calcola bounding box globale
        all_coords = []
        for obj in created_objects:
            for v in obj.data.vertices:
                all_coords.append(obj.matrix_world @ v.co)

        min_x = min(c.x for c in all_coords)
        max_x = max(c.x for c in all_coords)
        min_y = min(c.y for c in all_coords)
        max_y = max(c.y for c in all_coords)
        min_z = min(c.z for c in all_coords)
        max_z = max(c.z for c in all_coords)

        raw_h = max_z - min_z
        cx = (min_x + max_x) * 0.5
        cy = (min_y + max_y) * 0.5
        scale = target_height / raw_h if raw_h > 0 else 1.0

        print(f"Raw bbox mm: X[{min_x:.2f}, {max_x:.2f}] Y[{min_y:.2f}, {max_y:.2f}] Z[{min_z:.2f}, {max_z:.2f}] (H={raw_h:.2f}mm)")
        print(f"Normalizing with scale={scale:.5f} -> target_height={target_height}")

        rot_mat = Matrix.Rotation(rotate_z_deg * 3.14159265 / 180.0, 4, "Z")

        for obj in created_objects:
            for v in obj.data.vertices:
                p = Vector(((v.co.x - cx) * scale, (v.co.y - cy) * scale, (v.co.z - min_z) * scale))
                v.co = rot_mat @ p
            obj.data.update()

        print(f"Normalized height: {target_height:.3f} (feet/base at Y=0 in Three.js, neck top at Y={target_height:.3f})")


def main():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser()
    parser.add_argument("input_3mf")
    parser.add_argument("output_glb")
    parser.add_argument("--target-height", type=float, default=1.38)
    parser.add_argument("--decimate", type=float, default=0.55)
    parser.add_argument("--rotate-z", type=float, default=0.0)
    args = parser.parse_args(argv)

    os.makedirs(os.path.dirname(os.path.abspath(args.output_glb)), exist_ok=True)
    load_3mf_into_blender(
        args.input_3mf,
        target_height=args.target_height,
        decimate_ratio=args.decimate,
        rotate_z_deg=args.rotate_z,
    )

    bpy.ops.export_scene.gltf(
        filepath=args.output_glb,
        export_format="GLB",
        export_yup=True,
        export_materials="EXPORT",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
    )

    size_kb = os.path.getsize(args.output_glb) / 1024.0
    print(f"Exported GLB successfully: {args.output_glb} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
