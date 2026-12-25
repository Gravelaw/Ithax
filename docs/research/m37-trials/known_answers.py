"""The published answers of docs/research/m37-machine-parts.md, worked out from their formulas.
Run with `python docs/research/m37-trials/known_answers.py`."""

import math

# NASA RP-1123, "Application Example", pages 18 and 19: SAE 1045 steel, 100,000 cycles.
SCHEDULE = [(2000, 15_000), (1500, 35_000), (1000, 50_000)]


def shaft(guess: float, schedule: list[tuple[float, float]]) -> tuple[float, float, float]:
    held = 323e6 * math.sqrt(1 - 77.8 * (3000 / (guess**3 * 634e6)) ** 2)
    limit = 0.4 * held
    slope = math.log10(1227e6 / limit) / 6
    moment = math.fsum(n / 1e6 * m ** (1 / slope) for m, n in schedule) ** slope
    return held, slope, (32 * 2 / (math.pi * limit) * moment) ** (1 / 3)


print("shaft: limit, slope, diameter", *shaft(0.055, SCHEDULE))
print("shaft: diameter, the largest moment alone", shaft(0.055, SCHEDULE[:1])[2])
again = 0.055
for _ in range(50):
    again = shaft(again, SCHEDULE)[2]
print("shaft: the diameter that gives itself", again)
for _ in range(50):
    again = shaft(again, SCHEDULE[:1])[2]
print("shaft: the same, the largest moment alone", again)

# NASA TM-20250005284, Appendix C and Table J.2: a countersunk 3/8 in bolt, inches and pounds.
HOLE, SLOPE = 0.3835, math.tan(math.radians(30))


def frustum(modulus: float, small: float, thick: float) -> float:
    grown = 2 * thick * SLOPE + small
    ratio = (grown - HOLE) * (small + HOLE) / ((grown + HOLE) * (small - HOLE))
    return math.pi * modulus * HOLE * SLOPE / math.log(ratio)


parts, small = [], 0.54375
for modulus, thick in ((1.06e7, 0.21), (1.06e7, 0.21), (1.06e7, 0.05), (2.9e7, 0.5675)):
    parts.append(frustum(modulus, small, thick))
    small += 2 * thick * SLOPE
small, below = 0.575, []
for modulus, thick in ((2.91e7, 0.078), (2.9e7, 0.75), (2.9e7, 0.1825)):
    below.append(frustum(modulus, small, thick))
    small += 2 * thick * SLOPE
clamped = 1 / math.fsum(1 / one for one in parts + below)
enters = clamped * math.fsum(1 / one for one in [*parts[1:], below[2]])
share = enters * 1_557_000 / (clamped + 1_557_000)
print("bolt: joint stiffness, load introduction", clamped, enters)
print("bolt: bolt load, clamp load", 3000 + 2500 * share, 3000 - 2500 * (1 - share))
print("bolt: preload of 400 ft-lb", 400 * 12 / (0.15 * 0.875))

# IIT Madras, Machine Design II, lecture 9, problems 1 and 2: 18 and 36 teeth, module 2.5 mm.
speed = math.pi * 45 * 1720 / 60_000
dynamic = (50 + math.sqrt(200 * speed)) / 50
raised = dynamic * 1.25 * 1.6
print("gear: speed, dynamic factor", speed, dynamic)
for name, shape, strength in (("pinion", 0.338, 150.7), ("gear", 0.385, 134.6)):
    print("gear: bending load,", name, strength / 1.5 / (raised / (35 * 2.5 * shape)))
print("gear: bending power", 150.7 / 1.5 / (raised / (35 * 2.5 * 0.338)) * speed / 1000)
form = math.sin(math.radians(20)) * math.cos(math.radians(20)) / 2 * 2 / 3
unit = 191 * math.sqrt(raised / (35 * 45 * form))
print("gear: form factor, stress of 1 N", form, unit)
print("gear: contact load, power", (954 / 1.2 / unit) ** 2, (954 / 1.2 / unit) ** 2 * speed / 1000)

# NASA RP-1152, section 5.1, pages 35 to 37: two gears of 28 teeth, 149 kW at 10,000 rpm.
angle, module, teeth = math.radians(20), 25.4 / 8, 28
pitch = teeth * module / 2
base, tip = pitch * math.cos(angle), pitch + module
load = 149_000 / (10_000 * 2 * math.pi / 60) / base * 1000
path = 2 * math.sqrt(tip**2 - base**2) - 2 * pitch * math.sin(angle)
step = 2 * math.pi * base / teeth
start = (2 * pitch * math.sin(angle) - math.sqrt(tip**2 - base**2)) / base
light, heavy = (path - step) / base, (2 * step - path) / base
length = base * heavy * (start + light + heavy / 2)
curve = 2 / pitch / math.sin(angle)
life = 6.44e9 * load**-4.3 * 9.52**3.9 * curve**-5 * length**-0.4
print("tooth: load, path, base pitch", load, path, step)
print("tooth: length, curvature, millions of cycles", length, curve, life)

# IIT Bombay, ME 206, Rolling, slides 24 to 26: 75 to 60 mm, 250 mm wide, rolls of 750 mm.
flow = 1100 * math.log(75 / 60) ** 0.14 / 1.14
arc = math.sqrt(0.375 * 0.015)
force = arc * 0.25 * 2 / math.sqrt(3) * flow * (1 + 0.2 * arc / (2 * 0.0675))
print("rolling: flow stress, force, power", flow, force, math.pi * force * arc * 100 / 60)

# Nascimento and others (2016), Tables 1 to 3: 0.355 to 0.252 mm, rolls of 277.5 mm.
for case in (10272.04, 17702.40):
    flat = 277.5 * (1 + 16 * (1 - 0.3**2) / (math.pi * 210e3) * case / (0.355 - 0.252))
    print("rolling: flattened radius, contact length", flat, math.sqrt(flat * 0.103))

# IIT Guwahati, Plastic Working of Metallic Materials, lecture 23: 4 to 3.3 mm, rolls of 500 mm.
ratio = math.sqrt(250 / 3.3)
entry = 2 * ratio * math.atan(ratio * math.sqrt(0.7 / 250))
neutral = (entry - math.log(4 / 3.3) / 0.06) / 2
print("rolling: entry, neutral, angle", entry, neutral, math.tan(neutral / ratio / 2) / ratio)
