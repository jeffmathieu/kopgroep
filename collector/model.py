"""Win chances. Learned from finished races, never typed in by hand.

Each rider gets ten numbers before a race: recent form, form over the year,
results in races that suit the same riders (total and average), peak level, the
record in this very race over the years, average result per start (long and short term),
level in the other discipline, and how well they have done over the years in
this race and in races that suit the same riders. Elite cyclo-cross leaves out
the totals: they reward riding every week, and badly underrated road stars who
race a few crosses. A softmax over the start list turns them into chances, with weights
fitted on past races and checked on races the fit has not seen.
"""
import datetime as dt, math
from collections import defaultdict

CLASS = {"1.UWT": 1, "CM": 1.1, "1.Pro": .55, "1.1": .3, "1.2": .14, "CN": .22, "CC": .35, "1.2U": .14, "1.Ncup": .25,
         "2.UWT": 1, "2.Pro": .5, "2.1": .3, "2.2": .12, "2.2U": .13, "2.Ncup": .22, "CDM": 1, "C1": .6, "C2": .25, "BEL": .08}


def v(rank):
    return 1 / (1 + .35 * (rank - 1)) if rank and rank <= 40 else 0


def ordinal(iso):
    return dt.date.fromisoformat(iso).toordinal()


class History:
    """Every result of every rider in one discipline."""

    def __init__(self, races):
        self.events, self.by, self.memo = [], defaultdict(list), {}
        self.other = None      # the same riders in the other discipline
        self.career = self     # the same results plus the bigger races of earlier seasons
        for r in races:
            w = CLASS.get(r["cls"], .1) * (.4 if r["cat"] != "ME" and r["cls"] in ("CDM", "C1", "C2", "CM", "CC", "CN") else 1)
            if r["kind"] == "stage":
                for s in r["stages"]:
                    self.add(r, s["rows"], s["date"], w * .5, s["label"])
                if r.get("rows"):
                    self.add(r, r["rows"], r["end"], w, "GC")
            else:
                self.add(r, r["rows"], r["start"], w, "")
        for h in self.by.values():
            h.sort(key=lambda x: x[0])

    def add(self, race, rows, date, w, label):
        vec = {key(x): v(x[0]) for x in rows if v(x[0])}
        n = len(self.events)
        self.events.append({"race": race, "label": label, "date": date, "vec": vec, "w": w, "norm": math.sqrt(sum(a * a for a in vec.values())) or 1})
        d = ordinal(date)
        for x in rows:
            self.by[key(x)].append((d, n, w * v(x[0]), x))


def key(row):
    return (row[1], row[6] or 0)


def strength(hist, k, day):
    """Recent form, form over the year and peak level; the same for every race on a day, so remembered."""
    got = hist.memo.get((k, day))
    if got is None:
        recent = year = 0.0
        runs = []
        for d, _, p, _ in hist.by.get(k, ()):
            if d >= day:
                break
            if p:
                age = day - d
                recent += p * .5 ** (age / 40)
                year += p * .5 ** (age / 240)
                runs.append(p * .5 ** (age / 300))
        got = hist.memo[k, day] = (recent, year, sum(sorted(runs, reverse=True)[:5]) / 5)
    return got


def over_the_years(career, riders, day, past):
    """Average result in earlier editions of this race and in races where the same riders do well.
    `past` is [(years ago, rows)]; results fade slowly, so a specialist stays a specialist."""
    best, sim, out = defaultdict(float), defaultdict(float), {}
    for years, rows in past:
        for x in rows:
            if v(x[0]):
                best[key(x)] += v(x[0]) * .8 ** (years - 1)
    size = math.sqrt(sum(a * a for a in best.values())) or 1
    for k, a in best.items():
        for d, n, _, _ in career.by.get(k, ()):
            if d >= day:
                break
            sim[n] += a * career.events[n]["vec"].get(k, 0)
    for n in sim:
        sim[n] = (sim[n] / (size * career.events[n]["norm"])) ** 2
    for k in riders:
        s = w = 0.0
        for d, n, p, _ in career.by.get(k, ()):
            if d >= day:
                break
            if n in sim:
                f = sim[n] * .5 ** ((day - d) / 900)
                s, w = s + f * p, w + f * career.events[n]["w"]
        out[k] = math.log(.02 + s / (w + .3))
    return out


def features(hist, riders, day, prev_rows, past=()):
    """Ten numbers per rider, using only results from before `day`."""
    years = over_the_years(hist.career, riders, day, past)
    own = defaultdict(float)       # the record in this very race: every good edition adds to it
    for ago, rows in past:
        for x in rows:
            own[key(x)] += v(x[0]) * .85 ** (ago - 1)
    prev = {key(x): v(x[0]) for x in prev_rows or [] if v(x[0])}
    pn = math.sqrt(sum(a * a for a in prev.values())) or 1
    sim = defaultdict(float)
    for k, a in prev.items():
        for d, n, _, _ in hist.by.get(k, ()):
            if d < day:
                sim[n] += a * hist.events[n]["vec"].get(k, 0)
    # Squaring makes races that suit the same riders count far more than vaguely similar ones.
    for n in sim:
        sim[n] = (sim[n] / (pn * hist.events[n]["norm"])) ** 2
    out = {}
    for k in riders:
        suit, met = 0.0, .25
        for d, n, p, x in hist.by.get(k, ()):
            if d >= day:
                break
            if n in sim and x[0]:
                s = sim[n] * .5 ** ((day - d) / 300)
                suit += s * p
                met += s * hist.events[n]["w"]
        recent, year, peak = strength(hist, k, day)
        out[k] = [math.log(.05 + recent), math.log(.05 + year), math.log(.02 + suit), math.log(.02 + suit / met), math.log(.03 + peak), min(own.get(k, 0), 3)]
        a, b = per_start(hist, k, day)
        other = strength(hist.other, k, day)[2] if hist.other and k in hist.other.by else 0
        out[k] += [math.log(.03 + a), math.log(.03 + b), math.log(.05 + other), years[k]]
    return out


NF = 10
USUAL, YOUNG, CROSS = (0, 1, 4, 5, 9), (0, 1, 2, 3, 4, 5), (3, 4, 5, 6, 7, 8, 9)


def per_start(hist, k, day):
    """Average result per start, over some months and over some weeks."""
    got = hist.memo.get((k, day, "avg"))
    if got is None:
        s = w = near = nw = 0.0
        for d, n, p, _ in hist.by.get(k, ()):
            if d >= day:
                break
            weight, long, short = hist.events[n]["w"], .5 ** ((day - d) / 120), .5 ** ((day - d) / 20)
            s, w, near, nw = s + p * long, w + weight * long, near + p * short, nw + weight * short
        got = hist.memo[k, day, "avg"] = (s / (w + .35), near / (nw + .35))
    return got


def softmax(u):
    m = max(u)
    e = [math.exp(x - m) for x in u]
    s = sum(e)
    return [x / s for x in e]


def dot(w, x):
    return sum(a * b for a, b in zip(w, x))


def fit(samples, cols=USUAL, steps=140, l2=.02):
    """samples: [(matrix, indices of 1st, 2nd, 3rd)]. Learns who finishes in front of whom."""
    w = [.25 if j in cols else 0 for j in range(NF)]
    if not samples:
        return w
    speed = [0.0] * NF
    for _ in range(steps):
        g, n = [0.0] * NF, 0
        for X, top in samples:
            e = [math.exp(sum(w[j] * x[j] for j in cols)) for x in X]
            total, mean = sum(e), {j: sum(q * x[j] for q, x in zip(e, X)) for j in cols}
            for t in top:      # the winner against everyone, then second against the rest, then third
                for j in cols:
                    g[j] += X[t][j] - mean[j] / total
                    mean[j] -= e[t] * X[t][j]
                total -= e[t]
                n += 1
        for j in cols:
            speed[j] = .8 * speed[j] + g[j] / n - l2 * w[j]
            w[j] += .25 * speed[j]
    best = max((.5 + .05 * i for i in range(31)), key=lambda t: sum(math.log(softmax([t * dot(w, x) for x in X])[top[0]]) for X, top in samples))
    return [a * best for a in w]


def sample(hist, race, prev, lead=0, past=()):
    riders = [key(x) for x in race["rows"]]
    podium = [key(x) for x in race["rows"] if x[0] in (1, 2, 3)][:3]
    if len(podium) < 3 or len(riders) < 15:
        return None
    f = features(hist, riders, ordinal(race["start"]) - lead, prev["rows"] if prev else None, past)
    keep = sorted(f, key=lambda k: -(f[k][1] + f[k][3] + f[k][4] + 2 * f[k][6]))[:50]
    keep += [k for k in podium if k not in keep]
    return [f[k] for k in keep], [keep.index(k) for k in podium]


def train(hist, races, prev_of, lead=0, cols=USUAL, past_of={}):
    """Weights, plus how well they did on races left out of the fit.

    `lead` is how many days beforehand we look: far-off races get weights of their own,
    because today's form says little about them.
    """
    s = [x for x in (sample(hist, r, prev_of.get(r["id"]), lead, [(y, q["rows"]) for y, q in past_of.get(r["id"], ())]) for r in races) if x]
    hit = {1: 0, 3: 0, 5: 0}
    said = loss = 0.0
    for fold in (0, 1):
        w = fit([x for i, x in enumerate(s) if i % 2 != fold], cols)
        for X, top in (x for i, x in enumerate(s) if i % 2 == fold):
            p = softmax([dot(w, x) for x in X])
            order = sorted(range(len(p)), key=lambda i: -p[i])
            said += p[order[0]]
            loss -= math.log(p[top[0]])
            for n in hit:
                hit[n] += top[0] in order[:n]
    n = max(len(s), 1)
    return fit(s, cols), {"races": len(s), "top1": round(100 * hit[1] / n), "top3": round(100 * hit[3] / n), "top5": round(100 * hit[5] / n), "said1": round(100 * said / n), "loss": round(loss / n, 3)}
