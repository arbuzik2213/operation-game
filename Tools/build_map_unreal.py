"""Строит черновую карту (blockout) в Unreal Engine 5 из JSON.

Как запустить:
  1. В Unreal: Edit > Plugins > включить "Python Editor Script Plugin", перезапустить.
  2. Окно Output Log, внизу переключить Cmd на Python и ввести:
       py "C:/OperationGame/Tools/build_map_unreal.py" "C:/OperationGame/Maps/01_Warehouse/warehouse.json"
     (или File > Execute Python Script — тогда JSON берётся из DEFAULT_JSON ниже)

Модели Poly Haven: сначала скачай их (python Tools/fetch_assets.py Assets Maps/01_Warehouse/warehouse.json)
или возьми архив Assets из GitHub Actions. Скрипт сам импортирует их в /Game/PolyHaven.
Персонажи и предметы с физикой — это C++ классы проекта Unreal/OperationGame (OGCharacter,
OGPhysicsProp, OGTrashBag), проект должен быть скомпилирован.

Метры из JSON переводятся в сантиметры Unreal. План: x вправо, y вниз.
В Unreal: Y = x плана, X = -y плана (тогда вид сверху совпадает с планом).
"""
import json
import math
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maplib  # noqa: E402

ASSETS_DIR = os.path.join(HERE, "..", "Assets")
LIB = json.load(open(os.path.join(HERE, "assets.json"), encoding="utf-8"))
PHYS = LIB.get("physics", {})

DEFAULT_JSON = ""  # можно вписать путь к json, если запускаешь через меню
CM = 100.0

MAT_COLORS = {
    "asphalt": (0.05, 0.05, 0.055), "concrete": (0.25, 0.25, 0.24), "metal": (0.3, 0.33, 0.36),
    "brick": (0.35, 0.15, 0.1), "plaster": (0.55, 0.53, 0.48), "panel": (0.5, 0.58, 0.62),
    "fence": (0.3, 0.35, 0.25), "rack": (0.15, 0.25, 0.4), "wood": (0.35, 0.24, 0.12),
    "barrel": (0.1, 0.3, 0.15), "yellow": (0.6, 0.45, 0.05), "vehicle": (0.2, 0.2, 0.25),
    "fabric": (0.3, 0.2, 0.27), "container_red": (0.4, 0.08, 0.06),
    "container_blue": (0.08, 0.17, 0.35), "container_green": (0.12, 0.28, 0.1),
}

eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
CUBE = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Cube.Cube")
BASE_MAT = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial")
_mats = {}


def ue(x, y, z=0.0):
    """Точка плана (м) -> координаты Unreal (см)."""
    return unreal.Vector(-y * CM, x * CM, z * CM)


def material(name):
    if name in _mats:
        return _mats[name]
    path = "/Game/Blockout/Materials/MI_" + name
    mi = None
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mi = unreal.EditorAssetLibrary.load_asset(path)
    else:
        try:
            mi = asset_tools.create_asset("MI_" + name, "/Game/Blockout/Materials",
                                          unreal.MaterialInstanceConstant,
                                          unreal.MaterialInstanceConstantFactoryNew())
            unreal.MaterialEditingLibrary.set_material_instance_parent(mi, BASE_MAT)
            r, g, b = MAT_COLORS.get(name, (0.4, 0.4, 0.4))
            unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
                mi, "Color", unreal.LinearColor(r, g, b, 1.0))
            unreal.EditorAssetLibrary.save_loaded_asset(mi)
        except Exception as e:
            unreal.log_warning("Материал %s не создан: %s" % (name, e))
            mi = BASE_MAT
    _mats[name] = mi
    return mi


def box(label, folder, center, size_cm, yaw=0.0, mat="concrete"):
    """Куб 1 м с центром в center, размер size_cm = (X, Y, Z) в см."""
    a = eas.spawn_actor_from_object(CUBE, center, unreal.Rotator(0, 0, yaw))
    a.set_actor_scale3d(unreal.Vector(size_cm[0] / 100.0, size_cm[1] / 100.0, size_cm[2] / 100.0))
    a.set_actor_label(label)
    a.set_folder_path(folder)
    a.static_mesh_component.set_material(0, material(mat))
    return a


def build_floors(m):
    for f in m.get("floors", []):
        c = ue(f["x"] + f["w"] / 2, f["y"] + f["d"] / 2, f["z"] - f["t"] / 2)
        box(f["name"], "Map/Floors", c, (f["d"] * CM, f["w"] * CM, f["t"] * CM), 0, f["mat"])


def wall_pieces(w):
    ax, ay = w["a"]; bx, by = w["b"]
    L = math.hypot(bx - ax, by - ay)
    H = w["h"]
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


def build_walls(m):
    for w in m.get("walls", []):
        a = ue(w["a"][0], w["a"][1]); b = ue(w["b"][0], w["b"][1])
        dx, dy = b.x - a.x, b.y - a.y
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        yaw = math.degrees(math.atan2(dy, dx))
        z0 = w.get("z", 0) * CM
        for i, (s0, s1, bot, top) in enumerate(wall_pieces(w)):
            s0c, s1c = s0 * CM, s1 * CM
            mid = (s0c + s1c) / 2
            c = unreal.Vector(a.x + ux * mid, a.y + uy * mid, z0 + (bot + top) / 2 * CM)
            box("%s_%d" % (w["name"], i), "Map/Walls", c,
                ((s1c - s0c), w["t"] * CM, (top - bot) * CM), yaw, w["mat"])
        # метки проёмов (двери/окна/ворота под подрыв) — пустые актёры для будущей логики
        for j, o in enumerate(w.get("openings", [])):
            mid = (o["at"] + o["w"] / 2) * CM
            loc = unreal.Vector(a.x + ux * mid, a.y + uy * mid, z0 + (o["bottom"] + o["top"]) / 2 * CM)
            t = eas.spawn_actor_from_class(unreal.TargetPoint, loc, unreal.Rotator(0, 0, yaw))
            t.set_actor_label("Opening_%s_%s_%d" % (o["kind"], w["name"], j))
            t.set_folder_path("Map/Openings")
            t.set_editor_property("tags", [unreal.Name("Opening"), unreal.Name(o["kind"])])


def build_stairs(m):
    dirs = {"south": (0, 1), "north": (0, -1), "east": (1, 0), "west": (-1, 0)}
    for st in m.get("stairs", []):
        ddx, ddy = dirs[st["dir"]]
        rise = st["z1"] - st["z0"]
        n = max(2, int(round(rise / 0.18)))
        step_h, step_l = rise / n, st["len"] / n
        for i in range(n):
            # i = 0 — верхняя ступень (у площадки), дальше вниз по направлению dir
            along = (i + 0.5) * step_l
            top = st["z1"] - i * step_h
            if ddy:
                px, py = st["x"] + st["w"] / 2, st["y"] + ddy * along
                size = (step_l * CM, st["w"] * CM, step_h * CM)
            else:
                px, py = st["x"] + ddx * along, st["y"] + st["w"] / 2
                size = (st["w"] * CM, step_l * CM, step_h * CM)
            box("%s_step%02d" % (st["name"], i), "Map/Stairs", ue(px, py, top - step_h / 2), size, 0, st["mat"])
        # невидимая рампа-коллизия, чтобы персонаж ходил плавно, — пока делаем видимой
        length = math.hypot(st["len"], rise)
        pitch = math.degrees(math.atan2(rise, st["len"]))
        if ddy:
            cx, cy = st["x"] + st["w"] / 2, st["y"] + ddy * st["len"] / 2
            yaw = 0 if ddy > 0 else 180
        else:
            cx, cy = st["x"] + ddx * st["len"] / 2, st["y"] + st["w"] / 2
            yaw = 90 if ddx > 0 else -90
        yaw_ue = {0: 180, 180: 0, 90: 90, -90: -90}[yaw]  # направление спуска в осях UE
        r = eas.spawn_actor_from_object(CUBE, ue(cx, cy, st["z0"] + rise / 2),
                                        unreal.Rotator(0, -pitch, yaw_ue))
        r.set_actor_scale3d(unreal.Vector(length, st["w"], 0.05))
        r.set_actor_label(st["name"] + "_Ramp")
        r.set_folder_path("Map/Stairs")
        r.set_actor_hidden_in_game(True)
        r.static_mesh_component.set_material(0, material(st["mat"]))


def build_boxes(m):
    for b in m.get("boxes", []):
        if b.get("model") and place_fit(b):
            continue
        z = b.get("z", 0)
        c = ue(b["x"] + b["w"] / 2, b["y"] + b["d"] / 2, z + b["h"] / 2)
        box(b["name"], "Map/Props", c, (b["d"] * CM, b["w"] * CM, b["h"] * CM), b.get("rot", 0), b["mat"])



# ------------------------------------------------------------------ модели Poly Haven
_models = {}
_classes = {}


def og_class(name):
    """C++ класс проекта (OGCharacter, OGPhysicsProp, OGTrashBag)."""
    if name not in _classes:
        _classes[name] = unreal.load_class(None, "/Script/OperationGame." + name)
        if not _classes[name]:
            unreal.log_error("Нет класса %s — скомпилируй C++ проект" % name)
    return _classes[name]


def import_model(name):
    """Импортирует glTF из Assets/models/<name> один раз. Возвращает (меши, min, max) в см."""
    if name in _models:
        return _models[name]
    folder = "/Game/PolyHaven/" + name
    path = os.path.abspath(os.path.join(ASSETS_DIR, "models", name, name + ".gltf"))
    existing = unreal.EditorAssetLibrary.list_assets(folder, recursive=True, include_folder=False) \
        if unreal.EditorAssetLibrary.does_directory_exist(folder) else []
    if not existing:
        if not os.path.exists(path):
            unreal.log_warning("Нет модели %s (%s)" % (name, path))
            _models[name] = None
            return None
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", path)
        task.set_editor_property("destination_path", folder)
        task.set_editor_property("automated", True)
        task.set_editor_property("save", True)
        task.set_editor_property("replace_existing", True)
        asset_tools.import_asset_tasks([task])
        existing = unreal.EditorAssetLibrary.list_assets(folder, recursive=True, include_folder=False)
    meshes = []
    for a in existing:
        obj = unreal.EditorAssetLibrary.load_asset(a)
        if isinstance(obj, unreal.StaticMesh):
            meshes.append(obj)
    if not meshes:
        _models[name] = None
        return None
    mn = [1e9, 1e9, 1e9]; mx = [-1e9, -1e9, -1e9]
    for sm in meshes:
        bb = sm.get_bounding_box()
        for i, k in enumerate("xyz"):
            mn[i] = min(mn[i], getattr(bb.min, k)); mx[i] = max(mx[i], getattr(bb.max, k))
    _models[name] = (meshes, mn, mx)
    return _models[name]


def _rotate_xy(x, y, yaw_deg):
    a = math.radians(yaw_deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def spawn_model(name, loc, yaw, scale=1.0, folder="Map/Props", tilt=0.0):
    """Ставит модель низом-центром в точку loc (см). Предметы из таблицы physics — с физикой."""
    info = import_model(name)
    if not info:
        return []
    meshes, mn, mx = info
    cx, cy, cz = (mn[0] + mx[0]) / 2 * scale, (mn[1] + mx[1]) / 2 * scale, mn[2] * scale
    ox, oy = _rotate_xy(cx, cy, yaw)
    pos = unreal.Vector(loc.x - ox, loc.y - oy, loc.z - cz)
    rot = unreal.Rotator(tilt, 0, yaw)
    phys = PHYS.get(name)
    actors = []
    if phys and len(meshes) == 1:
        cls = og_class("OGTrashBag" if phys.get("class") == "trashbag" else "OGPhysicsProp")
        if cls:
            a = eas.spawn_actor_from_class(cls, pos, rot)
            a.get_editor_property("mesh").set_static_mesh(meshes[0])
            a.set_editor_property("mass_kg", float(phys.get("mass", 0)))
            if phys.get("class") == "trashbag":
                spills = []
                for c in phys.get("contents", []):
                    ci = import_model(c["model"])
                    if not ci:
                        continue
                    sp = unreal.OGSpill()
                    sp.set_editor_property("mesh", ci[0][0])
                    sp.set_editor_property("min_count", int(c.get("min", 1)))
                    sp.set_editor_property("max_count", int(c.get("max", 3)))
                    sp.set_editor_property("mass_kg", float(c.get("mass", 0.2)))
                    spills.append(sp)
                a.set_editor_property("contents", spills)
            actors.append(a)
    if not actors:
        for sm in meshes:
            a = eas.spawn_actor_from_object(sm, pos, rot)
            actors.append(a)
    for a in actors:
        a.set_actor_scale3d(unreal.Vector(scale, scale, scale))
        a.set_actor_label("%s_%d" % (name, len(_models)))
        a.set_folder_path(folder)
    return actors


def place_fit(b):
    """Модель вместо блока: подгоняем под размер блока (uniform) или ставим рядком (array)."""
    info = import_model(b["model"])
    if not info:
        return False
    meshes, mn, mx = info
    sx, sy, sz = (mx[0] - mn[0]) / CM, (mx[1] - mn[1]) / CM, (mx[2] - mn[2]) / CM
    bw, bd, bh = b["w"], b["d"], b["h"]  # w — вдоль Y Unreal, d — вдоль X
    yaw = b.get("rot", 0)
    extra = 0.0
    if (bw >= bd) != (sy >= sx):
        extra = 90.0; sx, sy = sy, sx
    z = b.get("z", 0)
    c = ue(b["x"] + bw / 2, b["y"] + bd / 2, z)
    max_s = b.get("max_scale", 3.0 if b["mat"] == "rack" else 1.3)
    if b.get("fit") == "array":
        long_box, short_box = max(bw, bd), min(bw, bd)
        long_m, short_m = max(sx, sy), min(sx, sy)
        s = min(short_box / short_m, bh * 1.3 / sz, max_s)
        n = max(1, int(round(long_box / (long_m * s))))
        step = long_box / n
        ax, ay = (_rotate_xy(0, 1, yaw) if bw >= bd else _rotate_xy(1, 0, yaw))
        for i in range(n):
            off = ((i + 0.5) * step - long_box / 2) * CM
            spawn_model(b["model"], unreal.Vector(c.x + ax * off, c.y + ay * off, c.z), yaw + extra, s)
    else:
        s = min(bw / sy, bd / sx, bh * 1.3 / sz, max_s)
        spawn_model(b["model"], c, yaw + extra, s)
    return True


def build_props(m):
    for p in m.get("props", []):
        info = import_model(p["model"])
        sc = p.get("scale", 1.0)
        if info and p.get("height"):
            sc = p["height"] * CM / max(info[2][2] - info[1][2], 1.0)
        spawn_model(p["model"], ue(p["x"], p["y"], p.get("z", 0)), p.get("rot", 0), sc, tilt=p.get("tilt", 0.0))


def build_scatter(m):
    for model, x, y, z, rot, scale in maplib.scatter_items(m):
        spawn_model(model, ue(x, y, z + 0.02), rot, scale, folder="Map/Scatter")


def build_fixtures(m):
    for li in m.get("lights", []):
        if li.get("fixture"):
            spawn_model(li["fixture"], ue(li["x"], li["y"], li["z"] + 0.03), 0, 1.0, folder="Map/Lights")


# ------------------------------------------------------------------ звук
AUDIO_DIR = os.path.join(HERE, "..", "Audio")


def import_audio(m):
    """Импорт Audio/<событие>/*.wav в /Game/Audio/<событие>/ (один раз)."""
    if not os.path.isdir(AUDIO_DIR):
        unreal.log_warning("Нет папки Audio — звуки не импортированы")
        return
    tasks = []
    for ev in sorted(os.listdir(AUDIO_DIR)):
        d = os.path.join(AUDIO_DIR, ev)
        if ev.startswith("_") or not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.endswith(".wav"):
                continue
            dest = "/Game/Audio/" + ev
            if unreal.EditorAssetLibrary.does_asset_exist(dest + "/" + f[:-4]):
                continue
            t = unreal.AssetImportTask()
            t.set_editor_property("filename", os.path.abspath(os.path.join(d, f)))
            t.set_editor_property("destination_path", dest)
            t.set_editor_property("automated", True)
            t.set_editor_property("save", True)
            tasks.append(t)
    if tasks:
        asset_tools.import_asset_tasks(tasks)
        unreal.log("Импортировано звуков: %d" % len(tasks))


def build_ambience(m):
    cls = og_class("OGAmbientEmitter")
    if not cls:
        return
    for i, a in enumerate(m.get("ambience", [])):
        act = eas.spawn_actor_from_class(cls, ue(a["x"], a["y"], a.get("z", 2)))
        act.set_editor_property("event", a["event"])
        act.set_editor_property("loop", bool(a.get("loop", True)))  # bLoop в Python — loop
        act.set_editor_property("volume", float(a.get("volume", 0.5)))
        act.set_editor_property("radius", float(a.get("radius", 3000)))  # см, 0 — звучит везде
        act.set_editor_property("min_interval", float(a.get("min", 15)))
        act.set_editor_property("max_interval", float(a.get("max", 40)))
        act.set_actor_label("Amb_%02d_%s" % (i, a["event"]))
        act.set_folder_path("Map/Audio")


def plan_yaw_to_ue(yaw):
    a = math.radians(yaw)
    px, py = math.cos(a), math.sin(a)   # направление на плане
    return math.degrees(math.atan2(px, -py))  # UE: X=-y, Y=x


_weapons = None


def weapon_meshes():
    """Импорт нормализованного оружия Weapons/game/*.glb -> {имя: StaticMesh} для OGCharacter."""
    global _weapons
    if _weapons is not None:
        return _weapons
    _weapons = {}
    wdir = os.path.join(HERE, "..", "Weapons", "game")
    names = {"carbine": "carbine", "ak": "ak", "shotgun": "shotgun", "smg": "smg", "svd": "svd", "dmr": "dmr", "pistol": "pistol"}
    for look_name, file_name in names.items():
        path = os.path.abspath(os.path.join(wdir, file_name + ".glb"))
        if not os.path.exists(path):
            continue
        folder = "/Game/Weapons/" + file_name
        if not unreal.EditorAssetLibrary.does_directory_exist(folder):
            task = unreal.AssetImportTask()
            task.set_editor_property("filename", path)
            task.set_editor_property("destination_path", folder)
            task.set_editor_property("automated", True)
            task.set_editor_property("save", True)
            asset_tools.import_asset_tasks([task])
        for a in unreal.EditorAssetLibrary.list_assets(folder, recursive=True, include_folder=False):
            obj = unreal.EditorAssetLibrary.load_asset(a)
            if isinstance(obj, unreal.StaticMesh):
                _weapons[look_name] = obj
                break
    return _weapons


def build_spawns(m):
    """Игрок — PlayerStart. Остальные — OGCharacter с внешностью из characters.json."""
    char_cls = og_class("OGCharacter")
    for i, s in enumerate(m.get("spawns", []), 1):
        rot = unreal.Rotator(0, 0, plan_yaw_to_ue(s["yaw"]))
        if s["type"] == "player":
            a = eas.spawn_actor_from_class(unreal.PlayerStart, ue(s["x"], s["y"], s["z"] + 0.95), rot)
        elif s["type"] in ("enemy", "squad", "hostage") and char_cls and s.get("look"):
            a = eas.spawn_actor_from_class(char_cls, ue(s["x"], s["y"], s["z"] + 0.92), rot)
            a.set_editor_property("look_id", s["look"])
            wm = weapon_meshes()
            if wm:
                a.set_editor_property("weapon_meshes", wm)
            a.call_method("ApplyLook")
        else:
            a = eas.spawn_actor_from_class(unreal.TargetPoint, ue(s["x"], s["y"], s["z"] + 0.95), rot)
        a.set_actor_label("%02d_%s_%s" % (i, s["type"], s.get("look", "")))
        a.set_folder_path("Map/Spawns/" + s["type"])
        a.set_editor_property("tags", [unreal.Name(s["type"]), unreal.Name(s.get("note", ""))])


def build_lights(m):
    for i, li in enumerate(m.get("lights", [])):
        a = eas.spawn_actor_from_class(unreal.PointLight, ue(li["x"], li["y"], li["z"]))
        a.set_actor_label("Light_%02d%s" % (i, "_flicker" if li.get("flicker") else ""))
        a.set_folder_path("Map/Lights")
        lc = a.point_light_component
        lc.set_intensity(li.get("power", 100) * 0.4)  # Вт Blender -> кандела UE (примерно)
        r, g, b = li["color"]
        lc.set_light_color(unreal.LinearColor(r, g, b, 1))
        lc.set_attenuation_radius(li["radius"] * CM)
        lc.set_editor_property("source_radius", 8.0)
        if li.get("flicker"):
            a.set_editor_property("tags", [unreal.Name("Flicker")])


def build_environment(m):
    night = m.get("time_of_day") == "night"
    sun = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 3000),
                                     unreal.Rotator(0, -35 if not night else -25, 130))
    sun.set_actor_label("Sun_Moon"); sun.set_folder_path("Map/Environment")
    sc = sun.get_component_by_class(unreal.DirectionalLightComponent)
    sc.set_intensity(0.3 if night else 6.0)
    sc.set_light_color(unreal.LinearColor(0.55, 0.65, 1.0, 1) if night else unreal.LinearColor(1, 0.95, 0.85, 1))
    try:
        sc.set_editor_property("atmosphere_sun_light", True)
    except Exception:
        pass
    sky = eas.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0))
    sky.set_actor_label("SkyAtmosphere"); sky.set_folder_path("Map/Environment")
    sl = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 2000))
    sl.set_actor_label("SkyLight"); sl.set_folder_path("Map/Environment")
    slc = sl.get_component_by_class(unreal.SkyLightComponent)
    try:
        slc.set_editor_property("real_time_capture", True)
    except Exception:
        pass
    slc.set_intensity(0.4 if night else 1.0)
    fog = eas.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 0))
    fog.set_actor_label("Fog"); fog.set_folder_path("Map/Environment")
    fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    fc.set_editor_property("fog_density", 0.03 if night else 0.015)
    try:
        fc.set_editor_property("volumetric_fog", True)
    except Exception:
        pass
    pp = eas.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0))
    pp.set_actor_label("PostProcess"); pp.set_folder_path("Map/Environment")
    pp.set_editor_property("unbound", True)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_JSON
    if not path:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "..", "Maps", "01_Warehouse", "warehouse.json")
    with open(path, encoding="utf-8") as fh:
        m = json.load(fh)
    level = m.get("level_path", "/Game/Maps/" + m["name"])
    if unreal.EditorAssetLibrary.does_asset_exist(level):
        unreal.log_warning("Уровень %s уже есть — открываю и перестраиваю." % level)
        les.load_level(level)
        for a in eas.get_all_level_actors():
            if str(a.get_folder_path()).startswith("Map"):
                eas.destroy_actor(a)
    else:
        les.new_level(level)
    with unreal.ScopedSlowTask(12, "Строю карту " + m["name"]) as task:
        task.make_dialog(True)
        for step in (import_audio, build_environment, build_floors, build_walls, build_stairs,
                     build_boxes, build_props, build_scatter, build_fixtures, build_lights, build_spawns, build_ambience):
            task.enter_progress_frame(1, step.__name__)
            step(m)
    les.save_current_level()
    unreal.log("Готово: %s" % level)


main()
