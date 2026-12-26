"""Key moments from a motion-energy curve (stages\\timing.py makes the curve).

E[i] is the motion between frames i-1 and i (E[0] = 0). Frames are clip frames (0 = the trim's first frame). Every moment has a
confidence 0..1: how clearly the curve shows it (a person or AI checks timing.png before trusting a low one).

    combat / tool   windup_start, strike [a, b] (the fastest 2-4 frame stretch), hit (= b, where the fast stretch ends),
                    recovery_end (the next move starts, or the motion has died down)
                    tuned on 11 moves with known timing (Work\\combat\\moves.md): hit within 2 frames on 9 of 11 (mean error
                    1.5), recovery end on 11 of 11 (1.3); the wind-up start is the weakest (mean error 3.8: after a roll
                    or a previous move it is ambiguous)
    locomotion      period (frames per cycle, autocorrelation; one cycle = two steps), contacts (energy minima one step apart)
    emote / pet     start, peak (the main pose: where the biggest burst comes to rest), end, holds, peaks
"""
import numpy as np


def _levels(E):
    t = E[1:] if len(E) > 1 else E
    base = float(np.percentile(t, 20)) if len(t) else 0.0
    pk = float(t.max()) if len(t) else 0.0
    return base, pk


def runs(mask):
    """[(a, b)] index runs where mask is True (inclusive)"""
    out, a = [], None
    for i, m in enumerate(list(mask) + [False]):
        if m and a is None:
            a = i
        elif not m and a is not None:
            out.append((a, i - 1))
            a = None
    return out


def strike(E, fps=30.0):
    """the fastest stretch: the peak transition (a mild preference for the middle of the trim, and against the trim's first and last
    two transitions, where the fall-off is not seen), grown to 2-4 frames (at 30 fps) while the energy stays >= 70% of the peak,
    later frames first -> (first transition, last transition, confidence)"""
    n = len(E)
    if n < 4:
        return 1, max(1, n - 1), 0.0
    base, pk = _levels(E)
    lo_w, hi_w = max(2, round(2 * fps / 30)), max(2, round(4 * fps / 30))
    mid = (n - 1) / 2.0
    score = [-1.0] + [E[p] * (1 - 0.3 * abs(p - mid) / (n / 2.0)) * (0.7 if p <= 1 or p >= n - 2 else 1.0) for p in range(1, n)]
    p = int(np.argmax(score))
    a = b = p
    lim = 0.7 * E[p]
    while b - a + 1 < hi_w:
        if b + 1 < n and E[b + 1] >= lim:
            b += 1
        elif a - 1 >= 1 and E[a - 1] >= lim:
            a -= 1
        else:
            break
    while b - a + 1 < lo_w and (a > 1 or b < n - 1):
        if a > 1 and (b + 1 >= n or E[a - 1] >= E[b + 1]):
            a -= 1
        else:
            b += 1
    m = float(E[a:b + 1].mean())
    outside = np.concatenate([E[1:max(1, a - 2)], E[min(n, b + 3):]])
    second = float(outside.max()) if len(outside) else 0.0
    prom = (m - base) / (m + 1e-9)
    unique = 1.0 - min(1.0, second / (m + 1e-9))
    return a, b, round(float(np.clip(0.5 * prom + 0.6 * unique, 0, 1)), 2)


def combat(E, fps=30.0):
    n = len(E)
    base, pk = _levels(E)
    rest = base + 0.25 * (pk - base)
    a, b, conf = strike(E, fps)
    s0, hit = a - 1, b
    out = {"strike": {"frames": [s0, hit], "confidence": conf}, "hit": {"frame": hit, "confidence": conf}}
    # wind-up: back from the strike down its ramp to the dip before it (the cocked pose), over a short hold there, then over the
    # wind-up motion to the still frame where it began
    i = s0
    while i > 1 and E[i - 1] <= E[i]:
        i -= 1
    hold = 0
    while i >= 1 and E[i] < rest and hold < round(3 * fps / 30):
        i, hold = i - 1, hold + 1
    moved = 0
    while i >= 1 and E[i] >= rest:
        i, moved = i - 1, moved + 1
    max_w = round(15 * fps / 30)
    if moved == 0:
        ws, wc = i + 1 if i < s0 else s0, 0.3                         # still before the strike: no wind-up seen
    elif i >= 1:
        quiet, j = 0, i
        while j >= 1 and E[j] < rest:
            j, quiet = j - 1, quiet + 1
        ws, wc = i, 0.75 if quiet >= 2 else 0.55                      # frame i: the last still frame before the wind-up moves
    else:                                                             # it moves all the way back to the trim start: the dip
        lo, hi_ = max(1, s0 - hold - max_w), s0 - hold - 1            # between the earlier motion and the wind-up
        ws = lo + int(np.argmin(E[lo:hi_])) if hi_ > lo else 0
        wc = 0.4 if hi_ > lo else 0.2
    if s0 - ws > max_w:
        lo = s0 - max_w
        ws = lo + int(np.argmin(E[lo:s0 - 1])) if s0 - 1 > lo else lo
        wc = min(wc, 0.45)
    out["windup_start"] = {"frame": int(max(0, min(ws, s0))), "confidence": round(wc, 2)}
    # recovery: after the follow-through (the motion right after the hit) comes a quiet stretch; the move ends where the last burst
    # of motion inside the trim begins (a combo's next move, or a step the trim cut), looking at most 24 frames (30 fps) past the
    # hit; with no burst after the quiet, where the motion died down
    w_end = min(n - 1, hit + round(24 * fps / 30))
    thr = max(rest, 0.5 * pk)
    q = hit + 1
    while q <= w_end and E[q] >= rest:
        q += 1
    if q > w_end:
        end, rc = w_end, (0.2 if hit >= n - 1 else 0.3)               # still moving where the trim (or the window) ends
    else:
        starts = [j for j in range(q + 1, w_end + 1) if E[j] >= thr and E[j - 1] < thr]
        if starts:
            end, rc = starts[-1] - 1, (0.65 if (E[starts[-1]:w_end + 1] >= thr).all() else 0.55)
        else:
            j = w_end
            while j > q and E[j] < rest:
                j -= 1
            end, rc = max(j, q - 1), (0.6 if w_end - j >= 2 else 0.4)
    out["recovery_end"] = {"frame": int(min(n - 1, max(end, hit))), "confidence": round(rc, 2)}
    out["levels"] = {"base": round(base, 3), "peak": round(pk, 3), "rest": round(rest, 3)}
    return out


def autocorr(x):
    x = np.asarray(x, float) - np.mean(x)
    d = np.correlate(x, x, "full")[len(x) - 1:]
    return d / (d[0] + 1e-9) * len(x) / np.maximum(1, len(x) - np.arange(len(x)))


def locomotion(E, fps=30.0, repeat=None):
    """step period from the energy (two steps per cycle), checked against how the silhouette repeats (repeat[lag]) when known"""
    n = len(E)
    lo, hi = max(3, round(6 * fps / 30)), min(n // 2, round(30 * fps / 30))
    out = {}
    if hi <= lo:
        out["period"] = {"frames": None, "confidence": 0.0, "why": "the trim is too short for a cycle (need 2+ steps)"}
        return out
    ac = autocorr(E[1:])
    k = lo + int(np.argmax(ac[lo:hi + 1]))
    conf = float(np.clip(ac[k], 0, 1))
    step = float(k)
    if 1 <= k < len(ac) - 1:                                          # parabolic peak: a fractional step
        y0, y1, y2 = ac[k - 1], ac[k], ac[k + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-9:
            step = k + float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5))
    cycle, why = 2 * step, "two steps per cycle"
    if repeat is not None and len(repeat) > 2 * k:
        if repeat[2 * k] > repeat[k] + 0.02:                          # mirrored at one step, alike after two: a gait cycle
            conf = min(1.0, conf + 0.1)
            why = "two steps per cycle (the silhouette repeats after two steps)"
        else:                                                         # alike every step: a hop, or a view that hides the sides
            conf *= 0.8
            why = "two steps per cycle assumed (the silhouette looks alike every step: check the period)"
    out["period"] = {"frames": round(cycle, 2), "step": round(step, 2), "confidence": round(conf, 2), "why": why}
    mins = [i for i in range(1, n - 1) if E[i] <= E[i - 1] and E[i] <= E[i + 1]]
    contacts, last = [], -1e9
    for i in sorted(mins, key=lambda i: E[i]):
        if all(abs(i - c) >= 0.6 * step for c in contacts):
            contacts.append(i)
    contacts = sorted(contacts)
    out["contacts"] = [{"frame": int(c), "side": "LR"[i % 2], "confidence": round(conf * 0.6, 2)} for i, c in enumerate(contacts)]
    out["contacts_note"] = "energy minima one step apart; the side (L first) is a convention: a silhouette cannot tell left from right"
    return out


def emote(E, fps=30.0):
    n = len(E)
    base, pk = _levels(E)
    rest = base + 0.25 * (pk - base)
    act = E >= rest
    act[0] = False
    on = int(np.argmax(act)) - 1 if act.any() else 0
    off = n - 1 - int(np.argmax(act[::-1])) if act.any() else n - 1
    holds = [(a, b) for a, b in runs(~act[1:]) if b - a + 1 >= max(2, round(3 * fps / 30))]
    holds = [(a + 1 - 1, b + 1) for a, b in holds]                     # transitions -> frames still from a to b
    peaks = [i for i in range(1, n) if E[i] >= 0.5 * pk and E[i] >= E[i - 1] and (i == n - 1 or E[i] >= E[i + 1])]
    top = int(np.argmax(E))
    after = [h for h in holds if h[0] >= top - 1]
    if after:
        pf, pc = after[0][0], 0.6
    else:
        j = top
        while j + 1 < n and E[j + 1] < E[j]:
            j += 1
        pf, pc = j, 0.4
    return {"start": {"frame": int(max(0, on)), "confidence": 0.6 if on > 0 else 0.3},
            "peak": {"frame": int(min(n - 1, pf)), "confidence": pc},
            "end": {"frame": int(min(n - 1, max(off, pf))), "confidence": 0.6 if off < n - 1 else 0.35},
            "holds": [[int(a), int(b)] for a, b in holds], "peaks": [int(p) for p in peaks],
            "levels": {"base": round(base, 3), "peak": round(pk, 3), "rest": round(rest, 3)}}


def find(kind, E, fps=30.0, repeat=None):
    E = np.asarray(E, float)
    if kind in ("combat", "tool"):
        return combat(E, fps)
    if kind == "locomotion":
        return locomotion(E, fps, repeat)
    return emote(E, fps)
