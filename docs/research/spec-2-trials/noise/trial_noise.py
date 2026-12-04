"""Noisy 1-D search: f(x) = (x-3)^2 + N(0, 2^2) per replication, x integer in 0..10, minimise.

Mimics the Ithax run model: each trial is a run of R replications (its mean is told to the
sampler); a repeated setting is not re-run (its stored mean is told again); the search stops
after BUDGET distinct settings (baseline x=8 first) or 10*BUDGET asks. Then one of:
  naive    best search-stage mean
  top3     today's confirmation: top 3 by search mean re-run with CONF fresh reps, best mean
  ocba     OCBA: CONF*3 fresh reps spread over every tried setting, 10 at a time
  bnk      Boesel-Nelson-Kim style clean-up: screen with the search data (Nelson et al. 2001
           screening, alpha0 = 0.025), then procedure KN (alpha1 = 0.025, delta = 0.5) on the
           survivors with fresh replications (first stage n0 = 10)
Noise is independent between settings (no common random numbers).
"""

import sys

import numpy as np
import optuna
from scipy import stats

optuna.logging.set_verbosity(optuna.logging.ERROR)
SD, BUDGET, CONF, DELTA = 2.0, 8, 30, 0.5


def f(x):
    return (x - 3) ** 2


def search(sampler_name, seed, R, rng):
    if sampler_name == "tpe":
        sampler = optuna.samplers.TPESampler(seed=seed)
    else:
        sampler = optuna.samplers.GPSampler(seed=seed, n_startup_trials=4)
    study = optuna.create_study(direction="minimize", sampler=sampler)
    study.enqueue_trial({"x": 8})
    data, asks = {}, 0
    while len(data) < BUDGET and asks < 10 * BUDGET:
        t = study.ask()
        asks += 1
        x = t.suggest_int("x", 0, 10)
        if x not in data:
            data[x] = list(f(x) + rng.normal(0, SD, R))
        study.tell(t, float(np.mean(data[x])))
    return data


def naive(data, rng):
    return min(data, key=lambda x: np.mean(data[x])), 0


def top3(data, rng):
    top = sorted(data, key=lambda x: np.mean(data[x]))[:3]
    conf = {x: f(x) + rng.normal(0, SD, CONF) for x in top}
    return min(conf, key=lambda x: conf[x].mean()), 3 * CONF


def ocba(data, rng, total=3 * CONF, step=10):
    obs = {x: list(f(x) + rng.normal(0, SD, 2)) for x in data}  # fresh, 2 each to start
    used = 2 * len(data)
    while used < total:
        m = {x: np.mean(v) for x, v in obs.items()}
        s = {x: max(np.std(v, ddof=1), 1e-6) for x, v in obs.items()}
        b = min(m, key=m.get)
        w = {x: (s[x] / max(abs(m[x] - m[b]), 1e-6)) ** 2 for x in m if x != b}
        w[b] = s[b] * np.sqrt(sum((w[x] / s[x]) ** 2 for x in m if x != b))
        tot = sum(len(v) for v in obs.values()) + step
        need = {x: w[x] / sum(w.values()) * tot - len(obs[x]) for x in m}
        for x in sorted(need, key=need.get, reverse=True)[:1]:
            obs[x] += list(f(x) + rng.normal(0, SD, step))
            used += step
    return min(obs, key=lambda x: np.mean(obs[x])), used


def bnk(data, rng, a0=0.025, a1=0.025):
    xs = list(data)
    k = len(xs)
    n = len(data[xs[0]])
    m = {x: np.mean(data[x]) for x in xs}
    v = {x: np.var(data[x], ddof=1) for x in xs}
    t = stats.t.ppf((1 - a0) ** (1 / (k - 1)), n - 1)
    keep = [
        i for i in xs if all(m[i] <= m[j] + t * np.sqrt((v[i] + v[j]) / n) for j in xs if j != i)
    ]
    if len(keep) == 1:
        return keep[0], 0
    k, n0 = len(keep), 10  # procedure KN (Kim and Nelson 2001), minimising, fresh replications
    eta = 0.5 * ((2 * a1 / (k - 1)) ** (-2 / (n0 - 1)) - 1)
    h2 = 2 * eta * (n0 - 1)
    obs = {x: list(f(x) + rng.normal(0, SD, n0)) for x in keep}
    S2 = {
        (i, j): np.var(np.array(obs[i]) - np.array(obs[j]), ddof=1)
        for i in keep
        for j in keep
        if i != j
    }
    alive, r, used = list(keep), n0, n0 * k
    while len(alive) > 1:
        mean = {x: np.mean(obs[x]) for x in alive}
        alive = [
            i
            for i in alive
            if all(
                mean[i] <= mean[j] + max(0, DELTA / (2 * r) * (h2 * S2[i, j] / DELTA**2 - r))
                for j in alive
                if j != i
            )
        ]
        if len(alive) > 1:
            for x in alive:
                obs[x].append(f(x) + rng.normal(0, SD))
                used += 1
            r += 1
    return alive[0], used


def main(sampler_name, R, seeds):
    res = {name: [] for name in ("naive", "top3", "ocba", "bnk")}
    for seed in range(seeds):
        rng = np.random.default_rng(seed)
        data = search(sampler_name, seed, R, rng)
        for name, fn in (("naive", naive), ("top3", top3), ("ocba", ocba), ("bnk", bnk)):
            x, extra = fn(data, np.random.default_rng(10_000 + seed))
            res[name].append((x == 3, f(x), extra, 3 in data))
    tried3 = np.mean([r[3] for r in res["naive"]])
    print(
        f"{sampler_name} R={R} budget={BUDGET} seeds={seeds}: optimum x=3 tried in {tried3:.0%} of searches;"
        f" search reps {BUDGET * R}"
    )
    for name, rows in res.items():
        ok, reg, extra, _ = zip(*rows)
        print(
            f"  {name:6s} returned x=3 {np.mean(ok):5.0%}  mean true regret {np.mean(reg):.3f}"
            f"  extra reps mean {np.mean(extra):6.1f} median {np.median(extra):6.1f} max {max(extra)}"
        )


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
