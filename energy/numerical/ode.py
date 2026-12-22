"""
Initial value problems: model how electricity demand evolves over time.
Demand P(t) (kW) relaxes toward the household's target load profile, and the
cumulative energy E(t) (kWh) is the running integral of P. Euler, Improved Euler
and Runge-Kutta 4 solve the same system so their accuracy can be compared.
"""
import math


# ------------------------------------------------------------------ helpers
def _vec(y):
    return list(y) if isinstance(y, (list, tuple)) else [y]


def _axpy(y, k, s):
    # y + s*k for vectors: lets the same solver handle one equation or a system.
    return [a + s * b for a, b in zip(y, k)]


def _wrap(f):
    # Accept scalar f(t, y) -> float as well as system f(t, [y1, y2]) -> [..].
    def F(t, y):
        out = f(t, y[0] if len(y) == 1 else y)
        return list(out) if isinstance(out, (list, tuple)) else [out]
    return F


# ------------------------------------------------------------------- steps
def _euler_step(F, t, y, h):
    # Euler: follow the tangent for one step, y + h·f(t, y).
    # Local error O(h²), global error O(h): simple but drifts on curved demand.
    return _axpy(y, F(t, y), h)


def _heun_step(F, t, y, h):
    # Improved Euler (Heun): predict with Euler, then average the slopes at both
    # ends of the step. Averaging cancels the first error term, giving global O(h²).
    k1 = F(t, y)
    k2 = F(t + h, _axpy(y, k1, h))
    return [yi + h / 2 * (a + b) for yi, a, b in zip(y, k1, k2)]


def _rk4_step(F, t, y, h):
    # Runge-Kutta 4: four slope samples (start, two midpoints, end) weighted
    # 1-2-2-1 (the same weights as Simpson's rule). Global error O(h⁴), so it
    # tracks fast evening peaks with far fewer steps.
    k1 = F(t, y)
    k2 = F(t + h / 2, _axpy(y, k1, h / 2))
    k3 = F(t + h / 2, _axpy(y, k2, h / 2))
    k4 = F(t + h, _axpy(y, k3, h))
    return [yi + h / 6 * (a + 2 * b + 2 * c + d)
            for yi, a, b, c, d in zip(y, k1, k2, k3, k4)]


_STEPS = {"euler": ("Euler", _euler_step),
          "heun": ("Improved Euler", _heun_step),
          "rk4": ("Runge-Kutta 4", _rk4_step)}


# ------------------------------------------------------------------ solver
def solve(method, f, t0, y0, t_end, n):
    name, step = _STEPS[method]
    scalar = not isinstance(y0, (list, tuple))
    F, y = _wrap(f), _vec(y0)
    h = (t_end - t0) / n
    ts, ys = [t0], [y]
    for i in range(n):
        y = step(F, t0 + i * h, y, h)
        ts.append(t0 + (i + 1) * h)
        ys.append(y)
    out_y = [v[0] for v in ys] if scalar else ys
    return {"method": name, "key": method, "h": h, "n": n, "t": ts, "y": out_y,
            "final": out_y[-1]}


def euler(f, t0, y0, t_end, n):
    return solve("euler", f, t0, y0, t_end, n)


def improved_euler(f, t0, y0, t_end, n):
    return solve("heun", f, t0, y0, t_end, n)


def runge_kutta4(f, t0, y0, t_end, n):
    return solve("rk4", f, t0, y0, t_end, n)


# ------------------------------------------------------- accuracy checking
def convergence_study(f, t0, y0, t_end, exact, ns=(10, 20, 40, 80)):
    """
    Halve h repeatedly and watch the error at t_end. If a method has order p,
    error ∝ h^p, so log2(err_n / err_2n) ≈ p (about 1, 2, 4). This is how we prove
    the implementation really has the accuracy the theory promises.
    """
    true_final = exact(t_end)
    rows = []
    for key in ("euler", "heun", "rk4"):
        prev = None
        for n in ns:
            r = solve(key, f, t0, y0, t_end, n)
            err = abs(r["final"] - true_final)
            order = math.log2(prev / err) if prev and err > 0 else None
            rows.append({"method": r["method"], "n": n, "h": r["h"],
                         "error": err, "observed_order": order})
            prev = err
    return rows


# --------------------------------------------------------- energy demand model
def demand_profile(base_kw, peak_kw, peak_hour):
    # Target load over 24 h: a smooth cosine from the night base load up to the
    # peak at peak_hour (e.g. 19:00). Periodic, so day 2 continues day 1.
    amp = (peak_kw - base_kw) / 2
    return lambda t: base_kw + amp * (1 + math.cos(2 * math.pi * (t - peak_hour) / 24))


def simulate_daily_demand(base_kw, peak_kw, peak_hour, k=0.8, p0=None,
                          hours=24, n=96, method="rk4"):
    """
    System of two ODEs:   dP/dt = k (P_target(t) - P)     demand follows the target
                          dE/dt = P                      energy accumulates
    k (per hour) is how quickly the household reacts. The final E is the day's kWh.
    Euler is only stable when k·h < 2, so we flag it when the step is too coarse.
    """
    target = demand_profile(base_kw, peak_kw, peak_hour)
    f = lambda t, y: [k * (target(t) - y[0]), y[0]]
    y0 = [target(0) if p0 is None else p0, 0.0]
    main = solve(method, f, 0.0, y0, hours, n)
    ref = solve("rk4", f, 0.0, y0, hours, n * 32)       # fine-step reference
    comparison = []
    for key in ("euler", "heun", "rk4"):
        r = solve(key, f, 0.0, y0, hours, n)
        comparison.append({"method": r["method"],
                           "daily_kwh": r["final"][1],
                           "abs_error_vs_reference": abs(r["final"][1] - ref["final"][1])})
    return {"t": main["t"],
            "power_kw": [v[0] for v in main["y"]],
            "energy_kwh": [v[1] for v in main["y"]],
            "target_kw": [target(t) for t in main["t"]],
            "daily_kwh": main["final"][1],
            "reference_kwh": ref["final"][1],
            "euler_stable": k * main["h"] < 2,
            "comparison": comparison}