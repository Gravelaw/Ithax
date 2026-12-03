"""Spec 7 trial: the calculator path (closed form + published worked values) for hot working.

Source (CC BY 4.0, licence read from the PMC full-text XML on 2026-12-03):
    Q. Dai, Y. Deng, Y. Wang, W. Huang, "Dynamic Recrystallization Critical Conditions and a
    Physically-Based Constitutive Model of Al-4.8Mg Alloy Under Hot Working Conditions",
    Materials 13 (2020) 4982, doi:10.3390/ma13214982 (PMC7663936).
    Alloy: Al-4.82Mg-0.49Mn-0.11Cr-0.29Fe-0.11Si (an AA5083-type alloy), hot compression
    280-520 C, 0.01-10 s-1.

Run (standard library only):
    python3 trial_al48mg.py > output.txt

Checks, each against a table printed in the paper (values copied into PRINTED below):
    Table 2: ln Z = ln(rate) + Q/(R T) with the average Q = 174.7 kJ/mol, R = 8.314 (Eq. 1).
    Table 3: Q(rate, T) = R S n, S = -0.1171 ln(rate) + 3.3171, n = -0.0096 T + 12.566 (Eq. 14),
             T in kelvin, Q in kJ/mol (S is the slope against 1000/T).
    Table 4: ln Z with Q from Eq. 14.
    Table 5: critical strain, 1000 eps_c = 96.7633 + 16.5577 ln(rate) - 0.01477 T
             - 0.03682 ln(rate) T - 0.03682 ln(rate)^2 - 0.0001 T^2 (Eq. 16), printed only
             where DRX occurs.
Then the flow-stress model of Eq. 24 (dynamic recovery) is evaluated with the Table 6
coefficients at one point; the paper prints no number for it, so that is reported, not checked.
"""

import math

R = 8.314
TEMPS_C = (280, 340, 400, 460, 520)
RATES = (0.01, 0.1, 1.0, 10.0)

PRINTED = {
    "Table 2": [
        [33.4, 29.7, 26.6, 24.1, 21.9],
        [35.7, 32.0, 28.9, 26.4, 24.2],
        [38.0, 34.3, 31.2, 28.7, 26.5],
        [40.3, 36.6, 33.5, 31.0, 28.8],
    ],
    "Table 3": [
        [232.7, 214.2, 195.7, 183.4, 158.8],
        [216.4, 199.2, 182.1, 170.6, 147.7],
        [200.1, 184.3, 168.4, 157.8, 136.6],
        [183.9, 169.3, 154.7, 145.0, 125.5],
    ],
    "Table 4": [
        [46.0, 37.4, 30.4, 24.5, 19.5],
        [44.8, 36.8, 30.2, 24.8, 20.1],
        [43.5, 36.2, 30.1, 25.0, 20.7],
        [42.3, 35.5, 29.9, 25.3, 21.3],
    ],
    "Table 5": [
        [None, None, None, 0.0123, 0.0087],
        [None, None, 0.0300, 0.0164, 0.0125],
        [None, None, 0.0430, 0.0302, 0.0223],
        [None, 0.0600, 0.0528, 0.0380, 0.0251],
    ],
}
TABLE6 = {  # Eq. 23 coefficients E, F, G, H, I, J as printed in Table 6
    "sigma_sat": (788.26028, 23.02247, -1.44929, -0.01448, 0.18729, 0.00069),
    "sigma_0": (568.86909, 15.52260, -1.10668, -0.01087, 0.12466, 0.00056),
    "omega": (399.36983, 23.03059, -1.27480, -0.03902, 0.57730, 0.00105),
}


def q_kj(rate: float, t: float) -> float:
    return R * (-0.1171 * math.log(rate) + 3.3171) * (-0.0096 * t + 12.566)


def calc(table: str, rate: float, t: float) -> float:
    if table == "Table 2":
        return math.log(rate) + 174.7e3 / (R * t)
    if table == "Table 3":
        return q_kj(rate, t)
    if table == "Table 4":
        return math.log(rate) + q_kj(rate, t) * 1e3 / (R * t)
    lr = math.log(rate)
    return (
        96.7633 + 16.5577 * lr - 0.01477 * t - 0.03682 * lr * t - 0.03682 * lr**2 - 0.0001 * t**2
    ) / 1000


def eq23(c: tuple[float, ...], rate: float, t: float) -> float:
    e, f, g, h, i, j = c
    lr = math.log(rate)
    return e + f * lr + g * t + h * lr * t + i * lr**2 + j * t**2


def compare(offset: float) -> None:
    print(f"kelvin = celsius + {offset}")
    for table, rows in PRINTED.items():
        worst, n, within = 0.0, 0, 0
        print(table)
        for rate, row in zip(RATES, rows, strict=True):
            line = []
            for tc, printed in zip(TEMPS_C, row, strict=True):
                if printed is None:
                    line.append("      -      ")
                    continue
                value = calc(table, rate, tc + offset)
                decimals = 4 if table == "Table 5" else 1
                diff = abs(round(value, decimals) - printed)
                worst = max(worst, diff)
                within += diff < 0.5 * 10**-decimals
                n += 1
                line.append(
                    f"{value:7.4f}|{printed:<5}"
                    if table == "Table 5"
                    else f"{value:6.2f}|{printed:<6}"
                )
            print(f"  {rate:5} s-1: " + "  ".join(line))
        print(
            f"  {n} values, {within} equal to the printed value after rounding;"
            f" largest |calculated rounded - printed| = {worst:.4f}"
        )


def main() -> None:
    compare(273.15)
    compare(273.0)
    print(
        "Table 3's 460 C column against Eq. 14 evaluated at 440 C (K = C + 273): "
        + ", ".join(
            f"{q_kj(r, 440 + 273.0):.1f}|{row[3]}"
            for r, row in zip(RATES, PRINTED["Table 3"], strict=True)
        )
    )
    rate, t = 1.0, 400 + 273.15
    s_sat, s_0, om = (eq23(TABLE6[k], rate, t) for k in ("sigma_sat", "sigma_0", "omega"))
    print(
        f"Eq. 24 at 400 C, 1 s-1 (Table 6 coefficients): sigma_sat {s_sat:.2f} MPa,"
        f" sigma_0 {s_0:.2f} MPa, Omega {om:.3f}"
    )
    for strain in (0.1, 0.3, 0.5):
        sigma = math.sqrt(s_sat**2 + (s_0**2 - s_sat**2) * math.exp(-om * strain))
        print(f"  strain {strain}: sigma {sigma:.2f} MPa (no printed value to compare)")
    alt = list(TABLE6["sigma_sat"])
    alt[4] = -alt[4]
    print(
        "  sigma_sat with the sign of I as written in Eq. 24 (-0.18729):"
        f" {eq23(tuple(alt), rate, t):.2f} MPa;"
        f" the two differ only when ln(rate) != 0, e.g. at 10 s-1:"
        f" {eq23(TABLE6['sigma_sat'], 10.0, t):.2f} vs {eq23(tuple(alt), 10.0, t):.2f} MPa"
    )


if __name__ == "__main__":
    main()
