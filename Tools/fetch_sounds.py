"""Скачивает звуки CC0 с Freesound (HQ-превью) и готовит их для Unreal.
python3 Tools/fetch_sounds.py            — скачать недостающее
Результат: Audio/<событие>/<событие>_NN.wav (моно 48 кГц, обрезана тишина, нормализована громкость)
           Audio/sources.json — откуда каждый звук.
Нужен ffmpeg.
"""
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Audio")
RAW = os.path.join(ROOT, "_raw")
UA = {"User-Agent": "Mozilla/5.0 (operation-game sound fetch)"}

# событие: (запросы, мин. длит., макс. длит., сколько, тип, обязательные слова [группы: в каждой хотя бы одно])
# тип: sfx — один звук; split — длинная запись, режем на отдельные звуки; loop/amb — фон
EXCLUDE = ["sci", "blaster", "laser", "game", "cartoon", "8bit", "8-bit", "toy", "ouch", "grunt", "voice",
           "scream", "music", "xylophone", "synth", "punch", "female", "woman", "vocal", "fantasy", "magic",
           "spell", "robot", "alien", "zombie", "comic", "funny", "ui ", "beep beep", "arrive", "talk", "dialog",
           "silenc", "suppress", "announcer", "elvis", "baby", "oven", "moan", "harp", "blues", "melee", "airsoft", "nerf", "cap gun", "reverse"]
EVENTS = {
    "shot_rifle":   (["ar15 gunshot", "m4 rifle gunshot", "rifle gunshot outdoor", "m16 shot"], 0.25, 4.0, 4, "sfx",
                     [["rifle", "ar15", "ar-15", "m4", "m16", "carbine", "223", "5.56"]], ["pistol", "handgun", "shotgun", "loop", "auto"]),
    "shot_ak":      (["ak47 gunshot", "ak-47 single shot", "ak74 shot", "kalashnikov"], 0.25, 4.0, 4, "sfx",
                     [["ak", "kalash", "7.62"]], ["loop", "burst"]),
    "shot_shotgun": (["shotgun gunshot", "shotgun blast", "12 gauge shotgun"], 0.3, 4.0, 3, "sfx",
                     [["shotgun", "gauge"]], ["pump", "rack", "reload"]),
    "shotgun_pump": (["shotgun pump", "shotgun rack", "pump action", "shotgun reload pump", "shotgun cock"], 0.2, 2.5, 2, "sfx", [["pump", "rack", "cock"]], ["fire", " shot"]),
    "shot_pistol":  (["pistol gunshot", "9mm gunshot", "handgun gunshot", "glock shot"], 0.2, 3.0, 4, "sfx",
                     [["pistol", "handgun", "9mm", "glock", "beretta", ".45", "colt"]], ["dry", "reload", "rifle", "sniper"]),
    "shot_smg":     (["mp5 gunshot", "submachine gun shot", "uzi gunshot", "smg gunshot", "mp5 fire"], 0.15, 3.0, 3, "sfx",
                     [["mp5", "submachine", "uzi", "smg", "sub machine"]], ["reload", "loop", "magazine", " out", "thompson"]),
    "shot_sniper":  (["sniper rifle gunshot", "bolt action rifle shot", "308 rifle shot"], 0.4, 5.0, 2, "sfx",
                     [["sniper", "bolt", "308", "rifle"]], ["reload", "airsoft"]),
    "dry_fire":     (["gun dry fire", "dry fire click gun"], 0.05, 1.0, 2, "sfx", [["dry"]], []),
    "reload_mag":   (["rifle magazine reload", "magazine insert", "gun reload rifle"], 0.4, 4.0, 3, "sfx",
                     [["reload", "magazine", "mag "]], ["shotgun", "uzi"]),
    "casing":       (["bullet casings falling concrete", "shell casings drop", "brass casings floor"], 0.3, 15.0, 6, "split",
                     [["casing", "shell", "brass", "cartridge"]], ["sea", "beach", "snail", "egg", "shotgun"]),
    # попадания
    "impact_concrete": (["bullet impact concrete", "bullet hits wall", "bullet impact stone", "concrete impact", "bullet impacts"], 0.05, 12.0, 4, "split",
                        [["impact", "hit"], ["concrete", "wall", "stone", "brick", "plaster", "bullet"]], ["metal", "wood", "flesh", "body"]),
    "impact_metal":    (["bullet impact metal", "bullet hitting metal", "bullet ping metal"], 0.05, 12.0, 4, "split",
                        [["bullet", "impact", "ping"], ["metal", "steel", "iron"]], ["knife", "flyby"]),
    "impact_wood":     (["bullet impact wood", "bullet hitting wood", "wood impact hit", "wood hit"], 0.05, 12.0, 3, "split",
                        [["bullet", "impact", "hit"], ["wood"]], ["rock", "door", "knock"]),
    "impact_body":     (["bullet impact flesh", "body hit gore", "meat impact"], 0.05, 6.0, 3, "split",
                        [["flesh", "body", "meat", "gore"]], ["fall", "headshot"]),
    "ricochet":        (["bullet ricochet", "ricochet whizz"], 0.2, 3.0, 3, "sfx", [["ricochet"]], ["gun shot"]),
    # шаги
    "foot_concrete": (["footsteps concrete boots", "boots walking concrete", "footsteps hard floor"], 1.0, 30.0, 8, "split",
                      [["foot", "step", "walk"], ["concrete", "cement", "hard", "stone", "asphalt"]], ["run", "high heel", "heels"]),
    "foot_gravel":   (["footsteps gravel", "walking on gravel"], 1.0, 30.0, 6, "split",
                      [["foot", "step", "walk"], ["gravel"]], ["run"]),
    "foot_metal":    (["footsteps metal", "walking metal grate", "footsteps metal stairs"], 1.0, 30.0, 6, "split",
                      [["foot", "step", "walk"], ["metal", "grate", "steel", "iron"]], []),
    "foot_debris":   (["footsteps broken glass", "walking on debris", "footsteps rubble"], 1.0, 30.0, 4, "split",
                      [["foot", "step", "walk", "crunch"], ["glass", "debris", "rubble"]], []),
    # предметы и физика
    "bag_tear":      (["plastic bag tear", "plastic bag rip", "trash bag rip", "plastic tearing", "bin bag"], 0.2, 3.0, 3, "sfx",
                      [["tear", "rip"], ["plastic", "bag"]], ["bone", "paper"]),
    "bag_rustle":    (["plastic bag rustle", "trash bag rustle", "plastic bag crinkle", "plastic bag"], 0.3, 5.0, 2, "sfx", [["rustle", "crinkle", "bag"], ["plastic", "bag"]], []),
    "can_hit":       (["tin can drop", "aluminum can drop", "can kicked"], 0.1, 8.0, 4, "split", [["can"]], ["scan", "cane"]),
    "bottle_hit":    (["plastic bottle drop", "plastic bottle hit floor"], 0.1, 6.0, 2, "split", [["plastic"], ["bottle", "container", "jug"]], []),
    "cardboard_hit": (["cardboard box drop", "cardboard box fall"], 0.1, 6.0, 2, "split", [["cardboard", "box"]], ["shatter"]),
    "barrel_hit":    (["metal barrel hit", "oil drum hit", "steel drum impact"], 0.2, 6.0, 2, "split", [["barrel", "drum"]], ["kick drum", "snare"]),
    "tire_hit":      (["tire drop", "rubber tire bounce", "tyre impact", "tire impact", "rubber impact", "tire thud"], 0.1, 6.0, 2, "split", [["tire", "tyre", "rubber"]], []),
    "wood_hit":      (["wooden crate drop", "wooden box impact", "wood plank drop"], 0.1, 6.0, 2, "split", [["wood"]], ["destroy"]),
    "metal_hit":     (["metal object drop", "metal clank", "metal impact"], 0.1, 6.0, 3, "split", [["metal", "steel", "iron"]], []),
    "glass_break":   (["glass break", "window glass shatter"], 0.3, 4.0, 2, "sfx", [["glass", "window"]], []),
    "body_fall":     (["body fall", "body falling floor", "body drop", "bodyfall"], 0.2, 3.0, 2, "sfx", [["body"]], []),
    "door_kick":     (["door kick", "door bash break", "door kicked open", "door breach"], 0.2, 3.0, 2, "sfx", [["door"]], []),
    # снаряжение и рация
    "gear_rattle":   (["tactical gear rattle", "backpack rattle walking", "military equipment movement"], 0.3, 10.0, 2, "split",
                      [["gear", "equipment", "rattle", "backpack", "webbing", "jingle"]], []),
    "breath_run":    (["man heavy breathing", "male breathing exhausted", "out of breath male"], 2.0, 30.0, 1, "loop",
                      [["breath"]], []),
    "radio_squelch": (["radio squelch", "walkie talkie squelch", "radio transmission end"], 0.1, 2.0, 3, "sfx",
                      [["radio", "walkie", "squelch"]], []),
    "radio_static":  (["radio static", "walkie talkie static noise", "radio noise", "static noise"], 2.0, 60.0, 1, "loop", [["static", "noise"]], []),
    # атмосфера
    "amb_warehouse": (["empty warehouse room tone", "industrial building ambience night", "empty factory ambience"], 20.0, 400.0, 1, "amb",
                      [["warehouse", "factory", "industrial", "room tone", "empty"]], ["people", "crowd", "machine", "forklift", "car"]),
    "amb_wind":      (["wind night ambience", "wind howling building"], 20.0, 400.0, 1, "amb", [["wind"]], ["chime", "rain"]),
    "amb_city":      (["distant city night", "city ambience night distant"], 20.0, 400.0, 1, "amb", [["night"]], ["crowd", "party"]),
    "amb_buzz":      (["fluorescent light buzz", "fluorescent tube hum"], 3.0, 60.0, 1, "loop", [["fluorescent", "hum", "buzz"]], []),
    "amb_dog":       (["dog barking distant night", "distant dog bark"], 1.0, 20.0, 2, "sfx", [["dog"]], []),
    "amb_siren":     (["distant police siren", "siren far away"], 5.0, 60.0, 1, "sfx", [["siren"]], ["ambulance horn"]),
}


def title_ok(title, req, excl):
    t = " " + title.lower() + " "
    if any(x in t for x in EXCLUDE + excl):
        return False
    return all(any(w in t for w in group) for group in req)


def split_hits(src, dst_tpl, start_n, need):
    """Режет запись на отдельные удары по паузам. Возвращает число нарезанных кусков."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", "silencedetect=noise=-38dB:d=0.06", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    segs = []
    if ends and (not starts or ends[0] > 0.02) and ends[0] > 0.05:
        segs.append((0.0, ends[0]))
    for st in starts:
        en = next((e for e in ends if e > st), None)
        if en is None:
            en = st + 1.0
        if 0.06 <= en - st <= 1.6:
            segs.append((st, en))
    made = 0
    for st, en in segs:
        if made >= need:
            break
        dst = dst_tpl % (start_n + made + 1)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "%.3f" % max(0, st - 0.01), "-t", "%.3f" % (en - st + 0.12),
                        "-i", src, "-af", "afade=t=out:st=%.3f:d=0.08,loudnorm=I=-14:TP=-1:LRA=20" % (en - st + 0.03),
                        "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", dst], check=True)
        made += 1
    return made


def fetch(url, tries=3):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        except Exception as e:
            print("  повтор", i + 1, e, flush=True)
            time.sleep(3 * (i + 1))
    return None


def search(q):
    url = ("https://freesound.org/search/?q=" + urllib.parse.quote_plus(q) +
           "&f=license%3A%22Creative+Commons+0%22")
    page = fetch(url)
    if not page:
        return []
    text = page.decode("utf-8", "ignore")
    out = []
    for block in text.split('data-sound-id="')[1:]:
        sid = block.split('"', 1)[0]
        dur = re.search(r'data-duration="([\d.]+)"', block)
        mp3 = re.search(r'data-mp3="([^"]+)"', block)
        title = re.search(r'href="/people/([^/]+)/sounds/%s/"[^>]*title="([^"]*)"' % sid, block)
        if not (dur and mp3 and title):
            continue
        out.append({"id": int(sid), "duration": float(dur.group(1)),
                    "mp3": mp3.group(1).replace("-lq.mp3", "-hq.mp3"),
                    "author": html.unescape(title.group(1)), "title": html.unescape(title.group(2)),
                    "page": "https://freesound.org/people/%s/sounds/%s/" % (title.group(1), sid)})
    return out


def process(src, dst, kind):
    """В WAV 48 кГц: обрезать тишину по краям, выровнять громкость. Атмосферу — до 60 с."""
    if kind == "amb":
        af = "atrim=0:60,afade=t=in:d=1,afade=t=out:st=58:d=2,loudnorm=I=-24:TP=-2"
        ch = "2"
    elif kind == "loop":
        af = "atrim=0:30,loudnorm=I=-22:TP=-2"
        ch = "1"
    else:
        af = ("silenceremove=start_periods=1:start_threshold=-50dB,"
              "areverse,silenceremove=start_periods=1:start_threshold=-55dB,areverse,"
              "loudnorm=I=-14:TP=-1:LRA=20")
        ch = "1"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-af", af, "-ac", ch, "-ar", "48000",
                    "-c:a", "pcm_s16le", dst], check=True)


def main():
    os.makedirs(RAW, exist_ok=True)
    src_path = os.path.join(ROOT, "sources.json")
    sources = json.load(open(src_path, encoding="utf-8")) if os.path.exists(src_path) else {}
    only = sys.argv[1:]
    for ev, (queries, dmin, dmax, count, kind, req, excl) in EVENTS.items():
        if only and ev not in only:
            continue
        d = os.path.join(ROOT, ev)
        have = len([f for f in os.listdir(d) if f.endswith(".wav")]) if os.path.isdir(d) else 0
        if have >= count:
            continue
        os.makedirs(d, exist_ok=True)
        picked, used = [], {s["id"] for s in sources.get(ev, [])}
        for q in queries:
            for r in search(q):
                if dmin <= r["duration"] <= dmax and r["id"] not in used and title_ok(r["title"], req, excl):
                    picked.append(r); used.add(r["id"])
            time.sleep(1.5)
            if len(picked) >= count * 2:
                break
        n = have
        for r in picked:
            if n >= count:
                break
            raw = os.path.join(RAW, "%d.mp3" % r["id"])
            data = fetch(r["mp3"])
            if not data or len(data) < 2000:
                continue
            open(raw, "wb").write(data)
            tpl = os.path.join(d, ev + "_%02d.wav")
            try:
                if kind == "split":
                    # с одной записи берём не больше половины нужного — чтобы звуки были разными
                    made = split_hits(raw, tpl, n, max(1, min(count - n, (count + 1) // 2)))
                    if not made:
                        continue
                    r["files"] = [os.path.relpath(tpl % (n + k + 1), ROOT) for k in range(made)]
                    n += made
                else:
                    process(raw, tpl % (n + 1), kind)
                    r["files"] = [os.path.relpath(tpl % (n + 1), ROOT)]
                    n += 1
            except subprocess.CalledProcessError:
                continue
            sources.setdefault(ev, []).append(r)
        print("%-16s %d/%d  %s" % (ev, n, count, " | ".join("%s (%.1fс)" % (x["title"][:30], x["duration"])
                                                          for x in sources.get(ev, []))), flush=True)
        json.dump(sources, open(src_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
