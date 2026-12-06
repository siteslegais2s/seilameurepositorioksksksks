"""Leitura do OBJ/MTL do Roblox para uma estrutura simples usada por todos os exportadores."""
import io
import math


class SubMesh:
    def __init__(self, material):
        self.material = material      # nome do material
        self.positions = []           # [(x,y,z)]
        self.normals = []             # [(x,y,z)]
        self.uvs = []                 # [(u,v)]
        self.groups = []              # nome do grupo OBJ de cada vértice
        self.indices = []             # triângulos (3 índices por face)
        self._map = {}


class Material:
    def __init__(self, name):
        self.name = name
        self.color = (1.0, 1.0, 1.0)
        self.alpha = 1.0
        self.texture = None           # nome do arquivo de textura (png) ou None
        self.texture_bytes = None


class Mesh:
    def __init__(self):
        self.submeshes = []
        self.materials = {}

    def all_positions(self):
        for s in self.submeshes:
            yield from s.positions

    def bbox(self):
        pts = list(self.all_positions())
        mn = tuple(min(p[i] for p in pts) for i in range(3))
        mx = tuple(max(p[i] for p in pts) for i in range(3))
        return mn, mx

    def transform(self, fn_pos, fn_dir):
        for s in self.submeshes:
            s.positions = [fn_pos(p) for p in s.positions]
            s.normals = [fn_dir(n) for n in s.normals]

    def textures(self):
        """{nome_arquivo: bytes} das texturas usadas."""
        out = {}
        for m in self.materials.values():
            if m.texture and m.texture_bytes:
                out[m.texture] = m.texture_bytes
        return out


def parse_mtl(text, textures_by_hash):
    mats = {}
    cur = None
    for line in text.splitlines():
        parts = line.strip().split()
        if not parts:
            continue
        k = parts[0]
        if k == "newmtl":
            cur = Material(" ".join(parts[1:]))
            mats[cur.name] = cur
        elif cur is None:
            continue
        elif k == "Kd" and len(parts) >= 4:
            cur.color = tuple(float(x) for x in parts[1:4])
        elif k == "d" and len(parts) >= 2:
            cur.alpha = float(parts[1])
        elif k in ("map_Kd", "map_d") and len(parts) >= 2 and cur.texture is None:
            h = parts[-1]
            if h in textures_by_hash:
                cur.texture = f"tex_{len([m for m in mats.values() if m.texture]) }.png"
                cur.texture_bytes = textures_by_hash[h]
    return mats


def _norm(v):
    l = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


def parse_obj(obj_bytes, mtl_bytes, textures_by_hash):
    mesh = Mesh()
    mesh.materials = parse_mtl(mtl_bytes.decode("utf-8", "ignore"), textures_by_hash)
    vs, vts, vns = [], [], []
    group = "default"
    cur = None
    subs = {}

    def get_sub(name):
        if name not in subs:
            subs[name] = SubMesh(name)
            mesh.submeshes.append(subs[name])
            if name not in mesh.materials:
                mesh.materials[name] = Material(name)
        return subs[name]

    for raw in io.StringIO(obj_bytes.decode("utf-8", "ignore")):
        parts = raw.split()
        if not parts:
            continue
        k = parts[0]
        if k == "v":
            vs.append((float(parts[1]), float(parts[2]), float(parts[3])))
        elif k == "vt":
            vts.append((float(parts[1]), float(parts[2]) if len(parts) > 2 else 0.0))
        elif k == "vn":
            vns.append(_norm((float(parts[1]), float(parts[2]), float(parts[3]))))
        elif k in ("g", "o"):
            group = " ".join(parts[1:]) or "default"
        elif k == "usemtl":
            cur = get_sub(" ".join(parts[1:]))
        elif k == "f":
            if cur is None:
                cur = get_sub("default")
            idx = []
            for tok in parts[1:]:
                a = tok.split("/")
                vi = int(a[0]); vi = vi - 1 if vi > 0 else len(vs) + vi
                ti = None
                ni = None
                if len(a) > 1 and a[1]:
                    ti = int(a[1]); ti = ti - 1 if ti > 0 else len(vts) + ti
                if len(a) > 2 and a[2]:
                    ni = int(a[2]); ni = ni - 1 if ni > 0 else len(vns) + ni
                key = (vi, ti, ni, group)
                j = cur._map.get(key)
                if j is None:
                    j = len(cur.positions)
                    cur._map[key] = j
                    cur.positions.append(vs[vi])
                    cur.uvs.append(vts[ti] if ti is not None else (0.0, 0.0))
                    cur.normals.append(vns[ni] if ni is not None else (0.0, 1.0, 0.0))
                    cur.groups.append(group)
                idx.append(j)
            for t in range(1, len(idx) - 1):  # triangula polígonos
                cur.indices += [idx[0], idx[t], idx[t + 1]]
    mesh.submeshes = [s for s in mesh.submeshes if s.indices]
    for s in mesh.submeshes:
        del s._map
    return mesh
