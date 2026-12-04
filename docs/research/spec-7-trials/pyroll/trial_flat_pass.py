"""Spec 7 trial: PyRolL (open rolling simulation library, BSD-3-Clause) on one flat hot pass.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install pyroll-basic==3.1.0
Run (from this folder):
    <venv>/bin/python -I trial_flat_pass.py > output.txt

Case: a C45 strip 20 mm x 200 mm at 1100 degC rolled flat to 16 mm between rolls of
200 mm radius at 1 rev/s, Coulomb friction 0.3. PyRolL-basic uses the Freiberg
(Hensel-Spittel) flow stress with C45 coefficients from Spittel & Spittel (2009,
ISBN 978-3-540-44758-0), Zouhar contact area, Wusatowski spread and the Lippmann-
Mahrenholz roll force and torque.

Checks:
1. The out-profile flow stress against the Hensel-Spittel equation evaluated here from the
   published coefficients at PyRolL's final strain, strain rate and temperature (checks
   the plugin's equation, not the data; the run gave +1.85e-03, consistent with the flow
   stress being evaluated inside the thermal iteration, not traced).
2. The roll force against the textbook slab estimate for flat rolling,
   F = 1.15 * kf_mean * w * L * (1 + mu * L / (2 * h_mean)), L = sqrt(R * dh)
   (Kalpakjian & Schmid, Manufacturing Engineering and Technology, 7th ed., section 13.2.2,
   ISBN 978-0-13-312874-1). A different model: a plausibility check, agreement within
   about 25 % expected, not equality.
"""

import math

import pyroll.basic as pr

H0, W0, H1, R, MU, T_C = 20e-3, 200e-3, 16e-3, 200e-3, 0.3, 1100.0
C45 = dict(
    a=3268.49e6,
    m1=-0.00267855,
    m2=0.34446,
    m3=0.0,
    m4=0.000551814,
    m5=-0.00132042,
    m6=0.0,
    m7=0.0166334,
    m8=0.000149907,
    m9=0.0,
)


def hensel_spittel(strain: float, rate: float, temp_k: float) -> float:
    c, t = C45, temp_k - 273.15
    return (
        c["a"]
        * math.exp(c["m1"] * t)
        * strain ** c["m2"]
        * rate ** c["m3"]
        * math.exp(c["m4"] / strain)
        * (1 + strain) ** (c["m5"] * t)
        * (1 + strain) ** c["m6"]
        * math.exp(c["m7"] * strain)
        * rate ** (c["m8"] * t)
        * t ** c["m9"]
    )


def main() -> None:
    in_profile = pr.Profile.box(
        height=H0,
        width=W0,
        temperature=T_C + 273.15,
        strain=0,
        material=["C45", "steel"],
        density=7.7e3,
        specific_heat_capacity=465,
        thermal_conductivity=23,
    )
    rp = pr.RollPass(
        label="flat",
        roll=pr.Roll(
            groove=pr.FlatGroove(usable_width=400e-3), nominal_radius=R, rotational_frequency=1
        ),
        gap=H1,
        coulomb_friction_coefficient=MU,
    )
    seq = pr.PassSequence([rp])
    seq.solve(in_profile)
    out = rp.out_profile
    print(f"pyroll-core {pr.core.VERSION}, pyroll-basic {pr.VERSION}")
    print(f"out height {out.height * 1e3:.4f} mm, out width {out.width * 1e3:.4f} mm")
    print(
        f"out strain {out.strain:.6f}, strain rate {rp.strain_rate:.6f} 1/s, "
        f"out temperature {out.temperature - 273.15:.3f} degC"
    )
    hs = hensel_spittel(out.strain, rp.strain_rate, out.temperature)
    print(
        f"flow stress PyRolL {out.flow_stress / 1e6:.6f} MPa, "
        f"Hensel-Spittel here {hs / 1e6:.6f} MPa, rel diff {out.flow_stress / hs - 1:+.2e}"
    )
    kf = (rp.in_profile.flow_stress + 2 * out.flow_stress) / 3
    dh, hm, wm = H0 - out.height, (H0 + out.height) / 2, (W0 + out.width) / 2
    length = math.sqrt(R * dh)
    f_slab = 1.15 * kf * wm * length * (1 + MU * length / (2 * hm))
    print(
        f"mean flow stress {kf / 1e6:.3f} MPa, contact length sqrt(R dh) {length * 1e3:.3f} mm, "
        f"PyRolL contact length {rp.roll.contact_length * 1e3:.3f} mm"
    )
    print(
        f"roll force PyRolL {rp.roll_force / 1e3:.2f} kN, slab estimate {f_slab / 1e3:.2f} kN, "
        f"ratio {rp.roll_force / f_slab:.3f}"
    )
    print(f"roll torque PyRolL {rp.roll.roll_torque / 1e3:.3f} kNm")


if __name__ == "__main__":
    main()
