"""
views.py: thin JSON API over services.py. Views only parse and validate input
and format output; all numerical work stays in services.py / numerical/.
"""
import json
import logging
import math
from functools import wraps

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import services
from .services import _normalize as normalize_appliances

log = logging.getLogger(__name__)
_REQUIRED = object()


# ------------------------------------------------------------------ plumbing
def _clean(obj):
    # JSON has no inf/nan. Replace them with None (null) so JSON.parse never fails.
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


def api(view):
    """Run the view, return its dict as JSON, and map errors to clean responses."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        try:
            return JsonResponse(_clean(view(request, *args, **kwargs)))
        except KeyError as e:
            return JsonResponse({"error": f"Missing field: {e.args[0]}"}, status=400)
        except (ValueError, TypeError, ZeroDivisionError) as e:
            return JsonResponse({"error": str(e) or "Invalid input."}, status=400)
        except Exception:
            log.exception("Unexpected error in %s", view.__name__)
            return JsonResponse({"error": "Internal error while computing."}, status=500)
    return wrapper


# ---------------------------------------------------------- input parsing
def _body(request):
    if not request.body:
        return {}
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        raise ValueError("Request body is not valid JSON.")
    if not isinstance(data, dict):
        raise ValueError("JSON body must be an object.")
    return data


def _num(data, key, default=_REQUIRED, lo=None, hi=None):
    if key not in data or data[key] is None:
        if default is _REQUIRED:
            raise KeyError(key)
        return default
    try:
        v = float(data[key])
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must be a number.")
    if not math.isfinite(v):
        raise ValueError(f"'{key}' must be a finite number.")
    if lo is not None and v < lo:
        raise ValueError(f"'{key}' must be at least {lo}.")
    if hi is not None and v > hi:
        raise ValueError(f"'{key}' must be at most {hi}.")
    return v


def _nums(data, key, default=_REQUIRED):
    if key not in data or data[key] is None:
        if default is _REQUIRED:
            raise KeyError(key)
        return list(default)
    if not isinstance(data[key], list):
        raise ValueError(f"'{key}' must be a list of numbers.")
    try:
        vals = [float(v) for v in data[key]]
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must contain only numbers.")
    if not all(math.isfinite(v) for v in vals):
        raise ValueError(f"'{key}' must contain only finite numbers.")
    return vals


def _days(data):
    return int(_num(data, "days", 30, lo=1, hi=366))


def _appliances(data):
    raw = data.get("appliances")
    if raw is None:
        raw = services.DEFAULT_APPLIANCES
    if not isinstance(raw, list) or not all(isinstance(a, dict) for a in raw):
        raise ValueError("'appliances' must be a list of objects.")
    return normalize_appliances(raw)      # validates ranges and fills defaults


def _history(data):
    ys = _nums(data, "history", services.DEFAULT_HISTORY)
    if any(v < 0 for v in ys):
        raise ValueError("'history' values cannot be negative.")
    return ys


def _readings(data):
    src = data.get("readings") if isinstance(data.get("readings"), dict) else data
    days = _nums(src, "days", services.DEFAULT_READINGS["days"])
    vals = _nums(src, "readings", services.DEFAULT_READINGS["readings"])
    if len(days) != len(vals):
        raise ValueError("'days' and 'readings' must have the same length.")
    if len(set(days)) != len(days):
        raise ValueError("Reading days must be distinct.")
    return {"days": days, "readings": vals,
            "query_day": _num(src, "query_day", services.DEFAULT_READINGS["query_day"])}


def _matrix(data, key):
    rows = data.get(key)
    if not isinstance(rows, list) or not rows or not all(isinstance(r, list) and r for r in rows):
        raise ValueError(f"'{key}' must be a non-empty list of lists.")
    try:
        m = [[float(v) for v in r] for r in rows]
    except (TypeError, ValueError):
        raise ValueError(f"'{key}' must contain only numbers.")
    if len({len(r) for r in m}) != 1:
        raise ValueError(f"Every row of '{key}' must have the same length.")
    return m


# -------------------------------------------------------------------- views
@ensure_csrf_cookie
def dashboard(request):
    return render(request, "energy/dashboard.html")


@require_GET
@api
def defaults(request):
    # Prefill data for the frontend forms, plus the tariff so the UI can display it.
    return {"appliances": services.DEFAULT_APPLIANCES,
            "history": services.DEFAULT_HISTORY,
            "readings": services.DEFAULT_READINGS,
            "calibration": services.DEFAULT_CALIBRATION,
            "tax": services.DEFAULT_TAX,
            "slabs": [{"upto": u, "rate": r} for u, r in services.DEFAULT_SLABS]}


@require_http_methods(["GET", "POST"])
@api
def report(request):
    # Everything the dashboard needs in one call. GET uses the defaults.
    data = _body(request) if request.method == "POST" else {}
    return services.dashboard_report(
        appliances=_appliances(data),
        history=_history(data),
        readings=_readings(data),
        target_bill=_num(data, "target_bill", None, lo=1),
        focus=data.get("focus"),
        days=_days(data))


@require_POST
@api
def target(request):
    data = _body(request)
    return services.solve_target_bill(_appliances(data), _num(data, "target_bill", lo=1),
                                      data.get("focus"), _days(data))


@require_POST
@api
def forecast(request):
    return services.predict_next_month(_history(_body(request)))


@require_POST
@api
def readings(request):
    r = _readings(_body(request))
    return services.estimate_reading(r["days"], r["readings"], r["query_day"])


@require_POST
@api
def load(request):
    data = _body(request)
    return services.daily_load_profile(_appliances(data),
                                       _num(data, "peak_hour", 20.0, lo=0, hi=24),
                                       _num(data, "k", 0.8, lo=0.05, hi=10))


@require_POST
@api
def schedule(request):
    data = _body(request)
    return services.best_hours(_appliances(data), _days(data))


@require_POST
@api
def calibrate(request):
    data = _body(request)
    usage, totals = _matrix(data, "usage"), _nums(data, "totals")
    names = data.get("names")
    if names is not None and (not isinstance(names, list) or len(names) != len(usage[0])):
        raise ValueError("'names' must list one name per appliance (column).")
    return services.calibrate_appliances(usage, totals,
                                         _num(data, "accuracy", 1.0, lo=0, hi=50), names)

@require_http_methods(["GET", "POST"])
@api
def lab(request):
    # k is capped at 1.5 so Euler stays stable at the benchmark step h = 1 (k*h < 2).
    data = _body(request) if request.method == "POST" else {}
    return services.lab_report(_appliances(data),
                               _num(data, "peak_hour", 20.0, lo=0, hi=24),
                               _num(data, "k", 0.8, lo=0.05, hi=1.5))