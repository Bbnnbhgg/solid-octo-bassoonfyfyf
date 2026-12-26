"""af edit: change a clip by hand or by AI, one exact op at a time. Every edit is a NEW version (history kept, KEEP never changes),
and the gates run again on it. The engine is animforge/editors/edit.py (the web review screen uses the same one).

    af edit <clip> --frame 12 --joint RightShoulder --rotate 0,15,0 --ease out-cubic [--rig R15] [--falloff 4]
    af edit <clip> --ik RightHand --target 1.2,0.5,-1 --frame 10          (HumanoidRootPart space, studs)
    af edit <clip> --move-root 0,-0.3,0 --frame 10
    af edit <clip> --marker Hit --to 11      | --marker Hit --add --frame 11 | --marker Hit --delete [--frame 11]
    af edit <clip> --interp linear --frame 10 [--rig R15]
    af edit <clip> --sound rbxasset://sounds/swordslash.wav --marker Hit [--volume 0.5 --pitch 1]   (or --vfx Slash --marker Hit)
    af edit <clip> --ops ops.json            (a list of ops; format in animforge/editors/README.md)
    af edit <clip> --info --frame 12         joints and their angles, where the hands and feet are (plan an edit; changes nothing)
"""
import os

from ..core import clip as C
from ..core.errors import AFError
from ..editors import edit as E
from ..library import store

USAGE = "af edit <clip> --frame 12 --joint RightShoulder --rotate 0,15,0 --ease out-cubic   (af edit -h for every form)"


def _nums(s, n, what):
    try:
        v = [float(x) for x in str(s).replace(" ", "").split(",") if x != ""]
    except ValueError:
        v = []
    if len(v) != n:
        raise AFError("E_BAD_INPUT", "%s needs %d numbers separated by commas (got '%s')" % (what, n, s), fix=USAGE)
    return v


def _need_frame(a, what):
    if a.frame is None:
        raise AFError("E_BAD_INPUT", "%s needs --frame" % what, fix=USAGE)
    return a.frame


def build_ops(a):
    """the command line -> a list of ops"""
    if a.ops:
        txt = a.ops
        if os.path.isfile(txt):
            with open(txt, encoding="utf8") as f:
                txt = f.read()
        return E.check_ops(txt)
    rig = None if a.rig in (None, "both") else a.rig
    shape = {"falloff": a.falloff, "ease": a.ease}
    if a.bezier:
        shape["bezier"] = _nums(a.bezier, 4, "--bezier")
    ops = []
    if a.rotate is not None or a.rotvec is not None:
        if not a.joint:
            raise AFError("E_BAD_INPUT", "--rotate needs --joint (a Motor6D name, e.g. RightShoulder)", fix=USAGE)
        op = {"op": "rotate", "rig": rig, "frame": _need_frame(a, "--rotate"), "joint": a.joint, "space": a.space, **shape}
        if a.rotvec is not None:
            op["rotvec"] = _nums(a.rotvec, 3, "--rotvec")
        else:
            op["rotate"] = _nums(a.rotate, 3, "--rotate")
        ops.append(op)
    if a.ik:
        if not a.target:
            raise AFError("E_BAD_INPUT", "--ik needs --target x,y,z (HumanoidRootPart space)", fix="af edit <clip> --info --frame 10   (where the hands and feet are now)")
        ops.append({"op": "ik", "rig": rig, "frame": _need_frame(a, "--ik"), "effector": a.ik, "target": _nums(a.target, 3, "--target"), **shape})
    if a.move_root:
        ops.append({"op": "move_root", "rig": rig, "frame": _need_frame(a, "--move-root"), "offset": _nums(a.move_root, 3, "--move-root"), **shape})
    if a.interp:
        ops.append({"op": "set_key_interp", "rig": rig, "frame": _need_frame(a, "--interp"), "interp": a.interp})
    if a.sound or a.vfx:
        if not a.marker:
            raise AFError("E_BAD_INPUT", "an event needs --marker (the marker it fires on)", fix="af edit <clip> --sound <file> --marker Hit")
        ev = {"op": "event", "kind": "sound" if a.sound else "vfx", "action": "add", "marker": a.marker}
        ev.update({"sound": a.sound, "volume": a.volume, "pitch": a.pitch} if a.sound else {"effect": a.vfx})
        ops.append(ev)
    elif a.marker:
        if a.delete:
            ops.append({"op": "marker", "action": "delete", "name": a.marker, "frame": a.frame})
        elif a.add:
            ops.append({"op": "marker", "action": "add", "name": a.marker, "frame": _need_frame(a, "--marker --add")})
        elif a.to is not None:
            ops.append({"op": "marker", "action": "move", "name": a.marker, "frame": a.frame, "to": a.to})
        else:
            raise AFError("E_BAD_INPUT", "--marker needs --to <frame>, --add --frame <frame> or --delete", fix="af edit <clip> --marker Hit --to 11")
    if not ops:
        raise AFError("E_BAD_INPUT", "nothing to edit", fix=USAGE)
    return [{k: v for k, v in op.items() if v is not None} for op in ops]


def cmd_info(a, cid):
    clip = C.load(cid)
    rigs = [a.rig] if a.rig and a.rig != "both" else sorted(clip["rigs"])
    frame = a.frame if a.frame is not None else 0.0
    out, t = {}, []
    for r in rigs:
        if r not in clip["rigs"]:
            raise AFError("E_BAD_INPUT", "%s has no %s keys" % (cid, r), fix="af show %s" % cid)
        info = E.pose_info(clip, r, frame)
        out[r] = info
        t.append("%s %s v%s frame %g   keys near: %s" % (cid, r, clip["_version"], frame, ", ".join("%g" % f for f in info["keys_near"]) or "-"))
        t.append("  effectors (HumanoidRootPart space): " + "   ".join("%s %s" % (e, ",".join("%g" % x for x in p)) for e, p in info["effectors"].items()))
        for j in info["joints"]:
            t.append("  %-15s %-15s angles x,y,z %s" % (j["joint"], j["part"], ", ".join("%7.2f" % x for x in j["angles"])))
    t.append("markers: " + (", ".join("%s@%g" % (m["name"], float(m["frame"])) for m in clip.get("markers", [])) or "none"))
    return {"clip": cid, "version": clip["_version"], "frame": frame, "rigs": out, "text": t,
            "next": ["af edit %s --frame %g --joint <joint> --rotate x,y,z" % (cid, frame),
                     "af edit %s --frame %g --ik RightHand --target x,y,z" % (cid, frame)]}


def cmd_edit(a):
    cid = store.resolve(a.clip)
    if a.info:
        return cmd_info(a, cid)
    ops = build_ops(a)
    res = E.edit_clip(cid, ops, note=a.note or "", by=a.by, dry_run=a.dry_run)
    cf = res.get("changed_frames") or {}
    t = ["%s %s: %s" % (cid, "dry run (nothing saved), from v%s" % res["parent"] if a.dry_run else
                        ("v%s (from v%s) by %s" % (res["version"], res["parent"], a.by) if res["version"] != res["parent"] else
                         "v%s kept (events only)" % res["version"]), E.describe(ops)[6:])]
    if cf:
        t.append("  changed frames  " + "   ".join("%s %s" % (k, E.spans(v, 0.25) if isinstance(v, list) else v) for k, v in cf.items()))
    elif not a.dry_run and res["version"] != res["parent"]:
        t.append("  changed frames  none (the pose is the same everywhere)")
    g = res.get("gates")
    if g:
        t.append("  gates           %s%s" % ("PASS" if g["ok"] else "FAIL", ("  (" + ", ".join(g["fails"][:8]) + ")") if g["fails"] else ""))
        t.append("  gates changed   " + ("; ".join(res["gates_changed"]) if res["gates_changed"] else "none"))
    for w in res.get("warnings", []):
        t.append("  warning         " + w)
    if res.get("events") is not None:
        t.append("  events          sound %d, vfx %d" % (len(res["events"].get("sound", [])), len(res["events"].get("vfx", []))))
    res["text"] = t
    if a.dry_run:
        res["next"] = ["the same command without --dry-run saves it"]
    else:
        res["next"] = ["af sheet %s" % cid] + (["af versions %s   (undo: af restore %s %s)" % (cid, cid, res["parent"])]
                                               if res["version"] != res["parent"] else [])
    return res


def register(sub):
    s = sub.add_parser("edit", help="edit a clip: rotate a joint, IK a hand or foot, move the root, markers, events, key interp "
                                    "(a new version; KEEP never changes; gates re-run)")
    s.add_argument("clip")
    s.add_argument("--frame", type=float, help="the frame the edit is centred on (fractions allowed)")
    s.add_argument("--rig", choices=["R6", "R15", "both"], help="default: every rig of the clip that is not KEEP")
    s.add_argument("--joint", help="Motor6D name: RightShoulder (R15), Right Shoulder (R6), Neck, Waist, Root ...")
    s.add_argument("--rotate", help="x,y,z degrees in the joint's parent axes (CFrame.Angles order), added to the pose")
    s.add_argument("--rotvec", help="x,y,z axis * angle in degrees, instead of --rotate")
    s.add_argument("--space", choices=["parent", "world"], default="parent", help="axes of --rotate (world = HumanoidRootPart)")
    s.add_argument("--ik", metavar="EFFECTOR", help="RightHand, LeftHand, RightFoot or LeftFoot (with --target)")
    s.add_argument("--target", help="x,y,z studs, HumanoidRootPart space: where the hand's grip point / the foot's sole goes")
    s.add_argument("--move-root", dest="move_root", help="x,y,z studs added to the root (HumanoidRootPart axes)")
    s.add_argument("--marker", help="marker name: Hit, FootL, FootR, Land, Release, Sound, VFX or your own")
    s.add_argument("--to", type=float, help="move the marker to this frame")
    s.add_argument("--add", action="store_true", help="add the marker at --frame")
    s.add_argument("--delete", action="store_true", help="delete the marker (--frame picks one of several)")
    s.add_argument("--interp", choices=["linear", "constant", "hermite"], help="set the key at --frame to this interpolation")
    s.add_argument("--sound", help="add a sound event at --marker: a file in the AnimForge folder or rbxasset://sounds/...")
    s.add_argument("--vfx", help="add a VFX event at --marker: the effect's name")
    s.add_argument("--volume", type=float, default=0.5)
    s.add_argument("--pitch", type=float, default=1.0)
    s.add_argument("--ease", default="in-out-cubic", help="linear, in-quad, out-quad, in-out-quad, in-cubic, out-cubic, in-out-cubic, bezier")
    s.add_argument("--bezier", help="x1,y1,x2,y2 for --ease bezier")
    s.add_argument("--falloff", type=float, default=4.0, help="frames the edit fades over on each side (0 = this key only)")
    s.add_argument("--ops", help="a JSON file, or inline JSON, with a list of ops")
    s.add_argument("--info", action="store_true", help="show joints, angles and effector positions at --frame; change nothing")
    s.add_argument("--dry-run", action="store_true", help="say what would change; save nothing")
    s.add_argument("--note")
    s.add_argument("--by", default="agent", choices=["agent", "ai", "owner"])
    s.set_defaults(run=cmd_edit)
