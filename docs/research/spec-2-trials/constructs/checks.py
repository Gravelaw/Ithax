"""D11 check formulas: closed forms against small independent simulations (not Ithax)."""

import math
import random


def bd(lam, death, nmax=400):
    """Birth-death stationary distribution, birth rates lam(n), death rates death(n)."""
    w = [1.0]
    for n in range(1, nmax):
        w.append(w[-1] * lam(n - 1) / death(n))
    s = sum(w)
    return [x / s for x in w]


def ctmc_sim(lam, death, T, seed):
    """Simulate a birth-death chain; return time-average distribution and counts."""
    r = random.Random(seed)
    n = 0
    t = 0.0
    occ = {}
    while t < T:
        a = lam(n)
        d = death(n) if n > 0 else 0.0
        tot = a + d
        dt = r.expovariate(tot)
        occ[n] = occ.get(n, 0) + min(dt, T - t)
        t += dt
        n = n + 1 if r.random() < a / tot else n - 1
    return {k: v / T for k, v in occ.items()}


print("1a. M/M/1+M (Erlang-A, n=1): lam=1, mu=1, theta=0.5")
lam, mu, th = 1.0, 1.0, 0.5
p = bd(lambda n: lam, lambda j: mu + (j - 1) * th)
EQ = sum((j - 1) * p[j] for j in range(1, len(p)))
pab = th * EQ / lam
print(
    f"   P0={p[0]:.6f} E[Q]={EQ:.6f} P(Ab)=theta*E[Q]/lam={pab:.6f} 1-mu(1-P0)/lam={1 - mu * (1 - p[0]) / lam:.6f} E[W]=E[Q]/lam={EQ / lam:.6f}"
)


# event simulation with explicit patience per customer (FIFO)
def sim_erlang_a(T, seed):
    r = random.Random(seed)
    t = 0.0
    q = []
    busy_until = None
    arr = ab = 0
    nxt = r.expovariate(lam)
    while t < T:
        # next event: arrival, service end, or earliest deadline in queue
        cands = [(nxt, "a")]
        if busy_until is not None:
            cands.append((busy_until, "s"))
        if q:
            cands.append((min(q), "r"))
        t, kind = min(cands)
        if kind == "a":
            arr += 1
            nxt = t + r.expovariate(lam)
            if busy_until is None:
                busy_until = t + r.expovariate(mu)
            else:
                q.append(t + r.expovariate(th))
        elif kind == "s":
            if q:
                q.pop(0)
                busy_until = t + r.expovariate(mu)
            else:
                busy_until = None
        else:
            q.remove(min(q))
            ab += 1
    return ab / arr


sims = [sim_erlang_a(200000, s) for s in range(5)]
print(
    f"   simulated P(Ab), 5 reps of 200000: mean {sum(sims) / 5:.4f} values {[round(x, 4) for x in sims]}"
)

print("1b. M/M/1/K: lam=1, mu=1.25, K=5 (K in system)")
lam, mu, K = 1.0, 1.25, 5
rho = lam / mu
pK = (1 - rho) * rho**K / (1 - rho ** (K + 1))
print(f"   P_K=(1-rho)rho^K/(1-rho^(K+1))={pK:.6f}")
occ = ctmc_sim(lambda n: lam if n < K else 0.0, lambda n: mu, 200000, 1)
print(f"   simulated time fraction at K (=loss by PASTA): {occ.get(K, 0):.4f}")

print("1c. balking b_n=1/(n+1) (join prob), lam=1, mu=1: birth-death gives Poisson(lam/mu)")
lam, mu = 1.0, 1.0
p = bd(lambda n: lam / (n + 1), lambda n: mu)
pois = [math.exp(-1) / math.factorial(n) for n in range(6)]
pbalk = sum(p[n] * (1 - 1 / (n + 1)) for n in range(len(p)))
print(
    f"   p0..p3 {[round(x, 6) for x in p[:4]]} Poisson {[round(x, 6) for x in pois[:4]]} P(balk)={pbalk:.6f} (join prob (1-e^-rho)/rho, so balk = e^-1 = {math.exp(-1):.6f})"
)
# n is the number in the system (in service and waiting). Indexed by the number waiting,
# max(n - 1, 0), the same b gives another answer (review of PR #305):
pw = bd(lambda n: lam / (max(n - 1, 0) + 1), lambda n: mu)
pbalk_w = sum(pw[n] * (1 - 1 / (max(n - 1, 0) + 1)) for n in range(len(pw)))
print(
    f"   indexed by the number waiting instead: P(balk)={pbalk_w:.6f} (1/(1+e) = {1 / (1 + math.e):.6f})"
)

print("2a. assembly, deterministic: A every 1 min (2 per kit), B every 1.5 min (1 per kit)")


def assemble(T, gaps, qty):
    stock = {k: 0 for k in gaps}
    nxt = {k: g for k, g in gaps.items()}
    kits = 0
    while True:
        k = min(nxt, key=nxt.get)
        t = nxt[k]
        if t > T:
            break
        stock[k] += 1
        nxt[k] = t + gaps[k]
        while all(stock[j] >= qty[j] for j in qty):
            for j in qty:
                stock[j] -= qty[j]
            kits += 1
    return kits, stock


kits, st = assemble(6000, {"A": 1.0, "B": 1.5}, {"A": 2, "B": 1})
print(
    f"   identity rate=min(1/2, 1/1.5)=0.5/min -> 3000 kits in 6000 min; run: {kits} kits, left {st}"
)
print(
    "2b. assembly, Poisson A and B rate 1 each, 1 of each per kit, instant assembly (Harrison 1973 unstable)"
)
for T in (1000, 10000):
    ds = []
    for s in range(200):
        r = random.Random(s)
        na = nb = 0
        t = 0.0
        # number of arrivals by T: Poisson; use exponential gaps
        ta = r.expovariate(1)
        tb = r.expovariate(1)
        while ta < T:
            na += 1
            ta += r.expovariate(1)
        while tb < T:
            nb += 1
            tb += r.expovariate(1)
        ds.append(abs(na - nb))
    print(
        f"   T={T}: mean parts waiting |NA-NB| over 200 reps {sum(ds) / len(ds):.1f}; sqrt(4T/pi)={math.sqrt(4 * T / math.pi):.1f}"
    )

print("3. (R,S), Poisson demand lam=5/day, R=1 day, L=2 days constant, S=20, backorders")
lam, R, L, S = 5.0, 1.0, 2.0, 20


def pmf(m, k):
    return math.exp(-m + k * math.log(m) - math.lgamma(k + 1))


def exc(m, S):
    return sum((k - S) * pmf(m, k) for k in range(S + 1, 120))


P2 = 1 - (exc(lam * (R + L), S) - exc(lam * L, S)) / (lam * R)
# time-average on hand: net stock at time u after an order arrives = S - D(L+u), u~U(0,R)
N = 2000
onh = (
    sum(
        sum(max(S - k, 0) * pmf(lam * (L + (i + 0.5) * R / N), k) for k in range(0, S + 1))
        for i in range(N)
    )
    / N
)
print(f"   P2 (3.10) = {P2:.6f}; E[on hand] = {onh:.4f}")


def sim_rs(days, seed):
    r = random.Random(seed)
    t = 0.0
    net = S
    pipe = []
    demand = filled = 0
    area = 0.0
    nr = 0.0
    nxt = r.expovariate(lam)
    while t < days:
        ev = min([nxt, nr] + [d for d, _ in pipe])
        area += max(net, 0) * (ev - t)
        t = ev
        if pipe and ev == min(d for d, _ in pipe):
            d, q = min(pipe)
            pipe.remove((d, q))
            net += q
        elif ev == nr:
            pos = net + sum(q for _, q in pipe)
            if S - pos > 0:
                pipe.append((t + L, S - pos))
            nr = t + R
        else:
            demand += 1
            filled += net > 0
            net -= 1
            nxt = t + r.expovariate(lam)
    return filled / demand, area / t


res = [sim_rs(200000, s) for s in range(3)]
print(
    f"   simulated (3 reps x 200000 days): fill {[round(a, 4) for a, _ in res]} on hand {[round(b, 3) for _, b in res]}"
)

print(
    "4. partial availability, saturated server: rate 1/min at full speed, exp service, preempt-resume"
)
states = [("up", 90.0, 1.0), ("degraded", 20.0, 0.5), ("down", 10.0, 0.0)]
print(
    f"   rate = sum(m_i f_i)/sum(m_i) = {sum(m * f for _, m, f in states) / sum(m for _, m, _ in states):.6f} per min"
)


def sim_pa(T, seed):
    r = random.Random(seed)
    t = 0.0
    done = 0
    work = r.expovariate(1.0)
    i = 0
    while t < T:
        dur = r.expovariate(1 / states[i][1])
        f = states[i][2]
        end = min(t + dur, T)
        cap = (end - t) * f
        while cap >= work:
            cap -= work
            done += 1
            work = r.expovariate(1.0)
        work -= cap
        t = end
        i = (i + 1) % 3
    return done / T


print(f"   simulated, 3 reps x 1e6 min: {[round(sim_pa(1e6, s), 4) for s in range(3)]}")
