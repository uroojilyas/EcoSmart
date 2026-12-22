"""
Numerical calculus for energy data.
- Differentiation: power (kW) is the RATE OF CHANGE of energy (kWh) over time.
- Integration:     energy (kWh) is the AREA under the power-vs-time curve.
"""


# ============================================================ DIFFERENTIATION
def forward_diff(f, x, h):
    # f'(x) ≈ (f(x+h) - f(x))/h. Only needs a future point, so it's used at the
    # first reading. Error is O(h): first-order accurate.
    return (f(x + h) - f(x)) / h


def backward_diff(f, x, h):
    # f'(x) ≈ (f(x) - f(x-h))/h. Only needs a past point, so it's used at the
    # latest reading. Error is O(h).
    return (f(x) - f(x - h)) / h


def central_diff(f, x, h):
    # f'(x) ≈ (f(x+h) - f(x-h))/2h. Errors from both sides cancel (Taylor series),
    # leaving O(h²): much more accurate for the same step size.
    return (f(x + h) - f(x - h)) / (2 * h)


def second_derivative(f, x, h):
    # f''(x) ≈ (f(x+h) - 2f(x) + f(x-h))/h². It measures how fast the demand
    # itself is accelerating (is consumption speeding up or leveling off?).
    return (f(x + h) - 2 * f(x) + f(x - h)) / (h * h)


def richardson_diff(f, x, h):
    """
    Richardson extrapolation: combine central differences at h and h/2:
    D = (4·D(h/2) - D(h)) / 3 cancels the h² error term, giving O(h⁴) accuracy.
    """
    d1, d2 = central_diff(f, x, h), central_diff(f, x, h / 2)
    return (4 * d2 - d1) / 3


def derivative_compare(f, x, h, true_value=None):
    rows = [("Forward  O(h)", forward_diff(f, x, h)),
            ("Backward O(h)", backward_diff(f, x, h)),
            ("Central  O(h²)", central_diff(f, x, h)),
            ("Richardson O(h⁴)", richardson_diff(f, x, h))]
    return [{"method": m, "value": v,
             "abs_error": abs(v - true_value) if true_value is not None else None}
            for m, v in rows]


def derivative_from_data(xs, ys):
    """
    Derivative at every reading from a table (works for uneven spacing too).
    Interior points use 3-point central, end points use 3-point one-sided formulas,
    so every point gets second-order accuracy O(h²).
    """
    n = len(xs)
    if n < 3:
        raise ValueError("Need at least 3 points.")
    d = [0.0] * n
    h1, h2 = xs[1] - xs[0], xs[2] - xs[1]
    d[0] = (-(2 * h1 + h2) / (h1 * (h1 + h2)) * ys[0]
            + (h1 + h2) / (h1 * h2) * ys[1]
            - h1 / (h2 * (h1 + h2)) * ys[2])
    for i in range(1, n - 1):
        a, b = xs[i] - xs[i - 1], xs[i + 1] - xs[i]
        d[i] = (-b / (a * (a + b)) * ys[i - 1]
                + (b - a) / (a * b) * ys[i]
                + a / (b * (a + b)) * ys[i + 1])
    a, b = xs[-2] - xs[-3], xs[-1] - xs[-2]
    d[-1] = (b / (a * (a + b)) * ys[-3]
             - (a + b) / (a * b) * ys[-2]
             + (a + 2 * b) / (b * (a + b)) * ys[-1])
    return d


# ================================================================ INTEGRATION
def trapezoidal_func(f, a, b, n):
    # Replace the curve with n straight-line trapezoids: (h/2)[f0 + 2Σfi + fn].
    # Exact for linear power curves; error ∝ h² f''.
    h = (b - a) / n
    s = f(a) + f(b) + 2 * sum(f(a + i * h) for i in range(1, n))
    return h / 2 * s


def simpson_func(f, a, b, n):
    # Fit parabolas through each pair of intervals: (h/3)[f0 + 4Σodd + 2Σeven + fn].
    # Needs EVEN n. Error ∝ h⁴ f⁗, so it beats the trapezoid for smooth curves.
    if n % 2:
        n += 1
    h = (b - a) / n
    odd = sum(f(a + i * h) for i in range(1, n, 2))
    even = sum(f(a + i * h) for i in range(2, n, 2))
    return h / 3 * (f(a) + 4 * odd + 2 * even + f(b))


def trapezoidal_data(xs, ys):
    # Trapezoid rule on meter readings. It works for any spacing, since each
    # trapezoid uses its own width (x[i+1] - x[i]).
    return sum((xs[i + 1] - xs[i]) * (ys[i] + ys[i + 1]) / 2 for i in range(len(xs) - 1))


def simpson_data(xs, ys):
    """
    Simpson 1/3 on equally spaced readings. With an ODD number of intervals one
    pair can't be formed, so Simpson 3/8 handles the last 3 intervals instead
    (same accuracy order), and 1/3 handles the rest.
    """
    n = len(xs) - 1
    if n < 2:
        raise ValueError("Need at least 3 readings.")
    h = xs[1] - xs[0]
    if any(abs((xs[i + 1] - xs[i]) - h) > 1e-9 * max(1.0, abs(h)) for i in range(n)):
        raise ValueError("Simpson's rule needs equally spaced readings.")
    if n == 2 or n % 2 == 0:
        m, tail = n, 0.0
    else:
        m = n - 3
        tail = 3 * h / 8 * (ys[m] + 3 * ys[m + 1] + 3 * ys[m + 2] + ys[m + 3]) if m >= 0 else 0.0
        if m < 0:
            raise ValueError("Need at least 4 readings for the 3/8 rule.")
    total = 0.0
    if m >= 2:
        total = ys[0] + ys[m] + 4 * sum(ys[1:m:2]) + 2 * sum(ys[2:m:2])
        total *= h / 3
    return total + tail


def richardson_error(rule, f, a, b, n, order):
    # Error of the n-interval result: since error ∝ h^order,
    # I_true - I_n ≈ (I_2n - I_n) * 2^order / (2^order - 1).
    # Lets the dashboard show a trustworthy ± without knowing the exact integral.
    coarse, fine = rule(f, a, b, n), rule(f, a, b, 2 * n)
    return abs(fine - coarse) * 2 ** order / (2 ** order - 1)


def integrate_compare(f, a, b, n, true_value=None):
    t, s = trapezoidal_func(f, a, b, n), simpson_func(f, a, b, n)
    ts = richardson_error(trapezoidal_func, f, a, b, n, 2)
    ss = richardson_error(simpson_func, f, a, b, n if n % 2 == 0 else n + 1, 4)
    rows = [("Trapezoidal", t, ts), ("Simpson 1/3", s, ss)]
    return [{"method": m, "value": v, "estimated_error": e,
             "abs_error": abs(v - true_value) if true_value is not None else None}
            for m, v, e in rows]


# ============================================================ ENERGY HELPERS
def energy_from_power(hours, power_watts):
    """
    Total energy E = ∫ P(t) dt (kWh) from power readings in watts at given hours.
    Both rules are returned; their difference shows how reliable the estimate is
    (a big gap means the readings are too sparse for the curve's shape).
    """
    kw = [p / 1000.0 for p in power_watts]
    trap = trapezoidal_data(hours, kw)
    try:
        simp = simpson_data(hours, kw)
    except ValueError:
        simp = None
    return {"trapezoidal_kwh": trap, "simpson_kwh": simp,
            "difference": abs(trap - simp) if simp is not None else None}


def consumption_rate(hours, energy_kwh):
    # Rate of change of cumulative energy (kWh) = power (kW).
    # Peaks in this curve reveal the hours of heaviest load.
    return derivative_from_data(hours, energy_kwh)