"""
Ottimizza e importa le foto reali dei giocatori/staff dalla cartella footage
in public/assets/foto/*.webp (480x640, ~25-40 KB) e aggiorna squadra.json.
"""

import os
import glob
import json
import re
from PIL import Image, ImageOps

FOOTAGE_DIR = r"C:\Users\User\Desktop\atletico tuglie\footage"
OUT_DIR = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public\assets\foto"
JSON_PATH = r"C:\Users\User\.gemini\antigravity\scratch\bobblehead-3d-web\public\data\squadra.json"


def norm(s):
    s = re.sub(r"\(staff\)", "", s, flags=re.I)
    return re.sub(r"[^a-z0-9]", "", s.lower())


ALIASES = {
    "badjiemodoulamin": "lamin",
    "samueleblandini": "blandini",
    "antoniocarteni": "carteni",
    "lidiacataldi": "lidia",
    "marcostefanelli": "marco",
    "angelochimienti": "chimienti",
    "andreastamerra": "staffandreastamerra",
    "gianlucaepifani": "staffgianlucaepifani",
}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    sources = {}
    for entry in os.listdir(FOOTAGE_DIR):
        full = os.path.join(FOOTAGE_DIR, entry)
        if os.path.isdir(full):
            imgs = sorted(
                glob.glob(os.path.join(full, "*.jpg"))
                + glob.glob(os.path.join(full, "*.jpeg"))
                + glob.glob(os.path.join(full, "*.png"))
            )
            if imgs:
                sources[norm(entry)] = imgs[0]
        elif entry.lower().endswith((".jpg", ".jpeg", ".png")):
            sources[norm(os.path.splitext(entry)[0])] = full

    with open(JSON_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    matched = 0
    for p in cfg["personaggi"]:
        key = norm(p["nome"])
        src_img = sources.get(key) or sources.get(ALIASES.get(key, ""))
        if not src_img:
            print("NO PHOTO:", p["nome"])
            continue

        out_name = f"{p['id']}.webp"
        out_path = os.path.join(OUT_DIR, out_name)

        im = ImageOps.exif_transpose(Image.open(src_img)).convert("RGB")
        w, h = im.size
        target_ratio = 3 / 4
        cur_ratio = w / h
        if cur_ratio > target_ratio:
            new_w = int(h * target_ratio)
            left = (w - new_w) // 2
            im = im.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target_ratio)
            top = int((h - new_h) * 0.20)
            im = im.crop((0, top, w, top + new_h))

        im.thumbnail((480, 640), Image.Resampling.LANCZOS)
        im.save(out_path, "WEBP", quality=82, method=4)
        p["foto"] = f"./assets/foto/{out_name}"
        matched += 1
        kb = os.path.getsize(out_path) // 1024
        print(f"OK | {p['nome']:24s} -> {out_name:32s} ({kb} KB)")

    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"\nTotale foto importate: {matched}")


if __name__ == "__main__":
    main()
