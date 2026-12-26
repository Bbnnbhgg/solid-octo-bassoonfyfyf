"""Read every KeyframeSequence (poses, markers, loop, priority, attributes) from a .rbxmx, .rbxm or .rbxl / .rbxlx file.

joint_check.load_pack reads the poses the same way; this adds what AnimForge also needs: KeyframeMarkers, Priority, the folder path.
Binary files (.rbxm / .rbxl) are converted to XML with Rojo first (into Cache\\rbx\\, keyed by the file's hash).
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

from ..core import paths
from ..core.errors import AFError
import joint_check as JC  # noqa: E402  (Tools/baker, on sys.path via paths)
import rbxmx as RX  # noqa: E402

PRIORITY_NAMES = {0: "Idle", 1: "Movement", 2: "Action", 3: "Core", 4: "Action2", 5: "Action3", 6: "Action4", 1000: "Core"}


def _hash(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def to_xml(path):
    """an XML copy of a binary Roblox file (cached); XML files come back as they are"""
    low = path.lower()
    if low.endswith(".rbxmx") or low.endswith(".rbxlx"):
        return path
    out_dir = os.path.join(paths.CACHE, "rbx")
    os.makedirs(out_dir, exist_ok=True)
    ext = ".rbxlx" if low.endswith(".rbxl") else ".rbxmx"
    out = os.path.join(out_dir, _hash(path) + ext)
    if os.path.exists(out):
        return out
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "in" + os.path.splitext(path)[1])
        shutil.copy(path, src)
        proj = os.path.join(d, "default.project.json")
        if ext == ".rbxlx":
            raise AFError("E_BAD_INPUT", "binary places (.rbxl) are not read; save it as .rbxlx or export the folder as .rbxm",
                          fix="In Studio: right-click the folder > Save to File (.rbxmx)")
        json.dump({"name": "root", "tree": {"$path": os.path.basename(src)}}, open(proj, "w"))
        r = subprocess.run([RX.rojo(), "build", proj, "-o", out], capture_output=True, text=True)
        if r.returncode:
            raise AFError("E_ROJO", "Rojo could not read %s: %s" % (path, (r.stdout + r.stderr)[-400:]), fix="open it in Studio and save as .rbxmx")
    return out


def _props(it):
    return it.find("Properties")


def _value(it, tag, name):
    p = _props(it)
    if p is None:
        return None
    return next((e for e in p if e.tag == tag and e.get("name") == name), None)


def _name(it):
    v = _value(it, "string", "Name")
    return v.text if v is not None and v.text else ""


def read(path):
    """[{path: [folders], name, rig, loop, priority, attributes, markers[{time, name, value}], anim (joint_check form)}]"""
    xml = to_xml(path)
    root = ET.parse(xml).getroot()
    out = []

    def walk(item, where):
        cls = item.get("class")
        nm = _name(item)
        if cls == "KeyframeSequence":
            out.append(sequence(item, where, nm))
            return
        for ch in item.findall("Item"):
            walk(ch, where + [nm])

    for top in root.findall("Item"):
        walk(top, [])
    return out


def sequence(seq, where, name, fps_default=30.0):
    tracks, times, markers = {}, [], []

    def poses(item, parent, t):
        for ch in item.findall("Item"):
            if ch.get("class") != "Pose":
                continue
            pn = _name(ch)
            c = _value(ch, "CoordinateFrame", "CFrame")
            v = [float(c.find(k).text) for k in ("X", "Y", "Z", "R00", "R01", "R02", "R10", "R11", "R12", "R20", "R21", "R22")]
            w = _value(ch, "float", "Weight")
            es = _value(ch, "token", "EasingStyle")
            rec = tracks.setdefault(pn, {"parent": parent, "t": [], "pos": [], "quat": [], "ease": []})
            if w is None or float(w.text) > 0:
                rec["t"].append(t)
                rec["pos"].append(v[:3])
                rec["quat"].append(JC.quat(np.reshape(v[3:], (3, 3))).tolist())
                rec["ease"].append(int(es.text) if es is not None else 0)
            poses(ch, pn, t)

    for kf in seq.findall("Item"):
        if kf.get("class") != "Keyframe":
            continue
        t = float(_value(kf, "float", "Time").text)
        times.append(t)
        poses(kf, None, t)
        for ch in kf.findall("Item"):
            if ch.get("class") == "KeyframeMarker":
                val = _value(ch, "string", "Value")
                markers.append({"time": t, "name": _name(ch), "value": (val.text or "") if val is not None else ""})
    loop = _value(seq, "bool", "Loop")
    pr = _value(seq, "token", "Priority")
    at = _value(seq, "BinaryString", "AttributesSerialize")
    attrs = JC.read_attributes(at.text if at is not None else "")
    attrs = {k: (list(v) if isinstance(v, tuple) else v) for k, v in attrs.items()}
    rig = "R15" if {"LowerTorso", "UpperTorso"} & set(tracks) else "R6"
    length = max(times) if times else 0.0
    fps = float(attrs.get("FPS") or fps_default)
    eases = sorted({e for r in tracks.values() for e in r["ease"]})
    anim = {"name": name, "loop": loop is not None and loop.text == "true", "length": length, "fps": fps,
            "source_frames": length * fps, "attributes": attrs, "times": sorted(set(times)),
            "joints": {p: {"t": r["t"], "pos": r["pos"], "quat": r["quat"]} for p, r in tracks.items() if p != JC.ROOT_PART}}
    parents = {p: r["parent"] for p, r in tracks.items()}
    return {"path": [w for w in where if w], "name": name, "rig": rig, "loop": anim["loop"],
            "priority": PRIORITY_NAMES.get(int(pr.text), "Action") if pr is not None else "Action",
            "attributes": attrs, "markers": sorted(markers, key=lambda m: m["time"]), "anim": anim, "parents": parents,
            "easing_styles": eases, "keyframes": len(times)}
