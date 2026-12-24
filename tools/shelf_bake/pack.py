"""Turn bake.py's renders into the shelf's overlays (a Blender script: it needs numpy and an
EXR reader, and Blender bundles both).

    blender-run <bake out dir> tools/shelf_bake/pack.py -- --factory-startup --python pack.py -- <dir>
    cp <out>/out/*.webp static/shelf-mats/

For every face: S = object / flat plane, in linear light, which is the shape's own shading
and nothing else (the light's level and falloff are the same in both and cancel). Encoded
for plain alpha compositing, no blend mode — a blend mode inside a preserve-3d case is what
stopped the disc's sheen painting at all (see .md-disc in style.css):

    darker  (S < 1): black at alpha 1 - S'      over the scan:  scan * S'
    lighter (S > 1): white at alpha S' - 1      over a mid-tone: about scan * S'

where S' = S^(1/2.2), since the browser composites in sRGB. Outside the object's silhouette
(its rounded corners, seen from that side) the overlay is empty.

The cartridge and game-card walls are shot as the TOP wall only; the side walls get it
turned a quarter clockwise, which is how their CSS faces are oriented (back on the right).
"""
import os
import sys

import bpy
import numpy as np

SRC = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "."
OUT = os.path.join(os.getcwd(), "out")
os.makedirs(OUT, exist_ok=True)

# How hard each face's shading is laid on. The cardboard's wear and the jewel case's glints
# are the point of those materials; a keepcase is mostly smooth plastic under a sleeve.
STRENGTH = {"keep": 2.2, "card": 2.6, "jewel": 1.8, "cart": 2.0, "gcard": 2.0}
MAX_DARK, MAX_LIGHT = 0.85, 0.7


def load(path):
    im = bpy.data.images.load(path)
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    return px.reshape(h, w, 4)


def lum(px):
    a = np.maximum(px[..., 3], 1e-3)
    rgb = px[..., :3] / a[..., None]                       # Cycles' EXR is premultiplied
    return rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32), px[..., 3]


def save(name, rgba):
    h, w = rgba.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=True)
    im.alpha_mode = "STRAIGHT"
    im.pixels.foreach_set(rgba.astype(np.float32).ravel())
    im.filepath_raw = os.path.join(OUT, name + ".webp")
    im.file_format = "WEBP"
    sc = bpy.context.scene
    sc.render.image_settings.file_format = "WEBP"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.quality = 92
    im.save_render(im.filepath_raw, scene=sc)
    print("PACKED", name, w, h)


def main():
    for f in sorted(os.listdir(SRC)):
        if not f.endswith(".exr") or f.endswith(".ref.exr"):
            continue
        name = f[:-4]
        kind = name.split("-")[0]
        obj, cover = lum(load(os.path.join(SRC, f)))
        ref, _ = lum(load(os.path.join(SRC, name + ".ref.exr")))
        s = np.power(np.clip(obj / np.maximum(ref, 1e-4), 0, 4), 1 / 2.2)
        k = STRENGTH[kind]
        dark = np.clip((1 - s) * k, 0, MAX_DARK)
        light = np.clip((s - 1) * k, 0, MAX_LIGHT)
        out = np.zeros(s.shape + (4,), np.float32)
        lit = s > 1
        out[..., :3][lit] = 1.0
        out[..., 3] = np.where(lit, light, dark) * np.clip(cover, 0, 1)
        if kind in ("cart", "gcard"):
            save(f"{kind}-wall-h", out)
            # Blender's rows run bottom-up, so this turns the picture a quarter CLOCKWISE.
            save(f"{kind}-wall-v", np.rot90(out, k=1))
        else:
            save(name, out)


main()
