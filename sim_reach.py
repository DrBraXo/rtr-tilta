#!/usr/bin/env python3
"""
Check of TILTA-PATCH-11: the projectile flight range grows by exactly the same
factor by which the mod increases the tower's targeting radius.

The simulation repeats the vanilla flight loop one-to-one from the decompile:

    MissileBase.update():      decayRateTick++                  <- the patch slows it down k times
    <Family>Base.update():     velMod -= friction               <- the patch divides friction by k
                               if decayRateTick > BRAKE: velMod -= BRAKE_AMOUNT
                               if velocity + velMod <= 0: the projectile is dead
                               x += cos(angle) * (velocity + velMod)

What we claim and what we check:
  1. range(k) = k * range(1) for every projectile family - i.e. the trajectory
     is vanilla, stretched in space by exactly k times;
  2. the "range / radius" margin of every tower at every k equals vanilla's -
     so the mod does not create "aiming farther than shooting" situations that
     do not exist in vanilla;
  3. for comparison we print what it was BEFORE the patch: the radius was
     multiplied, the range was not. The ballista's margin in vanilla is only
     1.06, so a multiplier of 1.1 already took the target beyond the flight
     limit - that was the bug with shooting a building into empty space.

The vanilla values all this rests on (taken from the Core.jar decompile):
  MissileBallistaArrowBase  threshold 150 ticks, braking -1.0
  MissileArrowBase          threshold 100 ticks, braking -0.5
  MissileBulletBase         extends MissileArrowBase
  MissileSprayBulletBase    threshold 50 ticks,  braking -0.5
  MissileStoneBallBase      no sharp braking, only friction
"""
import math
import sys

TILE = 16.0
TOL_REACH = 0.02   # tolerance for "reach grew exactly k times"
# The margin is checked one-sided: it may grow by any amount, but may drop
# only by rounding. The radius is a whole number of tiles computed via
# Tilta.scaleUp (round to nearest), so for a tower with radius 10 the rounding
# step is already 5-10%: scaleUp(10, 1.06) = 11, i.e. the radius grew by
# 10% and the reach by 6%. Tick quantization adds up to 2% more at large k.
TOL_MARGIN = 0.06

FAMILIES = {
    "ballista_arrow": dict(v=(6.0, 6.5, 7.0), f=(0.02, 0.02, 0.02), brake=150, brake_amount=1.0, decay=5000),
    "arrow":          dict(v=(6.0, 6.5, 7.0), f=(0.02, 0.02, 0.02), brake=100, brake_amount=0.5, decay=5000),
    "bullet":         dict(v=(4.0, 5.0, 6.0), f=(0.01, 0.01, 0.01), brake=100, brake_amount=0.5, decay=5000),
    "spray_bullet":   dict(v=(3.0, 4.0, 5.0), f=(0.03, 0.02, 0.01), brake=50,  brake_amount=0.5, decay=5000),
    "stone_ball":     dict(v=(1.5, 2.0, 2.5), f=(0.01, 0.01, 0.01), brake=None, brake_amount=0.0, decay=5000),
    # villager bow: the patch does not reach it (damageCause == COMBAT), kept for comparison
    "item_bow_arrow": dict(v=(6.0, 6.5, 7.0), f=(0.02, 0.02, 0.02), brake=50,  brake_amount=0.5, decay=5000),
}

# Vanilla targeting radii from the TowerHeadFlags subclasses, in tiles.
TOWERS = [
    ("Ballista makeshift",   "ballista_arrow", 32),
    ("Ballista base",        "ballista_arrow", 36),
    ("Ballista established", "ballista_arrow", 40),
    ("Bow makeshift",        "arrow", 16),
    ("Bow base",             "arrow", 18),
    ("Bow established",      "arrow", 20),
    ("Bullet tower",         "bullet", 10),
    ("Spray tower",          "spray_bullet", 10),
    ("Sling tower",          "stone_ball", 12),
]

FACTORS = [1.0, 1.06, 1.3, 1.6, 2.0, 3.0, 5.0]
ROLLS = ("мин", "сред", "макс")


def reach_px(fam, roll, tick_scale):
    """Projectile path in pixels. tick_scale == 1.0 is vanilla, k > 1 is with the patch."""
    p = FAMILIES[fam]
    velocity = p["v"][roll]
    friction = p["f"][roll] / tick_scale
    brake, brake_amount, decay = p["brake"], p["brake_amount"], p["decay"]

    vel_mod = 0.0
    acc = 0.0
    dist = 0.0
    guard = 0
    while True:
        guard += 1
        if guard > 2_000_000:
            raise AssertionError(fam + ": снаряд не умирает")
        acc += 1.0 / tick_scale
        tick = int(acc)
        if tick > decay:
            break
        vel_mod -= friction
        if brake is not None and tick > brake:
            vel_mod -= brake_amount
        if velocity + vel_mod <= 0.0:
            break
        dist += velocity + vel_mod
    return dist


def scale_up(base, mult):
    """Copy of Tilta.scaleUp: rounding to nearest, not below 1."""
    return max(1, int(math.floor(base * mult + 0.5)))


def main():
    fails = []

    print("== дальность полёта растёт ровно в k раз (бросок скорости: средний)")
    print("семейство             k   дальность  k*ваниль   откл.")
    for fam in ("ballista_arrow", "arrow", "bullet", "spray_bullet", "stone_ball"):
        base = reach_px(fam, 1, 1.0) / TILE
        for k in FACTORS:
            got = reach_px(fam, 1, k) / TILE
            want = base * k
            dev = abs(got - want) / want
            if dev > TOL_REACH:
                fails.append("%s k=%.2f: дальность %.1f, ожидали %.1f" % (fam, k, got, want))
            print("%-18s %5.2f %10.1f %9.1f %7.2f%%%s"
                  % (fam, k, got, want, dev * 100, "" if dev <= TOL_REACH else "  <-- ОТКЛОНЕНИЕ"))

    print()
    print("== запас 'дальность / радиус' не меняется ни на одном множителе")
    print("   (было = радиус множится, дальность ванильная; стало = патч)")
    print("башня                    k  радиус   было   стало   ваниль")
    for name, fam, dist in TOWERS:
        vanilla_margin = [reach_px(fam, r, 1.0) / TILE / dist for r in range(3)]
        for k in FACTORS:
            rng = scale_up(dist, k)
            for r in range(3):
                before = reach_px(fam, r, 1.0) / TILE / rng
                after = reach_px(fam, r, k) / TILE / rng
                dev = (vanilla_margin[r] - after) / vanilla_margin[r]
                if dev > TOL_MARGIN:
                    fails.append("%s k=%.2f бросок %s: запас %.2f, ванильный %.2f"
                                 % (name, k, ROLLS[r], after, vanilla_margin[r]))
            # print the average roll, which is also the typical one
            print("%-20s %5.2f %7d %6.2f %7.2f %8.2f%s"
                  % (name, k, rng,
                     reach_px(fam, 1, 1.0) / TILE / rng,
                     reach_px(fam, 1, k) / TILE / rng,
                     vanilla_margin[1],
                     "" if k == 1.0 or reach_px(fam, 1, 1.0) / TILE / rng >= 1.0
                     else "  <-- так было: снаряд не долетал"))

    print()
    print("== ванильный запас по броскам скорости (что мы обязаны сохранить)")
    print("башня                 мин   сред   макс")
    for name, fam, dist in TOWERS:
        m = [reach_px(fam, r, 1.0) / TILE / dist for r in range(3)]
        print("%-20s %5.2f %6.2f %6.2f%s"
              % (name, m[0], m[1], m[2], "   (в ванили не всегда долетает)" if m[0] < 1.0 else ""))

    bow = reach_px("item_bow_arrow", 1, 1.0) / TILE
    print("\nлук жителя (патч до него не доходит, damageCause == COMBAT): %.1f тайла" % bow)

    if fails:
        print("\nПАДЕНИЯ:")
        for f in fails:
            print("  - " + f)
        return 1
    print("\nвсе проверки дальности пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
