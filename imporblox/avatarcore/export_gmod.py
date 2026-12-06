"""Gera um player model do Garry's Mod com esqueleto ValveBiped.

Saída (pasta pronta para compilar com studiomdl/Crowbar, ou já compilada se o GMod
estiver instalado no PC):
  modelsrc/<nome>/reference.smd, <nome>.qc
  materials/models/player/roblox/<nome>/*.vmt + *.vtf
  lua/autorun/roblox_<nome>.lua   (registra o player model no menu do GMod)

A malha recebe pesos rígidos por osso (o avatar do Roblox é feito de peças rígidas),
e o .qc inclui as animações padrão de jogador (m_anm etc.), então ele anda, corre,
pula e segura armas com as animações do próprio GMod.
"""
import math
import os
import re

from .vtf import png_to_vtf, color_vtf

K = 72.0 / 5.2   # studs -> unidades do Source (avatar padrão ~72 unidades de altura)

# (nome, pai, junta, ponta)  — posições em "studs de avatar padrão" (x=frente, y=esquerda, z=cima)
_BONES = [
    ("Pelvis", None, (0, 0, 2.0), (0, 0, 2.3)),
    ("Spine", "Pelvis", (0, 0, 2.3), (0, 0, 2.75)),
    ("Spine1", "Spine", (0, 0, 2.75), (0, 0, 3.2)),
    ("Spine2", "Spine1", (0, 0, 3.2), (0, 0, 3.6)),
    ("Spine4", "Spine2", (0, 0, 3.6), (0, 0, 3.95)),
    ("Neck1", "Spine4", (0, 0, 3.95), (0, 0, 4.15)),
    ("Head1", "Neck1", (0, 0, 4.15), (0, 0, 5.2)),
]
for side, s in (("L", 1), ("R", -1)):
    _BONES += [
        (f"{side}_Clavicle", "Spine4", (0, 0.2 * s, 3.75), (0, 1.0 * s, 3.75)),
        (f"{side}_UpperArm", f"{side}_Clavicle", (0, 1.5 * s, 3.75), (0, 1.5 * s, 2.95)),
        (f"{side}_Forearm", f"{side}_UpperArm", (0, 1.5 * s, 2.95), (0, 1.5 * s, 2.2)),
        (f"{side}_Hand", f"{side}_Forearm", (0, 1.5 * s, 2.2), (0, 1.5 * s, 1.9)),
        (f"{side}_Thigh", "Pelvis", (0, 0.5 * s, 2.0), (0, 0.5 * s, 1.0)),
        (f"{side}_Calf", f"{side}_Thigh", (0, 0.5 * s, 1.0), (0, 0.5 * s, 0.25)),
        (f"{side}_Foot", f"{side}_Calf", (0, 0.5 * s, 0.25), (0.45, 0.5 * s, 0.05)),
        (f"{side}_Toe0", f"{side}_Foot", (0.45, 0.5 * s, 0.05), (0.7, 0.5 * s, 0.05)),
    ]

# ossos que podem "receber" vértices (clavícula e dedo do pé ficam só para animação)
_SKIN = {"Pelvis", "Spine", "Spine1", "Spine2", "Spine4", "Neck1", "Head1",
         "L_UpperArm", "L_Forearm", "L_Hand", "R_UpperArm", "R_Forearm", "R_Hand",
         "L_Thigh", "L_Calf", "L_Foot", "R_Thigh", "R_Calf", "R_Foot"}

# nomes de peças R15 / R6 -> osso
_PART_HINTS = [
    ("head", "Head1"), ("uppertorso", "Spine2"), ("lowertorso", "Pelvis"), ("torso", "Spine1"),
    ("leftupperarm", "L_UpperArm"), ("leftlowerarm", "L_Forearm"), ("lefthand", "L_Hand"),
    ("rightupperarm", "R_UpperArm"), ("rightlowerarm", "R_Forearm"), ("righthand", "R_Hand"),
    ("leftupperleg", "L_Thigh"), ("leftlowerleg", "L_Calf"), ("leftfoot", "L_Foot"),
    ("rightupperleg", "R_Thigh"), ("rightlowerleg", "R_Calf"), ("rightfoot", "R_Foot"),
]


def _vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _vmul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    l = math.sqrt(_dot(a, a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


def _seg_dist(p, a, b):
    ab = _vsub(b, a)
    t = max(0.0, min(1.0, _dot(_vsub(p, a), ab) / (_dot(ab, ab) or 1e-9)))
    d = _vsub(p, _vadd(a, _vmul(ab, t)))
    return _dot(d, d)


def _basis(direction):
    """Eixo X ao longo do osso (convenção Biped)."""
    x = _norm(direction)
    ref = (1.0, 0.0, 0.0) if abs(x[0]) < 0.9 else (0.0, 0.0, 1.0)
    z = _norm(_cross(x, ref))
    y = _cross(z, x)
    return [x, y, z]  # colunas


def _mat_mul_T(A, B):
    """A^T * B, com A e B dados como listas de colunas -> resultado como colunas."""
    return [[_dot(A[i], B[j]) for i in range(3)] for j in range(3)]


def _euler_xyz(cols):
    # R[linha][coluna] ; Source: R = Rz*Ry*Rx
    R = [[cols[c][r] for c in range(3)] for r in range(3)]
    y = math.asin(max(-1.0, min(1.0, -R[2][0])))
    if abs(R[2][0]) < 0.9999:
        x = math.atan2(R[2][1], R[2][2])
        z = math.atan2(R[1][0], R[0][0])
    else:
        x = math.atan2(-R[1][2], R[1][1])
        z = 0.0
    return x, y, z


def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9_]", "_", s).strip("_").lower()
    return s or "avatar"


def fit_skeleton(points, handle_flags):
    """Ajusta as proporções do esqueleto ao corpo (ignorando acessórios)."""
    body = [p for p, h in zip(points, handle_flags) if not h] or points
    top = max(p[2] for p in body)
    sz = top / 5.2 if top > 0 else 1.0
    band = [p for p in body if 2.4 * sz < p[2] < 3.9 * sz]
    half = max((abs(p[1]) for p in band), default=2.0)
    sy = half / 2.0 if half > 0 else 1.0
    sy = max(0.5, min(2.0, sy))
    bones = []
    for name, parent, j, t in _BONES:
        f = lambda v: (v[0] * sz, v[1] * sy, v[2] * sz)
        bones.append((name, parent, f(j), f(t)))
    return bones


def assign_bones(points, groups, bones):
    skin = [(i, b) for i, b in enumerate(bones) if b[0] in _SKIN]
    names = [b[0] for b in bones]

    def nearest(p):
        best, bi = 1e18, 0
        for i, (_, _, j, t) in skin:
            d = _seg_dist(p, j, t)
            if d < best:
                best, bi = d, i
        return bi

    per_vertex = [nearest(p) for p in points]
    result = list(per_vertex)
    top = max(p[2] for p in points) or 1.0
    by_group = {}
    for k, g in enumerate(groups):
        by_group.setdefault(g, []).append(k)
    for g, idxs in by_group.items():
        key = re.sub(r"[^a-z]", "", g.lower())
        hinted = next((b for h, b in _PART_HINTS if key.startswith(h)), None)
        if hinted and hinted in names:
            for k in idxs:
                result[k] = names.index(hinted)
            continue
        zs = [points[k][2] for k in idxs]
        if max(zs) - min(zs) < 0.4 * top:   # peça pequena/rígida: osso único
            c = _vmul(tuple(sum(points[k][a] for k in idxs) for a in range(3)), 1.0 / len(idxs))
            bi = nearest(c)
            for k in idxs:
                result[k] = bi
    return result


def export_gmod(mesh, out_dir, display_name, progress=None):
    """mesh deve estar em coordenadas Source (x frente, y esquerda, z cima) em studs."""
    name = safe_name(display_name)
    mdl_rel = f"player/roblox/{name}"
    mat_rel = f"models/player/roblox/{name}"
    src_dir = os.path.join(out_dir, "modelsrc", name)
    mat_dir = os.path.join(out_dir, "materials", *mat_rel.split("/"))
    lua_dir = os.path.join(out_dir, "lua", "autorun")
    for d in (src_dir, mat_dir, lua_dir):
        os.makedirs(d, exist_ok=True)

    points, groups, flags = [], [], []
    for s in mesh.submeshes:
        points += s.positions
        groups += s.groups
        flags += ["handle" in g.lower() or "accessory" in g.lower() for g in s.groups]
    bones = fit_skeleton(points, flags)
    assign = assign_bones(points, groups, bones)
    index = {b[0]: i for i, b in enumerate(bones)}

    # ---------- materiais ----------
    if progress:
        progress("Convertendo texturas para VTF...")
    mat_names = {}
    for i, s in enumerate(mesh.submeshes):
        if s.material in mat_names:
            continue
        m = mesh.materials.get(s.material)
        mn = f"mat{len(mat_names)}"
        mat_names[s.material] = mn
        if m is not None and m.texture_bytes:
            vtf, alpha = png_to_vtf(m.texture_bytes)
            with open(os.path.join(mat_dir, mn + ".png"), "wb") as f:
                f.write(m.texture_bytes)
        else:
            vtf, alpha = color_vtf(m.color if m else (0.8, 0.8, 0.8))
        if vtf:
            with open(os.path.join(mat_dir, mn + ".vtf"), "wb") as f:
                f.write(vtf)
        with open(os.path.join(mat_dir, mn + ".vmt"), "w") as f:
            f.write('"VertexLitGeneric"\n{\n')
            f.write(f'\t"$basetexture" "{mat_rel}/{mn}"\n')
            if alpha:
                f.write('\t"$alphatest" "1"\n\t"$nocull" "1"\n')
            f.write("}\n")

    # ---------- SMD de referência ----------
    world = []
    for (bn, parent, j, t) in bones:
        world.append((_vmul(j, K), _basis(_vsub(t, j))))
    lines = ["version 1", "nodes"]
    for i, (bn, parent, _, _) in enumerate(bones):
        lines.append(f'{i} "ValveBiped.Bip01_{bn}" {index[parent] if parent else -1}')
    lines += ["end", "skeleton", "time 0"]
    for i, (bn, parent, _, _) in enumerate(bones):
        pos, rot = world[i]
        if parent:
            ppos, prot = world[index[parent]]
            d = _vsub(pos, ppos)
            lpos = tuple(_dot(prot[a], d) for a in range(3))
            lrot = _mat_mul_T(prot, rot)
        else:
            lpos, lrot = pos, rot
        rx, ry, rz = _euler_xyz(lrot)
        lines.append(f"{i} {lpos[0]:.6f} {lpos[1]:.6f} {lpos[2]:.6f} {rx:.6f} {ry:.6f} {rz:.6f}")
    lines += ["end", "triangles"]
    base = 0
    for s in mesh.submeshes:
        mn = mat_names[s.material]
        for t in range(0, len(s.indices), 3):
            lines.append(mn)
            for k in s.indices[t:t + 3]:
                p = _vmul(s.positions[k], K)
                n = s.normals[k]
                u, v = s.uvs[k]
                b = assign[base + k]
                lines.append(f"{b} {p[0]:.5f} {p[1]:.5f} {p[2]:.5f} {n[0]:.5f} {n[1]:.5f} {n[2]:.5f} "
                             f"{u:.5f} {v:.5f} 1 {b} 1.0")
        base += len(s.positions)
    lines.append("end")
    with open(os.path.join(src_dir, "reference.smd"), "w") as f:
        f.write("\n".join(lines) + "\n")

    # ---------- QC ----------
    hb = []
    groups_hb = {"Head1": 1, "Neck1": 1, "Spine4": 2, "Spine2": 2, "Spine1": 3, "Spine": 3, "Pelvis": 3}
    for (bn, parent, j, t) in bones:
        if bn not in _SKIN:
            continue
        L = math.sqrt(_dot(_vsub(t, j), _vsub(t, j))) * K
        w = (0.6 if "Head" in bn else 0.45) * K
        is_arm = "arm" in bn.lower() or "hand" in bn.lower()
        grp = groups_hb.get(bn, (4 if bn.startswith("L_") else 5) if is_arm else
                            (6 if bn.startswith("L_") else 7))
        hb.append(f'$hbox {grp} "ValveBiped.Bip01_{bn}" 0 {-w/2:.2f} {-w/2:.2f} {L:.2f} {w/2:.2f} {w/2:.2f}')
    head_top = bones[index["Head1"]][3][2] * K
    eye_z = bones[index["Head1"]][2][2] * K + (head_top - bones[index["Head1"]][2][2] * K) * 0.45
    qc = f'''$modelname "{mdl_rel}.mdl"
$cdmaterials "{mat_rel}/"
$surfaceprop "flesh"
$eyeposition 0 0 {eye_z:.1f}
$illumposition 0 0 36
$body "body" "reference.smd"

$attachment "eyes" "ValveBiped.Bip01_Head1" 4 -3 0 rotate 0 -80 -90
$attachment "mouth" "ValveBiped.Bip01_Head1" 1 -6 0 rotate 0 -80 -90
$attachment "chest" "ValveBiped.Bip01_Spine2" 5 4 0 rotate 0 90 90
$attachment "anim_attachment_RH" "ValveBiped.Bip01_R_Hand" 4 -1.5 0 rotate 0 0 0
$attachment "anim_attachment_LH" "ValveBiped.Bip01_L_Hand" 4 -1.5 0 rotate 0 0 0
$attachment "anim_attachment_head" "ValveBiped.Bip01_Head1" 0 0 0 rotate -90 -90 0

$hboxset "default"
{chr(10).join(hb)}

$includemodel "m_anm.mdl"
$includemodel "m_gst.mdl"
$includemodel "m_pst.mdl"
$includemodel "m_shd.mdl"
$includemodel "m_ss.mdl"

$sequence "reference" "reference.smd" fps 1
'''
    with open(os.path.join(src_dir, name + ".qc"), "w") as f:
        f.write(qc)

    lua = f'''-- Player model gerado pelo imporblox
player_manager.AddValidModel("Roblox - {display_name}", "models/{mdl_rel}.mdl")
list.Set("PlayerOptionsModel", "Roblox - {display_name}", "models/{mdl_rel}.mdl")
'''
    with open(os.path.join(lua_dir, f"roblox_{name}.lua"), "w") as f:
        f.write(lua)

    with open(os.path.join(out_dir, "COMO_USAR_NO_GMOD.txt"), "w", encoding="utf-8") as f:
        f.write(f"""PLAYER MODEL DO GMOD - {display_name}

Se o app compilou automaticamente (PC com Garry's Mod instalado), o modelo já está
na pasta do GMod. Abra o jogo -> menu de contexto (C) -> Player Model -> "Roblox - {display_name}".

Para compilar manualmente:
1. Baixe o Crowbar (programa gratuito) e aponte o "Game" para o Garry's Mod.
2. Aba Compile -> escolha modelsrc/{name}/{name}.qc -> Compile.
   (ou: GarrysMod/bin/studiomdl.exe -game "...GarrysMod/garrysmod" -nop4 {name}.qc)
3. Copie as pastas "materials" e "lua" para GarrysMod/garrysmod/
   (ou crie um addon: garrysmod/addons/roblox_{name}/ com models, materials e lua).
4. No jogo: menu C -> Player Model -> "Roblox - {display_name}".

O modelo usa o esqueleto ValveBiped e inclui as animações de jogador do GMod
(andar, correr, pular, agachar, segurar armas).
""")
    return os.path.join(src_dir, name + ".qc"), name
