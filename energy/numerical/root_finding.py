"""
Root finding: "How many usage hours give exactly the target bill?"
We solve f(h) = Bill(h) - target = 0 with IVT + Bisection, False Position,
Newton-Raphson and Fixed Point Iteration, then compare them.

All methods return the same dict shape, so the dashboard can tabulate them.
"""
import math


# ------------------------------------------------------------------ helpers
def _central_diff(f, x, h=1e-6):
    # Numerical derivative f'(x) ≈ (f(x+h) - f(x-h)) / 2h, so Newton-Raphson works
    # even when the bill function has no simple formula for its derivative.
    step = h * max(1.0, abs(x))
    return (f(x + step) - f(x - step)) / (2 * step)


def _result(method, root, history, converged, message, **extra):
    out = {
        "method": method,
        "root": root,
        "converged": converged,
        "iterations": len(history),
        "final_error": history[-1]["error"] if history else None,
        "history": history,
        "message": message,
    }
    out.update(extra)
    return out


# ------------------------------------------------- Intermediate Value Theorem
def ivt_check(f, a, b):
    """
    IVT: if f is continuous on [a, b] and f(a), f(b) have opposite signs, then
    at least one root exists inside. For us it answers: "is this target bill
    achievable within this range of usage hours?" before we waste any iterations.
    """
    if a > b:
        a, b = b, a
    fa, fb = f(a), f(b)
    endpoint = a if fa == 0 else (b if fb == 0 else None)
    guaranteed = fa * fb < 0 or endpoint is not None
    if endpoint is not None:
        msg = "Target is met exactly at an interval endpoint."
    elif guaranteed:
        msg = "f(a) and f(b) have opposite signs, so IVT guarantees a root in [a, b]."
    else:
        msg = "No sign change: the target is NOT guaranteed reachable in this range."
    return {"a": a, "b": b, "fa": fa, "fb": fb, "guaranteed": guaranteed,
            "root_at_endpoint": endpoint, "message": msg}


def find_bracket(f, a, b, n=200):
    # Scan [a, b] in n small steps and return the first sub-interval where f
    # changes sign. IVT applied to each piece locates a valid starting bracket.
    h = (b - a) / n
    x0, f0 = a, f(a)
    for i in range(1, n + 1):
        x1 = a + i * h
        f1 = f(x1)
        if f0 == 0:
            return (x0, x0)
        if f0 * f1 < 0:
            return (x0, x1)
        x0, f0 = x1, f1
    return None


# ------------------------------------------------------------------ Bisection
def bisection(f, a, b, tol=1e-6, max_iter=100):
    """
    Repeatedly halve [a, b], keeping the half where the sign change (IVT) stays.
    Slow but guaranteed: the error bound halves every step, so we can even
    predict the iterations needed: n >= log2((b - a) / tol).
    """
    if a > b:
        a, b = b, a
    ivt = ivt_check(f, a, b)
    if not ivt["guaranteed"]:
        return _result("Bisection", None, [], False, ivt["message"], ivt=ivt)
    if ivt["root_at_endpoint"] is not None:
        r = ivt["root_at_endpoint"]
        return _result("Bisection", r, [{"iteration": 1, "x": r, "fx": 0.0, "error": 0.0}],
                       True, ivt["message"], ivt=ivt)

    predicted = max(1, math.ceil(math.log2((b - a) / tol)))
    fa = ivt["fa"]
    history, converged, c = [], False, a
    for i in range(1, max_iter + 1):
        c = (a + b) / 2
        fc = f(c)
        err = (b - a) / 2          # the root is within half the interval of c
        history.append({"iteration": i, "a": a, "b": b, "x": c, "fx": fc, "error": err})
        if fc == 0 or err < tol:
            converged = True
            break
        if fa * fc < 0:
            b = c
        else:
            a, fa = c, fc
    return _result("Bisection", c, history, converged,
                   "Converged." if converged else "Max iterations reached.",
                   ivt=ivt, predicted_iterations=predicted)


# -------------------------------------------------------------- False Position
def false_position(f, a, b, tol=1e-6, max_iter=100):
    """
    Regula Falsi: instead of the midpoint, use where the straight line through
    (a, f(a)) and (b, f(b)) crosses zero. Bill curves are nearly linear within
    a slab, so this usually needs far fewer steps than bisection.
    """
    if a > b:
        a, b = b, a
    ivt = ivt_check(f, a, b)
    if not ivt["guaranteed"]:
        return _result("False Position", None, [], False, ivt["message"], ivt=ivt)
    if ivt["root_at_endpoint"] is not None:
        r = ivt["root_at_endpoint"]
        return _result("False Position", r, [{"iteration": 1, "x": r, "fx": 0.0, "error": 0.0}],
                       True, ivt["message"], ivt=ivt)

    fa, fb = ivt["fa"], ivt["fb"]
    history, converged, c_prev, c = [], False, None, a
    for i in range(1, max_iter + 1):
        c = (a * fb - b * fa) / (fb - fa)     # x-intercept of the secant line
        fc = f(c)
        err = abs(c - c_prev) if c_prev is not None else abs(b - a)
        history.append({"iteration": i, "a": a, "b": b, "x": c, "fx": fc, "error": err})
        if fc == 0 or (c_prev is not None and err < tol):
            converged = True
            break
        if fa * fc < 0:
            b, fb = c, fc
        else:
            a, fa = c, fc
        c_prev = c
    return _result("False Position", c, history, converged,
                   "Converged." if converged else "Max iterations reached.", ivt=ivt)


# -------------------------------------------------------------- Newton-Raphson
def newton_raphson(f, x0, df=None, tol=1e-6, max_iter=50):
    """
    x_{n+1} = x_n - f(x_n) / f'(x_n): follow the tangent line down to zero.
    Quadratic convergence (correct digits roughly double each step), which is
    why it is the fastest estimate. Needs a good x0 and f' != 0, otherwise it can fail.
    """
    x, history, converged = x0, [], False
    for i in range(1, max_iter + 1):
        fx = f(x)
        d = df(x) if df else _central_diff(f, x)
        if abs(d) < 1e-12:
            return _result("Newton-Raphson", x, history, False,
                           "Derivative is ~0 (flat slab): Newton step undefined.")
        x_new = x - fx / d
        if not math.isfinite(x_new):
            return _result("Newton-Raphson", x, history, False, "Diverged.")
        err = abs(x_new - x)
        history.append({"iteration": i, "x": x_new, "fx": f(x_new), "error": err, "derivative": d})
        x = x_new
        if err < tol:
            converged = True
            break
    return _result("Newton-Raphson", x, history, converged,
                   "Converged." if converged else "Max iterations reached.")


# --------------------------------------------------------- Fixed Point Iteration
def make_fixed_point_g(f, a, b, samples=40):
    """
    Rewrite f(x) = 0 as x = g(x) with g(x) = x - f(x)/L.
    L is the steepest slope of f on [a, b]. Then g'(x) = 1 - f'(x)/L lies in [0, 1)
    for an increasing f, so |g'| < 1 and the iteration is guaranteed to converge.
    """
    h = (b - a) / samples
    slopes = [_central_diff(f, a + i * h) for i in range(samples + 1)]
    L = max(slopes, key=abs)
    if abs(L) < 1e-12:
        L = 1.0
    return (lambda x: x - f(x) / L), L


def check_fixed_point_convergence(g, a, b, samples=40):
    # Contraction condition: if max |g'(x)| < 1 on the interval, the iteration
    # converges to the unique fixed point for any starting value inside it.
    h = (b - a) / samples
    k = max(abs(_central_diff(g, a + i * h)) for i in range(samples + 1))
    return {"max_abs_g_prime": k, "converges": k < 1}


def fixed_point(g, x0, tol=1e-6, max_iter=200, name="Fixed Point"):
    """
    x_{n+1} = g(x_n). Also used for "iterative future consumption estimates",
    where next month's usage depends on the previous month's. The ratio of
    successive errors estimates |g'|, i.e. the linear convergence rate.
    """
    x, history, converged, prev_err = x0, [], False, None
    for i in range(1, max_iter + 1):
        x_new = g(x)
        if not math.isfinite(x_new) or abs(x_new) > 1e12:
            return _result(name, x, history, False, "Diverged (|g'| >= 1).")
        err = abs(x_new - x)
        rate = (err / prev_err) if prev_err else None
        history.append({"iteration": i, "x": x_new, "fx": g(x_new) - x_new,
                        "error": err, "rate": rate})
        x, prev_err = x_new, err
        if err < tol:
            converged = True
            break
    return _result(name, x, history, converged,
                   "Converged." if converged else "Max iterations reached.")


# --------------------------------------------------------------- comparison
def compare_root_methods(f, a, b, tol=1e-6, df=None, x0=None):
    """
    Runs all four methods on the same equation and compares them against a
    high-precision reference root (bisection at 1e-12), giving each method's true error.
    """
    ref = bisection(f, a, b, tol=1e-12, max_iter=200)["root"]
    g, L = make_fixed_point_g(f, a, b)
    runs = [
        bisection(f, a, b, tol),
        false_position(f, a, b, tol),
        newton_raphson(f, x0 if x0 is not None else (a + b) / 2, df, tol),
        fixed_point(g, x0 if x0 is not None else (a + b) / 2, tol),
    ]
    for r in runs:
        r["abs_error_vs_reference"] = abs(r["root"] - ref) if (r["root"] is not None and ref is not None) else None
        r["residual"] = abs(f(r["root"])) if r["root"] is not None else None
    return {"reference_root": ref, "fixed_point_L": L, "results": runs}