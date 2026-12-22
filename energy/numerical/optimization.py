"""
Optimization: find the cheapest time of day to run an appliance.
The tariff changes through the day (expensive evening peak), so the cost of a run
depends on its start time s. Golden Section Search finds the s that minimizes cost.
"""
import math
from .calculus import simpson_func

PHI = (math.sqrt(5) - 1) / 2          # 0.618..., the golden ratio conjugate


# ------------------------------------------------------------ golden section
def golden_section(f, a, b, tol=1e-5, max_iter=200, maximize=False):
    """
    Shrinks [a, b] by the factor 0.618 each step. Because PHI² = 1 - PHI, one of the
    two interior points is reused, so every iteration costs just ONE new evaluation
    of f (cheap when f is an integral). Works only if f has a single minimum inside
    [a, b] (unimodal), which is why we bracket it first.
    """
    sign = -1.0 if maximize else 1.0
    g = lambda x: sign * f(x)
    width0 = b - a
    predicted = 0 if width0 <= tol else math.ceil(math.log(tol / width0) / math.log(PHI))
    x1, x2 = b - PHI * (b - a), a + PHI * (b - a)
    f1, f2 = g(x1), g(x2)
    history = []
    for i in range(1, max_iter + 1):
        if f1 < f2:                       # minimum lies in [a, x2]
            b, x2, f2 = x2, x1, f1
            x1 = b - PHI * (b - a)
            f1 = g(x1)
        else:                             # minimum lies in [x1, b]
            a, x1, f1 = x1, x2, f2
            x2 = a + PHI * (b - a)
            f2 = g(x2)
        history.append({"iteration": i, "a": a, "b": b, "x1": x1, "x2": x2,
                        "width": b - a, "error": (b - a) / 2})
        if b - a < tol:
            break
    x = (a + b) / 2
    return {"method": "Golden Section", "x": x, "fx": f(x), "iterations": len(history),
            "predicted_iterations": predicted, "final_error": (b - a) / 2,
            "history": history}


def bracket_minimum(f, a, b, n=96):
    # Golden Section needs a unimodal interval, but a daily tariff has several
    # dips. A coarse scan finds the lowest sample and brackets it between its
    # neighbours, where the curve is guaranteed to be locally unimodal.
    step = (b - a) / n
    xs = [a + i * step for i in range(n + 1)]
    i = min(range(n + 1), key=lambda j: f(xs[j]))
    return xs[i] - step, xs[i] + step


# ------------------------------------------------------------ tariff + cost
def make_tariff(base=32.0, peaks=((19.0, 2.5, 18.0), (8.0, 1.5, 5.0))):
    # Price per kWh (Rs) = base + smooth bumps at peak hours: (center, width, extra).
    # Smooth bumps keep the cost function differentiable and unimodal near its dip.
    def tariff(t):
        rate = base
        for c, w, extra in peaks:
            d = abs((t - c + 12) % 24 - 12)          # circular distance on a 24h clock
            rate += extra * math.exp(-d * d / (2 * w * w))
        return rate
    return tariff


def run_cost(tariff, power_kw, duration_h, start):
    # Cost = power × ∫ tariff(t) dt over the run window. The integral is done with
    # Simpson's rule (from calculus.py) since the tariff is a smooth curve.
    return power_kw * simpson_func(tariff, start, start + duration_h, 48)


def best_start_time(tariff, power_kw, duration_h, preferred_start=19.0, tol=1e-4):
    cost = lambda s: run_cost(tariff, power_kw, duration_h, s)
    lo, hi = bracket_minimum(cost, 0.0, 24.0)
    best = golden_section(cost, lo, hi, tol)
    wlo, whi = bracket_minimum(lambda s: -cost(s), 0.0, 24.0)
    worst = golden_section(cost, wlo, whi, tol, maximize=True)
    s = best["x"] % 24
    base_cost = cost(preferred_start)
    saving = base_cost - best["fx"]
    return {"best_start": s, "best_end": (s + duration_h) % 24, "best_cost": best["fx"],
            "worst_start": worst["x"] % 24, "worst_cost": worst["fx"],
            "preferred_start": preferred_start, "preferred_cost": base_cost,
            "saving_per_day": saving, "saving_per_month": saving * 30,
            "bracket": (lo, hi), "search": best}


def optimize_schedule(tariff, appliances):
    # appliances: [{"name", "power_kw", "duration_h", "preferred_start"}, ...]
    rows = []
    for ap in appliances:
        r = best_start_time(tariff, ap["power_kw"], ap["duration_h"],
                            ap.get("preferred_start", 19.0))
        r["name"] = ap["name"]
        rows.append(r)
    return {"appliances": rows,
            "total_saving_per_month": sum(r["saving_per_month"] for r in rows)}