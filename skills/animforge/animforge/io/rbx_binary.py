"""Read Roblox binary files (.rbxl places and .rbxm models, zstd or LZ4 chunks) into a plain instance tree, without Studio or Rojo.

Rojo only reads models with one top-level instance and no places, so this is how AnimForge reads Eclipse / Moon Animator projects
and KeyframeSequences saved inside a place (ServerStorage), e.g. `af import --eclipse <place.rbxl>`.

    doc = read(path)                       -> Doc: doc.roots, doc.find("ServerStorage/Eclipse Animator Saves"), inst.children ...
    inst.cls, inst.name, inst.props[...], inst.attrs (decoded AttributesSerialize), inst.parent

Property types decoded: String, Bool, Int32, Float32, Float64, Enum, Referent, Vector3, CFrame, Color3 (others are skipped).
Attribute types: string, bool, number, Vector2/3, CFrame, Color3, EnumItem, NumberRange, NumberSequence, ColorSequence, UDim(2), Rect.
Format notes: rbx-dom's binary spec (chunks META/SSTR/INST/PROP/PRNT/END; interleaved big-endian ints, rotated floats).
"""
import struct

import numpy as np

AXES = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1)]


class Inst:
    __slots__ = ("ref", "cls", "props", "children", "parent")

    def __init__(self, ref, cls):
        self.ref, self.cls, self.props, self.children, self.parent = ref, cls, {}, [], None

    @property
    def name(self):
        return self.props.get("Name", "")

    @property
    def attrs(self):
        raw = self.props.get("AttributesSerialize")
        return attributes(raw.encode("utf8") if isinstance(raw, str) else raw) if raw else {}      # (_prop decodes as utf8 when it can)

    def child(self, name):
        return next((c for c in self.children if c.name == name), None)

    def path(self):
        out, p = [], self
        while p is not None:
            out.append(p.name or p.cls)
            p = p.parent
        return "/".join(reversed(out))

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def __repr__(self):
        return "<%s %r>" % (self.cls, self.name)


class Doc:
    def __init__(self, insts, roots, meta):
        self.insts, self.roots, self.meta = insts, roots, meta

    def find(self, path):
        """'ServerStorage/Eclipse Animator Saves' (names; the first part may also be a top-level class name)"""
        parts = [p for p in path.replace("\\", "/").split("/") if p]
        cur = next((r for r in self.roots if r.name == parts[0] or r.cls == parts[0]), None)
        for p in parts[1:]:
            if cur is None:
                return None
            cur = cur.child(p)
        return cur

    def walk(self):
        for r in self.roots:
            yield from r.walk()


# ------------------------------------------------------------------------------------------------ decoding helpers
def _lz4(src, ulen):
    dst, i, n = bytearray(), 0, len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit = tok >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        dst += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        ml = tok & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        st = len(dst) - off
        if off >= ml:
            dst += dst[st:st + ml]
        else:
            for k in range(ml):
                dst.append(dst[st + k])
    return bytes(dst)


def _chunks(b):
    pos = 32
    zd = None
    while pos + 16 <= len(b):
        name = b[pos:pos + 4].rstrip(b"\0").decode("ascii", "replace")
        clen, ulen = struct.unpack("<II", b[pos + 4:pos + 12])
        pos += 16
        n = clen if clen else ulen
        data = b[pos:pos + n]
        pos += n
        if clen:
            if data[:4] == b"\x28\xb5\x2f\xfd":
                if zd is None:
                    import zstandard
                    zd = zstandard.ZstdDecompressor()
                data = zd.decompress(data, max_output_size=ulen)
            else:
                data = _lz4(data, ulen)
        yield name, data
        if name == "END":
            break


class _R:
    def __init__(self, data):
        self.d, self.i = data, 0

    def u8(self):
        v = self.d[self.i]
        self.i += 1
        return v

    def u32(self):
        v = struct.unpack_from("<I", self.d, self.i)[0]
        self.i += 4
        return v

    def string(self):
        n = self.u32()
        s = self.d[self.i:self.i + n]
        self.i += n
        return s

    def raw(self, n):
        s = self.d[self.i:self.i + n]
        self.i += n
        return s

    def interleaved(self, count, width=4):
        """count big-endian values of `width` bytes stored byte-plane by byte-plane -> uint array"""
        raw = np.frombuffer(self.raw(count * width), np.uint8).reshape(width, count)
        out = np.zeros(count, np.uint64)
        for k in range(width):
            out = (out << np.uint64(8)) | raw[k].astype(np.uint64)
        return out

    def ints(self, count):
        u = self.interleaved(count).astype(np.int64)
        return (u >> 1) ^ -(u & 1)

    def refs(self, count):
        return np.cumsum(self.ints(count)) if count else np.zeros(0, np.int64)

    def floats(self, count):
        u = self.interleaved(count).astype(np.uint32)
        bits = (u >> np.uint32(1)) | ((u & np.uint32(1)) << np.uint32(31))
        return bits.view(np.float32).astype(float)


def _rot(rid):
    xi, yi = divmod(rid - 1, 6)
    r, u = np.array(AXES[xi], float), np.array(AXES[yi], float)
    return np.stack([r, u, np.cross(r, u)], axis=1)


def _prop(r, typ, n):
    """the n values of one PROP chunk (None for a type AnimForge does not need)"""
    if typ == 0x01:
        out = []
        for _ in range(n):
            s = r.string()
            try:
                out.append(s.decode("utf8"))
            except UnicodeDecodeError:
                out.append(bytes(s))
        return out
    if typ == 0x02:
        return [bool(x) for x in r.raw(n)]
    if typ == 0x03:
        return [int(x) for x in r.ints(n)]
    if typ == 0x04:
        return list(r.floats(n))
    if typ == 0x05:
        return list(struct.unpack_from("<%dd" % n, r.raw(8 * n)))
    if typ == 0x0C:
        rr, gg, bb = r.floats(n), r.floats(n), r.floats(n)
        return [(rr[k], gg[k], bb[k]) for k in range(n)]
    if typ == 0x0E:
        x, y, z = r.floats(n), r.floats(n), r.floats(n)
        return [(x[k], y[k], z[k]) for k in range(n)]
    if typ == 0x10:
        rots = []
        for _ in range(n):
            rid = r.u8()
            rots.append(np.array(struct.unpack_from("<9f", r.raw(36)), float).reshape(3, 3) if rid == 0 else _rot(rid))
        x, y, z = r.floats(n), r.floats(n), r.floats(n)
        out = []
        for k in range(n):
            m = np.eye(4)
            m[:3, :3] = rots[k]
            m[:3, 3] = (x[k], y[k], z[k])
            out.append(m)
        return out
    if typ == 0x12:
        return [int(x) for x in r.interleaved(n)]
    if typ == 0x13:
        return [int(x) for x in r.refs(n)]
    return None


def read(path):
    with open(path, "rb") as f:
        b = f.read()
    if b[:8] != b"<roblox!":
        raise ValueError("%s is not a binary Roblox file (an XML .rbxmx/.rbxlx? use rbx_read)" % path)
    classes, insts, meta = {}, {}, {}
    for name, data in _chunks(b):
        r = _R(data)
        if name == "META":
            for _ in range(r.u32()):
                meta[r.string().decode("utf8", "replace")] = r.string().decode("utf8", "replace")
        elif name == "INST":
            cid = r.u32()
            cls = r.string().decode("utf8")
            r.u8()
            n = r.u32()
            refs = [int(x) for x in r.refs(n)]
            classes[cid] = (cls, refs)
            for ref in refs:
                insts[ref] = Inst(ref, cls)
        elif name == "PROP":
            cid = r.u32()
            pname = r.string().decode("utf8")
            typ = r.u8()
            cls, refs = classes[cid]
            try:
                vals = _prop(r, typ, len(refs))
            except Exception:              # a malformed or unknown property: skip it, keep the rest
                vals = None
            if vals is not None:
                for ref, v in zip(refs, vals):
                    insts[ref].props[pname] = v
        elif name == "PRNT":
            r.u8()
            n = r.u32()
            kids, pars = r.refs(n), r.refs(n)
            for c, p in zip(kids, pars):
                c, p = int(c), int(p)
                if c in insts and p in insts:
                    insts[c].parent = insts[p]
                    insts[p].children.append(insts[c])
    roots = [i for i in insts.values() if i.parent is None]
    return Doc(insts, roots, meta)


# ------------------------------------------------------------------------------------------------ attributes
def attributes(raw):
    """AttributesSerialize bytes -> {name: value} (CFrames as 4x4 numpy matrices)"""
    if isinstance(raw, str):
        raw = raw.encode("latin1") if not raw.isascii() else raw.encode()
    if not raw:
        return {}
    r = _R(raw)
    out = {}
    for _ in range(r.u32()):
        key = r.string().decode("utf8", "replace")
        out[key] = _attr(r, r.u8())
    return out


def _f32(r, n=1):
    v = struct.unpack_from("<%df" % n, r.raw(4 * n))
    return v[0] if n == 1 else tuple(v)


def _attr(r, t):
    if t == 0x02:
        s = r.string()
        try:
            return s.decode("utf8")
        except UnicodeDecodeError:
            return bytes(s)
    if t == 0x03:
        return bool(r.u8())
    if t == 0x05:
        return _f32(r)
    if t == 0x06:
        return struct.unpack_from("<d", r.raw(8))[0]
    if t == 0x09:
        return (_f32(r), struct.unpack_from("<i", r.raw(4))[0])
    if t == 0x0A:
        return (_attr(r, 0x09), _attr(r, 0x09))
    if t == 0x0E:
        return r.u32()
    if t in (0x0F, 0x11):
        return _f32(r, 3)
    if t == 0x10:
        return _f32(r, 2)
    if t == 0x14:
        pos = _f32(r, 3)
        rid = r.u8()
        rot = np.array(_f32(r, 9), float).reshape(3, 3) if rid == 0 else _rot(rid)
        m = np.eye(4)
        m[:3, :3] = rot
        m[:3, 3] = pos
        return m
    if t == 0x15:
        return (r.string().decode("utf8"), r.u32())
    if t == 0x17:
        return [_f32(r, 3) for _ in range(r.u32())]
    if t == 0x19:
        return [_f32(r, 5) for _ in range(r.u32())]
    if t == 0x1B:
        return _f32(r, 2)
    if t == 0x1C:
        return _f32(r, 4)
    raise ValueError("attribute type 0x%02x not supported" % t)
