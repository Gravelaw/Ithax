"""Spec 7 trial: pyroomacoustics (MIT) image-source reverberation against Sabine and Eyring.

Install (scratch venv, outside the repository):
    uv venv -p 3.12 venv && VIRTUAL_ENV=$PWD/venv uv pip install pyroomacoustics==0.10.1
Run (from this folder):
    <venv>/bin/python -I trial_sabine.py > output.txt

Case: a shoebox room 10 m x 8 m x 4 m, uniform energy absorption alpha on all walls, one
source and one microphone, sampling rate 16 kHz, speed of sound 343 m/s, image-source
method to the order pyroomacoustics' inverse_sabine gives for the target. Known answers:
Sabine T60 = 24 ln(10) V / (c S alpha), Eyring T60 = 24 ln(10) V / (-c S ln(1 - alpha))
(Kuttruff, Room Acoustics, 6th ed., 2016, ISBN 978-1-4822-6043-4, sections 5.1-5.3).
The image-source method in a shoebox with uniform absorption should sit near Eyring;
Sabine over-predicts T60 as alpha grows.
"""

import math

import numpy as np
import pyroomacoustics as pra

DIM, FS, C = [10.0, 8.0, 4.0], 16000, 343.0


def closed_form(alpha: float) -> tuple[float, float]:
    lx, ly, lz = DIM
    vol, surf = lx * ly * lz, 2 * (lx * ly + lx * lz + ly * lz)
    k = 24 * math.log(10) * vol / (C * surf)
    return k / alpha, k / -math.log(1 - alpha)


def measured(alpha: float, order: int) -> float:
    room = pra.ShoeBox(
        DIM,
        fs=FS,
        materials=pra.Material(alpha),
        max_order=order,
        air_absorption=False,
        use_rand_ism=False,
    )
    room.set_sound_speed(C)
    room.add_source([2.3, 3.1, 1.7])
    room.add_microphone(np.array([7.4, 5.2, 1.3]))
    room.compute_rir()
    return float(room.measure_rt60(decay_db=30)[0, 0])


def main() -> None:
    print(f"pyroomacoustics {pra.__version__}, room {DIM} m, fs {FS} Hz, c {C} m/s, T30 fit")
    for target in (0.5, 1.0, 2.0):
        alpha, order = pra.inverse_sabine(target, DIM, c=C)
        sab, eyr = closed_form(alpha)
        t = measured(alpha, order)
        print(
            f"alpha {alpha:.4f} order {order:3d}: ISM {t:.3f} s, Sabine {sab:.3f} s "
            f"({t / sab - 1:+.1%}), Eyring {eyr:.3f} s ({t / eyr - 1:+.1%})"
        )


if __name__ == "__main__":
    main()
