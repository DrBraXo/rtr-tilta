#!/usr/bin/env python3
"""
What difficulty.monsterPressure=1.05 means physically.

The request was to take away "about five percent of easiness, but not abruptly".
Five percent is easy to announce and impossible to feel, so this computes the
ABSOLUTE addition: how many extra monsters per night it gives on different days.
With this table it is clear which way to turn next, instead of guessing.

The formula repeats SpawnModule.updateDailySpawns:
  rate  = baseSpawnRate * (1 + corruptionThreatenedPercentBoost/100)
  rate *= dayModifier, where dayModifier for each passed day adds
          0.15 + (randomFloat() - randomFloat())/12
  per day: NIGHT = rate, DUSK = rate/3, MIDDAY = rate/2 only during an eclipse
  first day of corruption: rate is divided by 2
  full moon: no night spawns at all

baseSpawnRate in survival mode is 25. The mod's multiplier sits on rate, so it is
exactly proportional and depends neither on the day nor on corruption.
"""
import random

BASE = 25          # survival
PRESSURE = 1.05    # difficulty.monsterPressure


def day_modifier(day, rng):
    m = 1.0
    for _ in range(1, day):
        m += 0.15 + (rng.random() - rng.random()) / 12.0
    return m


def night_total(day, boost, pressure, rng):
    """Monsters per day: night plus dusk. An ordinary day, no eclipse."""
    rate = BASE + BASE * (boost / 100.0)
    rate *= day_modifier(day, rng)
    rate *= pressure
    return rate + rate / 3.0


def average(day, boost, pressure, runs=4000, seed=7):
    rng = random.Random(seed)
    return sum(night_total(day, boost, pressure, rng) for _ in range(runs)) / runs


def main():
    fails = []
    print("== монстров за сутки (ночь + сумерки), boost порчи = 0")
    print("  день   ванилла   x1.05   разница")
    for day in (5, 10, 20, 30, 50):
        a = average(day, 0, 1.0)
        b = average(day, 0, PRESSURE)
        print("  %4d %9.1f %7.1f %9.1f" % (day, a, b, b - a))
        if abs((b / a - 1.0) - 0.05) > 0.002:
            fails.append("день %d: множитель дал %.3f вместо 1.05" % (day, b / a))

    print()
    print("== то же на 30-й день при разном boost-е порчи")
    print("  boost  ванилла   x1.05   разница")
    for boost in (0, 100, 300, 1000):
        a = average(30, boost, 1.0)
        b = average(30, boost, PRESSURE)
        print("  %5d %8.1f %7.1f %9.1f" % (boost, a, b, b - a))
        if abs((b / a - 1.0) - 0.05) > 0.002:
            fails.append("boost %d: множитель дал %.3f вместо 1.05" % (boost, b / a))

    print()
    print("== почему множитель стоит ПОСЛЕ boost-а, а не на бюджете порчи")
    # B = (delta/2000)^2 - 1: a five percent increase in delta gives ~10% more B
    for delta in (4000, 8000, 20000):
        b0 = (delta / 2000.0) ** 2 - 1.0
        b5 = ((delta * 1.05) / 2000.0) ** 2 - 1.0
        print("  delta %6d: boost %8.1f -> %8.1f  (+%.1f%%)"
              % (delta, b0, b5, (b5 / b0 - 1.0) * 100.0))
        if b5 / b0 - 1.0 < 0.09:
            fails.append("квадратичность boost-а не подтвердилась на delta=%d" % delta)

    print()
    if fails:
        for f in fails:
            print("FAIL " + f)
        raise SystemExit(1)
    print("все проверки давления пройдены")


if __name__ == "__main__":
    main()
