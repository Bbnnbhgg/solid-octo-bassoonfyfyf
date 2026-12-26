"""Dense poses: a clip sampled every half frame, corrected like an animator's correction layer, written back as keys.

Every fixer works on (frames, poses): poses[i] = {part: 4x4 joint Transform} at frames[i]. A correction is computed per sample,
then smoothed in time (envelope + Gaussian) so a fix never adds a pop, and applied to every sample. Authored keys keep their tags.
"""
import numpy as np

from ..core import clip as C, rigs as RG
import joint_check as JC  # noqa: E402


def sample(clip, rig, step=0.5):
    """-> frames (array), poses (list of {part: 4x4}) from the clip's curves"""
    tr = C.Track(clip, rig)
    n = C.meta(clip, rig)["frames"]
    frames = np.round(np.arange(0.0, n + 1e-6, step), 4)
    keyf = {round(float(f), 4) for f in tr.f}
    frames = np.array(sorted(set(frames.tolist()) | {f for f in keyf if 0 <= f <= n}))
    return frames, [tr.pose(float(f)) for f in frames], tr


def to_keys(clip, rig, frames, poses, tag="fix"):
    """dense keys (hermite through every sample); the original keys' tags stay on their frames"""
    old = {round(float(k["f"]), 4): k for k in clip["rigs"][rig]["keys"]}
    keys = []
    for f, P in zip(frames, poses):
        k0 = old.get(round(float(f), 4))
        tags = list(k0.get("tags", [])) if k0 else [tag]
        keys.append({"f": float(f), "interp": "hermite", "tags": tags, "pose": {p: C.pose_entry(T) for p, T in P.items()}})
    return keys


def world(rg, P):
    return RG.fk(rg, P)


def rotate_at_joint(rg, P, part, G, W=None):
    """turn `part` (and everything below it) by the world rotation G about its own joint"""
    j = RG.joint_of(rg, part)
    W = W or RG.fk(rg, P)
    R0 = (W[j["part0"]] @ JC.cf(j["c0"]))[:3, :3]
    L = R0.T @ G @ R0
    T = P[part].copy()
    T[:3, :3] = L @ T[:3, :3]
    T[:3, 3] = L @ T[:3, 3]
    P[part] = T
    return P


def envelope(x, reach=2, sigma=1.5):
    """a smooth curve that stays at or above x near its peaks: max over +-reach samples, then a Gaussian"""
    x = np.asarray(x, float)
    if not np.any(x):
        return x
    n = len(x)
    m = np.array([x[max(0, i - reach):i + reach + 1].max() for i in range(n)])
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(m, r, mode="edge")
    out = np.convolve(pad, k, mode="valid")
    return np.maximum(out, x)


def smooth_vectors(V, sigma=1.5):
    """Gaussian smoothing of rows of V (N, d)"""
    V = np.asarray(V, float)
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    pad = np.pad(V, ((r, r), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, i], k, mode="valid") for i in range(V.shape[1])], 1)


def corners(M, half, size_xz=(1.0, 1.0)):
    sx, sz = size_xz[0] / 2, size_xz[1] / 2
    return np.array([(M @ np.array([cx, -half, cz, 1.0]))[:3] for cx in (-sx, sx) for cz in (-sz, sz)])


SOLE_HALF = {"R6": 1.0, "R15": 0.15}


def foot_contacts(rg, frames, poses, gs, fps, near=0.03, still=0.02):
    """per foot: planted flag per sample (a sole corner on the floor that does not move, ground speed undone)"""
    rig = rg["rig"]
    out = {}
    for s in "LR":
        part = RG.FOOT[rig][s]
        pts = []
        for i, (f, P) in enumerate(zip(frames, poses)):
            W = RG.fk(rg, P)
            c = corners(W[part], SOLE_HALF[rig])
            c[:, 2] -= gs * f / fps
            pts.append(c)
        pts = np.array(pts)                               # [N, 4, 3]
        low = pts[:, :, 1] - RG.FLOOR <= near             # [N, 4]
        planted = np.zeros(len(frames), bool)
        for i in range(len(frames)):
            for c in range(4):
                if not low[i, c]:
                    continue
                for j in (i - 1, i + 1):
                    if 0 <= j < len(frames) and low[j, c] and np.hypot(*(pts[j, c, [0, 2]] - pts[i, c, [0, 2]])) <= still * abs(frames[j] - frames[i]) * 2 + 1e-9:
                        planted[i] = True
        out[s] = {"planted": planted, "pts": pts, "low": low}
    return out
