"""Делает из чистого рендера кадр «с нагрудной камеры».
Использование: python3 bodycam_fx.py map.json raw_dir out_dir
Для камер с "fx": false — просто конвертирует в JPEG.
"""
import io
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
]


def font(size):
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def sample(ch, sx, sy):
    """Билинейная выборка канала ch в точках (sx, sy); вне кадра — чёрное."""
    H, W = ch.shape
    x0 = np.floor(sx).astype(np.int32); y0 = np.floor(sy).astype(np.int32)
    fx = sx - x0; fy = sy - y0
    valid = (x0 >= 0) & (y0 >= 0) & (x0 < W - 1) & (y0 < H - 1)
    x0c = np.clip(x0, 0, W - 2); y0c = np.clip(y0, 0, H - 2)
    a = ch[y0c, x0c]; b = ch[y0c, x0c + 1]; c = ch[y0c + 1, x0c]; d = ch[y0c + 1, x0c + 1]
    out = (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy
    return np.where(valid, out, 0.0)


def fisheye(img, k=0.42, ca=0.014):
    H, W, _ = img.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = (W - 1) / 2, (H - 1) / 2
    norm = np.hypot(cx, cy)
    nx, ny = (xx - cx) / norm, (yy - cy) / norm
    r2 = nx * nx + ny * ny
    zoom = 1.0 / (1.0 + k * 0.55)  # углы слегка уходят в черноту, как у дешёвой оптики
    out = np.empty_like(img)
    for i, kk in enumerate((k * (1 + ca), k, k * (1 - ca))):  # хроматическая аберрация
        f = (1 + kk * r2) * zoom
        out[..., i] = sample(img[..., i], cx + nx * f * norm, cy + ny * f * norm)
    return out, r2


def grade(img, r2, rng):
    lum = img @ np.array([0.299, 0.587, 0.114], np.float32)
    img = lum[..., None] + (img - lum[..., None]) * 0.72            # меньше цвета
    img = img * np.array([0.96, 1.02, 0.98], np.float32)            # холодно-зелёный сенсор
    img = 0.035 + img * 0.95                                         # приподнятые чёрные
    img = np.clip(img, 0, 1) ** 0.92
    img *= (1.0 - 0.5 * r2)[..., None]                               # виньетка
    lum = img.mean(axis=2, keepdims=True)
    amp = 0.05 * (1.15 - lum)                                        # в темноте шумит сильнее
    img += rng.normal(0, 1, img.shape[:2])[..., None].astype(np.float32) * amp
    img += rng.normal(0, 1, img.shape).astype(np.float32) * amp * 0.35
    return np.clip(img, 0, 1)


def overlay(im, idx, cam):
    W, H = im.size
    d = ImageDraw.Draw(im)
    s = max(14, H // 34)
    f, fb = font(s), font(int(s * 1.15))
    t = 2 * 3600 + 14 * 60 + 7 + idx * 37
    stamp = "2026-12-11  %02d:%02d:%02d" % (t // 3600 % 24, t // 60 % 60, t % 60)
    lines = [stamp, "BODY CAM 07   SN 3814-22", "UNIT 4  ALPHA-2"]
    y = int(H * 0.035)
    for ln in lines:
        w = d.textlength(ln, font=f)
        x = W - w - int(W * 0.03)
        d.text((x + 2, y + 2), ln, font=f, fill=(0, 0, 0))
        d.text((x, y), ln, font=f, fill=(235, 235, 225))
        y += int(s * 1.35)
    x, y = int(W * 0.03), int(H * 0.035)
    r = s // 2
    d.ellipse((x, y + 3, x + 2 * r, y + 3 + 2 * r), fill=(225, 20, 20))
    d.text((x + 2 * r + 10, y), "REC", font=fb, fill=(235, 235, 225))
    d.text((x, H - int(H * 0.035) - s), cam.upper().replace("_", " "), font=f, fill=(200, 200, 190))
    return im


def jpeg_roundtrip(im, q):
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=q); buf.seek(0)
    return Image.open(buf).convert("RGB")


def process(src, dst, idx, cam_name):
    rng = np.random.default_rng(idx + 1)
    im = Image.open(src).convert("RGB")
    W, H = im.size
    img = np.asarray(im).astype(np.float32) / 255.0
    img, r2 = fisheye(img)
    img = grade(img, r2, rng)
    im = Image.fromarray((img * 255).astype(np.uint8))
    im = im.resize((int(W * 0.7), int(H * 0.7)), Image.BILINEAR).resize((W, H), Image.BILINEAR)  # мыльная оптика
    im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))  # пересвеченная резкость
    im = jpeg_roundtrip(im, 45)                                                 # сжатие потока
    im = overlay(im, idx, cam_name)
    im.save(dst, "JPEG", quality=88)


def main():
    m = json.load(open(sys.argv[1], encoding="utf-8"))
    raw, out = sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    for i, cam in enumerate(m.get("cameras", [])):
        src = None
        for ext in (".png", ".jpg"):
            p = os.path.join(raw, cam["name"] + ext)
            if os.path.exists(p):
                src = p
        if not src:
            print("нет кадра", cam["name"]); continue
        dst = os.path.join(out, cam["name"] + ".jpg")
        if cam.get("fx", True):
            process(src, dst, i, cam["name"])
        else:
            Image.open(src).convert("RGB").save(dst, "JPEG", quality=90)
        print("готово", dst, flush=True)


if __name__ == "__main__":
    main()
