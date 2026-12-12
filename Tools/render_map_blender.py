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
from mathutils import Matrix, Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MAP_PATH, OUT_DIR, ASSETS = argv[0], argv[1], argv[2]
SAMPLES = int(argv[3]) if len(argv) > 3 else 48
ONLY_CAM = argv[4] if len(argv) > 4 else "all"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maplib  # noqa: E402
os.makedirs(OUT_DIR, exist_ok=True)

M = json.load(open(MAP_PATH, encoding="utf-8"))
_roster_path = os.path.join(HERE, "..", "Unreal", "OperationGame", "Content", "Data", "characters.json")
ROSTER = json.load(open(_roster_path, encoding="utf-8")) if os.path.exists(_roster_path) else {"factions": {}, "characters": []}
LOOKS = {c["id"]: c for c in ROSTER["characters"]}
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


def build_fence(w, a, u, L, yaw, z0):
    for i, (s0, s1, bot, top) in enumerate(maplib.wall_pieces(w)):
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
    for i, (s0, s1, bot, top) in enumerate(maplib.wall_pieces(w)):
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
        for i, (s0, s1, bot, top) in enumerate(maplib.wall_pieces(w)):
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


CHAR_DIR = os.path.join(HERE, "..", "Characters")


def char_glb(look_id):
    """Готовая 3D-модель персонажа (Characters/<id>.glb), если есть."""
    if not look_id:
        return None
    p = os.path.join(CHAR_DIR, look_id + ".glb")
    return p if os.path.exists(p) else None


def load_model(name, path=None, pivot="bottom"):
    if name in _models:
        return _models[name]
    path = path or os.path.join(ASSETS, "models", name, name + ".gltf")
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
    col.instance_offset = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z if pivot == "bottom" else (mn.z + mx.z) / 2))
    info = {"col": col, "size": mx - mn}
    _models[name] = info
    return info


def place(name, loc, rot_deg, scale=1.0, col=None, tilt=0.0, path=None):
    info = load_model(name, path)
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


def build_scatter():
    for model, x, y, z, rot, scale in maplib.scatter_items(M):
        place(model, P(x, y, z), -rot, scale)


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
            if maplib.blocked(M, x, y, 0.2):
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


def _meta(name, parent, mat):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = 0.025; mb.render_resolution = 0.014; mb.threshold = 0.6
    ob = bpy.data.objects.new(name, mb)
    mb.materials.append(mat)
    parent.users_collection[0].objects.link(ob)
    ob.parent = parent
    return mb


def _col(c, default=(0.1, 0.1, 0.1)):
    return tuple(c[:3]) if c else default


def _cmat(key, color, rough=0.9, metal=0.0):
    return simple_mat("c_%s_%.3f_%.3f_%.3f" % (key, *color), color, rough, metal)


def _part(name, parent, mesh_fn, loc, rot=(0, 0, 0), scale=(1, 1, 1), mat=None, smooth=True):
    mesh_fn(location=(0, 0, 0))
    ob = bpy.context.active_object; ob.name = name
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    parent.users_collection[0].objects.link(ob)
    ob.parent = parent
    ob.location = loc; ob.rotation_euler = rot; ob.scale = scale
    if mat:
        ob.data.materials.append(mat)
    if smooth:
        for poly in ob.data.polygons:
            poly.use_smooth = True
    return ob


def _sphere(**kw):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, segments=24, ring_count=12, **kw)


def _cyl(**kw):
    bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, vertices=24, **kw)


def _cube(**kw):
    bpy.ops.mesh.primitive_cube_add(size=1, **kw)


def _torus(**kw):
    bpy.ops.mesh.primitive_torus_add(major_radius=1, minor_radius=0.3, major_segments=24, minor_segments=8, **kw)


def _band(name, root, a, b, along, color):
    """Повязка-кольцо на руке между точками a и b."""
    a, b = Vector(a), Vector(b)
    d = (b - a).normalized()
    q = Vector((0, 0, 1)).rotation_difference(d)
    t = _part(name, root, _torus, a.lerp(b, along), q.to_euler(), (0.062, 0.062, 0.11), _cmat("band", color, 0.7))
    return t


WEAPON_DIR = os.path.join(HERE, "..", "Weapons", "game")


def weapon(key, parent, loc, rot=(0, 0, 0), col=None):
    """Нормализованное оружие (ствол +X, центр в 0), дочернее к parent, в его локальных осях."""
    path = os.path.join(WEAPON_DIR, key + ".glb")
    if not os.path.exists(path):
        return None
    info = load_model("w_" + key, path, pivot="center")
    if not info:
        return None
    e = bpy.data.objects.new("W_" + key, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = info["col"]
    (col or parent.users_collection[0]).objects.link(e)
    e.parent = parent
    e.location = loc
    e.rotation_euler = rot
    return e


def gear_for(look, root, statue=False):
    """Оружие и снаряжение персонажа (из characters.json)."""
    w = look.get("weapon")
    gear = " ".join(look.get("gear", []))
    L = {"pistol": 0.22, "smg": 0.68, "shotgun": 1.0, "dmr": 0.95, "svd": 1.22, "ak": 0.88}.get(w, 0.84)
    key = {"carbine": "carbine", "ak": "ak", "shotgun": "shotgun", "smg": "smg", "svd": "svd", "dmr": "dmr", "pistol": "pistol"}.get(w)
    placed = False
    if key:
        if statue:
            if key == "pistol":
                placed = weapon(key, root, (0.02, -0.2, 0.98), (math.radians(90), math.radians(-80), 0)) is not None
            else:  # винтовка на ремне поперёк груди
                rot = (Matrix.Rotation(math.radians(38), 4, "X") @ Matrix.Rotation(math.radians(90), 4, "Z")).to_euler()
                placed = weapon(key, root, (0.2, 0.0, 1.12), rot) is not None
        else:
            loc = (0.4, 0.0, 1.25) if key == "pistol" else (0.26 + L * 0.25, 0.0, 1.24)
            placed = weapon(key, root, loc) is not None
    if "кувалда" in gear:
        weapon("sledgehammer", root, (-0.2, 0.05, 1.15), (math.radians(12), math.radians(-90), 0))
    if "щит" in gear:
        weapon("shield", root, (0.5, 0.06, 1.0))
    return placed


def human(name, base, yaw_plan, pose, look, col):
    """Человек: метаболы (тело) + меши (голова, снаряжение). Локально X — вперёд, Y — влево."""
    look = look or {}
    root = bpy.data.objects.new(name, None)
    col.objects.link(root)
    root.location = base
    root.rotation_euler = (0, 0, math.radians(-yaw_plan))
    hgt = look.get("height", 1.8) / 1.8
    wide = {"slim": 0.92, "heavy": 1.1}.get(look.get("build"), 1.0)
    root.scale = (wide * hgt, wide * hgt, hgt)

    top = look.get("top") or {}
    m_top = _cmat("top", _col(top.get("color"), (0.1, 0.1, 0.1)), 0.95)
    m_pants = _cmat("pants", _col(look.get("pants"), (0.1, 0.1, 0.12)), 0.95)
    m_skin = _cmat("skin", _col(look.get("skin"), (0.6, 0.45, 0.35)), 0.55)
    m_glove = _cmat("glove", _col(look.get("gloves"), _col(look.get("skin"), (0.6, 0.45, 0.35))), 0.8)
    head = look.get("head") or {"type": "hair", "color": [0.05, 0.04, 0.03]}
    htype = head.get("type", "none")
    m_head = _cmat("head", _col(head.get("color"), (0.05, 0.05, 0.05)), 0.85)

    body = _meta(name + "T", root, m_top)
    legs = _meta(name + "L", root, m_pants)
    if pose == "sit":
        hip = 0.5
        _ell(legs, (0, 0, hip + 0.05), 0.2, 0.8, 1.0, 0.7)
        _ell(body, (-0.02, 0, hip + 0.38), 0.24, 0.65, 0.95, 1.2)
        _cap(body, (-0.02, 0, hip + 0.62), (0.0, 0, hip + 0.7), 0.07)
        head_c = Vector((0.05, 0, hip + 0.83))  # голова опущена
        arms = []
        for sd in (1, -1):
            _cap(legs, (0, sd * 0.1, hip), (0.45, sd * 0.11, hip + 0.02), 0.085)
            _cap(legs, (0.45, sd * 0.11, hip), (0.47, sd * 0.12, 0.08), 0.065)
            _ell(legs, (0.53, sd * 0.12, 0.04), 0.09, 1.6, 0.8, 0.6)
            _cap(body, (-0.02, sd * 0.2, hip + 0.55), (-0.15, sd * 0.16, hip + 0.3), 0.06)
            _cap(body, (-0.15, sd * 0.16, hip + 0.3), (-0.2, sd * 0.04, hip + 0.22), 0.05)
        _part(name + "_hands", root, _sphere, (-0.21, 0, hip + 0.21), scale=(0.06, 0.1, 0.05), mat=m_skin)
        if look.get("restraints"):  # стяжки на запястьях
            _part(name + "_ties", root, _torus, (-0.21, 0, hip + 0.21), (math.radians(90), 0, 0), (0.05, 0.05, 0.05),
                  _cmat("ties", (0.02, 0.02, 0.02), 0.4))
    else:
        _ell(legs, (0, 0, 0.98), 0.2, 0.75, 1.0, 0.75)
        _ell(body, (0, 0, 1.3), 0.25, 0.7, 1.0, 1.15)
        _cap(body, (0, 0, 1.5), (0, 0, 1.58), 0.075)
        head_c = Vector((0.01, 0, 1.7))
        for sd in (1, -1):
            _cap(legs, (0, sd * 0.1, 0.95), (0.03, sd * 0.12, 0.5), 0.095)
            _cap(legs, (0.03, sd * 0.12, 0.5), (-0.01, sd * 0.13, 0.1), 0.07)
            _ell(legs, (0.06, sd * 0.13, 0.05), 0.09, 1.7, 0.8, 0.6)
        armL = [(0, 0.22, 1.45), (0.12, 0.2, 1.2), (0.38, 0.03, 1.28)]
        armR = [(0, -0.22, 1.45), (0.18, -0.16, 1.25), (0.22, 0.0, 1.22)]
        for arm in (armL, armR):
            _cap(body, arm[0], arm[1], 0.065)
            _cap(body, arm[1], arm[2], 0.055)
            _part(name + "_hand", root, _sphere, arm[2], scale=(0.055, 0.045, 0.05), mat=m_glove)
        # повязки
        fac = ROSTER["factions"].get(look.get("faction", ""), {}) or {}
        fband = fac.get("armband")
        band = look.get("armband")
        if fband and band:
            arm = armL if band.get("arm", "left") == "left" else armR
            _band(name + "_band", root, arm[0], arm[1], 0.4, _col(fband["color"]))
            _band(name + "_stripe", root, arm[0], arm[1], 0.4, _col(fband["stripe"])).scale = (0.0635, 0.0635, 0.035)
            extra = band.get("extra_band")
            if extra:
                arm2 = armL if extra.get("arm") == "left" else armR
                _band(name + "_band2", root, arm2[0], arm2[1], 0.4 if arm2 is not arm else 0.7, _col(extra["color"]))
        # жилет / разгрузка
        vest = look.get("vest")
        if vest:
            vm = _cmat("vest", _col(vest.get("color")), 0.9)
            vt = vest.get("type")
            if vt == "chest_rig":
                _part(name + "_vest", root, _cube, (0.17, 0, 1.2), scale=(0.08, 0.34, 0.22), mat=vm, smooth=False)
            else:
                big = 1.12 if vt == "heavy_armor" else 1.0
                _part(name + "_vest", root, _cube, (0.02, 0, 1.3), scale=(0.34 * big, 0.44 * big, 0.42 * big), mat=vm, smooth=False)
                for k in range(3):  # подсумки
                    _part(name + "_pouch%d" % k, root, _cube, (0.2 * big, (k - 1) * 0.12, 1.16), scale=(0.06, 0.1, 0.14), mat=vm, smooth=False)
            if vt == "heavy_armor":
                for sd in (1, -1):
                    _part(name + "_pad%d" % sd, root, _sphere, (0, sd * 0.24, 1.47), scale=(0.11, 0.09, 0.06), mat=vm)
        # оружие и снаряжение: настоящие модели, если есть; иначе — заглушки
        if not gear_for(look, root):
            w = look.get("weapon")
            if w:
                L = {"pistol": 0.22, "smg": 0.6, "shotgun": 1.0, "dmr": 1.15, "svd": 1.2, "ak": 0.9}.get(w, 0.85)
                gm = simple_mat("gun_metal", (0.02, 0.02, 0.02), 0.45, 0.6)
                _part(name + "_gun", root, _cube, (0.3 + L * 0.2, 0.02, 1.25), scale=(L, 0.05, 0.08), mat=gm, smooth=False)

    # голова и головной убор
    covered = htype in ("balaclava", "shemagh", "hood", "bag")
    _part(name + "_head", root, _sphere, head_c, scale=(0.115, 0.1, 0.13), mat=m_head if covered else m_skin)
    if htype.startswith("helmet"):
        _part(name + "_helmet", root, _sphere, head_c + Vector((-0.005, 0, 0.045)), scale=(0.14, 0.13, 0.115), mat=m_head)
        if head.get("extra") and ("ПНВ" in head["extra"] or "забрало" in head["extra"] or "маска" in head["extra"]):
            _part(name + "_visor", root, _cube, head_c + Vector((0.12, 0, 0.0)), scale=(0.02, 0.18, 0.12),
                  mat=_cmat("visor", (0.02, 0.02, 0.02), 0.2, 0.3), smooth=False)
    elif htype == "cap":
        _part(name + "_cap", root, _cyl, head_c + Vector((0, 0, 0.08)), scale=(0.118, 0.108, 0.06), mat=m_head)
        _part(name + "_brim", root, _cube, head_c + Vector((0.13, 0, 0.065)), scale=(0.1, 0.16, 0.012), mat=m_head, smooth=False)
    elif htype == "beanie":
        _part(name + "_beanie", root, _sphere, head_c + Vector((0, 0, 0.04)), scale=(0.122, 0.108, 0.11), mat=m_head)
    elif htype == "bandana":
        _part(name + "_bandana", root, _cyl, head_c + Vector((0, 0, 0.05)), scale=(0.118, 0.105, 0.05), mat=m_head)
    elif htype == "hair":
        _part(name + "_hair", root, _sphere, head_c + Vector((-0.015, 0, 0.03)), scale=(0.118, 0.105, 0.115), mat=m_head)
    elif htype == "hood":
        _part(name + "_hood", root, _sphere, head_c + Vector((-0.02, 0, 0.01)), scale=(0.135, 0.125, 0.15), mat=m_head)
    return root


def place_character(look_id, base, yaw_plan, col):
    """Ставит готовую 3D-модель персонажа нужного роста. False — модели нет."""
    path = char_glb(look_id)
    if not path:
        return False
    info = load_model("char_" + look_id, path)
    if not info:
        return False
    hgt = (LOOKS.get(look_id) or {}).get("height", 1.8)
    sc = hgt / max(info["size"].z, 1e-3)
    # у моделей из TRELLIS лицо смотрит в -Y Blender; поворачиваем на направление взгляда с плана
    place("char_" + look_id, base, -yaw_plan + 90, sc, col=col, path=path)
    root = bpy.data.objects.new("Rig_" + look_id, None)
    col.objects.link(root)
    root.location = base
    root.rotation_euler = (0, 0, math.radians(-yaw_plan))
    k = hgt / 1.8
    root.scale = (k, k, k)
    gear_for(LOOKS.get(look_id) or {}, root, statue=True)
    return True


def build_people_and_markers():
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
        if t != "hostage" and place_character(s.get("look"), base, s.get("yaw", 0), COL_PEOPLE):
            continue
        human("Human%02d" % i, base, s.get("yaw", 0), "sit" if t == "hostage" else "stand",
              LOOKS.get(s.get("look")), COL_PEOPLE)


def build_weapon_showcase():
    """Стол со всем оружием — для кадра-витрины."""
    col = new_col("Showcase")
    C = Vector((500, 470, 0))
    add_box("ShowTable", C + Vector((0, 0, 0.45)), (1.6, 2.1, 0.9), 0, "wood", col=col, bevel=0.01)
    add_box("ShowFloor", C + Vector((0, 0, -0.05)), (12, 12, 0.1), 0, "concrete", col=col, bevel=0)
    root = bpy.data.objects.new("ShowRoot", None); col.objects.link(root); root.location = C + Vector((0, 0, 0.9))
    keys = ["svd", "dmr", "shotgun", "ak", "carbine", "smg", "sledgehammer", "pistol"]
    for n, k in enumerate(keys):
        y = 0.85 - n * 0.24
        weapon(k, root, (0, y, 0.04), (math.radians(90), 0, 0), col=col)
    weapon("shield", root, (0.55, -1.25, 0.0), (math.radians(-75), 0, math.radians(90)), col=col)
    for k2, (dx, dy, e) in enumerate([(-2, -3, 300), (2, -3, 200), (0, 2, 150)]):
        ld = bpy.data.lights.new("ShowLight%d" % k2, "AREA"); ld.energy = e; ld.size = 2
        ob = bpy.data.objects.new("ShowLight%d" % k2, ld); col.objects.link(ob)
        ob.location = C + Vector((dx, dy, 3)); aim(ob, C + Vector((0, 0, 0.9)))


def build_lineup():
    """Отдельная «шеренга» всех персонажей для кадра-представления (далеко от карты)."""
    COL_LINE = new_col("Lineup")
    groups = [("agent", 0), ("terrorist", 1), ("leader", 1), ("hostage", 2)]
    rows = {0: [], 1: [], 2: []}
    for c in ROSTER["characters"]:
        for fac, row in groups:
            if c["faction"] == fac:
                rows[row].append(c)
    origin = Vector((500, 500, 0))
    floor = add_box("LineupFloor", origin + Vector((0, 0, -0.05)), (40, 30, 0.1), 0, "concrete", col=COL_LINE, bevel=0)
    wall = add_box("LineupWall", origin + Vector((0, 9, 3)), (40, 0.2, 6), 0, "plaster", col=COL_LINE, bevel=0)
    for row, chars in rows.items():
        n = len(chars)
        for k, c in enumerate(chars):
            x = (k - (n - 1) / 2) * 1.25
            y = 8 - row * 8
            pose = "sit" if c["faction"] == "hostage" else "stand"
            if pose == "sit":
                place("plastic_monobloc_chair_01", origin + Vector((x, y, 0)), -90, 1.0, col=COL_LINE)
            if pose == "stand" and place_character(c["id"], origin + Vector((x, y, 0)), 90, COL_LINE):
                continue
            human("Line_" + c["id"], origin + Vector((x, y, 0)), 90, pose, c, COL_LINE)
    for k, (dx, dy, e) in enumerate([(-6, -8, 700), (6, -8, 700), (0, 4, 500)]):
        ld = bpy.data.lights.new("LineLight%d" % k, "AREA"); ld.energy = e; ld.size = 4
        ob = bpy.data.objects.new("LineLight%d" % k, ld); COL_LINE.objects.link(ob)
        ob.location = origin + Vector((dx, dy, 6)); aim(ob, origin + Vector((0, 0, 1)))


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
             build_scatter, build_debris, build_lights, build_people_and_markers, build_lineup, build_weapon_showcase):
    print("==", step.__name__, flush=True)
    step()
print("моделей загружено:", len([m for m in _models.values() if m]), flush=True)
render_cameras()
print("Готово", flush=True)
