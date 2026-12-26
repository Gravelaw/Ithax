# What the calculators of machine parts and rolling answer

## Status

Accepted, 2026-12-25, M37 (#987, under #906). Each point is a reading: reversible, and the owner may
turn any into a question.

## Context

The M37 row names shafts, bolts, gears and cold rolling, each with a worked example read at its source.
Spec 7 lists more machine elements (bearings, springs, belts) and more rolling rows.
`docs/research/m37-machine-parts.md` names the examples.

## Decision

- **M37 builds what its row names**: shafts, bolts, gears and one cold pass. Bearings, springs and belts stay
  planned rows of spec 7.
- **The examples come from sources anyone may read** (NASA, open course notes, an open journal), so nothing waits
  for a purchased Shigley.
- **Inputs are in N, N·m, MPa, mm, kW and rpm**, named in each title. A choice of US units can be added later.
- **The strengths and the factors of a standard's tables are the user's to give**, and no answer claims
  that a standard is met (#312).
- **The verdict on a shaft, a joint and gear teeth compares with a factor of safety the user gives**: *yes* or *no*
  against it. A cold pass is held against the mill's force and power, where given, and the life of gears is a life,
  with no verdict. `not_shown` says what was left out of each.
- **A shaft's factor of safety is on the bending moments**, as NASA RP-1123 has it, not on the steady torque.
- **The load enters a bolted joint where the user says**, since it decides both the bolt's share and when the joint
  opens.
- **A cold pass has no strip tension**: no worked example was found. Tension lowers the force, so the
  force is the higher one, and the answer says so.
- **The torque's lever arm is half the length of contact unless the user gives another.** The worked example uses
  half, and it is the safe side: 0.4, which its course notes quote for cold strip, gives a fifth less torque and power.
- **The inlet film and Λ are not built**: the one source with numbers does not reproduce.
- **The Sketch rolling template is outside M37** (#993), as #906 says: it follows M26.

## Consequences

- Spec 7 gains "Calculators of machine parts and rolling"; spec 6's row of the template names #993.

## Dependencies added

None.

### Added while building

2026-12-26, #990:

- **What decides a gear's strength is the stress that leaves room for the least load**, not the one with the least
  factor of safety: contact stress grows with the root of the load.
- **`gear_life` refuses teeth that cannot be**: a gear's tip that would reach below the pinion's base circle, and teeth
  that come to a point. `gear_strength` does not, since its geometry factors may be those of corrected teeth, and says so.
- **1.9 pairs in contact is Ithax's own limit, not the source's.** The law counts the stretch of the tooth that carries
  the load alone, which shrinks to nothing at two pairs, so above 1.9 the answer says that the life is too long.

2026-12-26, #991:

- **Friction decides a cold pass too.** A pass whose reduction friction does not draw in, or that has no neutral
  point, cannot be made whatever the mill's force and power, so the verdict is *no* and names friction. Without a
  force or a power of the mill there is no *yes*.
- **Two limits on the flattened roll are Ithax's own, not a source's.** Hitchcock's formula takes the contact as a short
  arc of a round roll. A contact longer than half the roll's radius is refused, and beyond twice the roll's own
  radius the answer says that force and power are rough.
- **The forward slip is worked out from the volume that passes**, not from the usual short form, radius times angle squared
  over thickness: that form leaves out the cosine of the neutral angle, which counts for strip thick beside the roll.
