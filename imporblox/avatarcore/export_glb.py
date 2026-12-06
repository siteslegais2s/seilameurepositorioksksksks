"""Exportador GLB (glTF 2.0 binário) sem dependências externas."""
import json
import struct


def _pad(b, ch=b"\x00"):
    return b + ch * ((4 - len(b) % 4) % 4)


def export_glb(mesh, path, name="RobloxAvatar"):
    blob = bytearray()
    views, accessors, images, textures, materials, prims = [], [], [], [], [], []

    def add_view(data, target=None):
        nonlocal blob
        off = len(blob)
        blob += data
        blob += b"\x00" * ((4 - len(blob) % 4) % 4)
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        views.append(v)
        return len(views) - 1

    def add_acc(values, comp, typ, n, target=None, minmax=False, ctype=5126):
        fmt = {5126: "f", 5125: "I"}[ctype]
        data = struct.pack("<%d%s" % (len(values), fmt), *values)
        acc = {"bufferView": add_view(data, target), "componentType": ctype,
               "count": n, "type": typ}
        if minmax:
            acc["min"] = [min(values[i::comp]) for i in range(comp)]
            acc["max"] = [max(values[i::comp]) for i in range(comp)]
        accessors.append(acc)
        return len(accessors) - 1

    tex_index = {}
    mat_index = {}
    for s in mesh.submeshes:
        m = mesh.materials.get(s.material)
        if s.material not in mat_index:
            pbr = {"metallicFactor": 0.0, "roughnessFactor": 0.9}
            mat = {"name": s.material, "pbrMetallicRoughness": pbr, "doubleSided": True}
            if m is not None:
                pbr["baseColorFactor"] = [*m.color, m.alpha]
                if m.texture and m.texture_bytes:
                    if m.texture not in tex_index:
                        iv = add_view(m.texture_bytes)
                        images.append({"bufferView": iv, "mimeType": "image/png", "name": m.texture})
                        textures.append({"source": len(images) - 1, "sampler": 0})
                        tex_index[m.texture] = len(textures) - 1
                    pbr["baseColorTexture"] = {"index": tex_index[m.texture]}
                    pbr["baseColorFactor"] = [1, 1, 1, m.alpha]
                    mat["alphaMode"] = "MASK"   # roupas/decalques usam transparência
                    mat["alphaCutoff"] = 0.5
                if m.alpha < 0.999:
                    mat["alphaMode"] = "BLEND"
            materials.append(mat)
            mat_index[s.material] = len(materials) - 1

        n = len(s.positions)
        pos = [c for p in s.positions for c in p]
        nor = [c for p in s.normals for c in p]
        uv = [c for (u, v) in s.uvs for c in (u, 1.0 - v)]
        prims.append({
            "attributes": {
                "POSITION": add_acc(pos, 3, "VEC3", n, 34962, True),
                "NORMAL": add_acc(nor, 3, "VEC3", n, 34962),
                "TEXCOORD_0": add_acc(uv, 2, "VEC2", n, 34962),
            },
            "indices": add_acc(s.indices, 1, "SCALAR", len(s.indices), 34963, ctype=5125),
            "material": mat_index[s.material],
        })

    gltf = {
        "asset": {"version": "2.0", "generator": "imporblox"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": name, "mesh": 0}],
        "meshes": [{"name": name, "primitives": prims}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    if images:
        gltf["images"] = images
        gltf["textures"] = textures
        gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]

    js = _pad(json.dumps(gltf, separators=(",", ":")).encode("utf-8"), b" ")
    bin_ = _pad(bytes(blob))
    total = 12 + 8 + len(js) + 8 + len(bin_)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON")); f.write(js)
        f.write(struct.pack("<I4s", len(bin_), b"BIN\x00")); f.write(bin_)
    return path
