"""Общая логика карт для Blender и Unreal (без зависимостей)."""
import math
import random


def wall_pieces(w):
    """Режет стену на сплошные куски с учётом проёмов: [(s0, s1, bottom, top)]."""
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


def blocked(M, x, y, pad):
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
    for s in M.get("stairs", []):
        if s["x"] - 0.5 < x < s["x"] + s["w"] + 0.5 and s["y"] - 0.5 < y < s["y"] + s["len"] + 0.5:
            return True
    return False


def scatter_items(M):
    """Случайный мусор по зонам scatter. Возвращает [(model, x, y, z, rot_plan_deg, scale)].
    rot_plan_deg — поворот на плане (по часовой)."""
    out = []
    for sc in M.get("scatter", []):
        rnd = random.Random(sc.get("seed", 1))
        x0, y0, x1, y1 = sc["area"]
        done = tries = 0
        while done < sc["count"] and tries < sc["count"] * 30:
            tries += 1
            x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
            if blocked(M, x, y, 0.6):
                continue
            model = rnd.choice(sc["models"])
            rot = rnd.uniform(0, 360)
            scale = rnd.uniform(0.85, 1.15)
            out.append((model, x, y, sc.get("z", 0), rot, scale))
            done += 1
    return out
