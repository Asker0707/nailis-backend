"""Минутный рекламный ролик 1080×1920 под музыку.

    MUSIC=~/Загрузки/penguinmusic-gardens-stylish-chill-303261.mp3 python3 promo/build60.py

Нужны: ffmpeg; Playwright + Chromium (PLAYWRIGHT_MODULE, CHROMIUM_PATH) для слоя надписей;
promo/work/site.mp4 — запись сайта (promo/record_site.js + promo/preview_site.py).
Все склейки стоят на долях такта трека (BEAT), окна сцен уходят в ad60.html через timeline.json.
Результат: promo/out/nailis-ad-60s-9x16.mp4.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "promo" / "work"
OUT = ROOT / "promo" / "out" / "nailis-ad-60s-9x16.mp4"
MUSIC = os.path.expanduser(os.environ.get("MUSIC", "~/Загрузки/penguinmusic-gardens-stylish-chill-303261.mp3"))
MUSIC_FIRST_BEAT = 0.139  # первая доля в треке (анализ огибающей атак)
BEAT = 60 / 69.8          # ≈ 0,86 с — темп трека
FPS = 30

# ярче и теплее, чем исходники; к записи сайта и финалу не применяется
GRADE = "eq=brightness=0.04:contrast=1.06:saturation=1.22:gamma=1.04,colorbalance=rm=0.03:bm=-0.03"
FIT = f"scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps={FPS},setsar=1"

L = "static/videos/lenta"
H = "static/videos/hero"
R = "static/images/result_students"
# (имя, источник, начало в источнике, долей, переход В этот кадр, длительность перехода, сцена)
SEGMENTS = [
    ("s1", f"{R}/IMG_7222.MOV", 1.5, 6, None, 0, "hook"),
    ("r1", f"{H}/IMG_0062_hero.mp4", 0.4, 2, "zoomin", 0.40, "results"),
    ("r2", f"{H}/IMG_0110_hero.mp4", 0.4, 2, "slideleft", 0.30, "results"),
    ("r3", f"{R}/IMG_6178.MOV", 3.0, 2, "slideleft", 0.30, "results"),
    ("t1", f"{L}/otr_uchen2.mp4", 6.0, 4, "circleopen", 0.45, "teach"),
    ("t2", f"{L}/otr_uchen4.mp4", 0.2, 4, "smoothleft", 0.35, "teach"),
    ("o1", f"{L}/otr_uchen1.mp4", 50.0, 3, "hblur", 0.40, "olesya"),
    ("o2", f"{L}/otr_uchen6.mp4", 0.5, 2, "smoothup", 0.35, "olesya"),
    ("site", "promo/work/site_scene.mp4", 0.0, 14, "slideup", 0.45, "site"),
    ("c1", f"{R}/IMG_4168.MOV", 2.0, 6, "wipeleft", 0.40, "base"),
    ("c2", f"{H}/IMG_0889_hero.mp4", 0.0, 6, "smoothleft", 0.40, "adv"),
    ("b1", f"{L}/otr_uchen3.mp4", 0.5, 5, "radial", 0.45, "benefits"),
    ("rv", f"{L}/otr_uchen5.mp4", 10.0, 6, "dissolve", 0.45, "reviews"),
    ("cta", "color", 0.0, 8, "fade", 0.50, "cta"),
]
TOTAL = sum(s[3] for s in SEGMENTS) * BEAT

# экран телефона в сцене «сайт» — совпадает с phone_frame.html (--x/--y/--w/--h)
SCREEN = dict(x=220, y=300, w=640, h=1385)


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def duration(src: str) -> float:
    res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                         check=True, capture_output=True, text=True)
    return float(res.stdout)


def timeline() -> dict:
    starts, t = {}, 0.0
    for name, *_rest in SEGMENTS:
        starts[name] = t
        t += _rest[2] * BEAT
    scenes: dict[str, list[float]] = {}
    for name, _src, _ss, beats, _tr, _d, scene in SEGMENTS:
        a, b = starts[name], starts[name] + beats * BEAT
        scenes[name] = [a, b]
        lo, hi = scenes.get(scene, [a, b])
        scenes[scene] = [min(lo, a), max(hi, b)]
    return {"beat": BEAT, "total": TOTAL, "scenes": scenes}


def site_scene(length: float) -> None:
    """Светлый фон + запись сайта в экране телефона + корпус поверх."""
    s = SCREEN
    run(["ffmpeg", "-v", "error", "-y",
         "-loop", "1", "-i", str(WORK / "phone_bg" / "t0.png"),
         "-ss", "0.2", "-i", str(WORK / "site.mp4"),
         "-loop", "1", "-i", str(WORK / "phone_frame" / "t0.png"),
         "-filter_complex",
         f"[1:v]scale={s['w']}:{s['h']}:flags=lanczos,fps={FPS}[scr];"
         f"[0:v][scr]overlay={s['x']}:{s['y']}:shortest=1[a];[a][2:v]overlay=0:0,format=yuv420p",
         "-t", f"{length:.3f}", "-c:v", "libx264", "-crf", "14", "-preset", "fast", str(WORK / "site_scene.mp4")])


def main() -> None:
    tl = timeline()
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=1))

    # сцена «сайт» длиной под свои доли + перекрытие следующего перехода
    idx = [s[0] for s in SEGMENTS].index("site")
    site_scene(SEGMENTS[idx][3] * BEAT + SEGMENTS[idx + 1][5])

    # слой надписей
    run(["node", str(ROOT / "promo" / "render.js"), "--html", str(ROOT / "promo" / "ad60.html"),
         "--fps", str(FPS), "--duration", f"{TOTAL:.3f}", "--timeline", str(WORK / "timeline.json"),
         "--out", str(WORK / "frames60")])

    inputs, filters = [], []
    for i, (name, src, ss, beats, _tr, _d, scene) in enumerate(SEGMENTS):
        nxt = SEGMENTS[i + 1][5] if i + 1 < len(SEGMENTS) else 0
        length = beats * BEAT + nxt
        if src == "color":
            inputs += ["-f", "lavfi", "-t", f"{length:.3f}", "-i", f"color=c=0xf1e6d8:s=1080x1920:r={FPS}"]
            filters.append(f"[{i}:v]setsar=1,format=yuv420p[v{i}]")
            continue
        # короткий исходник обрывает цепочку переходов — дальше вместо видео пустой фон
        if ss + length > duration(src) + 0.01:
            raise SystemExit(f"{name}: {src} короче нужного ({ss} + {length:.2f} > {duration(src):.2f} с)")
        inputs += ["-ss", str(ss), "-t", f"{length:.3f}", "-i", src]
        if name == "site":
            filters.append(f"[{i}:v]fps={FPS},setsar=1,format=yuv420p[v{i}]")
        else:
            extra = ",gblur=sigma=14,eq=brightness=-0.02" if scene == "reviews" else ""
            filters.append(f"[{i}:v]{FIT},{GRADE}{extra},format=yuv420p[v{i}]")

    prev, t = "v0", 0.0
    for i in range(1, len(SEGMENTS)):
        t += SEGMENTS[i - 1][3] * BEAT
        _n, _s, _ss, _b, tr, d, _sc = SEGMENTS[i]
        filters.append(f"[{prev}][v{i}]xfade=transition={tr}:duration={d}:offset={t:.3f}[x{i}]")
        prev = f"x{i}"

    ov = len(SEGMENTS)
    inputs += ["-framerate", str(FPS), "-i", str(WORK / "frames60" / "%05d.png")]
    filters.append(f"[{prev}][{ov}:v]overlay=0:0:format=auto,trim=duration={TOTAL:.3f},"
                   f"fade=t=out:st={TOTAL - 0.3:.3f}:d=0.3,format=yuv420p[vout]")

    am = ov + 1
    inputs += ["-ss", str(MUSIC_FIRST_BEAT), "-t", f"{TOTAL:.3f}", "-i", MUSIC]
    filters.append(f"[{am}:a]afade=t=in:d=0.3,afade=t=out:st={TOTAL - 2.5:.3f}:d=2.5,"
                   "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vout]", "-map", "[aout]",
         "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{TOTAL:.3f}", str(OUT)])
    print(f"готово: {OUT} ({OUT.stat().st_size / 1048576:.1f} МБ, {TOTAL:.2f} с)")


if __name__ == "__main__":
    main()
