# EcoSmart: Smart Energy Consumption & Electricity Bill Predictor

Numerical Analysis Lab final project. A Django web app that predicts electricity consumption, estimates the monthly bill with its uncertainty, and recommends the cheapest time to run appliances. All numerical methods are written by hand in pure Python (no NumPy/SciPy).

## Run

```bash
pip install django
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/ in Chrome or Edge.

## Project structure

```
ecosmart/                 project settings and root urls
energy/
  numerical/              all numerical methods
    errors.py
    root_finding.py
    interpolation.py
    calculus.py
    ode.py
    optimization.py
    linear_algebra.py
  services.py             connects the methods to bill and appliance logic
  views.py, urls.py       JSON API
  templates/energy/       base.html, dashboard.html
  static/energy/          css/style.css, js/charts.js, js/main.js, js/dashboard.js
```

## Methods and where they are used

| Method | File | Used for |
|---|---|---|
| Errors and propagation | `errors.py` | Uncertainty in appliance energy, total kWh and bill |
| Intermediate Value Theorem | `root_finding.py` | Checks that a target bill is reachable |
| Bisection | `root_finding.py` | Hours of use that give the target bill |
| False Position | `root_finding.py` | Same equation, second method |
| Newton-Raphson | `root_finding.py` | Same equation, fastest method |
| Fixed Point Iteration | `root_finding.py` | Same equation; iterated future consumption |
| Newton Forward / Backward | `interpolation.py` | Next month's consumption from monthly readings |
| Lagrange / Divided Differences | `interpolation.py` | Meter readings on irregular days |
| Numerical Differentiation | `calculus.py` | Rate of change of consumption, peak power |
| Trapezoidal / Simpson's Rules | `calculus.py` | Total energy from power; tariff cost of a run |
| Euler / Improved Euler | `ode.py` | Time-dependent demand |
| Runge-Kutta 4 | `ode.py` | Accurate 24-hour demand simulation |
| Golden Section Search | `optimization.py` | Cheapest start time for an appliance |
| LU Decomposition | `linear_algebra.py` | Appliance power from meter readings; forecast fitting |

Each method has a short comment in the code explaining the concept and why it is used there.

## Dashboard sections

Overview, Appliances & Errors, Target Bill, Forecast, Daily Load, Best Hours, Calibration, Method Lab, Proposal Coverage.

The Method Lab tests each method on a curve with a known exact answer, so the true error is shown, not just an estimate.

## API

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/defaults/` | GET | Default appliances, history, tariff |
| `/api/report/` | GET, POST | Everything the dashboard needs |
| `/api/target/` | POST | Hours needed for a target bill |
| `/api/forecast/` | POST | Next-month prediction |
| `/api/readings/` | POST | Meter reading on a given day |
| `/api/load/` | POST | 24-hour load simulation |
| `/api/schedule/` | POST | Best hours to run appliances |
| `/api/calibrate/` | POST | Appliance power via LU |
| `/api/lab/` | GET, POST | Methods vs exact answers |

## Notes

- The tariff slabs in `energy/services.py` (`DEFAULT_SLABS`) are placeholders. Replace them with your real tariff.
- Frontend libraries load from CDNs, so an internet connection is needed: Tailwind CSS, ApexCharts, GSAP, CountUp.js, Lucide.
