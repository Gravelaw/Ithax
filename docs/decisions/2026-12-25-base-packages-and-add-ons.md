# Which packages go in the base, and which are add-ons

## Status

Accepted, 2026-12-25, with the second round of the expert council. It corrects `2026-12-17-planning-workbench.md`
on OR-Tools and forecasting. The licence remarks are flags for the owner, not legal advice.

## Context

The owner asked the council to revisit "add when needed" and "do not bundle". Each package was resolved
against today's locked versions and measured
(`docs/research/council-2026-12-25/coverage/addons.md`).

## Decision

- **A package goes in the base** when its newest version fits the locked versions on Linux and Windows, it adds
  under 100 MB unpacked, it needs no system library, compiler or network, and a milestone uses it.
  Otherwise it is an add-on, or refused.
- **Base, each with its milestone:** scikit-learn, pyDOE and SALib (M26), OR-Tools (M31), PyVRP (M33),
  statsmodels (M34, or M36 if that is first), WNTR (M41), MuJoCo (M25a) and FMPy (M25). WNTR and the later
  packages are measured by the same rule before they are added.
- **Add-ons (M51, spec 9):** Gmsh, CalculiX, code\_aster `nompi`, OpenModelica, and later BoTorch on PyTorch's
  CPU build.
- **Refused for now:** smt, sktime, Ax, BoFire, and any CUDA or ParMETIS build. ONNX Runtime too: its own
  privacy text says that it sends usage data by default, on Linux as well.
- **OR-Tools runs in a process of its own.** Importing CP-SAT loads CBC, CLP and other COIN-OR libraries. CBC is
  EPL-2.0, read from another build's package, and spec 1's rule allows that only in a separate process.
- **Forecasting uses statsmodels, not statsforecast.** Ithax may compare the AICc that the engine reports over a
  fixed list of ETS forms. It never computes the likelihood or searches the smoothing constants itself,
  so guide rule 7 holds. The gate on the M4 series decides, with its tolerance set before the run.
- **Budget for the base:** 350 MB to download and 1,000 MB unpacked, checked by the package build. The seven
  packages first measured would pass the second figure by about 94 MB, so test folders and unused parts are trimmed.
- **Add-ons come only from their publishers.** Ithax hosts no copy.

## Consequences

- M31's and M34's rows, #625 and #628 now say this.
- The first council report's lines on FMPy and statsforecast are corrected there.

## Dependencies added

None yet.
