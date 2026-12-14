"""Binary DSF reader (X-Plane DSF spec v1), numpy + stdlib.

``read(path, want=...)`` returns a :class:`Dsf` with
- ``props``: the HEAD/PROP pairs (``sim/west`` ...),
- ``terrain_defs`` / ``object_defs`` / ``polygon_defs`` / ``network_defs``,
- ``objects``: ``(def_index, lon, lat, heading, msl_or_nan)`` rows,
- ``polygons``: ``{"def", "param", "windings": [ (k, planes) arrays ]}``,
- ``patches`` (only with ``want`` containing ``"mesh"``): per terrain patch
  ``{"def", "flags", "tris": (m, 3, planes)}``; ``flags & 1`` = physical.

A 7-Zip compressed DSF (as X-Plane ships its global scenery) is unpacked
with a ``7z``/``7zz``/``7za`` binary or the ``py7zr`` module when either is
available; otherwise :class:`DsfError` says which to install.
"""

from __future__ import annotations

import dataclasses as dc
import os
import shutil
import struct
import subprocess
import tempfile

import numpy as np


class DsfError(RuntimeError):
    pass


@dc.dataclass
class Dsf:
    path: str
    props: dict
    terrain_defs: list
    object_defs: list
    polygon_defs: list
    network_defs: list
    objects: np.ndarray  # (n, 5): def, lon, lat, heading, msl (nan = on ground)
    polygons: list
    patches: list


def _raw_bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] == b"XPLNEDSF":
        return data
    if data[:6] == b"7z\xbc\xaf\x27\x1c":
        return _un7z(path)
    raise DsfError(f"{path}: not a DSF (no XPLNEDSF header)")


def _un7z(path: str) -> bytes:
    exe = next((shutil.which(x) for x in ("7zz", "7z", "7za") if shutil.which(x)), None)
    if exe:
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(
                [exe, "x", "-y", f"-o{td}", path],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for root, _d, files in os.walk(td):
                for f in files:
                    with open(os.path.join(root, f), "rb") as fh:
                        return fh.read()
    try:
        import py7zr  # optional

        with py7zr.SevenZipFile(path) as z:
            return next(iter(z.readall().values())).read()
    except ImportError:
        pass
    raise DsfError(f"{path} is 7-Zip compressed: install a 7z binary (p7zip/7-Zip) or py7zr")


def _atoms(buf: memoryview, start: int, end: int):
    """Yield ``(id, payload_start, payload_end)`` of the atoms in ``buf[start:end]``."""
    p = start
    while p + 8 <= end:
        aid = bytes(buf[p : p + 4])[::-1].decode("latin-1")
        n = struct.unpack_from("<I", buf, p + 4)[0]
        if n < 8 or p + n > end:
            break
        yield aid, p + 8, p + n
        p += n


def _strings(buf, a, b) -> list[str]:
    return [s.decode("utf-8", "replace") for s in bytes(buf[a:b]).split(b"\0")[:-1]]


def _pool(buf, a, b, wide: bool):
    """Decode a POOL/PO32 atom: ``(planes, n)`` raw unsigned ints."""
    n, planes = struct.unpack_from("<IB", buf, a)
    p = a + 5
    dt = np.dtype("<u4") if wide else np.dtype("<u2")
    sz = dt.itemsize
    out = np.zeros((planes, n), dtype=np.uint64 if wide else np.uint32)
    for k in range(planes):
        mode = buf[p]
        p += 1
        if mode in (0, 1):
            v = np.frombuffer(buf, dt, n, p).astype(np.int64)
            p += n * sz
        else:
            vals = []
            got = 0
            while got < n:
                code = buf[p]
                p += 1
                cnt = code & 0x7F
                if code & 0x80:
                    vals.append(np.full(cnt, np.frombuffer(buf, dt, 1, p)[0], dtype=np.int64))
                    p += sz
                else:
                    vals.append(np.frombuffer(buf, dt, cnt, p).astype(np.int64))
                    p += cnt * sz
                got += cnt
            v = np.concatenate(vals)[:n] if vals else np.zeros(n, np.int64)
        if mode in (1, 3):
            v = np.cumsum(v) % (2 ** (8 * sz))
        out[k] = v
    return out


def _scale(buf, a, b):
    v = np.frombuffer(buf, "<f4", (b - a) // 4, a)
    return v[0::2].astype(float), v[1::2].astype(float)


def read(path: str, want=("objects", "polygons")) -> Dsf:
    data = _raw_bytes(path)
    buf = memoryview(data)
    end = len(data) - 16  # trailing MD5
    props, tdefs, odefs, pdefs, ndefs = {}, [], [], [], []
    raw_pools, scals, raw32, scals32 = [], [], [], []
    cmds = None
    for aid, a, b in _atoms(buf, 12, end):
        if aid == "HEAD":
            for sid, sa, sb in _atoms(buf, a, b):
                if sid == "PROP":
                    s = _strings(buf, sa, sb)
                    props.update(zip(s[0::2], s[1::2], strict=False))
        elif aid == "DEFN":
            for sid, sa, sb in _atoms(buf, a, b):
                lst = {"TERT": tdefs, "OBJT": odefs, "POLY": pdefs, "NETW": ndefs}.get(sid)
                if lst is not None:
                    lst.extend(_strings(buf, sa, sb))
        elif aid == "GEOD":
            for sid, sa, sb in _atoms(buf, a, b):
                if sid == "POOL":
                    raw_pools.append((sa, sb))
                elif sid == "SCAL":
                    scals.append(_scale(buf, sa, sb))
                elif sid == "PO32":
                    raw32.append((sa, sb))
                elif sid == "SC32":
                    scals32.append(_scale(buf, sa, sb))
        elif aid == "CMDS":
            cmds = (a, b)
    pools = []
    for (sa, sb), (sc, off) in zip(raw_pools, scals, strict=False):
        r = _pool(buf, sa, sb, False)
        pools.append(
            (r.T.astype(float) / 65535.0) * sc[None, : r.shape[0]] + off[None, : r.shape[0]]
        )
    objects, polygons, patches = [], [], []
    if cmds is not None:
        _commands(buf, cmds[0], cmds[1], pools, set(want), objects, polygons, patches)
    obj = np.array(objects, float).reshape(-1, 5)
    return Dsf(path, props, tdefs, odefs, pdefs, ndefs, obj, polygons, patches)


def _commands(buf, p, end, pools, want, objects, polygons, patches):
    U16, U32 = struct.Struct("<H"), struct.Struct("<I")
    pool = 0
    cur_def = 0
    patch = None
    tri_idx: list = []  # (pool, np.array indices) of the current patch, triangle list order
    want_mesh, want_obj, want_poly = "mesh" in want, "objects" in want, "polygons" in want

    def flush():
        if patch is not None and tri_idx:
            verts = np.concatenate([_pad(pools[pl][idx], 7) for pl, idx in tri_idx])
            m = len(verts) // 3
            patch["tris"] = verts[: 3 * m].reshape(m, 3, -1)
            patches.append(patch)

    def tri_from(kind, idx):
        if kind == "tri":
            return idx
        if kind == "strip":
            k = np.arange(len(idx) - 2)
            even = (k % 2) == 0
            t = np.stack(
                [
                    idx[k],
                    np.where(even, idx[k + 1], idx[k + 2]),
                    np.where(even, idx[k + 2], idx[k + 1]),
                ],
                1,
            )
            return t.reshape(-1)
        k = np.arange(1, len(idx) - 1)
        return np.stack([np.full(len(k), idx[0]), idx[k], idx[k + 1]], 1).reshape(-1)

    while p < end:
        c = buf[p]
        p += 1
        if c == 1:
            pool = U16.unpack_from(buf, p)[0]
            p += 2
        elif c == 2:
            p += 4
        elif c == 3:
            cur_def = buf[p]
            p += 1
        elif c == 4:
            cur_def = U16.unpack_from(buf, p)[0]
            p += 2
        elif c == 5:
            cur_def = U32.unpack_from(buf, p)[0]
            p += 4
        elif c == 6:
            p += 1
        elif c in (7, 8):
            if c == 7:
                a = U16.unpack_from(buf, p)[0]
                b = a + 1
                p += 2
            else:
                a, b = struct.unpack_from("<HH", buf, p)
                p += 4
            if want_obj:
                P = pools[pool]
                for i in range(a, b):
                    row = P[i]
                    msl = row[3] if len(row) > 3 else np.nan
                    objects.append((cur_def, row[0], row[1], row[2], msl))
        elif c == 9:
            n = buf[p]
            p += 1 + 2 * n
        elif c == 10:
            p += 4
        elif c == 11:
            n = buf[p]
            p += 1 + 4 * n
        elif c == 12:
            param, n = struct.unpack_from("<HB", buf, p)
            p += 3
            idx = np.frombuffer(buf, "<u2", n, p)
            p += 2 * n
            if want_poly:
                polygons.append({"def": cur_def, "param": param, "windings": [pools[pool][idx]]})
        elif c == 13:
            param, a, b = struct.unpack_from("<HHH", buf, p)
            p += 6
            if want_poly:
                polygons.append({"def": cur_def, "param": param, "windings": [pools[pool][a:b]]})
        elif c == 14:
            param, nw = struct.unpack_from("<HB", buf, p)
            p += 3
            wind = []
            for _ in range(nw):
                n = buf[p]
                p += 1
                idx = np.frombuffer(buf, "<u2", n, p)
                p += 2 * n
                wind.append(pools[pool][idx] if want_poly else None)
            if want_poly:
                polygons.append({"def": cur_def, "param": param, "windings": wind})
        elif c == 15:
            param, n = struct.unpack_from("<HB", buf, p)
            p += 3
            idx = np.frombuffer(buf, "<u2", n + 1, p)
            p += 2 * (n + 1)
            if want_poly:
                polygons.append(
                    {
                        "def": cur_def,
                        "param": param,
                        "windings": [pools[pool][idx[k] : idx[k + 1]] for k in range(n)],
                    }
                )
        elif c in (16, 17, 18):
            flags = patch["flags"] if (c == 16 and patch) else 1
            if c == 17:
                flags = buf[p]
                p += 1
            elif c == 18:
                flags = buf[p]
                p += 9
            if want_mesh:
                flush()
            patch = {"def": cur_def, "flags": flags}
            tri_idx = []
        elif c in (23, 26, 29):
            n = buf[p]
            p += 1
            idx = np.frombuffer(buf, "<u2", n, p).astype(np.int64)
            p += 2 * n
            if want_mesh:
                tri_idx.append((pool, tri_from({23: "tri", 26: "strip", 29: "fan"}[c], idx)))
        elif c in (24, 27, 30):
            n = buf[p]
            p += 1
            pr = np.frombuffer(buf, "<u2", 2 * n, p).reshape(n, 2).astype(np.int64)
            p += 4 * n
            if want_mesh:
                kind = {24: "tri", 27: "strip", 30: "fan"}[c]
                t = tri_from(kind, np.arange(n))
                for k in t:
                    tri_idx.append((int(pr[k, 0]), pr[k : k + 1, 1]))
        elif c in (25, 28, 31):
            a, b = struct.unpack_from("<HH", buf, p)
            p += 4
            if want_mesh:
                tri_idx.append(
                    (
                        pool,
                        tri_from(
                            {25: "tri", 28: "strip", 31: "fan"}[c], np.arange(a, b, dtype=np.int64)
                        ),
                    )
                )
        elif c == 32:
            p += 1 + buf[p]
        elif c == 33:
            p += 2 + U16.unpack_from(buf, p)[0]
        elif c == 34:
            p += 4 + U32.unpack_from(buf, p)[0]
        else:
            raise DsfError(f"unknown DSF command {c} at byte {p - 1}")
    if want_mesh:
        flush()


def _pad(a: np.ndarray, k: int) -> np.ndarray:
    if a.shape[1] >= k:
        return a[:, :k]
    return np.concatenate([a, np.full((len(a), k - a.shape[1]), np.nan)], 1)


def tile_of(lat: float, lon: float) -> str:
    import math

    la, lo = int(math.floor(lat)), int(math.floor(lon))
    return f"{la:+03d}{lo:+04d}"


def find_dsfs(root: str, tiles: set | None = None) -> list[str]:
    """Every ``Earth nav data/*/*.dsf`` under a scenery pack (optionally only ``tiles``)."""
    out = []
    end = os.path.join(root, "Earth nav data")
    # followlinks: a tile folder linked into a review copy of a pack must be read too
    for d, _s, files in os.walk(end, followlinks=True):
        for f in files:
            if f.lower().endswith(".dsf") and (tiles is None or f[:-4] in tiles):
                out.append(os.path.join(d, f))
    return sorted(out)


def mesh_triangles(path: str, box=None):
    """Physical terrain triangles of a base-mesh DSF: ``(tris (m,3,3) lon/lat/elev,
    uv (m,3,2) or None, terrain_def (m,), terrain_defs)``; ``box`` =
    ``(west, south, east, north)`` keeps triangles with a corner inside."""
    d = read(path, want=("mesh",))
    T, UV, D = [], [], []
    for pt in d.patches:
        if not pt["flags"] & 1 or "tris" not in pt:
            continue
        t = pt["tris"]
        if box is not None:
            w, s, e, n = box
            lo, la = t[..., 0], t[..., 1]
            keep = ((lo >= w) & (lo <= e) & (la >= s) & (la <= n)).any(1)
            t = t[keep]
        if not len(t):
            continue
        T.append(t[..., :3])
        UV.append(t[..., 5:7] if t.shape[2] >= 7 else np.full(t.shape[:2] + (2,), np.nan))
        D.append(np.full(len(t), pt["def"]))
    if not T:
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 2)), np.zeros(0, int), d.terrain_defs
    return np.concatenate(T), np.concatenate(UV), np.concatenate(D), d.terrain_defs
