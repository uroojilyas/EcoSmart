"""
Interpolation: estimate consumption at a time where we have no meter reading.
- Equally spaced readings (e.g. monthly)  -> Newton Forward / Backward
- Irregularly spaced readings             -> Divided Differences / Lagrange
All methods fit the same unique polynomial through the data, so they must agree
(up to rounding). Comparing them is therefore a good correctness check.
"""


def is_equally_spaced(xs, tol=1e-9):
    # Newton Forward/Backward formulas are only valid when h = x[i+1] - x[i] is constant.
    h = xs[1] - xs[0]
    return all(abs((xs[i + 1] - xs[i]) - h) < tol * max(1.0, abs(h)) for i in range(len(xs) - 1))


def _validate(xs, ys):
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("Need at least 2 points and equal-length x and y lists.")
    if len(set(xs)) != len(xs):
        raise ValueError("x values must be distinct.")


# ------------------------------------------------------------ difference table
def difference_table(ys):
    # Column k holds the k-th finite differences: Δ^k y_i = Δ^{k-1} y_{i+1} - Δ^{k-1} y_i.
    # If a column becomes ~constant, the data is a polynomial of that degree.
    table = [list(ys)]
    while len(table[-1]) > 1:
        prev = table[-1]
        table.append([prev[i + 1] - prev[i] for i in range(len(prev) - 1)])
    return table


# ------------------------------------------------------------- Newton Forward
def newton_forward(xs, ys, x):
    """
    P(x) = y0 + uΔy0 + u(u-1)/2! Δ²y0 + ...   with u = (x - x0)/h.
    Uses differences at the TOP of the table, so it is most accurate for x near the
    START of the data (early-month estimates).
    """
    _validate(xs, ys)
    if not is_equally_spaced(xs):
        raise ValueError("Newton Forward needs equally spaced x values.")
    n, h = len(xs), xs[1] - xs[0]
    u = (x - xs[0]) / h
    table = difference_table(ys)
    result, coeff, last = ys[0], 1.0, 0.0
    for k in range(1, n):
        coeff *= (u - (k - 1)) / k          # builds u(u-1)...(u-k+1)/k!
        last = coeff * table[k][0]
        result += last
    # The size of the last term added is a practical estimate of the truncation error.
    return {"method": "Newton Forward", "value": result, "u": u,
            "error_estimate": abs(last), "table": table,
            "extrapolated": not (min(xs) <= x <= max(xs))}


# ------------------------------------------------------------ Newton Backward
def newton_backward(xs, ys, x):
    """
    P(x) = yn + v∇yn + v(v+1)/2! ∇²yn + ...   with v = (x - xn)/h.
    Uses differences at the BOTTOM of the table, so it is best near the END of the
    data, which is exactly where we need it to predict next month's consumption.
    """
    _validate(xs, ys)
    if not is_equally_spaced(xs):
        raise ValueError("Newton Backward needs equally spaced x values.")
    n, h = len(xs), xs[1] - xs[0]
    v = (x - xs[-1]) / h
    table = difference_table(ys)
    result, coeff, last = ys[-1], 1.0, 0.0
    for k in range(1, n):
        coeff *= (v + (k - 1)) / k          # builds v(v+1)...(v+k-1)/k!
        last = coeff * table[k][-1]
        result += last
    return {"method": "Newton Backward", "value": result, "v": v,
            "error_estimate": abs(last), "table": table,
            "extrapolated": not (min(xs) <= x <= max(xs))}


# ---------------------------------------------------------- Divided Differences
def divided_difference_table(xs, ys):
    # f[xi..xj] = (f[xi+1..xj] - f[xi..xj-1]) / (xj - xi). Works for ANY spacing
    # because division by the actual gap replaces the constant step h.
    n = len(xs)
    table = [list(ys)]
    for j in range(1, n):
        prev = table[-1]
        table.append([(prev[i + 1] - prev[i]) / (xs[i + j] - xs[i]) for i in range(n - j)])
    return table


def newton_divided(xs, ys, x):
    """
    P(x) = f[x0] + f[x0,x1](x-x0) + f[x0,x1,x2](x-x0)(x-x1) + ...
    Adding a new reading only appends one term, so nothing is recomputed.
    """
    _validate(xs, ys)
    table = divided_difference_table(xs, ys)
    coef = [col[0] for col in table]
    result, prod, last = coef[0], 1.0, 0.0
    for k in range(1, len(xs)):
        prod *= (x - xs[k - 1])
        last = coef[k] * prod
        result += last
    return {"method": "Divided Differences", "value": result, "coefficients": coef,
            "error_estimate": abs(last), "table": table,
            "extrapolated": not (min(xs) <= x <= max(xs))}


# -------------------------------------------------------------------- Lagrange
def lagrange(xs, ys, x):
    """
    P(x) = Σ y_i · L_i(x),  L_i(x) = Π_{j≠i} (x - x_j)/(x_i - x_j).
    Each basis L_i equals 1 at x_i and 0 at all other nodes, so the curve passes
    exactly through every reading. Same polynomial as Newton's, different form.
    """
    _validate(xs, ys)
    n, total, basis = len(xs), 0.0, []
    for i in range(n):
        L = 1.0
        for j in range(n):
            if j != i:
                L *= (x - xs[j]) / (xs[i] - xs[j])
        basis.append(L)
        total += ys[i] * L
    # The polynomial is identical to Newton's, so reuse its last-term error estimate.
    err = newton_divided(xs, ys, x)["error_estimate"]
    return {"method": "Lagrange", "value": total, "basis": basis,
            "error_estimate": err, "extrapolated": not (min(xs) <= x <= max(xs))}


# ------------------------------------------------------------------- utilities
def interpolate(xs, ys, x, method="auto"):
    # 'auto' picks Newton Forward in the first half of equally spaced data and
    # Backward in the second half (smallest |u| or |v|, so smallest error);
    # irregular data falls back on Divided Differences.
    if method == "auto":
        if is_equally_spaced(xs):
            method = "forward" if x <= (xs[0] + xs[-1]) / 2 else "backward"
        else:
            method = "divided"
    fn = {"forward": newton_forward, "backward": newton_backward,
          "divided": newton_divided, "lagrange": lagrange}[method]
    return fn(xs, ys, x)


def compare_interpolation(xs, ys, x, true_value=None):
    # Run every applicable method at the same x. They should agree closely; any
    # spread is rounding error, and true_value (if known) gives the real error.
    runs = [newton_divided(xs, ys, x), lagrange(xs, ys, x)]
    if is_equally_spaced(xs):
        runs = [newton_forward(xs, ys, x), newton_backward(xs, ys, x)] + runs
    for r in runs:
        r["abs_error"] = abs(r["value"] - true_value) if true_value is not None else None
    return runs


def curve_points(xs, ys, n_points=100):
    # Sample the interpolating polynomial for the chart (smooth consumption curve).
    step = (xs[-1] - xs[0]) / (n_points - 1)
    pts = [xs[0] + i * step for i in range(n_points)]
    return {"x": pts, "y": [newton_divided(xs, ys, p)["value"] for p in pts]}