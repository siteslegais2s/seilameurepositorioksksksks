"""Exportador FBX 7.4 binário (malha + UV + materiais + texturas embutidas), sem dependências."""
import struct
import zlib

_HEADER = b"Kaydara FBX Binary  \x00\x1a\x00"
_VERSION = 7400
_FILE_ID = b"\x28\xb3\x2a\xeb\xb6\x24\xcc\xc2\xbf\xc8\xb0\x2a\xa9\x2b\xfc\xf1"
_TIME_ID = "1970-01-01 10:00:00:000"
_FOOT_ID = b"\xfa\xbc\xab\x09\xd0\xc8\xd4\x66\xb1\x76\xfb\x83\x1c\xf7\x26\x7e"
_FOOT_MAGIC = b"\xf8\x5a\x8c\x6a\xde\xf5\xd9\x7e\xec\xe9\x0c\xe3\x75\x8f\x29\x0b"


class N:
    """Nó FBX: N(nome, [props], [filhos]). props: valores Python ou tuplas (tipo, valor)."""

    def __init__(self, name, props=(), children=()):
        self.name = name.encode() if isinstance(name, str) else name
        self.props = list(props)
        self.children = list(children)


def _prop(p):
    if isinstance(p, tuple):
        t, v = p
    elif isinstance(p, bool):
        t, v = "C", p
    elif isinstance(p, int):
        t, v = ("I" if -2**31 <= p < 2**31 else "L"), p
    elif isinstance(p, float):
        t, v = "D", p
    elif isinstance(p, (bytes, bytearray)):
        t, v = "R", bytes(p)
    else:
        t, v = "S", str(p)
    if t == "C":
        return b"C" + struct.pack("<B", 1 if v else 0)
    if t in "YIFDL":
        return t.encode() + struct.pack("<" + {"Y": "h", "I": "i", "F": "f", "D": "d", "L": "q"}[t], v)
    if t == "S":
        b = v.encode("utf-8") if isinstance(v, str) else v
        return b"S" + struct.pack("<I", len(b)) + b
    if t == "R":
        return b"R" + struct.pack("<I", len(v)) + v
    if t in "fdlib":
        fmt = {"f": "f", "d": "d", "l": "q", "i": "i", "b": "?"}[t]
        raw = struct.pack("<%d%s" % (len(v), fmt), *v)
        comp = zlib.compress(raw)
        return t.encode() + struct.pack("<III", len(v), 1, len(comp)) + comp
    raise ValueError(t)


def _write(node, out, base):
    props = b"".join(_prop(p) for p in node.props)
    start = len(out)
    out += b"\x00" * 12  # endOffset, numProps, propLen (preenchido depois)
    out += struct.pack("<B", len(node.name)) + node.name + props
    if node.children:
        for c in node.children:
            _write(c, out, base)
        out += b"\x00" * 13
    struct.pack_into("<III", out, start, base + len(out), len(node.props), len(props))


def _p70(*items):
    return N("Properties70", [], [N("P", list(it)) for it in items])


def _nm(name, cls):
    return ("S", name.encode("utf-8") + b"\x00\x01" + cls.encode())


def export_fbx(mesh, path, name="RobloxAvatar", unit_scale=1.0):
    """Coordenadas: Y para cima, unidade = centímetro (padrão FBX)."""
    ids = iter(range(1000000, 9999999))
    objects, conns = [], []
    model_id = next(ids)
    geom_id = next(ids)

    verts, pvi, normals, uvs, uvidx, matidx = [], [], [], [], [], []
    mat_order = []
    base = 0
    for s in mesh.submeshes:
        if s.material not in mat_order:
            mat_order.append(s.material)
        mi = mat_order.index(s.material)
        for p in s.positions:
            verts += [p[0] * unit_scale, p[1] * unit_scale, p[2] * unit_scale]
        uv_base = len(uvs) // 2
        for u, v in s.uvs:
            uvs += [u, v]
        for t in range(0, len(s.indices), 3):
            a, b, c = s.indices[t:t + 3]
            pvi += [base + a, base + b, -(base + c) - 1]
            for k in (a, b, c):
                normals += list(s.normals[k])
                uvidx.append(uv_base + k)
            matidx.append(mi)
        base += len(s.positions)

    def le(kind, extra):
        return N(kind, [0], [N("Version", [101]), N("Name", [""])] + extra)

    geom = N("Geometry", [("L", geom_id), _nm(name, "Geometry"), "Mesh"], [
        N("Properties70"),
        N("GeometryVersion", [124]),
        N("Vertices", [("d", verts)]),
        N("PolygonVertexIndex", [("i", pvi)]),
        le("LayerElementNormal", [N("MappingInformationType", ["ByPolygonVertex"]),
                                  N("ReferenceInformationType", ["Direct"]),
                                  N("Normals", [("d", normals)])]),
        le("LayerElementUV", [N("MappingInformationType", ["ByPolygonVertex"]),
                              N("ReferenceInformationType", ["IndexToDirect"]),
                              N("UV", [("d", uvs)]), N("UVIndex", [("i", uvidx)])]),
        le("LayerElementMaterial", [N("MappingInformationType", ["ByPolygon"]),
                                    N("ReferenceInformationType", ["IndexToDirect"]),
                                    N("Materials", [("i", matidx)])]),
        N("Layer", [0], [N("Version", [100])] + [
            N("LayerElement", [], [N("Type", [t]), N("TypedIndex", [0])])
            for t in ("LayerElementNormal", "LayerElementUV", "LayerElementMaterial")]),
    ])
    model = N("Model", [("L", model_id), _nm(name, "Model"), "Mesh"], [
        N("Version", [232]),
        _p70(("Lcl Translation", "Lcl Translation", "", "A", 0.0, 0.0, 0.0),
             ("Lcl Rotation", "Lcl Rotation", "", "A", 0.0, 0.0, 0.0),
             ("Lcl Scaling", "Lcl Scaling", "", "A", 1.0, 1.0, 1.0),
             ("DefaultAttributeIndex", "int", "Integer", "", 0)),
        N("Shading", [True]), N("Culling", ["CullingOff"]),
    ])
    objects += [geom, model]
    conns += [N("C", ["OO", ("L", model_id), ("L", 0)]),
              N("C", ["OO", ("L", geom_id), ("L", model_id)])]

    n_tex = 0
    for mname in mat_order:
        m = mesh.materials.get(mname)
        mid = next(ids)
        color = m.color if m else (1.0, 1.0, 1.0)
        alpha = m.alpha if m else 1.0
        if m and m.texture:
            color = (1.0, 1.0, 1.0)
        objects.append(N("Material", [("L", mid), _nm(mname, "Material"), ""], [
            N("Version", [102]), N("ShadingModel", ["phong"]), N("MultiLayer", [0]),
            _p70(("DiffuseColor", "Color", "", "A", *map(float, color)),
                 ("DiffuseFactor", "Number", "", "A", 1.0),
                 ("TransparencyFactor", "Number", "", "A", float(1.0 - alpha)),
                 ("Opacity", "double", "Number", "", float(alpha)),
                 ("SpecularFactor", "Number", "", "A", 0.0)),
        ]))
        conns.append(N("C", ["OO", ("L", mid), ("L", model_id)]))
        if m and m.texture and m.texture_bytes:
            tid, vid = next(ids), next(ids)
            n_tex += 1
            objects.append(N("Video", [("L", vid), _nm(m.texture, "Video"), "Clip"], [
                N("Type", ["Clip"]),
                _p70(("Path", "KString", "XRefUrl", "", m.texture)),
                N("UseMipMap", [0]), N("Filename", [m.texture]),
                N("RelativeFilename", [m.texture]), N("Content", [("R", m.texture_bytes)]),
            ]))
            objects.append(N("Texture", [("L", tid), _nm(m.texture, "Texture"), ""], [
                N("Type", ["TextureVideoClip"]), N("Version", [202]),
                N("TextureName", [_nm(m.texture, "Texture")]),
                _p70(("UseMaterial", "bool", "", "", 1)),
                N("Media", [_nm(m.texture, "Video")]),
                N("FileName", [m.texture]), N("RelativeFilename", [m.texture]),
                N("ModelUVTranslation", [0.0, 0.0]), N("ModelUVScaling", [1.0, 1.0]),
                N("Texture_Alpha_Source", ["None"]), N("Cropping", [0, 0, 0, 0]),
            ]))
            conns.append(N("C", ["OP", ("L", tid), ("L", mid), "DiffuseColor"]))
            conns.append(N("C", ["OO", ("L", vid), ("L", tid)]))

    def otype(t, n):
        return N("ObjectType", [t], [N("Count", [n])])

    root = [
        N("FBXHeaderExtension", [], [
            N("FBXHeaderVersion", [1003]), N("FBXVersion", [_VERSION]), N("EncryptionType", [0]),
            N("CreationTimeStamp", [], [N("Version", [1000]), N("Year", [1970]), N("Month", [1]),
                                        N("Day", [1]), N("Hour", [10]), N("Minute", [0]),
                                        N("Second", [0]), N("Millisecond", [0])]),
            N("Creator", ["imporblox"]),
        ]),
        N("FileId", [("R", _FILE_ID)]),
        N("CreationTime", [_TIME_ID]),
        N("Creator", ["imporblox"]),
        N("GlobalSettings", [], [N("Version", [1000]), _p70(
            ("UpAxis", "int", "Integer", "", 1), ("UpAxisSign", "int", "Integer", "", 1),
            ("FrontAxis", "int", "Integer", "", 2), ("FrontAxisSign", "int", "Integer", "", 1),
            ("CoordAxis", "int", "Integer", "", 0), ("CoordAxisSign", "int", "Integer", "", 1),
            ("OriginalUpAxis", "int", "Integer", "", 1), ("OriginalUpAxisSign", "int", "Integer", "", 1),
            ("UnitScaleFactor", "double", "Number", "", 1.0),
            ("OriginalUnitScaleFactor", "double", "Number", "", 1.0))]),
        N("Documents", [], [N("Count", [1]), N("Document", [("L", next(ids)), "Scene", "Scene"], [
            _p70(("SourceObject", "object", "", ""), ("ActiveAnimStackName", "KString", "", "", "")),
            N("RootNode", [("L", 0)])])]),
        N("References"),
        N("Definitions", [], [N("Version", [100]), N("Count", [3 + len(mat_order) + 2 * n_tex]),
                              otype("GlobalSettings", 1), otype("Model", 1), otype("Geometry", 1),
                              otype("Material", len(mat_order)), otype("Texture", n_tex),
                              otype("Video", n_tex)]),
        N("Objects", [], objects),
        N("Connections", [], conns),
    ]

    out = bytearray()
    base = len(_HEADER) + 4
    for node in root:
        _write(node, out, base)
    out += b"\x00" * 13
    out += _FOOT_ID + b"\x00" * 4
    ofs = base + len(out)
    pad = ((ofs + 15) & ~15) - ofs
    out += b"\x00" * (pad or 16)
    out += struct.pack("<I", _VERSION) + b"\x00" * 120 + _FOOT_MAGIC
    with open(path, "wb") as f:
        f.write(_HEADER + struct.pack("<I", _VERSION) + out)
    return path
