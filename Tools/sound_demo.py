"""Собирает звуковую сцену-демо из Audio/ в Audio/demo_scene.mp3 (ffmpeg)."""
import os
import random
import subprocess

A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Audio")
OUT = os.path.join(A, "demo_scene.mp3")
rnd = random.Random(4)
INDOOR = "aecho=0.8:0.55:45|95|180|320|520:0.5|0.36|0.24|0.14|0.07"


def f(ev, k=None):
    d = os.path.join(A, ev)
    files = sorted(x for x in os.listdir(d) if x.endswith(".wav"))
    return os.path.join(d, files[(k if k is not None else rnd.randrange(len(files))) % len(files)])


ev = []  # (время, файл, громкость, эффект)
def at(t, e, vol=1.0, fx="", k=None):
    ev.append((t, f(e, k), vol, fx))

# 0–10 с: снаружи, ночь. Ветер, город, собаки, рация
at(0.0, "amb_wind", 0.4); at(0.0, "amb_city", 0.25)
at(1.0, "radio_squelch", 0.8, k=0); at(1.4, "radio_static", 0.25)
at(4.5, "amb_dog", 0.45)
t = 2.5
for i in range(10):  # подход по гравию, снаряжение позвякивает
    at(t, "foot_gravel", 0.32); t += 0.55
    if i % 3 == 0: at(t - 0.2, "gear_rattle", 0.15)
at(8.0, "radio_squelch", 0.7, k=2)
# 9–12 с: выбивают дверь, заходим внутрь
at(9.2, "door_kick", 1.0, INDOOR, k=0)
at(9.4, "amb_warehouse", 0.6); at(9.4, "amb_buzz", 0.25)
t = 10.2
for i in range(8):  # шаги по бетону внутри (с эхом зала)
    at(t, "foot_concrete", 0.3, "aecho=0.6:0.4:60|140:0.25|0.12"); t += 0.5
at(12.0, "foot_debris", 0.35, k=0)
at(13.0, "bag_tear", 0.8, k=0); at(13.1, "can_hit", 0.6); at(13.3, "can_hit", 0.5); at(13.5, "bag_rustle", 0.5)
# 15–24 с: перестрелка в зале
t = 15.0
for i in range(3):  # наш M4
    at(t, "shot_rifle", 1.0, INDOOR); at(t + 0.5 + rnd.random() * 0.3, "casing", 0.5); t += 0.32
t = 16.6
for i in range(4):  # ответ из АК
    at(t, "shot_ak", 0.85, INDOOR); at(t + 0.05, rnd.choice(["impact_concrete", "impact_metal"]), 0.7, INDOOR); t += 0.13 + rnd.random() * 0.06
at(17.3, "ricochet", 0.6, INDOOR)
at(18.4, "shot_shotgun", 1.0, INDOOR, k=0); at(18.9, "shotgun_pump", 0.8, k=0)
at(19.0, "impact_body", 0.8); at(19.4, "body_fall", 0.9, INDOOR, k=0)
at(20.2, "metal_hit", 0.7, INDOOR); at(20.5, "barrel_hit", 0.7, INDOOR)
at(21.0, "shot_pistol", 0.9, INDOOR); at(21.1, "glass_break", 0.7, INDOOR, k=0)
at(22.0, "shot_rifle", 1.0, INDOOR); at(22.25, "shot_rifle", 1.0, INDOOR)
at(22.7, "casing", 0.5); at(22.9, "casing", 0.45)
at(23.5, "dry_fire", 0.9, k=0); at(24.0, "reload_mag", 0.9, k=2)
# 26–32 с: тишина, рация, сирены вдали
at(26.0, "breath_run", 0.5); at(27.0, "radio_squelch", 0.8, k=1); at(27.4, "radio_static", 0.25)
at(28.0, "amb_siren", 0.35)

dur = 34.0
inputs, filters = [], []
for i, (t, path, vol, fx) in enumerate(ev):
    inputs += ["-i", path]
    chain = "[%d:a]aresample=48000,aformat=channel_layouts=stereo" % i
    if fx:
        chain += "," + fx
    chain += ",volume=%.2f,adelay=%d|%d,apad,atrim=0:%.1f[a%d]" % (vol, int(t * 1000), int(t * 1000), dur, i)
    filters.append(chain)
mix = "".join("[a%d]" % i for i in range(len(ev))) + "amix=inputs=%d:normalize=0,alimiter=limit=0.9,afade=t=out:st=%.1f:d=2[out]" % (len(ev), dur - 2)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y"] + inputs + ["-filter_complex", ";".join(filters + [mix]),
               "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k", OUT], check=True)
print("готово", OUT, os.path.getsize(OUT) // 1024, "КБ")
