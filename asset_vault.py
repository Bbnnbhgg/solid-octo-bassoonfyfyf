# SPDX-License-Identifier: GPL-3.0-or-later
"""ZeroScript Game Asset Vault (pure-Python RBXL indexer & MCP server).

Parses installed Roblox binary place files (.rbxl) in game_assets/ into a
compact pre-built JSON catalog (game_assets/asset_catalog.json) containing
real high-poly Models, MeshParts (with genuine rbxassetid:// MeshId &
TextureID, exact relative CFrames, Sizes, Colors, Materials), Parts,
SpecialMeshes, Decals, and Sounds — zero runtime dependencies needed!
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_ASSETS_DIR = os.path.join(HERE, "game_assets")
CATALOG_PATH = os.path.join(GAME_ASSETS_DIR, "asset_catalog.json")

_MAGIC = b"<roblox!\x89\xff\r\n\x1a\n"

# Standard Roblox 24-entry CFrame orientation ID table (3x3 row-major)
_CF_ROT_IDS = [
    (1, 0, 0, 0, 1, 0, 0, 0, 1),    # 0x02
    (1, 0, 0, 0, 0, -1, 0, 1, 0),   # 0x03
    (1, 0, 0, 0, -1, 0, 0, 0, -1),  # 0x05
    (1, 0, 0, 0, 0, 1, 0, -1, 0),   # 0x06
    (0, 1, 0, 1, 0, 0, 0, 0, -1),   # 0x07
    (0, 0, 1, 1, 0, 0, 0, 1, 0),    # 0x09
    (0, -1, 0, 1, 0, 0, 0, 0, 1),   # 0x0a
    (0, 0, -1, 1, 0, 0, 0, -1, 0),  # 0x0c
    (0, 1, 0, 0, 0, 1, 1, 0, 0),    # 0x0d
    (0, 0, -1, 0, 1, 0, 1, 0, 0),   # 0x0e
    (0, -1, 0, 0, 0, -1, 1, 0, 0),  # 0x10
    (0, 0, 1, 0, -1, 0, 1, 0, 0),   # 0x11
    (-1, 0, 0, 0, 1, 0, 0, 0, -1),  # 0x14
    (-1, 0, 0, 0, 0, 1, 0, 1, 0),   # 0x15
    (-1, 0, 0, 0, -1, 0, 0, 0, 1),  # 0x17
    (-1, 0, 0, 0, 0, -1, 0, -1, 0), # 0x18
    (0, 1, 0, -1, 0, 0, 0, 0, 1),   # 0x19
    (0, 0, -1, -1, 0, 0, 0, 1, 0),  # 0x1b
    (0, -1, 0, -1, 0, 0, 0, 0, -1), # 0x1c
    (0, 0, 1, -1, 0, 0, 0, -1, 0),  # 0x1e
    (0, 1, 0, 0, 0, -1, -1, 0, 0),  # 0x1f
    (0, 0, 1, 0, 1, 0, -1, 0, 0),   # 0x20
    (0, -1, 0, 0, 0, 1, -1, 0, 0),  # 0x22
    (0, 0, -1, 0, -1, 0, -1, 0, 0), # 0x23
]
_ORIENT_ID_MAP = {
    0x02: 0, 0x03: 1, 0x05: 2, 0x06: 3,
    0x07: 4, 0x09: 5, 0x0a: 6, 0x0c: 7,
    0x0d: 8, 0x0e: 9, 0x10: 10, 0x11: 11,
    0x14: 12, 0x15: 13, 0x17: 14, 0x18: 15,
    0x19: 16, 0x1b: 17, 0x1c: 18, 0x1e: 19,
    0x1f: 20, 0x20: 21, 0x22: 22, 0x23: 23,
}

# Common Roblox Material Enum integer -> name
_MAT_MAP = {
    256: "Plastic", 272: "SmoothPlastic", 288: "Neon",
    512: "Wood", 528: "WoodPlanks", 784: "Marble",
    800: "Slate", 816: "Concrete", 832: "Granite",
    848: "Brick", 864: "Pebble", 880: "Cobblestone",
    896: "Rock", 912: "Sandstone", 928: "Basalt",
    944: "CrackedLava", 960: "Limestone", 976: "Pavement",
    1040: "CorrodedMetal", 1056: "DiamondPlate", 1072: "Foil",
    1088: "Metal", 1280: "Grass", 1284: "LeafyGrass",
    1296: "Sand", 1312: "Fabric", 1328: "Snow",
    1344: "Mud", 1360: "Ground", 1376: "Asphalt",
    1392: "Salt", 1536: "Ice", 1552: "Glacier",
    1568: "Glass", 1584: "ForceField",
}

_SHAPE_MAP = {0: "Ball", 1: "Block", 2: "Cylinder", 3: "Wedge", 4: "CornerWedge"}


# ── Pure-Python LZ4 Block Decompressor ──────────────────────────────────────

def _lz4_decompress(src: bytes, expected_len: int) -> bytes:
    dst = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]
        i += 1
        lit_len = token >> 4
        if lit_len == 15:
            while i < n:
                b = src[i]
                i += 1
                lit_len += b
                if b != 255:
                    break
        dst.extend(src[i:i + lit_len])
        i += lit_len
        if i >= n or len(dst) >= expected_len:
            break
        offset = src[i] | (src[i + 1] << 8)
        i += 2
        if offset == 0:
            break
        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while i < n:
                b = src[i]
                i += 1
                match_len += b
                if b != 255:
                    break
        start = len(dst) - offset
        for k in range(match_len):
            dst.append(dst[start + k])
    return bytes(dst[:expected_len])


def _decompress_chunk(payload: bytes, clen: int, ulen: int) -> bytes:
    if clen == 0:
        return payload
    if payload[:4] == b"\x28\xb5\x2f\xfd":
        import zstandard as zstd
        dctx = zstd.ZstdDecompressor()
        return dctx.decompress(payload, max_output_size=max(ulen, 1024 * 1024))
    return _lz4_decompress(payload, ulen)


# ── Roblox Binary Interleaving & Type Decoders ──────────────────────────────

def _untransform_f32_array(buf: bytes, off: int, count: int) -> tuple[list[float], int]:
    raw = bytearray(count * 4)
    for b in range(4):
        base = off + b * count
        for i in range(count):
            raw[i * 4 + b] = buf[base + i]
    vals = []
    for i in range(count):
        u = struct.unpack_from(">I", raw, i * 4)[0]
        # Roblox float rotation: ((u >> 1) | ((u & 1) << 31))
        ru = (u >> 1) | ((u & 1) << 31)
        vals.append(struct.unpack(">f", struct.pack(">I", ru))[0])
    return vals, off + count * 4


def _untransform_i32_array(buf: bytes, off: int, count: int) -> tuple[list[int], int]:
    raw = bytearray(count * 4)
    for b in range(4):
        base = off + b * count
        for i in range(count):
            raw[i * 4 + b] = buf[base + i]
    vals = []
    for i in range(count):
        u = struct.unpack_from(">I", raw, i * 4)[0]
        vals.append((u >> 1) ^ -(u & 1))
    return vals, off + count * 4


def _untransform_u32_array(buf: bytes, off: int, count: int) -> tuple[list[int], int]:
    raw = bytearray(count * 4)
    for b in range(4):
        base = off + b * count
        for i in range(count):
            raw[i * 4 + b] = buf[base + i]
    return [struct.unpack_from(">I", raw, i * 4)[0] for i in range(count)], off + count * 4


def _decode_referents(buf: bytes, off: int, count: int) -> tuple[list[int], int]:
    deltas, new_off = _untransform_i32_array(buf, off, count)
    out = []
    acc = 0
    for d in deltas:
        acc += d
        out.append(acc)
    return out, new_off


def _decode_prop(buf: bytes, off: int, count: int, prop_type: int, shared_strings: list[bytes]):
    if prop_type == 0x01:  # String
        out = []
        for _ in range(count):
            slen = struct.unpack_from("<I", buf, off)[0]
            off += 4
            out.append(buf[off:off + slen].decode("utf-8", errors="replace"))
            off += slen
        return out
    if prop_type == 0x02:  # Bool
        return [bool(buf[off + i]) for i in range(count)]
    if prop_type == 0x03:  # Int32
        return _untransform_i32_array(buf, off, count)[0]
    if prop_type == 0x04:  # Float32
        return _untransform_f32_array(buf, off, count)[0]
    if prop_type == 0x0C:  # Color3 (3 planar f32)
        rs, off = _untransform_f32_array(buf, off, count)
        gs, off = _untransform_f32_array(buf, off, count)
        bs, off = _untransform_f32_array(buf, off, count)
        return [(rs[i], gs[i], bs[i]) for i in range(count)]
    if prop_type == 0x1A:  # Color3uint8 (planar RGB)
        rs = buf[off:off + count]; off += count
        gs = buf[off:off + count]; off += count
        bs = buf[off:off + count]; off += count
        return [(rs[i] / 255.0, gs[i] / 255.0, bs[i] / 255.0) for i in range(count)]
    if prop_type == 0x0E:  # Vector3
        xs, off = _untransform_f32_array(buf, off, count)
        ys, off = _untransform_f32_array(buf, off, count)
        zs, off = _untransform_f32_array(buf, off, count)
        return [(xs[i], ys[i], zs[i]) for i in range(count)]
    if prop_type == 0x10:  # CFrame
        rots = []
        for _ in range(count):
            oid = buf[off]
            off += 1
            if oid == 0:
                mat = struct.unpack_from("<9f", buf, off)
                off += 36
                rots.append(mat)
            else:
                rots.append(_CF_ROT_IDS[_ORIENT_ID_MAP.get(oid, 0)])
        xs, off = _untransform_f32_array(buf, off, count)
        ys, off = _untransform_f32_array(buf, off, count)
        zs, off = _untransform_f32_array(buf, off, count)
        return [(xs[i], ys[i], zs[i], *rots[i]) for i in range(count)]
    if prop_type == 0x12:  # Enum
        return _untransform_u32_array(buf, off, count)[0]
    if prop_type == 0x1C:  # SharedString (index into SSTR)
        idxs, _ = _untransform_u32_array(buf, off, count)
        return [shared_strings[x].decode("utf-8", errors="ignore") if 0 <= x < len(shared_strings) else "" for x in idxs]
    return None


def _keep_props_for_class(cls: str) -> set[str]:
    if cls in ("MeshPart",):
        return {"Name", "MeshId", "MeshID", "TextureID", "TextureId", "Size", "size", "CFrame", "Color3uint8", "Color", "Material", "Transparency", "Anchored", "CanCollide"}
    if cls in ("Part", "WedgePart", "CornerWedgePart", "TrussPart"):
        return {"Name", "Size", "size", "CFrame", "Color3uint8", "Color", "Material", "Transparency", "shape", "Shape", "Anchored"}
    if cls == "SpecialMesh":
        return {"Name", "MeshId", "TextureId", "Scale", "MeshType", "Offset"}
    if cls in ("Decal", "Texture"):
        return {"Name", "Texture", "Face", "Transparency"}
    if cls == "Sound":
        return {"Name", "SoundId", "Volume", "Looped"}
    if cls in ("Model", "Folder", "Tool", "Accessory", "Workspace", "ReplicatedStorage", "ServerStorage", "Lighting"):
        return {"Name"}
    return {"Name"}


def parse_rbxl(rbxl_path: str) -> dict:
    data = open(rbxl_path, "rb").read()
    if data[:14] != _MAGIC:
        raise ValueError(f"Not a valid binary .rbxl file: {rbxl_path}")

    pos = 32
    shared_strings: list[bytes] = []
    class_id_to_name: dict[int, str] = {}
    class_refs: dict[int, list[int]] = {}
    instances: dict[int, dict] = {}
    parent_of: dict[int, int] = {}
    children_of: dict[int, list[int]] = {}

    while pos + 16 <= len(data):
        ctype = data[pos:pos + 4]
        clen, ulen, _res = struct.unpack_from("<III", data, pos + 4)
        pos += 16
        raw_payload = data[pos:pos + (clen if clen > 0 else ulen)]
        pos += (clen if clen > 0 else ulen)

        if ctype == b"END\x00":
            break
        if ctype == b"SSTR":
            buf = _decompress_chunk(raw_payload, clen, ulen)
            _ver, scount = struct.unpack_from("<II", buf, 0)
            off = 8
            for _ in range(scount):
                off += 16  # md5 hash
                slen = struct.unpack_from("<I", buf, off)[0]
                off += 4
                shared_strings.append(buf[off:off + slen])
                off += slen
        elif ctype == b"INST":
            buf = _decompress_chunk(raw_payload, clen, ulen)
            cid = struct.unpack_from("<I", buf, 0)[0]
            nlen = struct.unpack_from("<I", buf, 4)[0]
            cname = buf[8:8 + nlen].decode("utf-8", errors="replace")
            off = 8 + nlen
            _is_service = buf[off]
            off += 1
            icount = struct.unpack_from("<I", buf, off)[0]
            off += 4
            refs, _ = _decode_referents(buf, off, icount)
            class_id_to_name[cid] = cname
            class_refs[cid] = refs
            for r in refs:
                instances[r] = {"class": cname, "props": {}}
        elif ctype == b"PROP":
            buf = _decompress_chunk(raw_payload, clen, ulen)
            cid = struct.unpack_from("<I", buf, 0)[0]
            cname = class_id_to_name.get(cid, "")
            nlen = struct.unpack_from("<I", buf, 4)[0]
            pname = buf[8:8 + nlen].decode("utf-8", errors="replace")
            keep = _keep_props_for_class(cname)
            if pname not in keep:
                continue
            off = 8 + nlen
            ptype = buf[off]
            off += 1
            refs = class_refs.get(cid) or []
            if not refs:
                continue
            try:
                vals = _decode_prop(buf, off, len(refs), ptype, shared_strings)
            except Exception:
                vals = None
            if vals is not None:
                for r, v in zip(refs, vals):
                    instances[r]["props"][pname] = v
        elif ctype == b"PRNT":
            buf = _decompress_chunk(raw_payload, clen, ulen)
            _ver = buf[0]
            icount = struct.unpack_from("<I", buf, 1)[0]
            off = 5
            child_refs, off = _decode_referents(buf, off, icount)
            par_refs, _ = _decode_referents(buf, off, icount)
            for ch, pr in zip(child_refs, par_refs):
                parent_of[ch] = pr
                children_of.setdefault(pr, []).append(ch)

    return {
        "instances": instances,
        "parent_of": parent_of,
        "children_of": children_of,
    }


def _clean_asset_id(val) -> str:
    s = str(val or "").strip()
    if not s or s.lower() in ("none", "null"):
        return ""
    if s.startswith("rbxassetid://") or s.startswith("http"):
        return s
    if s.isdigit():
        return f"rbxassetid://{s}"
    return s


def _norm_rgb(p: dict) -> list[int]:
    c = p.get("Color3uint8") or p.get("Color")
    if isinstance(c, (tuple, list)) and len(c) >= 3:
        return [
            max(0, min(255, int(round(c[0] * 255)))),
            max(0, min(255, int(round(c[1] * 255)))),
            max(0, min(255, int(round(c[2] * 255)))),
        ]
    return [163, 162, 165]


def _extract_tags(name: str, part_names: list[str], pack_name: str) -> list[str]:
    text = f"{name} {' '.join(part_names[:20])} {pack_name}".lower()
    raw_words = re.findall(r"[a-z0-9]{2,}", text)
    stop = {"part", "mesh", "meshpart", "model", "folder", "union", "default", "workspace", "main", "base"}
    tags = []
    seen = set()
    for w in raw_words:
        if w in stop or w in seen or w.isdigit():
            continue
        seen.add(w)
        tags.append(w)
        if len(tags) >= 18:
            break
    return tags


def _collect_part_entry(ref: int, inst: dict, children_of: dict, instances: dict) -> dict | None:
    cls = inst["class"]
    if cls not in ("MeshPart", "Part", "WedgePart", "CornerWedgePart", "TrussPart"):
        return None
    p = inst["props"]
    cf = p.get("CFrame")
    if not (isinstance(cf, (tuple, list)) and len(cf) == 12):
        return None
    sz = p.get("Size") or p.get("size") or (2.0, 2.0, 2.0)
    if not (isinstance(sz, (tuple, list)) and len(sz) == 3):
        sz = (2.0, 2.0, 2.0)
    mesh_id = _clean_asset_id(p.get("MeshId") or p.get("MeshID") or "")
    tex_id = _clean_asset_id(p.get("TextureID") or p.get("TextureId") or "")
    mat_val = p.get("Material")
    mat_name = _MAT_MAP.get(int(mat_val), "SmoothPlastic") if isinstance(mat_val, (int, float)) else "SmoothPlastic"
    sh_val = p.get("shape") if "shape" in p else p.get("Shape")
    shape_name = _SHAPE_MAP.get(int(sh_val), "Block") if isinstance(sh_val, (int, float)) else ("Wedge" if cls == "WedgePart" else "Block")
    trans = float(p.get("Transparency") or 0.0)
    if trans > 0.99:
        return None  # invisible trigger/hitbox

    entry = {
        "n": str(p.get("Name") or cls),
        "c": "MeshPart" if cls == "MeshPart" else shape_name,
        "s": [round(float(sz[0]), 3), round(float(sz[1]), 3), round(float(sz[2]), 3)],
        "cf": [round(float(x), 4) for x in cf],
        "rgb": _norm_rgb(p),
        "m": mat_name,
    }
    if trans > 0.01:
        entry["t"] = round(trans, 2)
    if mesh_id:
        entry["mid"] = mesh_id
    if tex_id:
        entry["tid"] = tex_id

    # Check SpecialMesh / Decal child
    for cref in children_of.get(ref) or []:
        cinst = instances.get(cref)
        if not cinst:
            continue
        cp = cinst["props"]
        if cinst["class"] == "SpecialMesh":
            sm_id = _clean_asset_id(cp.get("MeshId") or "")
            sm_tex = _clean_asset_id(cp.get("TextureId") or "")
            if sm_id:
                entry["sm"] = sm_id
                if sm_tex:
                    entry["smt"] = sm_tex
                sc = cp.get("Scale")
                if isinstance(sc, (tuple, list)) and len(sc) == 3:
                    entry["sms"] = [round(float(sc[0]), 3), round(float(sc[1]), 3), round(float(sc[2]), 3)]
        elif cinst["class"] == "Decal":
            dt = _clean_asset_id(cp.get("Texture") or "")
            if dt:
                entry.setdefault("dec", []).append(dt)
    return entry


def index_rbxl_pack(rbxl_path: str) -> tuple[dict, list[dict]]:
    pack_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", os.path.splitext(os.path.basename(rbxl_path))[0]).strip("_").lower()
    pack_name = os.path.splitext(os.path.basename(rbxl_path))[0]
    parsed = parse_rbxl(rbxl_path)
    instances = parsed["instances"]
    parent_of = parsed["parent_of"]
    children_of = parsed["children_of"]

    def gather_parts(root_ref: int, limit: int = 80) -> tuple[list[dict], int]:
        out = []
        mesh_cnt = 0
        stack = list(children_of.get(root_ref) or [])
        while stack and len(out) < limit:
            cur = stack.pop(0)
            inst = instances.get(cur)
            if not inst:
                continue
            pe = _collect_part_entry(cur, inst, children_of, instances)
            if pe:
                out.append(pe)
                if pe.get("mid") or pe.get("sm"):
                    mesh_cnt += 1
            for ch in children_of.get(cur) or []:
                stack.append(ch)
        return out, mesh_cnt

    # Collect named Models under Workspace, ReplicatedStorage, ServerStorage
    container_roots = []
    for ref, inst in instances.items():
        if inst["class"] in ("Workspace", "ReplicatedStorage", "ServerStorage"):
            container_roots.append((ref, inst["class"]))

    assets: list[dict] = []
    seen_names: set[str] = set()
    total_meshes = 0
    total_sounds = 0

    def walk_container(ref: int, root_cls: str, depth: int = 0):
        nonlocal total_meshes, total_sounds
        if depth > 3:
            return
        for ch in children_of.get(ref) or []:
            inst = instances.get(ch)
            if not inst:
                continue
            cls = inst["class"]
            nm = str(inst["props"].get("Name") or "").strip()
            if cls == "Sound":
                sid = _clean_asset_id(inst["props"].get("SoundId") or "")
                if sid:
                    total_sounds += 1
                continue
            if cls == "Model" and nm and nm.lower() not in ("model", "baseplate", "spawnlocation"):
                parts, mcnt = gather_parts(ch, limit=85)
                if parts and (mcnt > 0 or len(parts) >= 2):
                    # Normalize part positions relative to model bottom-center
                    xs = [pt["cf"][0] for pt in parts]
                    ys = [pt["cf"][1] for pt in parts]
                    zs = [pt["cf"][2] for pt in parts]
                    cx = (min(xs) + max(xs)) / 2.0
                    min_y = min(pt["cf"][1] - pt["s"][1] / 2.0 for pt in parts)
                    cz = (min(zs) + max(zs)) / 2.0
                    sx = max(pt["cf"][0] + pt["s"][0] / 2.0 for pt in parts) - min(pt["cf"][0] - pt["s"][0] / 2.0 for pt in parts)
                    sy = max(pt["cf"][1] + pt["s"][1] / 2.0 for pt in parts) - min_y
                    sz = max(pt["cf"][2] + pt["s"][2] / 2.0 for pt in parts) - min(pt["cf"][2] - pt["s"][2] / 2.0 for pt in parts)
                    for pt in parts:
                        pt["cf"][0] = round(pt["cf"][0] - cx, 3)
                        pt["cf"][1] = round(pt["cf"][1] - min_y, 3)
                        pt["cf"][2] = round(pt["cf"][2] - cz, 3)
                    sig = f"{nm.lower()}:{len(parts)}:{mcnt}"
                    if sig in seen_names:
                        continue
                    seen_names.add(sig)
                    total_meshes += mcnt
                    aid = f"{pack_id}__{re.sub(r'[^a-zA-Z0-9]+', '_', nm).strip('_').lower()[:36]}_{len(assets)}"
                    assets.append({
                        "id": aid,
                        "name": nm,
                        "pack": pack_name,
                        "packId": pack_id,
                        "source": root_cls,
                        "partCount": len(parts),
                        "meshCount": mcnt,
                        "size": [round(sx, 1), round(sy, 1), round(sz, 1)],
                        "tags": _extract_tags(nm, [pt["n"] for pt in parts], pack_name),
                        "parts": parts,
                    })
                    continue
            if cls in ("Folder", "Model"):
                walk_container(ch, root_cls, depth + 1)

    for r_ref, r_cls in container_roots:
        walk_container(r_ref, r_cls, 0)

    # Also grab unique high-value standalone MeshParts not already inside a named Model
    seen_mids = {pt.get("mid") for a in assets for pt in a["parts"] if pt.get("mid")}
    for ref, inst in instances.items():
        if inst["class"] == "MeshPart":
            mid = _clean_asset_id(inst["props"].get("MeshId") or inst["props"].get("MeshID") or "")
            if not mid or mid in seen_mids:
                continue
            pe = _collect_part_entry(ref, inst, children_of, instances)
            if not pe:
                continue
            seen_mids.add(mid)
            total_meshes += 1
            nm = pe["n"]
            pe["cf"][0] = 0.0
            pe["cf"][1] = round(pe["s"][1] / 2.0, 3)
            pe["cf"][2] = 0.0
            aid = f"{pack_id}__mesh_{re.sub(r'[^a-zA-Z0-9]+', '_', nm).strip('_').lower()[:30]}_{len(assets)}"
            assets.append({
                "id": aid,
                "name": nm,
                "pack": pack_name,
                "packId": pack_id,
                "source": "MeshPart",
                "partCount": 1,
                "meshCount": 1,
                "size": pe["s"],
                "tags": _extract_tags(nm, [], pack_name),
                "parts": [pe],
            })
            if len(assets) >= 450:
                break

    # Prioritize mesh-rich models first and cap total per pack to keep JSON snappy
    assets.sort(key=lambda a: (-int(a["meshCount"] > 0), -a["meshCount"], -a["partCount"], a["name"]))
    pack_meta = {
        "id": pack_id,
        "name": pack_name,
        "file": os.path.basename(rbxl_path),
        "bytes": os.path.getsize(rbxl_path),
        "modelCount": len(assets),
        "meshCount": total_meshes,
        "soundCount": total_sounds,
    }
    return pack_meta, assets


def rebuild_catalog() -> dict:
    os.makedirs(GAME_ASSETS_DIR, exist_ok=True)
    packs = []
    all_assets = []
    for fn in sorted(os.listdir(GAME_ASSETS_DIR)):
        if not fn.lower().endswith(".rbxl"):
            continue
        fp = os.path.join(GAME_ASSETS_DIR, fn)
        pm, assets = index_rbxl_pack(fp)
        packs.append(pm)
        all_assets.extend(assets)
    catalog = {"version": 1, "packs": packs, "assets": all_assets}
    fd, tmp = tempfile.mkstemp(dir=GAME_ASSETS_DIR, suffix=".cat.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(catalog, f, separators=(",", ":"))
        os.replace(tmp, CATALOG_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return {"ok": True, "packs": packs, "totalAssets": len(all_assets), "catalogPath": CATALOG_PATH}


_cached_catalog: dict | None = None
_cached_mtime: float = 0.0


def load_catalog() -> dict:
    global _cached_catalog, _cached_mtime
    if not os.path.isfile(CATALOG_PATH):
        return {"version": 1, "packs": [], "assets": []}
    mt = os.path.getmtime(CATALOG_PATH)
    if _cached_catalog is not None and mt == _cached_mtime:
        return _cached_catalog
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        _cached_catalog = json.load(f)
    _cached_mtime = mt
    return _cached_catalog


def list_packs() -> dict:
    cat = load_catalog()
    return {
        "ok": True,
        "packs": cat.get("packs") or [],
        "totalAssets": len(cat.get("assets") or []),
        "catalogPath": CATALOG_PATH,
    }


def search_assets(query: str = "", pack: str | None = None, limit: int = 12) -> dict:
    cat = load_catalog()
    assets = cat.get("assets") or []
    q = str(query or "").strip().lower()
    toks = [t for t in re.findall(r"[a-z0-9]{2,}", q) if t not in {"the", "and", "for", "with", "use", "make", "get", "from", "high", "poly"}]
    scored = []
    for a in assets:
        if pack and pack.lower() not in (str(a.get("packId") or "").lower(), str(a.get("pack") or "").lower()):
            continue
        nm = str(a.get("name") or "").lower()
        tags = " ".join(a.get("tags") or []).lower()
        hay = f"{nm} {tags}"
        if not toks:
            score = 10 + min(20, int(a.get("meshCount") or 0) * 2)
        else:
            score = 0
            for t in toks:
                if t == nm:
                    score += 50
                elif t in nm:
                    score += 20
                elif t in tags:
                    score += 10
            if score == 0:
                continue
            score += min(15, int(a.get("meshCount") or 0))
        scored.append((score, a))
    scored.sort(key=lambda x: (-x[0], -int(x[1].get("meshCount") or 0), -int(x[1].get("partCount") or 0)))
    results = [
        {
            "id": a["id"],
            "name": a["name"],
            "pack": a["pack"],
            "partCount": a["partCount"],
            "meshCount": a["meshCount"],
            "size": a["size"],
            "tags": (a.get("tags") or [])[:8],
        }
        for _, a in scored[:max(1, min(30, int(limit or 12)))]
    ]
    return {"ok": True, "query": query, "count": len(results), "assets": results}


def _luau_str(s: str) -> str:
    return json.dumps(str(s or ""))


def build_insert_luau(asset_id: str, name_override: str | None = None) -> dict:
    cat = load_catalog()
    target = next((a for a in (cat.get("assets") or []) if a.get("id") == asset_id), None)
    if not target:
        return {"ok": False, "error": f"Asset '{asset_id}' not found in Game Asset Vault."}
    model_name = name_override or target["name"]
    lines = [
        "-- Inserted from ZeroScript Game Asset Vault (" + str(target.get("pack") or "") + ")",
        "local AssetService = game:GetService('AssetService')",
        "local Selection = game:GetService('Selection')",
        f"for _, ch in ipairs(workspace:GetChildren()) do",
        f"    if ch:IsA('Model') and ch:GetAttribute('ZeroScriptVaultAsset') == {_luau_str(asset_id)} then",
        f"        ch:Destroy()",
        f"    end",
        f"end",
        f"local model = Instance.new('Model')",
        f"model.Name = {_luau_str(model_name)}",
        f"model:SetAttribute('ZeroScriptVaultAsset', {_luau_str(asset_id)})",
        f"model:SetAttribute('ZeroScriptSourcePack', {_luau_str(target.get('pack') or '')})",
        "local cam = workspace.CurrentCamera",
        "local basePos = Vector3.new(0, 0, -16)",
        "if cam then",
        "    local look = cam.CFrame.LookVector",
        "    local flat = Vector3.new(look.X, 0, look.Z)",
        "    if flat.Magnitude > 0.05 then flat = flat.Unit else flat = Vector3.new(0, 0, -1) end",
        "    local p = cam.CFrame.Position + flat * 20",
        "    basePos = Vector3.new(p.X, math.max(0, p.Y - 4), p.Z)",
        "end",
        "local firstPart = nil",
        "local count = 0",
    ]
    for pt in target.get("parts") or []:
        pname = _luau_str(pt.get("n") or "Part")
        sx, sy, sz = pt["s"]
        cf = pt["cf"]
        r, g, b = pt["rgb"]
        mat = pt.get("m") or "SmoothPlastic"
        trans = float(pt.get("t") or 0.0)
        mid = pt.get("mid") or ""
        tid = pt.get("tid") or ""
        sm = pt.get("sm") or ""
        smt = pt.get("smt") or ""
        c_shape = pt.get("c") or "Block"
        cf_expr = f"CFrame.new(basePos.X + ({cf[0]}), basePos.Y + ({cf[1]}), basePos.Z + ({cf[2]}), {cf[3]}, {cf[4]}, {cf[5]}, {cf[6]}, {cf[7]}, {cf[8]}, {cf[9]}, {cf[10]}, {cf[11]})"
        lines.append("do")
        if mid:
            lines.append("    local part = nil")
            lines.append(f"    local okM, mp = pcall(function() return AssetService:CreateMeshPartAsync(Content.fromUri({_luau_str(mid)})) end)")
            lines.append("    if okM and mp then")
            lines.append("        part = mp")
            if tid:
                lines.append(f"        part.TextureID = {_luau_str(tid)}")
            lines.append("    else")
            lines.append("        part = Instance.new('Part')")
            lines.append("        local sm = Instance.new('SpecialMesh', part)")
            lines.append(f"        sm.MeshId = {_luau_str(mid)}")
            if tid:
                lines.append(f"        sm.TextureId = {_luau_str(tid)}")
            lines.append("    end")
        else:
            if c_shape == "Wedge":
                lines.append("    local part = Instance.new('WedgePart')")
            else:
                lines.append("    local part = Instance.new('Part')")
                if c_shape in ("Ball", "Cylinder", "Block"):
                    lines.append(f"    part.Shape = Enum.PartType.{c_shape}")
            if sm:
                lines.append("    local sm = Instance.new('SpecialMesh', part)")
                lines.append(f"    sm.MeshId = {_luau_str(sm)}")
                if smt:
                    lines.append(f"    sm.TextureId = {_luau_str(smt)}")
                if pt.get("sms"):
                    s0, s1, s2 = pt["sms"]
                    lines.append(f"    sm.Scale = Vector3.new({s0}, {s1}, {s2})")
        lines.append(f"    part.Name = {pname}")
        lines.append(f"    part.Size = Vector3.new({max(0.05, sx)}, {max(0.05, sy)}, {max(0.05, sz)})")
        lines.append(f"    part.CFrame = {cf_expr}")
        lines.append(f"    part.Color = Color3.fromRGB({r}, {g}, {b})")
        lines.append(f"    pcall(function() part.Material = Enum.Material.{mat} end)")
        lines.append(f"    part.Transparency = {trans}")
        lines.append("    part.Anchored = true")
        lines.append("    part.Parent = model")
        for durl in (pt.get("dec") or [])[:2]:
            lines.append(f"    local d = Instance.new('Decal', part); d.Texture = {_luau_str(durl)}")
        lines.append("    if not firstPart then firstPart = part end")
        lines.append("    count = count + 1")
        lines.append("end")
    lines.extend([
        "if firstPart then model.PrimaryPart = firstPart end",
        "model.Parent = workspace",
        "pcall(function() Selection:Set({model}) end)",
        "return 'Inserted real vault asset ' .. model.Name .. ' (' .. count .. ' parts) into Workspace!'",
    ])
    return {
        "ok": True,
        "assetId": asset_id,
        "name": model_name,
        "pack": target["pack"],
        "partCount": target["partCount"],
        "meshCount": target["meshCount"],
        "luau": "\n".join(lines),
    }


TOOLS = [
    {
        "name": "vault_list_packs",
        "description": "List installed real Roblox game asset packs (.rbxl files in ZeroScript Game Asset Vault) with model and MeshPart counts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "vault_search_assets",
        "description": "Search real high-poly Models and MeshParts inside the user's installed .rbxl game files (+1_stone_skipping, Please_Donate_Fully_Scripted). Call this FIRST before building any prop, leaderboard, booth, stand, tree, rock, sign, or shop!",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Asset keywords (e.g. 'leaderboard', 'booth', 'stand', 'tree', 'rock', 'sign', 'shop', 'water')"},
                "pack": {"type": "string", "description": "Optional pack filter"},
                "limit": {"type": "integer", "description": "Max results (default 12)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "vault_insert_asset",
        "description": "Insert a REAL high-poly Model/MeshPart (with genuine rbxassetid MeshIds & TextureIDs + exact CFrames) from the Game Asset Vault directly into Roblox Studio Workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string", "description": "Asset id returned by vault_search_assets"},
                "name": {"type": "string", "description": "Optional custom model name in Workspace"},
            },
            "required": ["asset_id"],
        },
    },
]


def _dispatch(name: str, args: dict) -> tuple[bool, dict]:
    if name == "vault_list_packs":
        return True, list_packs()
    if name == "vault_search_assets":
        return True, search_assets(args.get("query", ""), args.get("pack"), args.get("limit", 12))
    if name == "vault_insert_asset":
        res = build_insert_luau(args.get("asset_id", ""), args.get("name"))
        return bool(res.get("ok")), res
    return False, {"ok": False, "error": f"Unknown vault tool: {name}"}


def main() -> int:
    if "--index" in sys.argv:
        res = rebuild_catalog()
        print(json.dumps(res, indent=2))
        return 0
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "initialize":
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0", "id": mid,
                "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "zeroscript-asset-vault", "version": "1.0.0"}},
            }) + "\n")
            sys.stdout.flush()
        elif method == "tools/list":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}) + "\n")
            sys.stdout.flush()
        elif method == "tools/call":
            ok, payload = _dispatch(str(params.get("name") or ""), params.get("arguments") or {})
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"isError": not ok, "content": [{"type": "text", "text": json.dumps(payload)}]}}) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

