"""Bake the shelf's case and cartridge materials in Blender.

    blender-run --cpu 16 tools/shelf_bake/bake.py                 # -> <run>/out/*.exr
    cp -r <run>/out exr && blender-run --no-xvfb exr tools/shelf_bake/pack.py \
        -- --factory-startup --python pack.py -- exr              # -> <run2>/out/*.webp
    cp <run2>/out/*.webp static/shelf-mats/

The boxes on the shelf are drawn by the browser (CSS 3D), which is what lets you turn one
over and open it; what the browser cannot do is model them. So each kind of case is built
here for real — a keepcase with its rounded shell, its seam and hinge lines and its thumb
notch; a folded cardboard box with worn edges; a jewel case with its lid break and grip
ribs; a cartridge's and a game card's rounded sides — and every face is rendered twice, in
the same light: once as the object, once as a flat plane where that face is. The ratio
between the two is the shape alone, everything the flat CSS face lacks, and pack.py turns
it into an overlay (black where the shape darkens, white where it catches the light) that
the browser lays over the scan, nine-sliced so corners keep their size on every platform's
case. Nothing per game; it is re-run only when the models change.

Units are millimetres. Axes: X right, Y back (the front face looks down -Y), Z up — the
camera framings below match the CSS faces' own orientations (see shelf.js / style.css
.sh-case .f-*). Outputs, under //out/: <name>.exr (object) and <name>.ref.exr (flat),
linear, plus faces.json describing them.
"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Matrix, Vector

PPM = 4                    # render pixels per millimetre
OUT = os.path.join(os.getcwd(), "out")
os.makedirs(OUT, exist_ok=True)


# ---------- scene ----------

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 160
    sc.cycles.use_denoising = True
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_depth = "32"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.62, 0.62, 0.64, 1)
    bg.inputs["Strength"].default_value = 0.55
    # The shelf's light: up and to the left, in front — the same side every CSS gradient on
    # the case assumes (lit top and left edges, dark bottom and right).
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.2
    sun.data.angle = math.radians(28)
    d = -Vector((-0.55, -0.9, 0.85)).normalized()
    sun.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type = "ORTHO"
    cam.data.clip_start = 1
    cam.data.clip_end = 5000
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def box(name, dims, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * dims[0], v.co.y * dims[1], v.co.z * dims[2]))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    return ob


def sphere(name, r, loc):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=r)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    return ob


def bevel(ob, width, segments):
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width = width
    m.segments = segments
    m.limit_method = "NONE"
    m.harden_normals = False
    return m


def cut(ob, cutter):
    m = ob.modifiers.new("cut", "BOOLEAN")
    m.operation = "DIFFERENCE"
    m.solver = "EXACT"
    m.object = cutter
    cutter.hide_render = True
    cutter.display_type = "WIRE"
    return m


def ring_groove(ob, W, H, y, width, depth):
    """A groove running round the four sides at depth y — where two shell halves meet."""
    outer = box("ring", (W + 40, width, H + 40), (0, y, 0))
    inner = box("ring_in", (W - 2 * depth, width + 4, H - 2 * depth), (0, y, 0))
    cut(outer, inner)
    cut(ob, outer)


def material(name, rough, coat=0.0, coat_rough=0.05, spec=0.5, wear=None):
    """Neutral grey everywhere: the bake is of SHAPE, and colour comes from the CSS (the
    platform's plastic, the box's print). `wear` = (half extents) lightens the board where
    it is worn, on the edges, broken up by noise — a cardboard box's scuffed corners."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = coat_rough
    grey = (0.5, 0.5, 0.5, 1)
    if not wear:
        p.inputs["Base Color"].default_value = grey
        return m
    N = nt.nodes
    L = nt.links
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])

    def op(kind, a, b=None):
        n = N.new("ShaderNodeMath")
        n.operation = kind
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    # Distance to each pair of faces, in mm; on a face one of them is ~0, so the edge is
    # wherever the second-smallest is small: sum - max - min.
    e = [op("SUBTRACT", wear[i], op("ABSOLUTE", sep.outputs[i])) for i in range(3)]
    s = op("ADD", op("ADD", e[0], e[1]), e[2])
    mx = op("MAXIMUM", op("MAXIMUM", e[0], e[1]), e[2])
    mn = op("MINIMUM", op("MINIMUM", e[0], e[1]), e[2])
    e2 = op("SUBTRACT", op("SUBTRACT", s, mx), mn)
    near = N.new("ShaderNodeMapRange")
    near.interpolation_type = "SMOOTHSTEP"
    L.new(e2, near.inputs["Value"])
    near.inputs["From Min"].default_value = 2.6
    near.inputs["From Max"].default_value = 0.2
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 6
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    patchy = N.new("ShaderNodeMapRange")
    L.new(noise.outputs["Fac"], patchy.inputs["Value"])
    patchy.inputs["From Min"].default_value = 0.42
    patchy.inputs["From Max"].default_value = 0.62
    amt = op("MULTIPLY", near.outputs[0], patchy.outputs[0])
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    L.new(amt, mix.inputs["Factor"])
    mix.inputs["A"].default_value = grey
    mix.inputs["B"].default_value = (0.8, 0.8, 0.8, 1)
    L.new(mix.outputs["Result"], p.inputs["Base Color"])
    return m


# ---------- the faces ----------

# name: (centre fn, camera forward, right, up, size fn) for a W x D x H box.
FACES = {
    "front":  (lambda W, D, H: (0, -D / 2, 0), (0, 1, 0), (1, 0, 0), (0, 0, 1), lambda W, D, H: (W, H)),
    "right":  (lambda W, D, H: (W / 2, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1), lambda W, D, H: (D, H)),
    "left":   (lambda W, D, H: (-W / 2, 0, 0), (1, 0, 0), (0, -1, 0), (0, 0, 1), lambda W, D, H: (D, H)),
    "top":    (lambda W, D, H: (0, 0, H / 2), (0, 0, -1), (1, 0, 0), (0, 1, 0), lambda W, D, H: (W, D)),
    "bottom": (lambda W, D, H: (0, 0, -H / 2), (0, 0, 1), (1, 0, 0), (0, -1, 0), lambda W, D, H: (W, D)),
}


def frame(sc, cam, centre, fwd, right, up, size):
    fwd, right, up = Vector(fwd), Vector(right), Vector(up)
    m = Matrix((right, up, -fwd)).transposed().to_4x4()
    m.translation = Vector(centre) - fwd * 800
    cam.matrix_world = m
    w, h = size
    cam.data.ortho_scale = max(w, h)
    sc.render.resolution_x = round(w * PPM)
    sc.render.resolution_y = round(h * PPM)
    sc.render.resolution_percentage = 100


def shoot(sc, path):
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def bake(kind, W, D, H, build, faces, mat, ref_mat, meta):
    """Render `faces` of the model `build` makes, each with its flat reference."""
    sc, cam = reset()
    body = build(W, D, H)
    body.data.materials.append(material(**mat))
    ref = box("ref", (4000, 0.01, 4000))
    ref.data.materials.append(material(**ref_mat))
    for f in faces:
        cf, fwd, right, up, sf = FACES[f]
        c = cf(W, D, H)
        frame(sc, cam, c, fwd, right, up, sf(W, D, H))
        name = f"{kind}-{f}"
        body.hide_render = False
        ref.hide_render = True
        shoot(sc, os.path.join(OUT, name + ".exr"))
        # The flat plane where the face is, facing the same way.
        # (The plane is thin in Y, so its -Y side is turned to face the camera.)
        n = -Vector(fwd)
        ref.rotation_euler = Vector((0, -1, 0)).rotation_difference(n).to_euler()
        ref.location = c
        body.hide_render = True
        ref.hide_render = False
        shoot(sc, os.path.join(OUT, name + ".ref.exr"))
        meta[name] = {"mm": sf(W, D, H), "ppm": PPM}


# ---------- the models ----------

def keepcase(W, D, H):
    """A DVD keepcase: one moulded shell, edges rounded all round, the seam where the two
    halves meet running round the sides, the hinge lines pressed into the front and back
    a few mm in from the spine, and the thumb notch in the opening edge."""
    ob = box("keep", (W, D, H))
    bevel(ob, 2.2, 8)
    ring_groove(ob, W, H, 0.0, 0.5, 0.55)
    for y in (-D / 2, D / 2):
        cut(ob, box("hinge", (0.9, 0.5, H + 20), (-W / 2 + 7.5, y, 0)))
    cut(ob, sphere("thumb", 9.0, (W / 2 + 7.6, 0, 0)))
    return ob


def cardboard(W, D, H):
    """A printed cardboard box: crisp folds, slightly rounded by the board's own thickness.
    The wear is in its material (see material(wear=...))."""
    ob = box("card", (W, D, H))
    bevel(ob, 0.8, 3)
    return ob


def jewel(W, D, H):
    """A CD jewel case: square, barely rounded; the break where the lid meets the hinge a few
    mm from the spine; the line round the sides where lid meets tray; and the ribbed grips on
    the top and bottom edges by the opening side."""
    ob = box("jewel", (W, D, H))
    bevel(ob, 0.45, 3)
    cut(ob, box("lidbreak", (0.8, 0.6, H + 20), (-W / 2 + 6.0, -D / 2, 0)))
    ring_groove(ob, W, H, -D / 2 + 3.2, 0.45, 0.4)
    for z in (H / 2, -H / 2):
        rib = box("rib", (0.55, D + 20, 0.7), (W / 2 - 7.0, 0, z))
        arr = rib.modifiers.new("arr", "ARRAY")
        arr.count = 18
        arr.relative_offset_displace = (-2.4, 0, 0)
        cut(ob, rib)
    return ob


def cart_bar(depth, radius, seam):
    def build(W, D, H):
        ob = box("cart", (W, D, H))
        bevel(ob, radius, 8)
        if seam:
            ring_groove(ob, W, H, D * 0.1, 0.45, 0.5)
        return ob
    return build


def main():
    meta = {}
    plastic = dict(name="keep", rough=0.32, coat=0.7, coat_rough=0.06)
    board = dict(name="card", rough=0.85, spec=0.25)
    clear = dict(name="jewel", rough=0.04, coat=1.0, coat_rough=0.02, spec=1.0)
    bake("keep", 135, 14, 190, keepcase, ["front", "right", "left", "top", "bottom"],
         plastic, dict(plastic, name="keep_ref"), meta)
    bake("card", 127, 25, 178, cardboard, ["front", "right", "left", "top", "bottom"],
         dict(board, wear=(127 / 2, 25 / 2, 178 / 2)), dict(board, name="card_ref"), meta)
    bake("jewel", 142, 10, 125, jewel, ["front", "right", "left", "top", "bottom"],
         clear, dict(clear, name="jewel_ref"), meta)
    shell = dict(name="shell", rough=0.42, spec=0.45)
    # A cartridge's and a game card's sides: only the top wall is shot (a bar W long, D
    # deep); pack.py turns it for the side walls.
    bake("cart", 100, 13, 60, cart_bar(13, 2.0, True), ["top"], shell,
         dict(shell, name="shell_ref"), meta)
    bake("gcard", 100, 4, 60, cart_bar(4, 0.9, False), ["top"], shell,
         dict(shell, name="shell_ref"), meta)
    with open(os.path.join(OUT, "faces.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("BAKED", sorted(meta))


main()
