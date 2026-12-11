"""Рисует план карты (вид сверху) из JSON в SVG.
Использование: python3 plan_render.py map.json out.svg
Координаты в JSON — метры. x вправо, y вниз. yaw: 0 = восток, 90 = юг.
"""
import json, math, sys
from xml.sax.saxutils import escape

S = 10  # пикселей на метр
PAD = 6

MAT = {
    "asphalt": "#2b2d30", "concrete": "#55585c", "metal": "#6f7f8c", "brick": "#8a4b3a",
    "plaster": "#b8b2a6", "panel": "#9fb3c0", "fence": "#7a8a6a", "rack": "#4f6a85",
    "wood": "#8b6a43", "barrel": "#3d6b4f", "yellow": "#c9a227", "vehicle": "#5d5f6e",
    "fabric": "#7d5a6e", "container_red": "#8c2f2a", "container_blue": "#2f4f7a",
    "container_green": "#3f6b3a",
}
SPAWN = {"player": "#3fa9f5", "squad": "#7fd1ff", "enemy": "#ff3b30",
         "hostage": "#ffd60a", "objective": "#ff9f0a"}
LEVEL_SPLIT = 3.0
ROOF_Z = 9.0


def lvl(z):
    return 0 if z < LEVEL_SPLIT else 1


def wall_pieces(w):
    """Режет стену на сплошные куски с учётом проёмов. Возвращает (s0, s1, bottom, top)."""
    ax, ay = w["a"]; bx, by = w["b"]
    L = math.hypot(bx - ax, by - ay)
    H = w["h"]
    ops = sorted(w.get("openings", []), key=lambda o: o["at"])
    pieces, cur = [], 0.0
    for o in ops:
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


def render(m, out):
    x0, y0, x1, y1 = m["site"]
    vx0, vy0 = x0 - PAD - 6, y0 - PAD
    vw, vh = (x1 - x0) + 2 * PAD + 12, (y1 - y0) + 2 * PAD + 8
    panel_h = vh * S
    W = vw * S
    spawns = m.get("spawns", [])
    legend_h = 120 + 26 * len(spawns)
    H = 2 * panel_h + 80 + legend_h
    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" '
             f'font-family="DejaVu Sans, sans-serif">')
    o.append(f'<rect width="100%" height="100%" fill="#111214"/>')
    o.append(f'<text x="20" y="40" fill="#fff" font-size="28" font-weight="bold">{escape(m["title"])}</text>')

    def P(x, y):
        return (x - vx0) * S, (y - vy0) * S

    for L in (0, 1):
        oy = 60 + L * (panel_h + 10)
        o.append(f'<g transform="translate(0,{oy})">')
        o.append(f'<rect x="0" y="0" width="{W}" height="{panel_h}" fill="#1c1e21"/>')
        # сетка 5 м
        for gx in range(int(vx0) // 5 * 5, int(vx0 + vw) + 1, 5):
            X, _ = P(gx, 0)
            o.append(f'<line x1="{X}" y1="0" x2="{X}" y2="{panel_h}" stroke="#26292d" stroke-width="1"/>')
        for gy in range(int(vy0) // 5 * 5, int(vy0 + vh) + 1, 5):
            _, Y = P(0, gy)
            o.append(f'<line x1="0" y1="{Y}" x2="{W}" y2="{Y}" stroke="#26292d" stroke-width="1"/>')
        o.append(f'<text x="20" y="34" fill="#ddd" font-size="26" font-weight="bold">'
                 f'{"ЭТАЖ 1 (земля)" if L == 0 else "ЭТАЖ 2 (мостик, офис)"}</text>')
        # полы
        for f in m.get("floors", []):
            if f["name"] == "Ground" or f["z"] >= ROOF_Z or f.get("ceiling"):
                continue
            fl = lvl(f["z"])
            if fl != L and not (L == 1 and fl == 0):
                continue
            X, Y = P(f["x"], f["y"])
            op = 1.0 if fl == L else 0.25
            o.append(f'<rect x="{X}" y="{Y}" width="{f["w"]*S}" height="{f["d"]*S}" '
                     f'fill="{MAT.get(f["mat"], "#555")}" opacity="{op}"/>')
        # зоны
        for z in m.get("zones", []):
            X, Y = P(z["x"] + z["w"] / 2, z["y"] + z["d"] / 2)
            o.append(f'<text x="{X}" y="{Y}" fill="#ffffff" opacity="0.35" font-size="22" '
                     f'text-anchor="middle" font-weight="bold">{escape(z["label"])}</text>')
        # лестницы
        for st in m.get("stairs", []):
            X, Y = P(st["x"], st["y"])
            horiz = st["dir"] in ("east", "west")
            w = (st["len"] if horiz else st["w"]) * S
            h = (st["w"] if horiz else st["len"]) * S
            if st["dir"] == "north":
                Y -= h
            if st["dir"] == "west":
                X -= w
            o.append(f'<rect x="{X}" y="{Y}" width="{w}" height="{h}" fill="#888" stroke="#ddd"/>')
            n = 12
            for i in range(1, n):
                if horiz:
                    o.append(f'<line x1="{X+w*i/n}" y1="{Y}" x2="{X+w*i/n}" y2="{Y+h}" stroke="#333"/>')
                else:
                    o.append(f'<line x1="{X}" y1="{Y+h*i/n}" x2="{X+w}" y2="{Y+h*i/n}" stroke="#333"/>')
            cx, cy = X + w / 2, Y + h / 2
            o.append(f'<text x="{cx}" y="{cy+5}" fill="#fff" font-size="13" text-anchor="middle">ЛЕСТН.</text>')
        # объекты
        for b in m.get("boxes", []):
            z = b.get("z", 0)
            if lvl(z) != L and not (L == 0 and z < LEVEL_SPLIT + 0.1 and lvl(z) == 1):
                if lvl(z) != L:
                    continue
            cx, cy = P(b["x"] + b["w"] / 2, b["y"] + b["d"] / 2)
            rot = b.get("rot", 0)
            stacked = z > 0.5 and lvl(z) == 0
            o.append(f'<rect x="{-b["w"]*S/2}" y="{-b["d"]*S/2}" width="{b["w"]*S}" height="{b["d"]*S}" '
                     f'fill="{MAT.get(b["mat"], "#777")}" stroke="#000" stroke-width="{3 if stacked else 1}" '
                     f'transform="translate({cx},{cy}) rotate({rot})"/>')
        # стены
        for w in m.get("walls", []):
            if lvl(w.get("z", 0)) != L:
                continue
            ax, ay = w["a"]; bx, by = w["b"]
            Lw = math.hypot(bx - ax, by - ay)
            dx, dy = (bx - ax) / Lw, (by - ay) / Lw
            col = MAT.get(w["mat"], "#aaa")
            tpx = max(w["t"] * S, 3)
            for (s0, s1, bot, top) in wall_pieces(w):
                if bot > 0:  # перемычка над проёмом — на плане не видна
                    continue
                X1, Y1 = P(ax + dx * s0, ay + dy * s0)
                X2, Y2 = P(ax + dx * s1, ay + dy * s1)
                o.append(f'<line x1="{X1}" y1="{Y1}" x2="{X2}" y2="{Y2}" stroke="{col}" '
                         f'stroke-width="{tpx}" stroke-linecap="butt"/>')
            for op in w.get("openings", []):
                X1, Y1 = P(ax + dx * op["at"], ay + dy * op["at"])
                X2, Y2 = P(ax + dx * (op["at"] + op["w"]), ay + dy * (op["at"] + op["w"]))
                k = op["kind"]
                if op["bottom"] > 0:  # окно
                    c = "#5ac8fa" if "broken" not in k else "#2a6f8f"
                    o.append(f'<line x1="{X1}" y1="{Y1}" x2="{X2}" y2="{Y2}" stroke="{c}" stroke-width="3" '
                             f'stroke-dasharray="{"4,3" if "broken" in k else "0"}"/>')
                else:  # проход
                    c = {"roller_closed_breach": "#ff9f0a", "door_locked": "#ff453a",
                         "roller_broken": "#30d158", "fence_hole": "#30d158",
                         "stairs_exit": "#cccccc"}.get(k, "#30d158")
                    o.append(f'<line x1="{X1}" y1="{Y1}" x2="{X2}" y2="{Y2}" stroke="{c}" stroke-width="5" opacity="0.9"/>')
        # свет
        for li in m.get("lights", []):
            if lvl(li["z"] - 2.5 if li["z"] > 5 else li["z"]) != L and not (L == 0 and li["z"] >= 5):
                continue
            X, Y = P(li["x"], li["y"])
            o.append(f'<circle cx="{X}" cy="{Y}" r="{li["radius"]*S*0.35}" fill="#ffd27a" opacity="0.08"/>')
            o.append(f'<circle cx="{X}" cy="{Y}" r="5" fill="#ffd27a"/>')
        # точки появления
        for i, sp in enumerate(spawns, 1):
            if lvl(sp["z"]) != L:
                continue
            X, Y = P(sp["x"], sp["y"])
            c = SPAWN[sp["type"]]
            a = math.radians(sp["yaw"])
            o.append(f'<line x1="{X}" y1="{Y}" x2="{X+math.cos(a)*26}" y2="{Y+math.sin(a)*26}" '
                     f'stroke="{c}" stroke-width="3"/>')
            o.append(f'<circle cx="{X}" cy="{Y}" r="11" fill="{c}" stroke="#000" stroke-width="2"/>')
            o.append(f'<text x="{X}" y="{Y+5}" fill="#000" font-size="13" font-weight="bold" '
                     f'text-anchor="middle">{i}</text>')
        # масштаб
        X, Y = 20, panel_h - 20
        o.append(f'<line x1="{X}" y1="{Y}" x2="{X+10*S}" y2="{Y}" stroke="#fff" stroke-width="3"/>')
        o.append(f'<text x="{X}" y="{Y-8}" fill="#fff" font-size="16">10 м</text>')
        o.append('</g>')

    # легенда
    ly = 60 + 2 * (panel_h + 10) + 20
    items = [("#3fa9f5", "Игрок / группа"), ("#ff3b30", "Противник"), ("#ffd60a", "Заложник"),
             ("#ff9f0a", "Цель / ворота под подрыв"), ("#30d158", "Проход"), ("#ff453a", "Запертая дверь"),
             ("#5ac8fa", "Окно (пунктир — разбито)"), ("#ffd27a", "Свет")]
    for i, (c, t) in enumerate(items):
        X = 20 + (i % 4) * (W - 40) / 4
        Y = ly + (i // 4) * 30
        o.append(f'<rect x="{X}" y="{Y-14}" width="18" height="18" fill="{c}"/>')
        o.append(f'<text x="{X+26}" y="{Y}" fill="#ddd" font-size="17">{escape(t)}</text>')
    ly += 80
    for i, sp in enumerate(spawns, 1):
        c = SPAWN[sp["type"]]
        Y = ly + (i - 1) * 26
        fl = "2эт" if lvl(sp["z"]) else "1эт"
        o.append(f'<circle cx="32" cy="{Y-6}" r="10" fill="{c}"/>')
        o.append(f'<text x="32" y="{Y-1}" fill="#000" font-size="12" font-weight="bold" text-anchor="middle">{i}</text>')
        o.append(f'<text x="52" y="{Y}" fill="#ddd" font-size="18">[{fl}] {escape(sp.get("note", sp["type"]))}</text>')
    o.append('</svg>')
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(o))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as fh:
        render(json.load(fh), sys.argv[2])
