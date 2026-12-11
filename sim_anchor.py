#!/usr/bin/env python3
"""
Soul Anchor simulation: throughput and economy with N gates.

Why a separate script: the numbers in the panel and the soul price cannot be set
"by eye". The player has already caught me on arithmetic twice - first on the
instability cap, which was checked before feeding, then on the quiet mode, where
a quarter-bar reserve ate the whole window. Both times the right answer was in
the vanilla formulas, not in gut feeling. Here those formulas are run through an
honest step-by-step model, and its result is compared with the analytics the
tower prints to the panel.

The model repeats the vanilla code tick for tick:
  ObjectBase.instability()          - decays exactly 1 per tick, never below zero
  ObjectBase.sacrificeToCullisGate  - instability level*(251+rand(250)), at most
                                      2000; essence (level*50+exp)/25*4
  TowerSoulAnchor.update            - a cycle once per period, the cap is checked ahead
"""
import random

TICKS_PER_MINUTE = 3600
GATE_MAX = 8000
STORM = 0.5           # ObjectBase.instability(): lightning at >= 50% of the gauge
EXP_MULT = 50         # experienceMultiplier is the same for all monsters


def sacrifice_instability(level, rng):
    return min(2000, level * (251 + rng.randrange(250)))


def sacrifice_essence(level, exp):
    return (level * EXP_MULT + exp) // 25 * 4


def worst_cost(level):
    """What the tower reserves: the worst roll, with the same cap of 2000."""
    return min(2000, level * 501)


def simulate(gates, level, exp, limit, period, price, tank_max, refill_per_min,
             minutes=30, seed=1):
    rng = random.Random(seed)
    inst = [0] * gates
    tank = tank_max
    cost = worst_cost(level)
    cap = GATE_MAX * limit // 100
    took = 0
    essence_in = 0
    essence_out = 0
    storm_ticks = 0
    tick_of_next = period
    refill_per_tick = refill_per_min / TICKS_PER_MINUTE

    total = minutes * TICKS_PER_MINUTE
    carry = 0.0
    for t in range(total):
        for i in range(gates):
            if inst[i] > 0:
                inst[i] -= 1
            if inst[i] >= GATE_MAX * STORM:
                storm_ticks += 1
        carry += refill_per_tick
        if carry >= 1.0:
            add = int(carry)
            carry -= add
            tank = min(tank_max, tank + add)

        if t < tick_of_next:
            continue
        tick_of_next = t + period
        if price > 0 and tank < price:
            continue
        # the least loaded gate that can take the whole sacrifice
        best = -1
        for i in range(gates):
            if inst[i] + cost > cap:
                continue
            if best < 0 or inst[i] < inst[best]:
                best = i
        if best < 0:
            continue
        tank -= price
        essence_out += price
        inst[best] = min(GATE_MAX, inst[best] + sacrifice_instability(level, rng))
        essence_in += sacrifice_essence(level, exp)
        took += 1

    return {
        "per_min": took / minutes,
        "essence_net_per_min": (essence_in - essence_out) / minutes,
        "storm_share": storm_ticks / (total * gates),
    }


def typical_cost(level):
    """
    The rate estimate uses the AVERAGE roll, not the worst, and this matters.

    The worst roll (level*501, cap 2000) decides WHETHER the gate accepts the
    victim - otherwise an unlucky roll would break the cap. But the gate cools
    down by exactly as much as was actually poured into it, and that is
    level*376 on average. The first version of this script computed the rate
    from the worst roll and was off from the model by a factor of 1.5 on level 4
    mobs: 1.8 versus 2.4. The bug was in the script; the mod has had the right
    formula from the start (typicalVictimCost).
    """
    return min(2000, level * 376)


def predicted(gates, level, period, mode_maw=False):
    """Exactly what the tower prints to the panel."""
    by_gates = TICKS_PER_MINUTE * gates / typical_cost(level)
    by_tower = TICKS_PER_MINUTE / period
    return min(by_gates, by_tower)


def main():
    fails = []
    print("== пропускная способность: модель против формулы в панели")
    print("  гейтов  ур.  период  формула  модель")
    # period of 150 ticks = stage 3 with speed multiplier 1.6
    for gates in (1, 2, 4, 8, 16):
        for level, exp in ((4, 27), (12, 72)):
            period = 150
            r = simulate(gates, level, exp, 49, period, 0, 10 ** 9, 0)
            p = predicted(gates, level, period)
            print("  %6d %4d %7d %8.1f %7.1f" % (gates, level, period, p, r["per_min"]))
            # the model is discrete: a sacrifice goes through only on a cycle tick, so
            # it may fall below the prediction, but never above it
            if r["per_min"] > p * 1.05 + 0.05:
                fails.append("темп выше предсказанного: %d гейтов, ур. %d" % (gates, level))
            if r["per_min"] < p * 0.75 - 0.05:
                fails.append("темп сильно ниже предсказанного: %d гейтов, ур. %d" % (gates, level))

    print()
    print("== тихий режим 49%: молний быть не должно ни при каком числе гейтов")
    for gates in (1, 4, 16):
        r = simulate(gates, 5, 27, 49, 150, 0, 10 ** 9, 0)
        print("  гейтов %2d: доля времени в грозовой полосе %.4f" % (gates, r["storm_share"]))
        if r["storm_share"] > 0.0:
            fails.append("гроза в тихом режиме при %d гейтах" % gates)

    print()
    print("== 60%: гроза обязана появиться, иначе режим ничего не значит")
    r = simulate(1, 5, 27, 60, 150, 0, 10 ** 9, 0)
    print("  один гейт: доля времени в грозовой полосе %.4f" % r["storm_share"])
    if r["storm_share"] <= 0.0:
        fails.append("на 60% грозы нет — потолок перестал быть потолком")

    print()
    print("== экономика: цена души 25 из бака 400, подвоз 200/мин")
    print("  гейтов  ур.  жертв/мин  чистая эссенция/мин")
    for gates in (1, 4, 8):
        for level, exp in ((2, 1), (4, 27), (12, 72)):
            r = simulate(gates, level, exp, 49, 150, 25, 400, 200)
            print("  %6d %4d %10.1f %20.0f" % (gates, level, r["per_min"], r["essence_net_per_min"]))
            if level == 2 and r["essence_net_per_min"] > 0:
                fails.append("мелочь 2 уровня приносит прибыль — плата ничего не ограничивает")
            if level == 12 and r["essence_net_per_min"] <= 0:
                fails.append("элита 12 уровня убыточна — плата слишком велика")

    print()
    if fails:
        for f in fails:
            print("FAIL " + f)
        raise SystemExit(1)
    print("все проверки якоря пройдены")


if __name__ == "__main__":
    main()
