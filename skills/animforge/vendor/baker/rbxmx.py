"""Write Roblox model files (.rbxmx) from plain Python, and turn them into .rbxm / .rbxl with the Rojo CLI.

    f = folder("AnimKit", [folder("Packs", [...])])
    write("x.rbxmx", f);  to_rbxm("x.rbxmx", "x.rbxm")

An instance is a dict: {"class", "name", "props": {name: (type, value)}, "attrs": {name: value}, "children": [...]}.
"""
import base64
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
from xml.sax.saxutils import escape, unescape

PRIORITY = {"Idle": 0, "Movement": 1, "Action": 2, "Action2": 3, "Action3": 4, "Action4": 5, "Core": 1000}
MATERIAL = {"Plastic": 256, "SmoothPlastic": 272, "Neon": 288, "Wood": 512, "WoodPlanks": 528, "Marble": 784, "Slate": 800, "Concrete": 816,
            "Granite": 832, "Metal": 1088, "DiamondPlate": 1056, "CorrodedMetal": 1040, "Foil": 1072, "Fabric": 1312, "Glass": 1568}
SHAPE = {"Ball": 0, "Block": 1, "Cylinder": 2, "Wedge": 3, "CornerWedge": 4}


class CF(tuple):
    """12 numbers: x, y, z, r00, r01, r02, r10 .. r22 (same order as CFrame:GetComponents())"""


def cf(pos=(0, 0, 0), rot=(1, 0, 0, 0, 1, 0, 0, 0, 1)):
    if len(pos) == 12:
        return CF(pos)
    return CF(tuple(pos) + tuple(rot))


def quat_cf(pos, q):
    w, x, y, z = q
    n = (w * w + x * x + y * y + z * z) ** 0.5
    w, x, y, z = w / n, x / n, y / n, z / n
    return CF((*pos, 1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
               2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
               2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)))


def inst(cls, name, props=None, children=None, attrs=None, ref=None):
    return {"class": cls, "name": name, "props": props or {}, "children": children or [], "attrs": attrs or {}, "ref": ref}


def folder(name, children=None, attrs=None):
    return inst("Folder", name, children=children, attrs=attrs)


def encode_attributes(attrs):
    """the AttributesSerialize binary format"""
    o = struct.pack("<I", len(attrs))
    s = lambda t: struct.pack("<I", len(t.encode())) + t.encode()
    for k, v in attrs.items():
        o += s(k)
        if isinstance(v, bool):
            o += b"\x03" + struct.pack("<B", v)
        elif isinstance(v, (int, float)):
            o += b"\x06" + struct.pack("<d", v)
        elif isinstance(v, CF):
            o += b"\x14" + struct.pack("<3f", *v[:3]) + b"\x00" + struct.pack("<9f", *v[3:])
        elif isinstance(v, (tuple, list)) and len(v) == 3:
            o += b"\x11" + struct.pack("<3f", *v)
        else:
            o += b"\x02" + s(v if isinstance(v, str) else json.dumps(v))
    return base64.b64encode(o).decode()


def _num(x):
    s = "%.7g" % x
    return "0" if s in ("-0", "0") else s


def _prop(name, t, v):
    if t in ("CoordinateFrame", "CFrame"):
        tags = ("X", "Y", "Z", "R00", "R01", "R02", "R10", "R11", "R12", "R20", "R21", "R22")
        return '<CoordinateFrame name="%s">%s</CoordinateFrame>' % (name, "".join("<%s>%s</%s>" % (a, _num(b), a) for a, b in zip(tags, v)))
    if t == "Vector3":
        return '<Vector3 name="%s"><X>%s</X><Y>%s</Y><Z>%s</Z></Vector3>' % (name, *map(_num, v))
    if t == "Color3uint8":
        return '<Color3uint8 name="%s">%d</Color3uint8>' % (name, 0xFF000000 | (int(v[0]) << 16) | (int(v[1]) << 8) | int(v[2]))
    if t == "bool":
        return '<bool name="%s">%s</bool>' % (name, "true" if v else "false")
    if t in ("float", "double"):
        return '<%s name="%s">%s</%s>' % (t, name, _num(v), t)
    if t == "ProtectedString":
        return '<ProtectedString name="%s"><![CDATA[%s]]></ProtectedString>' % (name, v.replace("]]>", "]]]]><![CDATA[>"))
    return '<%s name="%s">%s</%s>' % (t, name, escape(str(v)), t)


def write(path, roots):
    roots = roots if isinstance(roots, list) else [roots]
    out, n = ['<roblox version="4">'], [0]

    def put(it):
        n[0] += 1
        out.append('<Item class="%s" referent="%s"><Properties>' % (it["class"], it["ref"] or "R%d" % n[0]))
        out.append(_prop("Name", "string", it["name"]))
        for k, (t, v) in it["props"].items():
            out.append(_prop(k, t, v))
        if it["attrs"]:
            out.append(_prop("AttributesSerialize", "BinaryString", encode_attributes(it["attrs"])))
        out.append("</Properties>")
        for c in it["children"]:
            put(c)
        out.append("</Item>")
    for r in roots:
        put(r)
    out.append("</roblox>")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf8", newline="\n") as f:
        f.write("\n".join(out))
    return n[0]


# ------------------------------------------------------------------------------------------------ animations
def keyframe_sequence(anim, joints, hip_height):
    """anim: one entry of bake.py's json"""
    kids = {}
    for j in joints:
        kids.setdefault(j["part0"], []).append(j["part1"])
    marks = {}
    T = anim["times"]
    for m in anim["markers"]:
        i = min(range(len(T)), key=lambda k: abs(T[k] - m["time"]))
        marks.setdefault(i, []).append(inst("KeyframeMarker", m["name"], {"Value": ("string", m["value"])}))

    def pose(part, i):
        c = anim["joints"].get(part)
        v = quat_cf(c["pos"][i], c["quat"][i]) if c else cf()
        # easing: Linear between 60 Hz samples
        return inst("Pose", part, {"CFrame": ("CFrame", v), "EasingDirection": ("token", 0), "EasingStyle": ("token", 0), "Weight": ("float", 1 if c else 0)},
                    [pose(k, i) for k in kids.get(part, [])])
    frames = [inst("Keyframe", "Keyframe", {"Time": ("float", t)}, marks.get(i, []) + [pose("HumanoidRootPart", i)]) for i, t in enumerate(T)]
    attrs = dict(anim["attributes"], Length=round(anim["length"], 5), Frames=anim["source_frames"])
    return inst("KeyframeSequence", anim["name"], {
        "Loop": ("bool", anim["loop"]), "Priority": ("token", PRIORITY[anim["priority"]]), "AuthoredHipHeight": ("float", hip_height)}, frames, attrs)


# ------------------------------------------------------------------------------------------------ props
def prop_model(prop):
    """A prop json as a Model: welded parts, plus a "Joints" folder that says how to hold it on each rig:
    one Configuration per joint with attributes Part0_R6, Part0_R15, Part1, C0_R6, C0_R15, C1."""
    parts, welds = [], []
    ref = lambda n: "PROP_%s_%s" % (prop["name"], n)
    jointed = {j["part1"] for j in prop["joints"]}
    for q in prop["parts"]:
        c = [int(round(x * 255)) for x in q["color"]] if max(q["color"]) <= 1 else q["color"]
        p = {"size": ("Vector3", q["size"]), "CFrame": ("CFrame", cf(q.get("cf", [0, 0, 0]))), "Color3uint8": ("Color3uint8", c),
             "Material": ("token", MATERIAL[q.get("material", "SmoothPlastic")]), "Anchored": ("bool", False), "CanCollide": ("bool", False),
             "CanTouch": ("bool", False), "CanQuery": ("bool", False), "Massless": ("bool", True), "TopSurface": ("token", 0), "BottomSurface": ("token", 0),
             "Transparency": ("float", q.get("transparency", 0))}
        cls = "WedgePart" if q.get("shape") == "Wedge" else "Part"
        if cls == "Part":
            p["shape"] = ("token", SHAPE[q.get("shape", "Block")])
        kids = []
        if q["name"] not in jointed:
            w = q.get("with", "Handle")  # a Weld, not a WeldConstraint: a WeldConstraint's offset is not readable from a file
            kids.append(inst("Weld", "Weld", {"Part0": ("Ref", ref(w)), "Part1": ("Ref", ref(q["name"])), "C0": ("CFrame", cf(q.get("cf", [0, 0, 0]))), "C1": ("CFrame", cf())}))
        parts.append(inst(cls, q["name"], p, kids, ref=ref(q["name"])))
    g = lambda v, r: v[r] if isinstance(v, dict) else v
    js = [inst("Configuration", j["name"], attrs={"Part0_R6": g(j["part0"], "R6"), "Part0_R15": g(j["part0"], "R15"), "Part1": j["part1"],
          "C0_R6": cf(g(j["c0"], "R6")), "C0_R15": cf(g(j["c0"], "R15")), "C1": cf(g(j.get("c1", [0, 0, 0]), "R6"))}) for j in prop["joints"]]
    return inst("Model", prop["name"], {"PrimaryPart": ("Ref", ref(prop["joints"][0]["part1"]))}, parts + [folder("Joints", js)])


# ------------------------------------------------------------------------------------------------ Rojo
def rojo():
    r = shutil.which("rojo")
    if r:
        return r
    g = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Rojo.Rojo_*\rojo.exe"))
    if not g:
        raise SystemExit("Rojo not found (needed only to write .rbxm / .rbxl; the .rbxmx file works in Studio too)")
    return g[0]


def to_rbxm(src, dst):
    """.rbxmx with one root -> .rbxm (binary, much smaller)"""
    with open(src, encoding="utf8") as f:  # Rojo names the root after the project, so hand it the root's own name
        name = unescape(re.search(r'<string name="Name">([^<]*)<', f.read(20000)).group(1))
    with tempfile.TemporaryDirectory() as d:
        shutil.copy(src, os.path.join(d, "model.rbxmx"))
        p = os.path.join(d, "default.project.json")
        json.dump({"name": name, "tree": {"$path": "model.rbxmx"}}, open(p, "w"))
        r = subprocess.run([rojo(), "build", p, "-o", os.path.abspath(dst)], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("rojo failed: " + r.stdout + r.stderr)
    return os.path.getsize(dst)
