"""Строит карту из JSON в Blender и рендерит «фото» с камер из JSON.
Запуск: blender -b --factory-startup -P render_map_blender.py -- map.json out_dir [samples]
Оси: план x -> Blender X, план y -> Blender -Y, z вверх. Метры.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MAP_PATH, OUT_DIR = argv[0], argv[1]
SAMPLES = int(argv[2]) if len(argv) > 2 else 64
os.makedirs(OUT_DIR, exist_ok=True)

with open(MAP_PATH, encoding="utf-8") as fh:
    M = json.load(fh)

MAT_DEF = {  # цвет, шероховатость, металл, масштаб грязи
    "asphalt": ((0.035, 0.035, 0.038), 0.95, 0.0, 1.5),
    "concrete": ((0.22, 0.215, 0.2), 0.9, 0.0, 1.0),
    "metal": ((0.25, 0.27, 0.29), 0.55, 0.8, 0.6),
    "brick": ((0.3, 0.12, 0.08), 0.9, 0.0, 0.8),
    "plaster": ((0.5, 0.48, 0.42), 0.85, 0.0, 1.2),
    "panel": ((0.45, 0.5, 0.52), 0.6, 0.3, 0.8),
    "fence": ((0.2, 0.24, 0.18), 0.7, 0.5, 0.5),
    "rack": ((0.1, 0.18, 0.32), 0.6, 0.6, 0.7),
    "wood": ((0.3, 0.2, 0.1), 0.85, 0.0, 0.8),
    "barrel": ((0.07, 0.22, 0.1), 0.6, 0.6, 0.7),
    "yellow": ((0.55, 0.38, 0.03), 0.6, 0.2, 0.8),
    "vehicle": ((0.12, 0.12, 0.14), 0.4, 0.7, 0.6),
    "fabric": ((0.25, 0.17, 0.22), 1.0, 0.0, 0.8),
    "container_red": ((0.32, 0.06, 0.04), 0.7, 0.6, 0.6),
    "container_blue": ((0.06, 0.13, 0.28), 0.7, 0.6, 0.6),
    "container_green": ((0.09, 0.2, 0.07), 0.7, 0.6, 0.6),
}
SPAWN_COL = {"player": (0.1, 0.5, 1), "squad": (0.3, 0.7, 1), "enemy": (1, 0.05, 0.03),
             "hostage": (1, 0.8, 0.0), "objective": (1, 0.45, 0.0)}


# ---------- сцена ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
COL_MAP = bpy.data.collections.new("Map"); scene.collection.children.link(COL_MAP)
COL_ROOF = bpy.data.collections.new("Roof"); scene.collection.children.link(COL_ROOF)
COL_MARK = bpy.data.collections.new("Markers"); scene.collection.children.link(COL_MARK)

CUBE_MESH = bpy.data.meshes.new("unit_cube")
_v = [(-.5, -.5, -.5), (.5, -.5, -.5), (.5, .5, -.5), (-.5, .5, -.5),
      (-.5, -.5, .5), (.5, -.5, .5), (.5, .5, .5), (-.5, .5, .5)]
_f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
CUBE_MESH.from_pydata(_v, [], _f); CUBE_MESH.update()
CUBE_MESH.materials.append(None)  # один слот, материал задаётся на объекте

_mats = {}


def material(name):
    if name in _mats:
        return _mats[name]
    col, rough, metal, dirt = MAT_DEF.get(name, ((0.3, 0.3, 0.3), 0.8, 0.0, 1.0))
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; n = nt.nodes; l = nt.links
    bsdf = n["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    # процедурная грязь/пятна — мировые координаты, чтобы не зависеть от масштаба куба
    tc = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = dirt
    noise.inputs["Detail"].default_value = 8
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.4; ramp.color_ramp.elements[0].color = (0.45, 0.42, 0.38, 1)
    ramp.color_ramp.elements[1].position = 0.7; ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix = n.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[6].default_value = (*col, 1)
    l.new(tc.outputs["Object"], noise.inputs["Vector"])
    l.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    l.new(ramp.outputs["Color"], mix.inputs[7])
    l.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bump = n.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.15
    l.new(noise.outputs["Fac"], bump.inputs["Height"])
    l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _mats[name] = m
    return m


def box(name, center, size, rot_z_deg=0.0, mat="concrete", col=None):
    ob = bpy.data.objects.new(name, CUBE_MESH)
    ob.location = center
    ob.scale = size
    ob.rotation_euler = (0, 0, math.radians(rot_z_deg))
    (col or COL_MAP).objects.link(ob)
    # материал на объект, а не на общий меш (меш один на всех)
    ob.material_slots[0].link = "OBJECT"
    ob.material_slots[0].material = material(mat)
    return ob


def P(x, y, z=0.0):
    return Vector((x, -y, z))


# ---------- геометрия ----------
def build_floors():
    for f in M.get("floors", []):
        roof = f["z"] >= 9
        box(f["name"], P(f["x"] + f["w"] / 2, f["y"] + f["d"] / 2, f["z"] - f["t"] / 2),
            (f["w"], f["d"], f["t"]), 0, f["mat"], COL_ROOF if roof else COL_MAP)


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


def build_walls():
    for w in M.get("walls", []):
        a = P(*w["a"]); b = P(*w["b"])
        d = b - a; L = d.length; u = d / L
        yaw = math.degrees(math.atan2(d.y, d.x))
        z0 = w.get("z", 0)
        for i, (s0, s1, bot, top) in enumerate(wall_pieces(w)):
            mid = (s0 + s1) / 2
            c = a + u * mid; c.z = z0 + (bot + top) / 2
            box("%s_%d" % (w["name"], i), c, (s1 - s0, w["t"], top - bot), yaw, w["mat"])
        # закрытые ворота / запертые двери — рисуем полотно
        for o in w.get("openings", []):
            if o["kind"] in ("roller_closed_breach", "door_locked", "door_heavy"):
                mid = o["at"] + o["w"] / 2
                c = a + u * mid; c.z = z0 + (o["bottom"] + o["top"]) / 2
                box("Door_" + o["kind"], c, (o["w"], 0.06, o["top"] - o["bottom"]), yaw,
                    "metal" if o["kind"] != "door_locked" else "wood")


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
                px, py, size = st["x"] + st["w"] / 2, st["y"] + ddy * along, (st["w"], sl, sh)
            else:
                px, py, size = st["x"] + ddx * along, st["y"] + st["w"] / 2, (sl, st["w"], sh)
            box("%s_%02d" % (st["name"], i), P(px, py, top - sh / 2), size, 0, st["mat"])


def build_boxes():
    for b in M.get("boxes", []):
        z = b.get("z", 0)
        box(b["name"], P(b["x"] + b["w"] / 2, b["y"] + b["d"] / 2, z + b["h"] / 2),
            (b["w"], b["d"], b["h"]), -b.get("rot", 0), b["mat"])


def marker_mat(t):
    key = "marker_" + t
    if key not in _mats:
        m = bpy.data.materials.new(key); m.use_nodes = True
        bs = m.node_tree.nodes["Principled BSDF"]
        bs.inputs["Base Color"].default_value = (*SPAWN_COL[t], 1)
        bs.inputs["Emission Color"].default_value = (*SPAWN_COL[t], 1)
        bs.inputs["Emission Strength"].default_value = 3.0
        _mats[key] = m
    return _mats[key]


def build_markers():
    """Люди-заглушки (капсулы ~1.8 м) — чтобы видеть масштаб и где стоят враги."""
    for i, s in enumerate(M.get("spawns", []), 1):
        if s["type"] == "objective":
            ob = box("Bomb", P(s["x"], s["y"], s["z"] + 0.15), (0.5, 0.35, 0.3), 0, "yellow", COL_MARK)
            ob.material_slots[0].material = marker_mat("objective")
            continue
        h = 1.0 if s["type"] == "hostage" else 1.8  # заложники сидят
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=h, vertices=12,
                                            location=P(s["x"], s["y"], s["z"] + h / 2))
        ob = bpy.context.active_object; ob.name = "%02d_%s" % (i, s["type"])
        for c in ob.users_collection:
            c.objects.unlink(ob)
        COL_MARK.objects.link(ob)
        ob.data.materials.append(marker_mat(s["type"]))


def build_lights():
    for i, li in enumerate(M.get("lights", [])):
        ld = bpy.data.lights.new("L%02d" % i, "POINT")
        ld.energy = li.get("power", 100)
        ld.color = li["color"]
        ld.shadow_soft_size = 0.15
        ld.use_custom_distance = True; ld.cutoff_distance = li["radius"] * 1.5
        ob = bpy.data.objects.new("Light_%02d" % i, ld)
        ob.location = P(li["x"], li["y"], li["z"])
        COL_MAP.objects.link(ob)
        # видимая лампа
        bulb = box("Bulb_%02d" % i, P(li["x"], li["y"], li["z"] + 0.12), (0.2, 0.2, 0.08), 0, "metal")


def build_world():
    night = M.get("time_of_day") == "night"
    w = bpy.data.worlds.new("World"); scene.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.012, 0.016, 0.03, 1) if night else (0.5, 0.6, 0.8, 1)
    bg.inputs["Strength"].default_value = 1.0
    sd = bpy.data.lights.new("Moon", "SUN")
    sd.energy = 0.08 if night else 4.0
    sd.color = (0.6, 0.7, 1.0) if night else (1, 0.95, 0.85)
    sd.angle = math.radians(1.5)
    sun = bpy.data.objects.new("Moon", sd)
    sun.rotation_euler = (math.radians(50), 0, math.radians(35))
    scene.collection.objects.link(sun)
    # лёгкий объёмный туман по всей площадке
    if M.get("fog", True):
        x0, y0, x1, y1 = M["site"]
        fog = box("FogVolume", P((x0 + x1) / 2, (y0 + y1) / 2 + 5, 6),
                  (x1 - x0 + 30, y1 - y0 + 30, 12), 0, "concrete")
        fm = bpy.data.materials.new("Fog"); fm.use_nodes = True
        nt = fm.node_tree
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        vol.inputs["Density"].default_value = 0.008 if night else 0.003
        nt.links.new(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
        fog.material_slots[0].material = fm
        fog.visible_shadow = False


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def render_cameras():
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.volume_bounces = 0
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 88
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    for cam in M.get("cameras", []):
        cd = bpy.data.cameras.new(cam["name"])
        if cam.get("ortho"):
            cd.type = "ORTHO"; cd.ortho_scale = cam["ortho"]
        else:
            cd.lens = cam.get("lens", 18)
        cd.clip_end = 500
        ob = bpy.data.objects.new(cam["name"], cd)
        scene.collection.objects.link(ob)
        ob.location = P(*cam["pos"])
        if cam.get("ortho"):
            ob.rotation_euler = (0, 0, 0)  # строго сверху, север вверху
        else:
            look_at(ob, P(*cam["look"]))
        # прячем метки людей, в которые упирается камера
        for mk in COL_MARK.objects:
            d = mk.location - ob.location
            mk.hide_render = Vector((d.x, d.y)).length < 1.5 and not cam.get("ortho")
        scene.camera = ob
        COL_ROOF.hide_render = bool(cam.get("hide_roof"))
        COL_MARK.hide_render = not cam.get("markers", True)
        scene.view_settings.exposure = cam.get("exposure", 2.0)
        scene.render.filepath = os.path.join(OUT_DIR, cam["name"] + ".jpg")
        print("Рендер", cam["name"], flush=True)
        bpy.ops.render.render(write_still=True)


build_world(); build_floors(); build_walls(); build_stairs(); build_boxes()
build_lights(); build_markers()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT_DIR, "map.blend"))
render_cameras()
print("Готово", flush=True)
