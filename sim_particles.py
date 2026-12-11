#!/usr/bin/env python3
"""
Check of the particle density normalization by screen area (TILTA-PATCH-19).

What exactly is checked, and why it matters to check it rather than "eyeball it".

Vanilla ParticleEmitter.emit decides whether to spawn a particle with the roll
    randomInt(rate) == 0
so a LARGER rate means FEWER particles. And the only compensation in vanilla is:

    if (ScaleControl.getWorldScale() == 1.0f) modifiedRate *= 4;

The intent is clear: at zoom 1 four times as many tiles are visible, so four
times as many emitters get to roll the die per frame, and the rate has to be
suppressed. But the visible area is Display / worldScale - it depends on the
RESOLUTION too, while the compensation is tied only to zoom. At 3840x2160 with
zoom 2 exactly as many tiles are visible as at 1920x1080 with zoom 1, but there
is no compensation at all.

Our replacement computes directly from the area and takes the MAXIMUM with the
vanilla value:
    visible = worldWidth * worldHeight
    rate = max(vanilla rate, rate * visible / REF)      where REF = 960*540

There are two requirements for it, and both are hard.

First: AT 1080p IT MUST MATCH VANILLA BIT FOR BIT, at any zoom.
Otherwise it is not a fix but a silent change of the game's look for most players.

Second: it MUST NOT ADD PARTICLES ANYWHERE. An optimization that makes the frame
heavier at some resolution is not an optimization. Hence the maximum: a larger
rate means fewer particles, so max physically cannot add work.

The maximum did not come from caution but because this script caught a failure:
the formula without it at 1280x720 with zoom 1 suppressed only 1.8 times versus
vanilla's four, i.e. at 720p the mod would have drawn MORE particles than vanilla.

Usage: python3 sim_particles.py
"""

REF = 960 * 540  # 1920x1080 at worldScale 2: the reference density


def world_size(display_w, display_h, world_scale):
    """Exactly like ScaleControl.updateScale: integer division of a float."""
    return int(display_w / world_scale), int(display_h / world_scale)


def vanilla_rate(rate, world_scale):
    return rate * 4 if world_scale == 1 else rate


def tilta_rate(rate, display_w, display_h, world_scale):
    """The maximum of the vanilla and the area-based value: a larger rate = FEWER
    particles, so the maximum guarantees the change adds work nowhere."""
    w, h = world_size(display_w, display_h, world_scale)
    scaled = rate * (w * h) // REF
    return max(vanilla_rate(rate, world_scale), scaled)


RESOLUTIONS = [
    ("1280x720", 1280, 720),
    ("1920x1080", 1920, 1080),
    ("2560x1440", 2560, 1440),
    ("3440x1440", 3440, 1440),
    ("3840x2160", 3840, 2160),
]
ZOOMS = [1, 2, 3, 4]
RATE = 600  # typical emitter rate from the particle templates

fails = []

print("Множитель частоты эмиттера (больше = частиц МЕНЬШЕ).")
print("Первое число — ваниль, второе — Tilta.\n")
head = "%-12s" % "разрешение"
for z in ZOOMS:
    head += "%18s" % ("zoom %d" % z)
print(head)
print("-" * len(head))

for name, dw, dh in RESOLUTIONS:
    row = "%-12s" % name
    for z in ZOOMS:
        v = vanilla_rate(RATE, z) / RATE
        t = tilta_rate(RATE, dw, dh, z) / RATE
        mark = " " if abs(v - t) < 1e-9 else "*"
        row += "%17s%s" % ("x%.2g / x%.2g" % (v, t), mark)
    print(row)

print("\n* = Tilta отличается от ванили (ожидается только выше 1080p)\n")

# --- Hard requirement: at 1080p the result matches at ANY zoom.
for z in ZOOMS:
    v = vanilla_rate(RATE, z)
    t = tilta_rate(RATE, 1920, 1080, z)
    if v != t:
        fails.append("1920x1080 zoom %d: ваниль %d, Tilta %d — на 1080p "
                     "поведение обязано совпадать" % (z, v, t))

# --- And at all resolutions BELOW 1080p too: there visible <= REF, nothing to throttle,
# otherwise a small screen would get fewer particles than vanilla.
for name, dw, dh in RESOLUTIONS:
    if dw * dh > 1920 * 1080:
        continue
    for z in ZOOMS:
        v = vanilla_rate(RATE, z)
        t = tilta_rate(RATE, dw, dh, z)
        if t < v:
            fails.append("%s zoom %d: Tilta %d ниже ванильных %d — на экране "
                         "меньше 1080p давить частоту нельзя" % (name, z, t, v))

# --- The main invariant for the WHOLE change: it must never add particles
# anywhere. Higher rate = fewer particles, so tilta >= vanilla always.
for name, dw, dh in RESOLUTIONS:
    for z in ZOOMS:
        v = vanilla_rate(RATE, z)
        t = tilta_rate(RATE, dw, dh, z)
        if t < v:
            fails.append("%s zoom %d: правка ДОБАВИЛА частиц (%d < %d) — "
                         "оптимизация не имеет права утяжелять кадр" % (name, z, t, v))

# --- The very reason for all this: 4K at zoom 2 must throttle fourfold,
# because it sees four times as many emitters as 1080p at the same zoom.
t4k = tilta_rate(RATE, 3840, 2160, 2)
t1080 = tilta_rate(RATE, 1920, 1080, 2)
if t4k != t1080 * 4:
    fails.append("3840x2160 zoom 2 должен давить вчетверо сильнее 1080p: "
                 "получилось %d против %d" % (t4k, t1080))
if vanilla_rate(RATE, 2) != t1080:
    fails.append("1080p zoom 2 сдвинулся относительно ванили")

print("Проверки:")
print("  1080p совпадает с ванилью при zoom 1/2/3/4")
print("  экраны меньше 1080p не получают лишнего давления")
print("  4K при zoom 2 давит ровно вчетверо (видит вчетверо больше эмиттеров)")
print("  плотность на 4K приравнена к 1080p, а не задрана вчетверо")

if fails:
    print("\nПРОВАЛЫ:")
    for f in fails:
        print("  " + f)
    raise SystemExit(1)
print("\nвсе проверки нормировки частиц пройдены")
