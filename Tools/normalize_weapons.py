"""Приводит модели оружия к одному виду и сохраняет Weapons/game/<id>.glb.
blender -b --factory-startup -P normalize_weapons.py -- REPO_DIR
Ствол вдоль +X, верх +Z, центр габаритов в начале координат, длина как в weapons.json.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

REPO = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
CFG = json.load(open(os.path.join(REPO, "Tools", "weapons.json"), encoding="utf-8"))
OUT = os.path.join(REPO, "Weapons", "game")
os.makedirs(OUT, exist_ok=True)


def world_verts(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = o.matrix_world
        pts.extend(mw @ v.co for v in me.vertices)
        ev.to_mesh_clear()
    return pts


def bbox(pts):
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def process(key, cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    src = os.path.join(REPO, cfg["src"])
    bpy.ops.import_scene.gltf(filepath=src)
    # модели со скелетом (анимации перезарядки): ставим позу покоя и «запекаем» её в меш,
    # иначе после удаления скелета детали разлетаются
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    # служебные фигуры костей (Icosphere и т.п.), которые импортёр создаёт сам — не часть модели
    shapes = {pb.custom_shape for a in arms for pb in a.pose.bones if pb.custom_shape}
    for o in list(bpy.context.scene.objects):
        if o in shapes or (o.type == "MESH" and o.parent is None and o.name.startswith("Icosphere") and arms):
            bpy.data.objects.remove(o, do_unlink=True)
    for a in arms:
        a.animation_data_clear()
        a.data.pose_position = "REST"
    skinned = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.modifiers]
    if skinned:
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for o in skinned:
            o.select_set(True)
        bpy.context.view_layer.objects.active = skinned[0]
        bpy.ops.object.convert(target="MESH")
        print("ОРУЖИЕ %s: запечён скелет у %d объектов" % (key, len(skinned)), flush=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if cfg.get("keep"):
        meshes = [o for o in meshes if any(k in o.name for k in cfg["keep"])]
    # отбрасываем лишнее, что лежит в стороне от основного корпуса (разложенные обвесы, патроны)
    # размеры считаем в мире (с учётом масштаба родителей), а не по локальным dimensions
    wb = {o: bbox(world_verts([o])) for o in meshes}
    main = max(meshes, key=lambda o: (wb[o][1] - wb[o][0]).length)
    mmn, mmx = wb[main]
    pad = (mmx - mmn).length * 0.25
    kept = []
    for o in meshes:
        omn, omx = wb[o]
        c = (omn + omx) / 2
        if all(mmn[i] - pad <= c[i] <= mmx[i] + pad for i in range(3)):
            kept.append(o)
    # защита: если фильтр отрезал больше половины длины модели — оставляем всё
    amn, amx = bbox(world_verts(meshes))
    kmn, kmx = bbox(world_verts(kept))
    if max(kmx - kmn) < 0.5 * max(amx - amn):
        print("ОРУЖИЕ %s: фильтр слишком строгий, оставляю все детали" % key, flush=True)
        kept = list(meshes)
    for o in list(bpy.context.scene.objects):
        if o not in kept and o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    # снимаем иерархию, сохраняя положение
    for o in kept:
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    pts = world_verts(kept)
    mn, mx = bbox(pts)
    dims = mx - mn
    center = (mn + mx) / 2
    shield = cfg.get("kind") == "shield"
    if shield:
        # высота -> Z, тонкая ось -> X (лицевая сторона вперёд)
        order = sorted(range(3), key=lambda i: dims[i])
        thin, tall = order[0], order[2]
        axes = [None, None, None]
        axes[thin] = Vector((1, 0, 0)); axes[tall] = Vector((0, 0, 1))
        rest = 3 - thin - tall
        axes[rest] = Vector((0, 1, 0))
        R3 = Matrix((axes[0], axes[1], axes[2])).transposed()
        if R3.determinant() < 0:  # без зеркала
            axes[rest] = Vector((0, -1, 0))
            R3 = Matrix((axes[0], axes[1], axes[2])).transposed()
        R = R3.to_4x4()
        size = cfg["height"] / dims[tall]
    else:
        long_i = max(range(3), key=lambda i: dims[i])
        # «вверх» — исходная ось Z, если она не длинная, иначе Y
        up_i = 2 if long_i != 2 else 1
        side_i = 3 - long_i - up_i
        # где ствол: у дульного конца вертикальный разброс точек меньше
        L0, L1 = mn[long_i], mx[long_i]
        span = L1 - L0
        def extent(lo, hi):
            zs = [p[up_i] for p in pts if lo <= p[long_i] <= hi]
            return (max(zs) - min(zs)) if zs else 0
        e_min = extent(L0, L0 + span * 0.12)
        e_max = extent(L1 - span * 0.12, L1)
        muzzle_at_max = e_max < e_min
        if cfg.get("tip") == "thick":
            muzzle_at_max = not muzzle_at_max
        fwd = Vector((0, 0, 0)); fwd[long_i] = 1 if muzzle_at_max else -1
        up = Vector((0, 0, 0)); up[up_i] = 1
        side = up.cross(fwd)  # правая тройка: X=fwd, Y=up×fwd, Z=up
        R = Matrix((fwd, side, up)).to_4x4()  # строки: проекция исходных осей на новые
        size = cfg["length"] / dims[long_i]
    M = Matrix.Scale(size, 4) @ R @ Matrix.Translation(-center)
    for o in kept:
        o.matrix_world = M @ o.matrix_world
    bpy.ops.object.select_all(action="DESELECT")
    for o in kept:
        o.select_set(True)
    bpy.context.view_layer.objects.active = kept[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = key
    bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
    ob.location = (0, 0, 0)
    out = os.path.join(OUT, key + ".glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=False,
                              export_image_format="JPEG", export_jpeg_quality=85)
    d = ob.dimensions
    print("ОРУЖИЕ %-12s %d объектов -> %.2f x %.2f x %.2f м  %s" % (key, len(kept), d.x, d.y, d.z, out), flush=True)


ONLY = sys.argv[sys.argv.index("--") + 2:]  # можно передать id оружия, чтобы обработать только их
for key, cfg in CFG.items():
    if key.startswith("_") or (ONLY and key not in ONLY):
        continue
    try:
        process(key, cfg)
    except Exception as e:
        print("ОШИБКА", key, repr(e), flush=True)
