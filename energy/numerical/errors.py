"""
Errors and error propagation.
Every meter reading and every predicted bill carries some uncertainty; this module
measures it, so the dashboard can show "Rs. 8,450 ± 120" instead of a bare number.
"""
import math


# ---------------------------------------------------------------- basic errors
def absolute_error(true_value, approx_value):
    # Absolute error = |true - approx|. Tells us HOW FAR the estimate is, in the
    # same units as the quantity (kWh or Rs).
    return abs(true_value - approx_value)


def relative_error(true_value, approx_value):
    # Relative error = |true - approx| / |true|. Unit-free, so errors in kWh and
    # in Rs can be compared fairly. Falls back to absolute error if true == 0.
    if true_value == 0:
        return abs(approx_value)
    return abs(true_value - approx_value) / abs(true_value)


def percent_error(true_value, approx_value):
    return relative_error(true_value, approx_value) * 100


def approx_relative_error(new, old):
    # Used inside iterative methods where the true root is unknown:
    # we estimate the error as the change between two successive iterates.
    if new == 0:
        return abs(new - old)
    return abs((new - old) / new)


def correct_significant_digits(percent_err):
    # Scarborough criterion: a result is correct to n significant digits if
    # percent error <= 0.5 x 10^(2-n). Solved for n to report result quality.
    if percent_err <= 0:
        return 15
    return max(0, math.floor(2 - math.log10(2 * percent_err)))


# ------------------------------------------------------- rounding vs chopping
def round_sig(x, digits):
    # Rounding error: a bill is printed to a limited number of digits, so the
    # stored value differs from the exact one by at most 0.5 unit of the last digit.
    if x == 0:
        return 0.0
    return round(x, digits - int(math.floor(math.log10(abs(x)))) - 1)


def chop_sig(x, digits):
    # Chopping (truncation) simply cuts extra digits without rounding.
    # Its error is up to 1 unit of the last digit, i.e. twice that of rounding.
    if x == 0:
        return 0.0
    factor = 10 ** (digits - int(math.floor(math.log10(abs(x)))) - 1)
    return math.trunc(x * factor) / factor


# ------------------------------------------------------- error propagation
def partial_derivative(f, xs, i, h=None):
    # Central difference for df/dx_i: (f(x+h) - f(x-h)) / 2h.
    # Used because propagation needs the sensitivity of f to each input.
    x = xs[i]
    step = h if h else 1e-6 * max(1.0, abs(x))
    up, down = list(xs), list(xs)
    up[i], down[i] = x + step, x - step
    return (f(*up) - f(*down)) / (2 * step)


def propagate_error(f, xs, dxs):
    """
    General first-order propagation:  Δf ≈ Σ |∂f/∂xi| · Δxi
    - worst_case: errors all push the same way (safe upper bound)
    - rss: errors are independent and partly cancel, sqrt(Σ term²) (realistic)
    A large 'share' tells which input (e.g. appliance power) dominates the uncertainty.
    """
    value = f(*xs)
    terms = [abs(partial_derivative(f, xs, i)) * abs(dxs[i]) for i in range(len(xs))]
    worst = sum(terms)
    rss = math.sqrt(sum(t * t for t in terms))
    shares = [(t / worst * 100 if worst else 0.0) for t in terms]
    return {
        "value": value,
        "worst_case_error": worst,
        "rss_error": rss,
        "relative_error_percent": (worst / abs(value) * 100) if value else 0.0,
        "contributions": terms,
        "shares_percent": shares,
        "low": value - worst,
        "high": value + worst,
    }


# ------------------------------------------------------- energy-specific helpers
def meter_uncertainty(reading, accuracy_percent):
    # A class-1 meter is accurate to ±1% of the reading, so Δreading = reading × 1%.
    return abs(reading) * accuracy_percent / 100.0


def energy_with_uncertainty(power_w, power_err_w, hours, hours_err):
    """
    E = P·t / 1000 (kWh). For a product, RELATIVE errors add:
    ΔE/E ≈ ΔP/P + Δt/t. This is why a 5% error in rated power directly gives
    about a 5% error in the energy estimate.
    """
    return propagate_error(lambda p, t: p * t / 1000.0,
                           [power_w, hours], [power_err_w, hours_err])


def bill_uncertainty(bill_fn, kwh, kwh_err):
    # Single-variable propagation: ΔBill ≈ |B'(kWh)| · ΔkWh.
    # The slope B' is the current tariff slab rate, so uncertainty near a higher
    # slab costs more money than the same kWh uncertainty in a cheaper slab.
    return propagate_error(bill_fn, [kwh], [kwh_err])