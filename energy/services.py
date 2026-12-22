"""
services.py: the glue between the numerical modules and the web views.
Each function takes plain Python data, runs the right numerical methods, and
returns JSON-friendly dicts. NOTE: the tariff numbers are illustrative; edit
DEFAULT_SLABS to match your real electricity tariff.
"""
import math
from .numerical import (errors, root_finding, interpolation, calculus,
                        ode, optimization, linear_algebra)

# ----------------------------------------------------------------- defaults
# (upper limit of slab in kWh, Rs per kWh)
DEFAULT_SLABS = [(100, 13.0), (200, 18.0), (300, 24.0),
                 (400, 30.0), (700, 36.0), (math.inf, 42.0)]
DEFAULT_TAX = 0.17
DEFAULT_FIXED = 0.0

DEFAULT_APPLIANCES = [
    {"name": "Air Conditioner", "power_w": 1500, "hours_per_day": 8},
    {"name": "Ceiling Fans", "power_w": 300, "hours_per_day": 12},
    {"name": "Refrigerator", "power_w": 150, "hours_per_day": 10},   # effective duty hours
    {"name": "LED Lighting", "power_w": 120, "hours_per_day": 6},
    {"name": "Television", "power_w": 120, "hours_per_day": 5},
    {"name": "Laptop / PC", "power_w": 100, "hours_per_day": 6},
    {"name": "Washing Machine", "power_w": 500, "hours_per_day": 1,
     "shiftable": True, "preferred_start": 18},
    {"name": "Water Pump", "power_w": 750, "hours_per_day": 1,
     "shiftable": True, "preferred_start": 8},
    {"name": "Iron", "power_w": 1000, "hours_per_day": 0.5,
     "shiftable": True, "preferred_start": 19},
]
DEFAULT_HISTORY = [380, 430, 495, 560, 600, 623]          # monthly kWh, oldest first
DEFAULT_READINGS = {"days": [1, 4, 9, 15, 22, 30],        # irregular meter-reading days
                    "readings": [0, 62, 166, 290, 435, 600],
                    "query_day": 12}
DEFAULT_CALIBRATION = {"names": ["Air Conditioner", "Refrigerator", "Washing Machine"],
                       "usage": [[8, 22, 1], [6, 24, 2], [10, 20, 0.5]],
                       "totals": [15.8, 13.6, 18.25]}


# ------------------------------------------------------------------ helpers
def _normalize(appliances):
    rows = []
    for a in appliances:
        name = str(a.get("name", "")).strip()
        if not name:
            raise ValueError("Every appliance needs a name.")
        power, hours = float(a.get("power_w", 0)), float(a.get("hours_per_day", 0))
        if power < 0 or not 0 <= hours <= 24:
            raise ValueError(f"{name}: power must be >= 0 and hours between 0 and 24.")
        rows.append({"name": name, "power_w": power, "hours_per_day": hours,
                     "power_err_pct": float(a.get("power_err_pct", 5)),   # rated-power tolerance
                     "hours_err": float(a.get("hours_err", 0.25)),        # usage-time uncertainty
                     "shiftable": bool(a.get("shiftable", False)),
                     "preferred_start": float(a.get("preferred_start", 19))})
    if not rows:
        raise ValueError("Add at least one appliance.")
    return rows


def make_bill_function(slabs=DEFAULT_SLABS, tax=DEFAULT_TAX, fixed=DEFAULT_FIXED):
    """
    Telescopic slabs: each kWh is charged at its own slab's rate. This makes
    Bill(kWh) CONTINUOUS (required by IVT), increasing and convex (rates only rise),
    which is why the root finders behave well on it.
    """
    def bill(kwh):
        kwh, energy, lower = max(kwh, 0.0), 0.0, 0.0
        for upper, rate in slabs:
            if kwh <= lower:
                break
            energy += (min(kwh, upper) - lower) * rate
            lower = upper
        return energy * (1 + tax) + fixed
    return bill


def _band(value, err):
    return {"value": value, "error": err, "low": value - err, "high": value + err}


# ------------------------------------------------- 1. consumption + errors
def analyse_consumption(appliances, days=30, bill=None):
    bill = bill or make_bill_function()
    rows = []
    for a in appliances:
        # E = P·t/1000: relative errors of power and time add, so we propagate both.
        e = errors.energy_with_uncertainty(a["power_w"], a["power_w"] * a["power_err_pct"] / 100,
                                           a["hours_per_day"], a["hours_err"])
        rows.append({"name": a["name"], "daily_kwh": e["value"],
                     "monthly_kwh": e["value"] * days,
                     "worst_error": e["worst_case_error"] * days,
                     "rss_error": e["rss_error"] * days,
                     "dominant_input": "rated power" if e["shares_percent"][0] >= e["shares_percent"][1]
                     else "usage hours"})
    total = sum(r["monthly_kwh"] for r in rows)
    # For a SUM, absolute errors add (worst case) or add in quadrature (independent).
    worst = sum(r["worst_error"] for r in rows)
    rss = math.sqrt(sum(r["rss_error"] ** 2 for r in rows))
    # Bill uncertainty = slope of the bill curve × kWh uncertainty (propagation, 1 variable).
    b = errors.bill_uncertainty(bill, total, worst)
    bill_value = b["value"]
    for r in rows:
        r["share_percent"] = r["monthly_kwh"] / total * 100 if total else 0.0
        r["bill_share"] = bill_value * r["share_percent"] / 100
    rows.sort(key=lambda r: r["monthly_kwh"], reverse=True)
    return {"appliances": rows, "daily_kwh": total / days, "total_kwh": total,
            "total_error_worst": worst, "total_error_rss": rss,
            "bill": _band(bill_value, b["worst_case_error"])}


def saving_tips(appliances, days=30, bill=None, cut_hours=1.0, top=3):
    # What-if: cutting the top consumers by 1 h/day. Bill() is evaluated twice, so the
    # saving automatically reflects the (higher) slab rate those last kWh were billed at.
    bill = bill or make_bill_function()
    total = sum(a["power_w"] * a["hours_per_day"] / 1000 * days for a in appliances)
    ranked = sorted(appliances, key=lambda a: a["power_w"] * a["hours_per_day"], reverse=True)[:top]
    tips = []
    for a in ranked:
        cut = min(cut_hours, a["hours_per_day"])
        new_total = total - a["power_w"] * cut / 1000 * days
        tips.append({"name": a["name"], "cut_hours": cut,
                     "saving_per_month": bill(total) - bill(new_total)})
    return tips


# ------------------------------------------------- 2. target bill (roots)
def solve_target_bill(appliances, target_bill, focus_name=None, days=30, tol=1e-6, bill=None):
    """
    Question: "How many hours/day can I run <appliance> and still hit the target bill?"
    f(h) = Bill(other_kWh + kWh_per_hour·h) - target, solved on h in [0, 24].
    """
    bill = bill or make_bill_function()
    focus = (next((a for a in appliances if a["name"] == focus_name), None)
             or max(appliances, key=lambda a: a["power_w"] * a["hours_per_day"]))
    others = sum(a["power_w"] * a["hours_per_day"] / 1000 * days
                 for a in appliances if a is not focus)
    per_hour = focus["power_w"] / 1000 * days
    if per_hour <= 0:
        raise ValueError("The chosen appliance has zero power.")
    f = lambda h: bill(others + per_hour * h) - target_bill

    # IVT first: a sign change of f on [0, 24] proves the target is achievable.
    ivt = root_finding.ivt_check(f, 0.0, 24.0)
    out = {"focus": focus["name"], "target_bill": target_bill,
           "current_hours": focus["hours_per_day"],
           "bill_at_0h": f(0.0) + target_bill, "bill_at_24h": f(24.0) + target_bill,
           "ivt": ivt, "achievable": ivt["guaranteed"]}
    if not ivt["guaranteed"]:
        out["hours"], out["comparison"] = None, None
        return out
    comp = root_finding.compare_root_methods(f, 0.0, 24.0, tol, x0=12.0)
    out["hours"] = comp["reference_root"]
    out["comparison"] = comp
    return out


# ------------------------------------------------- 3. forecasting
def _iterative_forecast(ys, months=3):
    """
    Model next = c + r·this (fitted by least squares, solved with LU), then iterate
    x_{n+1} = g(x_n) = c + r·x_n. This is Fixed Point Iteration: each pass is one more
    month ahead, and it converges to c/(1-r) only if |r| < 1 (g is a contraction).
    """
    A = [[1.0, x] for x in ys[:-1]]
    try:
        c, r = linear_algebra.least_squares(A, ys[1:])["x"]
    except ValueError:                      # flat history: no usable trend
        c, r = sum(ys) / len(ys), 0.0
    g = lambda x: c + r * x
    x, forecasts = ys[-1], []
    for _ in range(months):
        x = g(x)
        forecasts.append(max(x, 0.0))
    fp = root_finding.fixed_point(g, ys[-1], tol=1e-6, max_iter=500, name="Fixed Point")
    eq = fp["root"] if fp["converged"] and fp["root"] > 0 else None
    return {"c": c, "r": r, "contraction": abs(r) < 1, "forecasts": forecasts,
            "equilibrium": eq, "iterations": fp["iterations"], "converged": fp["converged"]}


def predict_next_month(history, bill=None, window=4):
    """
    Monthly readings are equally spaced, so Newton Backward (anchored at the latest
    month) is the natural predictor. Only the last 4 points are used: a high-degree
    polynomial extrapolates wildly, while a cubic follows the recent trend safely.
    """
    bill = bill or make_bill_function()
    ys = [float(v) for v in history]
    n = len(ys)
    if n < 3:
        raise ValueError("Need at least 3 months of history.")
    k = min(window, n)
    wx, wy = list(range(n - k + 1, n + 1)), ys[-k:]
    runs = interpolation.compare_interpolation(wx, wy, n + 1)
    methods = [{"method": r["method"], "value": r["value"],
                "error_estimate": r["error_estimate"]} for r in runs]
    values = [m["value"] for m in methods]
    headline = next(m for m in methods if m["method"] == "Newton Backward")
    spread = max(values) - min(values)          # disagreement = rounding noise only
    next_kwh = max(headline["value"], 0.0)
    err = headline["error_estimate"] + spread   # truncation estimate + rounding spread
    b = errors.bill_uncertainty(bill, next_kwh, err)
    return {"history": ys, "window": wx, "next_kwh": next_kwh, "error": err,
            "spread": spread, "methods": methods,
            "bill": _band(b["value"], b["worst_case_error"]),
            "iterative": _iterative_forecast(ys)}


# --------------------------------------- 4. irregular readings (Lagrange)
def estimate_reading(days, readings, query_day, k=4):
    """
    Meter readings were taken on irregular days, so Newton Forward/Backward cannot be
    used: Divided Differences and Lagrange can. Only the k nearest readings are used
    (local interpolation) to avoid the wiggles of a high-degree polynomial.
    """
    pts = sorted(zip(map(float, days), map(float, readings)))
    if len(pts) < 3:
        raise ValueError("Need at least 3 readings.")
    near = sorted(sorted(pts, key=lambda p: abs(p[0] - query_day))[:min(k, len(pts))])
    xs, ys = [p[0] for p in near], [p[1] for p in near]
    runs = interpolation.compare_interpolation(xs, ys, float(query_day))
    methods = [{"method": r["method"], "value": r["value"],
                "error_estimate": r["error_estimate"]} for r in runs]
    # Derivative of cumulative kWh vs day = average kWh per day around each reading.
    rate = calculus.derivative_from_data([p[0] for p in pts], [p[1] for p in pts])
    return {"query_day": query_day, "value": methods[0]["value"], "methods": methods,
            "nodes_used": list(zip(xs, ys)),
            "rate_points": [{"day": p[0], "kwh_per_day": r} for p, r in zip(pts, rate)]}


# --------------------------------- 5. daily load: ODE + calculus together
def daily_load_profile(appliances, peak_hour=20.0, k=0.8):
    """
    Build a 24 h demand curve with the ODE system (RK4), then CROSS-CHECK it:
    integrating the sampled power (Trapezoid/Simpson) must reproduce the ODE's own
    accumulated energy, and differentiating energy must give back the power.
    """
    daily = sum(a["power_w"] * a["hours_per_day"] / 1000 for a in appliances)
    if daily <= 0:
        raise ValueError("Total consumption is zero.")
    avg = daily / 24
    base = 0.35 * avg                 # night-time floor
    peak = 2 * avg - base             # makes the target's mean equal the true average
    sim = ode.simulate_daily_demand(base, peak, peak_hour, k=k, n=96, method="rk4")
    idx = range(0, 97, 4)             # hourly samples of the 15-minute solution
    hours = [sim["t"][i] for i in idx]
    power_w = [sim["power_kw"][i] * 1000 for i in idx]
    energy = calculus.energy_from_power(hours, power_w)
    rate = calculus.consumption_rate(hours, [sim["energy_kwh"][i] for i in idx])
    peak_i = max(range(len(rate)), key=rate.__getitem__)
    return {"t": sim["t"], "power_kw": sim["power_kw"], "target_kw": sim["target_kw"],
            "energy_kwh": sim["energy_kwh"], "euler_stable": sim["euler_stable"],
            "ode_comparison": sim["comparison"], "peak_hour": hours[peak_i],
            "peak_kw": rate[peak_i],
            "energy_check": {"ode_final": sim["daily_kwh"],
                             "trapezoidal": energy["trapezoidal_kwh"],
                             "simpson": energy["simpson_kwh"]}}


# --------------------------------------- 6. cheapest schedule (golden)
def best_hours(appliances, days=30):
    tariff = optimization.make_tariff()
    items = [{"name": a["name"], "power_kw": a["power_w"] / 1000,
              "duration_h": min(max(a["hours_per_day"], 0.25), 6.0),
              "preferred_start": a["preferred_start"]}
             for a in appliances if a["shiftable"] and a["power_w"] > 0]
    curve = {"hours": [i * 0.5 for i in range(49)],
             "rate": [tariff(i * 0.5) for i in range(49)]}
    if not items:
        return {"appliances": [], "total_saving_per_month": 0.0, "tariff": curve}
    res = optimization.optimize_schedule(tariff, items)
    for r in res["appliances"]:
        r["iterations"] = r["search"]["iterations"]
        r.pop("search")                    # keep the payload small
        r["saving_per_month"] = r["saving_per_day"] * days
    res["total_saving_per_month"] = sum(r["saving_per_month"] for r in res["appliances"])
    res["tariff"] = curve
    return res


# --------------------------------------- 7. LU: appliance calibration
def calibrate_appliances(usage, totals, meter_accuracy_pct=1.0, names=None):
    out = linear_algebra.calibrate_power(usage, totals, meter_accuracy_pct)
    out["names"] = names or [f"Appliance {i + 1}" for i in range(len(usage[0]))]
    return out


# --------------------------------------- everything for the dashboard
def dashboard_report(appliances=None, history=None, readings=None,
                     target_bill=None, focus=None, days=30):
    apps = _normalize(appliances or DEFAULT_APPLIANCES)
    bill = make_bill_function()
    analysis = analyse_consumption(apps, days, bill)
    if target_bill is None:
        target_bill = round(analysis["bill"]["value"] * 0.8, -2)   # default goal: -20%
    rd = readings or DEFAULT_READINGS
    cal = DEFAULT_CALIBRATION
    return {
        "analysis": analysis,
        "tips": saving_tips(apps, days, bill),
        "forecast": predict_next_month(history or DEFAULT_HISTORY, bill),
        "target": solve_target_bill(apps, float(target_bill), focus, days, bill=bill),
        "schedule": best_hours(apps, days),
        "load": daily_load_profile(apps),
        "readings": estimate_reading(rd["days"], rd["readings"], rd.get("query_day", 12)),
        "calibration": calibrate_appliances(cal["usage"], cal["totals"], names=cal["names"]),
    }

# --------------------------------------- 8. lab: methods vs exact answers
def _slim(runs):
    # Keep only what the comparison table needs (drops big difference tables).
    return [{"method": r["method"], "value": r["value"],
             "error_estimate": r.get("error_estimate"), "abs_error": r.get("abs_error")}
            for r in runs]


def lab_report(appliances=None, peak_hour=20.0, k=0.8):
    """
    Benchmarks every method on the household demand curve
        P(t) = c + A cos(w (t - peak)),   w = 2*pi/24,
    whose derivative, integral and ODE solution are all known exactly, so each
    method's TRUE error (not just an estimate) can be reported.
    """
    apps = _normalize(appliances or DEFAULT_APPLIANCES)
    daily = sum(a["power_w"] * a["hours_per_day"] / 1000 for a in apps)
    if daily <= 0:
        raise ValueError("Total consumption is zero.")
    avg = daily / 24
    base = 0.35 * avg
    peak = 2 * avg - base
    target = ode.demand_profile(base, peak, peak_hour)
    A, c, w = (peak - base) / 2, (peak + base) / 2, 2 * math.pi / 24

    # Differentiation: analytic P'(t) = -A w sin(w (t - peak)), compared at 14:00.
    t0, h = 16.0, 1.0
    true_slope = -A * w * math.sin(w * (t0 - peak_hour))
    diff = calculus.derivative_compare(target, t0, h, true_slope)

    # Integration: energy used between 06:00 and 22:00. The exact integral is
    # c*(b-a) + (A/w)[sin(w(b-peak)) - sin(w(a-peak))].
    a_, b_, n = 6.0, 18.0, 4   # window is NOT symmetric about an inflection, so errors are real
    true_energy = c * (b_ - a_) + A / w * (math.sin(w * (b_ - peak_hour)) - math.sin(w * (a_ - peak_hour)))
    integ = calculus.integrate_compare(target, a_, b_, n, true_energy)

    # ODE: P' = k (P_target - P). For a cosine forcing the exact solution is
    # c + kA/sqrt(k^2+w^2) cos(w(t-peak) - d) + C e^{-kt}, with d = atan2(w, k).
    p0 = target(0.0)
    d = math.atan2(w, k)
    amp_ss = k * A / math.hypot(k, w)
    C = p0 - (c + amp_ss * math.cos(-w * peak_hour - d))
    exact = lambda t: c + amp_ss * math.cos(w * (t - peak_hour) - d) + C * math.exp(-k * t)
    f = lambda t, y: k * (target(t) - y)
    conv = ode.convergence_study(f, 0.0, p0, 12.0, exact, ns=(12, 24, 48, 96))

    # Interpolation of the demand curve at 12:00: equally spaced vs irregular samples.
    truth = target(12.0)
    xs_eq = [2.0, 6.0, 10.0, 14.0, 18.0]
    xs_ir = [2.0, 5.0, 9.0, 15.0, 20.0]
    interp_eq = interpolation.compare_interpolation(xs_eq, [target(x) for x in xs_eq], 12.0, truth)
    interp_ir = interpolation.compare_interpolation(xs_ir, [target(x) for x in xs_ir], 12.0, truth)

    return {
        "model": {"base_kw": base, "peak_kw": peak, "peak_hour": peak_hour, "k": k},
        "differentiation": {"at_hour": t0, "h": h, "true_value": true_slope, "rows": diff},
        "integration": {"from": a_, "to": b_, "n": n, "true_value": true_energy, "rows": integ},
        "ode": {"t_end": 12.0, "rows": conv},
        "interpolation": {"query": 12.0, "true_value": truth,
                          "equal": _slim(interp_eq), "irregular": _slim(interp_ir)},
    }