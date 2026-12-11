"""Скачивает с Poly Haven (CC0) всё, что нужно картам: текстуры, модели, HDRI.
Использование: python3 fetch_assets.py Assets Maps/*/*.json
Уже скачанное пропускается.
"""
import json
import os
import sys
import time
import urllib.request

API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "operation-game-asset-fetch/1.0"}
TEX_RES, MODEL_RES, HDRI_RES = "2k", "1k", "2k"
HERE = os.path.dirname(os.path.abspath(__file__))


def get(url, dst=None, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if dst:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as fh:
                    fh.write(data)
            return data
        except Exception as e:
            print("  повтор", i + 1, url, e, flush=True)
            time.sleep(3 * (i + 1))
    raise RuntimeError("не скачалось: " + url)


def files(asset):
    return json.loads(get(API + asset))


def fetch_texture(out, name):
    d = os.path.join(out, "textures", name)
    if os.path.exists(os.path.join(d, "done")):
        return
    f = files(name)
    for key, short in (("Diffuse", "diff"), ("Rough", "rough"), ("Displacement", "disp"), ("nor_gl", "nor")):
        if key not in f:
            continue
        res = TEX_RES if TEX_RES in f[key] else sorted(f[key])[0]
        url = f[key][res]["jpg"]["url"] if "jpg" in f[key][res] else f[key][res]["png"]["url"]
        get(url, os.path.join(d, short + os.path.splitext(url)[1]))
    open(os.path.join(d, "done"), "w").close()
    print("текстура", name, flush=True)


def fetch_model(out, name):
    d = os.path.join(out, "models", name)
    if os.path.exists(os.path.join(d, "done")):
        return
    f = files(name)
    g = f["gltf"][MODEL_RES if MODEL_RES in f["gltf"] else sorted(f["gltf"])[0]]["gltf"]
    get(g["url"], os.path.join(d, name + ".gltf"))
    for rel, inc in g.get("include", {}).items():
        get(inc["url"], os.path.join(d, rel))
    open(os.path.join(d, "done"), "w").close()
    print("модель", name, flush=True)


def fetch_hdri(out, name):
    dst = os.path.join(out, "hdri", name + ".hdr")
    if os.path.exists(dst):
        return
    f = files(name)
    get(f["hdri"][HDRI_RES]["hdr"]["url"], dst)
    print("hdri", name, flush=True)


def models_in_map(m):
    names = set()
    for b in m.get("boxes", []):
        if b.get("model"):
            names.add(b["model"])
    for p in m.get("props", []):
        names.add(p["model"])
    for s in m.get("scatter", []):
        names.update(s["models"])
    for li in m.get("lights", []):
        if li.get("fixture"):
            names.add(li["fixture"])
    for name in m.get("people_models", []):
        names.add(name)
    return names


def main():
    out = sys.argv[1]
    lib = json.load(open(os.path.join(HERE, "assets.json"), encoding="utf-8"))
    tex, mods, hdris = set(), set(), set()
    for p in sys.argv[2:]:
        m = json.load(open(p, encoding="utf-8"))
        tex.update(v["tex"] for v in lib["materials"].values())
        mods |= models_in_map(m)
        hdris.add(lib["hdri"][m.get("time_of_day", "night")])
    for t in sorted(tex):
        fetch_texture(out, t)
    for name in sorted(mods):
        fetch_model(out, name)
    for h in sorted(hdris):
        fetch_hdri(out, h)


if __name__ == "__main__":
    main()
