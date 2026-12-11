"""Строит карту из JSON в Blender с фототекстурами и моделями Poly Haven и рендерит кадры.

blender -b --factory-startup -P render_map_blender.py -- MAP.json OUT_DIR ASSETS_DIR SAMPLES [CAMERA|all]

Оси: план x -> Blender X, план y -> Blender -Y, z вверх. Всё в метрах.
"""
import json
import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MAP_PATH, OUT_DIR, ASSETS = argv[0], argv[1], argv[2]
SAMPLES = int(argv[3]) if len(argv) > 3 else 48
ONLY_CAM = argv[4] if len(argv) > 4 else "all"
HERE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(OUT_DIR, exist_ok=True)

M = json.load(open(MAP_PATH, encoding="utf-8"))
LIB = json.load(open(os.path.join(HERE, "assets.json"), encoding="utf-8"))
NIGHT = M.get("time_of_day", "night") == "night"
SPAWN_COL = {"player": (0.1, 0.5, 1), "squad": (0.3, 0.7, 1), "enemy": (1, 0.05, 0.03),
             "hostage": (1, 0.8, 0.0), "objective": (1, 0.45, 0.0)}

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def new_col(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    return c


COL_MAP = new_col("Map")
COL_ROOF = new_col("Roof")
COL_MARK = new_col("Markers")
COL_PEOPLE = new_col("People")
COL_LIB = new_col("Lib")
bpy.context.view_layer.layer_collection.children["Lib"].exclude = True


def P(x, y, z=0.0):
    return Vector((x, -y, z))


# ---------------------------------------------------------------- материалы
_mats = {}


def node(nt, kind, x=0, y=0, **props):
    n = nt.nodes.new(kind)
    n.location = (x, y)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def load_img(folder, short, color=True):
    for ext in (".jpg", ".png"):
        p = os.path.join(folder, short + ext)
        if os.path.exists(p):
            img = bpy.data.images.load(p, check_existing=True)
            if not color:
                img.colorspace_settings.name = "Non-Color"
            return img
    return None


def material(name):
    if name in _mats:
        return _mats[name]
    spec = LIB["materials"].get(name, {"tex": None, "tile": 2, "metal": 0})
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; L = nt.links
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Metallic"].default_value = spec.get("metal", 0)
    folder = os.path.join(ASSETS, "textures", spec.get("tex") or "_none")

    tc = node(nt, "ShaderNodeTexCoord", -1400, 0)
    mp = node(nt, "ShaderNodeMapping", -1200, 0)
    s = 1.0 / spec.get("tile", 2)
    mp.inputs["Scale"].default_value = (s, s, s)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])

    def tex(short, color, y):
        img = load_img(folder, short, color)
        if not img:
            return None
        t = node(nt, "ShaderNodeTexImage", -900, y, projection="BOX", projection_blend=0.3)
        t.image = img
        L.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t

    diff = tex("diff", True, 300)
    rough = tex("rough", False, 0)
    disp = tex("disp", False, -300)

    geo = node(nt, "ShaderNodeNewGeometry", -1400, -600)
    sep_p = node(nt, "ShaderNodeSeparateXYZ", -1200, -600)
    L.new(geo.outputs["Position"], sep_p.inputs[0])

    # базовый цвет: текстура * оттенок * крупные пятна * грязь у пола
    col_out = diff.outputs["Color"] if diff else None
    if not diff:
        rgb = node(nt, "ShaderNodeRGB", -900, 300)
        rgb.outputs[0].default_value = (0.3, 0.3, 0.3, 1)
        col_out = rgb.outputs[0]

    def multiply(a, b_socket=None, b_value=None, x=-500, y=300):
        mx = node(nt, "ShaderNodeMix", x, y, data_type="RGBA", blend_type="MULTIPLY")
        mx.inputs["Factor"].default_value = 1.0
        L.new(a, mx.inputs[6])
        if b_socket is not None:
            L.new(b_socket, mx.inputs[7])
        else:
            mx.inputs[7].default_value = b_value
        return mx.outputs[2]

    tint = spec.get("tint")
    if tint:
        col_out = multiply(col_out, b_value=(*tint, 1), x=-650)
    big = node(nt, "ShaderNodeTexNoise", -900, 600)
    big.inputs["Scale"].default_value = 0.35
    big.inputs["Detail"].default_value = 6
    L.new(geo.outputs["Position"], big.inputs["Vector"])
    big_r = node(nt, "ShaderNodeMapRange", -700, 600)
    big_r.inputs["From Min"].default_value = 0.35; big_r.inputs["From Max"].default_value = 0.65
    big_r.inputs["To Min"].default_value = 0.6; big_r.inputs["To Max"].default_value = 1.05
    L.new(big.outputs["Fac"], big_r.inputs["Value"])
    col_out = multiply(col_out, big_r.outputs["Result"], x=-450, y=450)
    if spec.get("grime"):
        gr = node(nt, "ShaderNodeMapRange", -700, 800)
        gr.inputs["From Min"].default_value = 0.0; gr.inputs["From Max"].default_value = 1.6
        gr.inputs["To Min"].default_value = 0.35; gr.inputs["To Max"].default_value = 1.0
        L.new(sep_p.outputs["Z"], gr.inputs["Value"])
        col_out = multiply(col_out, gr.outputs["Result"], x=-300, y=600)

    rough_out = rough.outputs["Color"] if rough else None
    if spec.get("puddles"):
        # лужи: только на горизонтальных поверхностях, гладкие и тёмные
        sep_n = node(nt, "ShaderNodeSeparateXYZ", -1200, -900)
        L.new(geo.outputs["Normal"], sep_n.inputs[0])
        up = node(nt, "ShaderNodeMath", -1000, -900, operation="GREATER_THAN")
        up.inputs[1].default_value = 0.9
        L.new(sep_n.outputs["Z"], up.inputs[0])
        pn = node(nt, "ShaderNodeTexNoise", -1000, -1100)
        pn.inputs["Scale"].default_value = 0.12; pn.inputs["Detail"].default_value = 4
        L.new(geo.outputs["Position"], pn.inputs["Vector"])
        pr = node(nt, "ShaderNodeMapRange", -800, -1100)
        pr.inputs["From Min"].default_value = 0.6; pr.inputs["From Max"].default_value = 0.64
        L.new(pn.outputs["Fac"], pr.inputs["Value"])
        mask = node(nt, "ShaderNodeMath", -600, -1000, operation="MULTIPLY")
        L.new(up.outputs[0], mask.inputs[0]); L.new(pr.outputs["Result"], mask.inputs[1])
        if rough_out is not None:
            rm = node(nt, "ShaderNodeMix", -300, -200, data_type="FLOAT")
            L.new(mask.outputs[0], rm.inputs["Factor"])
            L.new(rough_out, rm.inputs[2]); rm.inputs[3].default_value = 0.03
            rough_out = rm.outputs[0]
        dm = node(nt, "ShaderNodeMix", -150, 300, data_type="RGBA")
        L.new(mask.outputs[0], dm.inputs["Factor"])
        L.new(col_out, dm.inputs[6]); dm.inputs[7].default_value = (0.02, 0.02, 0.02, 1)
        dmm = node(nt, "ShaderNodeMath", -150, 100, operation="MULTIPLY")
        L.new(mask.outputs[0], dmm.inputs[0]); dmm.inputs[1].default_value = 0.6
        col_mix = node(nt, "ShaderNodeMix", 0, 300, data_type="RGBA")
        L.new(dmm.outputs[0], col_mix.inputs["Factor"])
        L.new(col_out, col_mix.inputs[6]); L.new(dm.outputs[2], col_mix.inputs[7])
        col_out = col_mix.outputs[2]

    L.new(col_out, bsdf.inputs["Base Color"])
    if rough_out is not None:
        L.new(rough_out, bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.8
    if disp:
        bump = node(nt, "ShaderNodeBump", -300, -400)
        bump.inputs["Strength"].default_value = 0.6
        bump.inputs["Distance"].default_value = 0.03
        L.new(disp.outputs["Color"], bump.inputs["Height"])
        L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _mats[name] = m
    return m


def simple_mat(name, color, rough=0.8, metal=0.0, emit=0.0, alpha=None, transmission=0.0):
    if name in _mats:
        return _mats[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
    _mats[name] = m
    return m


def chainlink_mat():
    """Сетка-рабица: процедурные ромбы через альфу."""
    if "chainlink" in _mats:
        return _mats["chainlink"]
    m = bpy.data.materials.new("chainlink"); m.use_nodes = True
    nt = m.node_tree; L = nt.links
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.25, 0.24, 0.22, 1)
    b.inputs["Metallic"].default_value = 0.8
    b.inputs["Roughness"].default_value = 0.6
    tc = node(nt, "ShaderNodeTexCoord", -1200, 0)
    sep = node(nt, "ShaderNodeSeparateXYZ", -1000, 0)
    L.new(tc.outputs["Object"], sep.inputs[0])
    outs = []
    for i, sign in enumerate((1, -1)):
        add = node(nt, "ShaderNodeMath", -800, i * 200, operation="MULTIPLY_ADD")
        L.new(sep.outputs["Z"], add.inputs[0]); add.inputs[1].default_value = sign
        L.new(sep.outputs["X"], add.inputs[2])
        sc = node(nt, "ShaderNodeMath", -650, i * 200, operation="MULTIPLY")
        L.new(add.outputs[0], sc.inputs[0]); sc.inputs[1].default_value = 1 / 0.06
        fr = node(nt, "ShaderNodeMath", -500, i * 200, operation="FRACT")
        L.new(sc.outputs[0], fr.inputs[0])
        lt = node(nt, "ShaderNodeMath", -350, i * 200, operation="LESS_THAN")
        L.new(fr.outputs[0], lt.inputs[0]); lt.inputs[1].default_value = 0.13
        outs.append(lt)
    mx = node(nt, "ShaderNodeMath", -200, 0, operation="MAXIMUM")
    L.new(outs[0].outputs[0], mx.inputs[0]); L.new(outs[1].outputs[0], mx.inputs[1])
    L.new(mx.outputs[0], b.inputs["Alpha"])
    _mats["chainlink"] = m
    return m


# ---------------------------------------------------------------- геометрия
def add_box(name, center, size, rot_z_deg=0.0, mat="concrete", col=None, bevel=0.012, mat_obj=None):
    """Отдельный меш реального размера (чтобы текстуры ложились в метрах)."""
    sx, sy, sz = size
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = center
    ob.rotation_euler = (0, 0, math.radians(rot_z_deg))
    (col or COL_MAP).objects.link(ob)
    me.materials.append(mat_obj or material(mat))
    if bevel and min(size) > bevel * 3:
        md = ob.modifiers.new("bevel", "BEVEL")
        md.width = bevel; md.segments = 1; md.limit_method = "ANGLE"
    return ob


def build_floors():
    for f in M.get("floors", []):
        roof = f["z"] >= 9
        add_box(f["name"], P(f["x"] + f["w"] / 2, f["y"] + f["d"] / 2, f["z"] - f["t"] / 2),
                (f["w"], f["d"], f["t"]), 0, f["mat"], COL_ROOF if roof else COL_MAP, bevel=0)


def wall_pieces(w):
    ax, ay = w["a"]; bx, by = w["b"]
    L = math.hypot(bx - ax, by - ay); H = w["h"]
    pieces, cur = [], 0.0
    for o in sorted(w.get("openings", []), key=lambda o: o["at"]):
        s0, s1 = o["at"], o["at"] + o["w"]
        if s0 > cur:
            pieces.append((cur, s0, 0, H))
        if o["bottom"] > 0:
            pieces.append((s0, s1, 0, o["bottom"]))
        if o["top"] < H:
            pieces.append((s0, s1, o["top"], H))
        cur = max(cur, s1)
    if cur < L:
        pieces.append((cur, L, 0, H))
    return pieces


def build_fence(w, a, u, L, yaw, z0):
    for i, (s0, s1, bot, top) in enumerate(wall_pieces(w)):
        if bot > 0:
            continue
        mid = (s0 + s1) / 2
        c = a + u * mid; c.z = z0 + top / 2
        add_box("%s_mesh%d" % (w["name"], i), c, (s1 - s0, 0.01, top - 0.05), yaw,
                mat_obj=chainlink_mat(), bevel=0)
        c2 = a + u * mid; c2.z = z0 + top - 0.02
        add_box("%s_rail%d" % (w["name"], i), c2, (s1 - s0, 0.04, 0.04), yaw, "fence", bevel=0)
        n = max(1, int((s1 - s0) / 3))
        for k in range(n + 1):
            pc = a + u * (s0 + (s1 - s0) * k / n); pc.z = z0 + top / 2
            add_box("%s_post%d_%d" % (w["name"], i, k), pc, (0.06, 0.06, top), yaw, "fence", bevel=0)


def build_rail(w, a, u, L, yaw, z0):
    for i, (s0, s1, bot, top) in enumerate(wall_pieces(w)):
        if bot > 0:
            continue
        mid = (s0 + s1) / 2
        for hz in (top - 0.03, top * 0.5):
            c = a + u * mid; c.z = z0 + hz
            add_box("%s_bar%d_%.1f" % (w["name"], i, hz), c, (s1 - s0, 0.05, 0.05), yaw, "metal", bevel=0)
        n = max(1, int((s1 - s0) / 1.5))
        for k in range(n + 1):
            pc = a + u * (s0 + (s1 - s0) * k / n); pc.z = z0 + top / 2
            add_box("%s_post%d_%d" % (w["name"], i, k), pc, (0.05, 0.05, top), yaw, "metal", bevel=0)


def build_walls():
    glass = simple_mat("dirty_glass", (0.5, 0.48, 0.4), rough=0.35, transmission=0.9)
    for w in M.get("walls", []):
        a = P(*w["a"]); b = P(*w["b"])
        d = b - a; L = d.length; u = d / L
        yaw = math.degrees(math.atan2(d.y, d.x))
        z0 = w.get("z", 0)
        if w["mat"] == "fence":
            build_fence(w, a, u, L, yaw, z0); continue
        if w["name"].startswith("Rail_"):
            build_rail(w, a, u, L, yaw, z0); continue
        for i, (s0, s1, bot, top) in enumerate(wall_pieces(w)):
            c = a + u * ((s0 + s1) / 2); c.z = z0 + (bot + top) / 2
            add_box("%s_%d" % (w["name"], i), c, (s1 - s0, w["t"], top - bot), yaw, w["mat"])
        for j, o in enumerate(w.get("openings", [])):
            k = o["kind"]
            c = a + u * (o["at"] + o["w"] / 2)
            hgt = o["top"] - o["bottom"]
            if k == "window":
                c.z = z0 + o["bottom"] + hgt / 2
                add_box("Glass_%s_%d" % (w["name"], j), c, (o["w"], 0.012, hgt), yaw, mat_obj=glass, bevel=0)
            elif k == "roller_closed_breach":
                c.z = z0 + o["bottom"] + hgt / 2
                add_box("Shutter_%s_%d" % (w["name"], j), c, (o["w"], 0.08, hgt), yaw, "shutter")
            elif k == "roller_broken":  # ворота приподняты и перекошены
                c.z = z0 + o["top"] - hgt * 0.22
                add_box("ShutterBroken_%s_%d" % (w["name"], j), c, (o["w"], 0.08, hgt * 0.44), yaw, "shutter")
            elif k in ("door_locked", "door_heavy"):
                c.z = z0 + o["bottom"] + hgt / 2
                add_box("Door_%s_%d" % (w["name"], j), c, (o["w"], 0.06, hgt), yaw,
                        "panel" if k == "door_heavy" else "wood")


def build_stairs():
    dirs = {"south": (0, 1), "north": (0, -1), "east": (1, 0), "west": (-1, 0)}
    for st in M.get("stairs", []):
        ddx, ddy = dirs[st["dir"]]
        rise = st["z1"] - st["z0"]
        n = max(2, int(round(rise / 0.18)))
        sh, sl = rise / n, st["len"] / n
        for i in range(n):
            along = (i + 0.5) * sl; top = st["z1"] - i * sh
            if ddy:
                px, py, size = st["x"] + st["w"] / 2, st["y"] + ddy * along, (st["w"], sl, 0.05)
            else:
                px, py, size = st["x"] + ddx * along, st["y"] + st["w"] / 2, (sl, st["w"], 0.05)
            add_box("%s_%02d" % (st["name"], i), P(px, py, top - 0.025), size, 0, st["mat"], bevel=0)
        # косоуры по бокам
        length = math.hypot(st["len"], rise)
        ang = math.atan2(rise, st["len"])
        for side in (0, 1):
            if ddy:
                cx = st["x"] + side * st["w"]; cy = st["y"] + ddy * st["len"] / 2
            else:
                cx = st["x"] + ddx * st["len"] / 2; cy = st["y"] + side * st["w"]
            ob = add_box("%s_stringer%d" % (st["name"], side), P(cx, cy, st["z0"] + rise / 2 - 0.1),
                         (0.06, length, 0.25) if ddy else (length, 0.06, 0.25), 0, "metal", bevel=0)
            if ddy:
                ob.rotation_euler = (ang * (1 if ddy > 0 else -1), 0, 0)
            else:
                ob.rotation_euler = (0, ang * (1 if ddx < 0 else -1), 0)


# ---------------------------------------------------------------- модели
_models = {}


def load_model(name):
    if name in _models:
        return _models[name]
    path = os.path.join(ASSETS, "models", name, name + ".gltf")
    if not os.path.exists(path):
        print("НЕТ МОДЕЛИ", name, flush=True)
        _models[name] = None
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    col = bpy.data.collections.new("M_" + name)
    COL_LIB.children.link(col)
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    bpy.context.view_layer.update()
    mn = Vector((1e9, 1e9, 1e9)); mx = Vector((-1e9, -1e9, -1e9))
    for o in new:
        if o.type != "MESH":
            continue
        for v in o.bound_box:
            w = o.matrix_world @ Vector(v)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    col.instance_offset = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    info = {"col": col, "size": mx - mn}
    _models[name] = info
    return info


def place(name, loc, rot_deg, scale=1.0, col=None, tilt=0.0):
    info = load_model(name)
    if not info:
        return None
    e = bpy.data.objects.new(name + "_inst", None)
    e.instance_type = "COLLECTION"
    e.instance_collection = info["col"]
    e.location = loc
    e.rotation_euler = (math.radians(tilt), 0, math.radians(rot_deg))
    if tilt:  # лежащая модель: поднимаем, чтобы не уходила в пол
        e.location.z += info["size"].y * scale / 2 * math.sin(math.radians(abs(tilt)))
    e.scale = (scale, scale, scale)
    (col or COL_MAP).objects.link(e)
    return e


def place_fit(b):
    info = load_model(b["model"])
    if not info:
        return False
    mx, my, mz = info["size"]
    bw, bd, bh = b["w"], b["d"], b["h"]
    extra = 0.0
    if (bw >= bd) != (mx >= my):
        extra = 90.0; mx, my = my, mx
    rot = -b.get("rot", 0)
    z = b.get("z", 0)
    c = P(b["x"] + bw / 2, b["y"] + bd / 2, z)
    max_s = b.get("max_scale", 3.0 if b["mat"] == "rack" else 1.3)
    if b.get("fit") == "array":
        long_box, short_box = max(bw, bd), min(bw, bd)
        long_m, short_m = max(mx, my), min(mx, my)
        s = min(short_box / short_m, bh * 1.3 / mz, max_s)
        n = max(1, int(round(long_box / (long_m * s))))
        step = long_box / n
        r = math.radians(rot)
        axis = Vector((math.cos(r), math.sin(r), 0)) if bw >= bd else Vector((-math.sin(r), math.cos(r), 0))
        for i in range(n):
            place(b["model"], c + axis * ((i + 0.5) * step - long_box / 2), rot + extra, s)
    else:
        s = min(bw / mx, bd / my, bh * 1.3 / mz, max_s)
        place(b["model"], c, rot + extra, s)
    return True


def build_boxes():
    for b in M.get("boxes", []):
        if b.get("model") and place_fit(b):
            continue
        z = b.get("z", 0)
        add_box(b["name"], P(b["x"] + b["w"] / 2, b["y"] + b["d"] / 2, z + b["h"] / 2),
                (b["w"], b["d"], b["h"]), -b.get("rot", 0), b["mat"], bevel=0.03)


def build_props():
    for p in M.get("props", []):
        sc = p.get("scale", 1.0)
        info = load_model(p["model"])
        if info and p.get("height"):  # точная высота в метрах — у некоторых моделей странный масштаб
            sc = p["height"] / max(info["size"].z, 1e-3)
        elif info and max(info["size"]) * sc > 8:
            print("ВНИМАНИЕ: модель %s огромная (%.1f м), ужимаю до 2 м" % (p["model"], max(info["size"])), flush=True)
            sc = 2.0 / max(info["size"])
        place(p["model"], P(p["x"], p["y"], p.get("z", 0)), -p.get("rot", 0), sc, tilt=p.get("tilt", 0.0))


def blocked(x, y, pad):
    for b in M.get("boxes", []):
        if b.get("z", 0) > 1:
            continue
        if b["x"] - pad < x < b["x"] + b["w"] + pad and b["y"] - pad < y < b["y"] + b["d"] + pad:
            return True
    for w in M.get("walls", []):
        if w.get("z", 0) > 1:
            continue
        ax, ay = w["a"]; bx, by = w["b"]
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        if math.hypot(x - ax - t * dx, y - ay - t * dy) < pad + w["t"] / 2:
            return True
    for s in M.get("spawns", []):
        if math.hypot(x - s["x"], y - s["y"]) < 1.0:
            return True
    for c in M.get("cameras", []):
        if math.hypot(x - c["pos"][0], y - c["pos"][1]) < 1.5:
            return True
    st = M.get("stairs", [])
    for s in st:
        if s["x"] - 0.5 < x < s["x"] + s["w"] + 0.5 and s["y"] - 0.5 < y < s["y"] + s["len"] + 0.5:
            return True
    return False


def build_scatter():
    for sc in M.get("scatter", []):
        rnd = random.Random(sc.get("seed", 1))
        x0, y0, x1, y1 = sc["area"]
        done = tries = 0
        while done < sc["count"] and tries < sc["count"] * 30:
            tries += 1
            x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
            if blocked(x, y, 0.6):
                continue
            place(rnd.choice(sc["models"]), P(x, y, sc.get("z", 0)), rnd.uniform(0, 360), rnd.uniform(0.85, 1.15))
            done += 1


def build_debris():
    """Битый бетон/куски кровли: много мелких кусков в одном меше."""
    for dg in M.get("debris", []):
        rnd = random.Random(dg.get("seed", 1))
        x0, y0, x1, y1 = dg["area"]
        smin, smax = dg["size"]
        bm = bmesh.new()
        n = tries = 0
        while n < dg["count"] and tries < dg["count"] * 20:
            tries += 1
            x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
            if blocked(x, y, 0.2):
                continue
            s = smin + (smax - smin) * rnd.random() ** 2.5
            flat = dg.get("mat") == "roof"
            sz = (s * rnd.uniform(0.6, 1.4), s * rnd.uniform(0.6, 1.4), (0.01 if flat else s * rnd.uniform(0.3, 0.9)))
            res = bmesh.ops.create_cube(bm, size=1.0)
            vs = res["verts"]
            if flat:  # листы кровли лежат почти плашмя
                axis = Vector((rnd.uniform(-.15, .15), rnd.uniform(-.15, .15), 1)).normalized()
            else:
                axis = Vector((rnd.random() - .5, rnd.random() - .5, rnd.random() - .5 + 1e-3)).normalized()
            rot = Quaternion(axis, rnd.uniform(0, 6.28))
            for v in vs:
                v.co = rot @ Vector((v.co.x * sz[0], v.co.y * sz[1], v.co.z * sz[2])) + P(x, y, dg.get("z", 0) + sz[2] * 0.25)
            n += 1
        me = bpy.data.meshes.new(dg["name"]); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(dg["name"], me)
        me.materials.append(material(dg.get("mat", "concrete")))
        COL_MAP.objects.link(ob)


# ---------------------------------------------------------------- люди и метки
MB_K = 1.7  # поверхность метабола ~0.58 радиуса при threshold 0.6 — компенсируем


def _cap(mb, a, b, r):
    """Капсула метабола между точками a и b."""
    a, b = Vector(a), Vector(b)
    el = mb.elements.new(type="CAPSULE")
    el.co = (a + b) / 2
    el.radius = r * MB_K
    el.size_x = max((b - a).length / 2, 0.001)
    el.rotation = Vector((1, 0, 0)).rotation_difference((b - a).normalized())
    return el


def _ell(mb, co, r, sx, sy, sz):
    el = mb.elements.new(type="ELLIPSOID")
    el.co = co; el.radius = r * MB_K
    el.size_x, el.size_y, el.size_z = sx, sy, sz
    return el


def human(name, base, yaw_plan, pose, cloth, col):
    """Фигура человека из метаболов. Локально: X — вперёд, Y — влево, Z — вверх."""
    mb = bpy.data.metaballs.new(name)
    mb.resolution = 0.025; mb.render_resolution = 0.015; mb.threshold = 0.6
    if pose == "sit":
        hip = 0.5
        _ell(mb, (0, 0, hip + 0.05), 0.2, 0.8, 1.0, 0.7)               # таз
        _ell(mb, (-0.02, 0, hip + 0.38), 0.24, 0.65, 0.95, 1.2)         # корпус
        _cap(mb, (-0.02, 0, hip + 0.62), (0.0, 0, hip + 0.72), 0.07)    # шея
        el = mb.elements.new(type="BALL"); el.co = (0.04, 0, hip + 0.83); el.radius = 0.12 * MB_K  # голова (наклонена)
        for sd in (1, -1):
            _cap(mb, (0, sd * 0.1, hip), (0.45, sd * 0.11, hip + 0.02), 0.085)        # бедро
            _cap(mb, (0.45, sd * 0.11, hip), (0.47, sd * 0.12, 0.08), 0.065)          # голень
            _ell(mb, (0.53, sd * 0.12, 0.04), 0.09, 1.6, 0.8, 0.6)                    # стопа
            _cap(mb, (-0.02, sd * 0.2, hip + 0.55), (-0.15, sd * 0.16, hip + 0.3), 0.06)  # руки за спиной
            _cap(mb, (-0.15, sd * 0.16, hip + 0.3), (-0.2, sd * 0.04, hip + 0.22), 0.05)
    else:
        _ell(mb, (0, 0, 0.98), 0.2, 0.75, 1.0, 0.75)                     # таз
        _ell(mb, (0, 0, 1.3), 0.25, 0.7, 1.0, 1.15)                      # корпус
        _cap(mb, (0, 0, 1.5), (0, 0, 1.58), 0.075)                       # шея
        el = mb.elements.new(type="BALL"); el.co = (0.01, 0, 1.7); el.radius = 0.12 * MB_K
        for sd in (1, -1):
            _cap(mb, (0, sd * 0.1, 0.95), (0.03, sd * 0.12, 0.5), 0.095)  # бедро
            _cap(mb, (0.03, sd * 0.12, 0.5), (-0.01, sd * 0.13, 0.1), 0.07)  # голень
            _ell(mb, (0.06, sd * 0.13, 0.05), 0.09, 1.7, 0.8, 0.6)
        # руки держат оружие перед собой
        _cap(mb, (0, 0.22, 1.45), (0.12, 0.2, 1.2), 0.065)
        _cap(mb, (0.12, 0.2, 1.2), (0.38, 0.03, 1.28), 0.055)
        _cap(mb, (0, -0.22, 1.45), (0.18, -0.16, 1.25), 0.065)
        _cap(mb, (0.18, -0.16, 1.25), (0.22, 0.0, 1.22), 0.055)
    ob = bpy.data.objects.new(name, mb)
    ob.location = base
    ob.rotation_euler = (0, 0, math.radians(-yaw_plan))
    mb.materials.append(cloth)
    col.objects.link(ob)
    if pose != "sit":  # автомат и плитник — обычные меши, дочерние к фигуре
        gun = simple_mat("gun_metal", (0.02, 0.02, 0.02), 0.45, 0.6)
        vest = simple_mat("plate_carrier", (0.05, 0.055, 0.04), 0.9)
        parts = [((0.12, 0.0, 1.32), (0.26, 0.42, 0.34), vest),
                 ((0.42, 0.04, 1.25), (0.75, 0.05, 0.09), gun),
                 ((0.32, 0.04, 1.17), (0.05, 0.04, 0.14), gun),
                 ((0.42, 0.04, 1.15), (0.06, 0.03, 0.16), gun),
                 ((0.12, 0.04, 1.25), (0.22, 0.05, 0.12), gun)]
        for k, (co, size, mat) in enumerate(parts):
            p = add_box("%s_part%d" % (name, k), Vector(co), size, 0, mat_obj=mat, col=col, bevel=0.005)
            p.parent = ob
    return ob


def build_people_and_markers():
    cloth = {"enemy": simple_mat("cloth_dark", (0.025, 0.025, 0.028), 0.95),
             "hostage": simple_mat("cloth_light", (0.32, 0.29, 0.25), 0.95),
             "squad": simple_mat("cloth_police", (0.015, 0.02, 0.045), 0.85),
             "player": simple_mat("cloth_police", (0.015, 0.02, 0.045), 0.85)}
    for i, s in enumerate(M.get("spawns", []), 1):
        t = s["type"]
        base = P(s["x"], s["y"], s["z"])
        if t == "objective":
            add_box("Bomb", base + Vector((0, 0, 0.15)), (0.5, 0.35, 0.3), 0,
                    mat_obj=simple_mat("bomb", (0.12, 0.12, 0.08), 0.5), col=COL_PEOPLE)
            add_box("BombLED", base + Vector((0.1, -0.18, 0.25)), (0.06, 0.01, 0.03), 0,
                    mat_obj=simple_mat("led", (1, 0.05, 0.02), emit=40), col=COL_PEOPLE, bevel=0)
            add_box("BombMark", base + Vector((0, 0, 0.15)), (0.5, 0.35, 0.3), 0,
                    mat_obj=simple_mat("m_obj", SPAWN_COL[t], emit=3), col=COL_MARK)
            continue
        mk = simple_mat("m_" + t, SPAWN_COL[t], emit=3)
        h = 1.0 if t == "hostage" else 1.8
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=h, vertices=12, location=base + Vector((0, 0, h / 2)))
        ob = bpy.context.active_object; ob.name = "%02d_%s" % (i, t)
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        COL_MARK.objects.link(ob); ob.data.materials.append(mk)
        if t == "player":
            continue  # игрок — это камера
        human("Human%02d" % i, base, s.get("yaw", 0), "sit" if t == "hostage" else "stand",
              cloth.get(t, cloth["enemy"]), COL_PEOPLE)


# ---------------------------------------------------------------- свет и окружение
def build_lights():
    for i, li in enumerate(M.get("lights", [])):
        if li.get("fixture"):
            place(li["fixture"], P(li["x"], li["y"], li["z"] + 0.03), 0, 1.0)
        if not li.get("power"):
            continue
        ld = bpy.data.lights.new("L%02d" % i, "POINT")
        ld.energy = li["power"]
        ld.color = li["color"]
        ld.shadow_soft_size = 0.08
        ob = bpy.data.objects.new("Light_%02d" % i, ld)
        ob.location = P(li["x"], li["y"], li["z"] - 0.08)
        COL_MAP.objects.link(ob)


def build_world():
    w = bpy.data.worlds.new("World"); scene.world = w; w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    hdri = os.path.join(ASSETS, "hdri", LIB["hdri"]["night" if NIGHT else "day"] + ".hdr")
    if os.path.exists(hdri):
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri)
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 0.12 if NIGHT else 1.0
    else:
        bg.inputs["Color"].default_value = (0.012, 0.016, 0.03, 1)
    sd = bpy.data.lights.new("Moon", "SUN")
    sd.energy = 0.03 if NIGHT else 4.0
    sd.color = (0.6, 0.7, 1.0) if NIGHT else (1, 0.95, 0.85)
    sd.angle = math.radians(1.0)
    sun = bpy.data.objects.new("Moon", sd)
    sun.rotation_euler = (math.radians(40), 0, math.radians(35))
    scene.collection.objects.link(sun)
    x0, y0, x1, y1 = M["site"]
    fog = add_box("FogVolume", P((x0 + x1) / 2, (y0 + y1) / 2 + 5, 7),
                  (x1 - x0 + 40, y1 - y0 + 40, 14), 0, bevel=0,
                  mat_obj=bpy.data.materials.new("Fog"))
    fm = fog.data.materials[0]; fm.use_nodes = True
    nt = fm.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.012 if NIGHT else 0.003
    vol.inputs["Anisotropy"].default_value = 0.4
    nt.links.new(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    fog.visible_shadow = False


# ---------------------------------------------------------------- камеры и рендер
def aim(ob, target, roll_deg=0.0):
    d = (Vector(target) - ob.location).normalized()
    q = d.to_track_quat("-Z", "Y")
    q = Quaternion(d, math.radians(roll_deg)) @ q
    ob.rotation_euler = q.to_euler()


def render_cameras():
    sc = scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.03
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 6
    sc.cycles.transparent_max_bounces = 16
    sc.cycles.volume_bounces = 0
    sc.cycles.volume_step_rate = 2.0
    sc.cycles.sample_clamp_indirect = 8.0
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        sc.view_settings.view_transform = "Filmic"
    for cam in M.get("cameras", []):
        if ONLY_CAM not in ("all", cam["name"]):
            continue
        cd = bpy.data.cameras.new(cam["name"])
        if cam.get("ortho"):
            cd.type = "ORTHO"; cd.ortho_scale = cam["ortho"]
        else:
            cd.lens = cam.get("lens", 16)
        cd.clip_start = 0.05; cd.clip_end = 500
        ob = bpy.data.objects.new(cam["name"], cd)
        scene.collection.objects.link(ob)
        ob.location = P(*cam["pos"])
        if cam.get("ortho"):
            ob.rotation_euler = (0, 0, 0)
        else:
            aim(ob, P(*cam["look"]), cam.get("roll", 0))
        sc.camera = ob
        COL_ROOF.hide_render = bool(cam.get("hide_roof"))
        show_marks = bool(cam.get("markers"))
        COL_MARK.hide_render = not show_marks
        COL_PEOPLE.hide_render = show_marks
        objs = list(COL_MARK.objects) + list(COL_PEOPLE.objects)
        for o in objs:
            if o.parent:
                continue
            o.hide_render = False
            if not cam.get("ortho"):
                dd = o.location - ob.location
                if Vector((dd.x, dd.y)).length < 1.2:
                    o.hide_render = True
        for o in objs:
            if o.parent:
                o.hide_render = o.parent.hide_render
        sc.view_settings.exposure = cam.get("exposure", 2.0)
        sc.render.filepath = os.path.join(OUT_DIR, cam["name"] + ".png")
        print("Рендер", cam["name"], flush=True)
        bpy.ops.render.render(write_still=True)


for step in (build_world, build_floors, build_walls, build_stairs, build_boxes, build_props,
             build_scatter, build_debris, build_lights, build_people_and_markers):
    print("==", step.__name__, flush=True)
    step()
print("моделей загружено:", len([m for m in _models.values() if m]), flush=True)
render_cameras()
print("Готово", flush=True)
