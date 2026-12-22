"""
Linear algebra: find each appliance's real power draw from several meter readings.
Each day gives one equation  (hours of AC)*P1 + (hours of fridge)*P2 + ... = meter kWh,
so several days give a linear system A·p = b. LU Decomposition solves it, and the
factorization can be reused for many right-hand sides.
"""


# ------------------------------------------------------------ small helpers
def transpose(A):
    return [list(r) for r in zip(*A)]


def matvec(A, x):
    return [sum(a * b for a, b in zip(row, x)) for row in A]


def matmul(A, B):
    Bt = transpose(B)
    return [[sum(a * b for a, b in zip(row, col)) for col in Bt] for row in A]


def norm_1(A):
    # Matrix 1-norm = largest absolute column sum. Needed for the condition number.
    return max(sum(abs(A[i][j]) for i in range(len(A))) for j in range(len(A[0])))


# ------------------------------------------------------------ LU factorization
def lu_decompose(A, tol=1e-12):
    """
    Doolittle LU with partial pivoting:  P·A = L·U.
    L holds the elimination multipliers, U is the upper-triangular result of
    Gaussian elimination. Pivoting (swap in the largest entry) avoids dividing by
    a tiny number, which would magnify rounding error.
    """
    n = len(A)
    if any(len(r) != n for r in A):
        raise ValueError("Matrix must be square.")
    U = [[float(v) for v in row] for row in A]
    L = [[0.0] * n for _ in range(n)]
    perm, sign = list(range(n)), 1
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(U[i][k]))
        if abs(U[p][k]) < tol:
            raise ValueError("Matrix is singular: the equations are not independent.")
        if p != k:
            U[k], U[p] = U[p], U[k]
            L[k], L[p] = L[p], L[k]        # only columns < k are filled so far
            perm[k], perm[p] = perm[p], perm[k]
            sign = -sign
        for i in range(k + 1, n):
            m = U[i][k] / U[k][k]          # multiplier that zeroes U[i][k]
            L[i][k] = m
            for j in range(k, n):
                U[i][j] -= m * U[k][j]
            U[i][k] = 0.0
    for i in range(n):
        L[i][i] = 1.0
    return {"L": L, "U": U, "perm": perm, "sign": sign}


def solve_lu(lu, b):
    """
    Solving L·U·x = P·b takes two cheap triangular solves:
    forward substitution (L·y = P·b) then back substitution (U·x = y).
    Factorizing once and reusing it for new b costs O(n²) instead of O(n³).
    """
    L, U, perm = lu["L"], lu["U"], lu["perm"]
    n = len(L)
    pb = [b[perm[i]] for i in range(n)]
    y = [0.0] * n
    for i in range(n):
        y[i] = pb[i] - sum(L[i][j] * y[j] for j in range(i))
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (y[i] - sum(U[i][j] * x[j] for j in range(i + 1, n))) / U[i][i]
    return x


def determinant(lu):
    # det(A) = (±1 from row swaps) × product of U's diagonal. A value near 0 warns
    # that the readings are almost dependent (e.g. two appliances always used together).
    d = float(lu["sign"])
    for i in range(len(lu["U"])):
        d *= lu["U"][i][i]
    return d


def inverse(lu):
    # Solve A·x = e_j for every unit vector e_j; the solutions are the columns of A^-1.
    n = len(lu["L"])
    cols = [solve_lu(lu, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return transpose(cols)


def condition_number(A, lu=None):
    """
    cond(A) = ||A||·||A^-1||. It is the factor by which a relative error in the
    meter readings can grow in the computed powers: a cond of 1000 can turn a 1%
    reading error into a 1000% error in the worst case.
    """
    lu = lu or lu_decompose(A)
    return norm_1(A) * norm_1(inverse(lu))


def residual(A, x, b):
    # max |A·x - b|: how well the answer satisfies the original equations.
    return max(abs(r - bi) for r, bi in zip(matvec(A, x), b))


# ----------------------------------------------------------- full solve + LS
def solve_system(A, b):
    lu = lu_decompose(A)
    x = solve_lu(lu, b)
    return {"x": x, "L": lu["L"], "U": lu["U"], "perm": lu["perm"],
            "det": determinant(lu), "cond": condition_number(A, lu),
            "residual": residual(A, x, b)}


def least_squares(A, b):
    """
    More readings than unknowns (m > n): no exact solution exists, so minimize
    ||A·x - b||². Setting the gradient to zero gives the normal equations
    (AᵀA)·x = Aᵀb, a square system we solve with LU. (AᵀA squares the condition
    number, which is acceptable for the small systems here.)
    """
    At = transpose(A)
    M, rhs = matmul(At, A), matvec(At, b)
    lu = lu_decompose(M)
    x = solve_lu(lu, rhs)
    return {"x": x, "cond": condition_number(M, lu), "residual": residual(A, x, b)}


# --------------------------------------------------------- energy application
def calibrate_power(usage_hours, totals_kwh, meter_accuracy_pct=1.0):
    """
    usage_hours[i][j] = hours appliance j ran on day i; totals_kwh[i] = meter kWh.
    Solves for each appliance's power (kW). The SAME factorization is reused for
    three right-hand sides (readings, -accuracy, +accuracy), which gives a power
    range for each appliance at almost no extra cost.
    """
    m, n = len(usage_hours), len(usage_hours[0])
    if len(totals_kwh) != m:
        raise ValueError("Need one meter total per day.")
    if m < n:
        raise ValueError("Need at least as many days as appliances.")
    acc = meter_accuracy_pct / 100.0
    rhs = [list(totals_kwh),
           [t * (1 - acc) for t in totals_kwh],
           [t * (1 + acc) for t in totals_kwh]]
    if m == n:
        M, R, mode = usage_hours, rhs, "Direct LU (square system)"
    else:
        At = transpose(usage_hours)
        M = matmul(At, usage_hours)
        R = [matvec(At, b) for b in rhs]
        mode = "Normal equations + LU (least squares)"
    lu = lu_decompose(M)
    sols = [solve_lu(lu, b) for b in R]
    x = sols[0]
    low = [min(s[j] for s in sols[1:]) for j in range(n)]
    high = [max(s[j] for s in sols[1:]) for j in range(n)]
    return {"mode": mode, "power_kw": x, "power_w": [v * 1000 for v in x],
            "low_kw": low, "high_kw": high,
            "det": determinant(lu), "cond": condition_number(M, lu),
            "residual": residual(usage_hours, x, totals_kwh),
            "ill_conditioned": condition_number(M, lu) > 1e3}