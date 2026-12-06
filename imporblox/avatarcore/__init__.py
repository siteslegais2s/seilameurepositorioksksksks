"""Núcleo do imporblox (usado pelo app de PC e pelo app Android)."""
import copy
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile

from .roblox_api import resolve_user, get_avatar_3d, lookup, RobloxError
from .mesh import parse_obj
from .export_glb import export_glb
from .export_fbx import export_fbx
from .export_gmod import export_gmod, safe_name

__all__ = ["download", "lookup", "FORMATS", "RobloxError", "find_blender", "find_gmod"]

FORMATS = ["GLB", "FBX", "OBJ", "BLEND", "GMOD"]
STUD_M = 0.28   # 1 stud ≈ 0.28 m


def _orient_basis(meta):
    """Descobre para onde o avatar está virado usando a câmera do próprio Roblox."""
    up = (0.0, 1.0, 0.0)
    fwd = (0.0, 0.0, -1.0)
    try:
        cam = meta["camera"]
        mn, mx = meta["aabb"]["min"], meta["aabb"]["max"]
        c = [(mn[k] + mx[k]) / 2 for k in "xyz"]
        p = cam["position"]
        d = (p["x"] - c[0], 0.0, p["z"] - c[2])
        l = math.hypot(d[0], d[2])
        if l > 1e-6:
            fwd = (d[0] / l, 0.0, d[2] / l)
    except Exception:
        pass
    left = (up[1] * fwd[2] - up[2] * fwd[1], up[2] * fwd[0] - up[0] * fwd[2], up[0] * fwd[1] - up[1] * fwd[0])
    return fwd, left, up


def _make_variants(mesh, meta):
    fwd, left, up = _orient_basis(meta)
    mn, mx = mesh.bbox()
    cx, cz, y0 = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2, mn[1]

    def d(p, a):
        return p[0] * a[0] + p[1] * a[1] + p[2] * a[2]

    def rel(p):
        return (p[0] - cx, p[1] - y0, p[2] - cz)

    # glTF/FBX: Y cima, frente +Z, X = esquerda do personagem
    yup = copy.deepcopy(mesh)
    yup.transform(lambda p: (d(rel(p), left), d(rel(p), up), d(rel(p), fwd)),
                  lambda n: (d(n, left), d(n, up), d(n, fwd)))
    # Source: X frente, Y esquerda, Z cima
    src = copy.deepcopy(mesh)
    src.transform(lambda p: (d(rel(p), fwd), d(rel(p), left), d(rel(p), up)),
                  lambda n: (d(n, fwd), d(n, left), d(n, up)))
    return yup, src


def _scaled(mesh, k):
    m = copy.deepcopy(mesh)
    m.transform(lambda p: (p[0] * k, p[1] * k, p[2] * k), lambda n: n)
    return m


# ---------------- ferramentas externas (só no PC) ----------------
def find_blender():
    exe = shutil.which("blender")
    if exe:
        return exe
    if sys.platform.startswith("win"):
        roots = [os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]
        found = []
        for r in roots:
            bf = os.path.join(r, "Blender Foundation")
            if os.path.isdir(bf):
                for sub in os.listdir(bf):
                    p = os.path.join(bf, sub, "blender.exe")
                    if os.path.isfile(p):
                        found.append(p)
        steam = os.path.join(roots[1], "Steam", "steamapps", "common", "Blender", "blender.exe")
        if os.path.isfile(steam):
            found.append(steam)
        if found:
            return sorted(found)[-1]
    elif sys.platform == "darwin":
        p = "/Applications/Blender.app/Contents/MacOS/Blender"
        if os.path.isfile(p):
            return p
    return None


def _steam_libraries():
    libs = []
    if not sys.platform.startswith("win"):
        return libs
    base = [os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam"),
            os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Steam")]
    for b in base:
        if os.path.isdir(b):
            libs.append(b)
            vdf = os.path.join(b, "steamapps", "libraryfolders.vdf")
            if os.path.isfile(vdf):
                for m in re.finditer(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf-8", errors="ignore").read()):
                    libs.append(m.group(1).replace("\\\\", "\\"))
    for letter in "CDEFGH":
        libs.append(f"{letter}:\\SteamLibrary")
    return libs


def find_gmod():
    """Retorna (pasta garrysmod, studiomdl.exe) ou (None, None)."""
    for lib in _steam_libraries():
        root = os.path.join(lib, "steamapps", "common", "GarrysMod")
        smdl = os.path.join(root, "bin", "studiomdl.exe")
        gm = os.path.join(root, "garrysmod")
        if os.path.isfile(smdl) and os.path.isdir(gm):
            return gm, smdl
    return None, None


_BLEND_SCRIPT = r'''
import bpy, sys
glb, out = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
try:
    bpy.ops.file.pack_all()
except Exception:
    pass
bpy.ops.wm.save_as_mainfile(filepath=out)
'''


def make_blend(glb_path, out_path, blender):
    script = os.path.join(os.path.dirname(out_path), "_to_blend.py")
    with open(script, "w") as f:
        f.write(_BLEND_SCRIPT)
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # sem janela de console
    try:
        subprocess.run([blender, "-b", "--python", script, "--", glb_path, out_path],
                       check=True, capture_output=True, timeout=300, creationflags=flags)
    finally:
        os.remove(script)
    return os.path.isfile(out_path)


def compile_gmod(qc_path, gmod_dir, studiomdl, pack_dir):
    flags = 0x08000000 if sys.platform.startswith("win") else 0
    r = subprocess.run([studiomdl, "-game", gmod_dir, "-nop4", "-verbose", qc_path],
                       capture_output=True, text=True, timeout=300, creationflags=flags,
                       cwd=os.path.dirname(qc_path))
    if r.returncode != 0:
        raise RobloxError("studiomdl falhou:\n" + (r.stdout or "")[-1500:])
    for sub in ("materials", "lua"):
        src = os.path.join(pack_dir, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(gmod_dir, sub), dirs_exist_ok=True)
    return True


def _zip_dir(folder, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder):
            for fn in files:
                full = os.path.join(root, fn)
                z.write(full, os.path.relpath(full, folder))


# ---------------- função principal ----------------
def download(query, out_root, formats, progress=None, auto_compile_gmod=True):
    """Baixa o avatar e exporta nos formatos pedidos. Retorna (pasta, [arquivos], [avisos])."""
    say = progress or (lambda m: None)
    formats = [f.upper() for f in formats]
    say("Procurando usuário...")
    uid, name = resolve_user(query)
    say(f"Usuário: {name} ({uid}). Pedindo o avatar 3D...")
    data = get_avatar_3d(uid, say)
    say("Lendo o modelo...")
    mesh = parse_obj(data["obj"], data["mtl"], data["textures"])
    yup, src = _make_variants(mesh, data["meta"])

    folder = os.path.join(out_root, f"{safe_name(name)}_{uid}")
    os.makedirs(folder, exist_ok=True)
    base = safe_name(name)
    files, warnings = [], []

    glb_path = os.path.join(folder, base + ".glb")
    if "GLB" in formats or "BLEND" in formats:
        say("Gerando GLB...")
        export_glb(_scaled(yup, STUD_M), glb_path, name)
        if "GLB" in formats:
            files.append(glb_path)

    if "FBX" in formats:
        say("Gerando FBX...")
        p = os.path.join(folder, base + ".fbx")
        export_fbx(_scaled(yup, STUD_M * 100), p, name)
        files.append(p)

    if "OBJ" in formats:
        say("Salvando OBJ original...")
        od = os.path.join(folder, "obj")
        os.makedirs(od, exist_ok=True)
        mtl = data["mtl"].decode("utf-8", "ignore")
        for h in data["textures"]:
            mtl = mtl.replace(h, h + ".png")
            with open(os.path.join(od, h + ".png"), "wb") as f:
                f.write(data["textures"][h])
        with open(os.path.join(od, base + ".obj"), "wb") as f:
            obj = data["obj"].decode("utf-8", "ignore")
            obj = re.sub(r"^mtllib .*$", f"mtllib {base}.mtl", obj, flags=re.M)
            f.write(obj.encode("utf-8"))
        with open(os.path.join(od, base + ".mtl"), "w", encoding="utf-8") as f:
            f.write(mtl)
        files.append(od)

    if "BLEND" in formats:
        blender = find_blender()
        if blender:
            say("Gerando .blend com o Blender...")
            p = os.path.join(folder, base + ".blend")
            try:
                if make_blend(glb_path, p, blender):
                    files.append(p)
            except Exception as e:
                warnings.append(f".blend falhou ({e}). Use o GLB: no Blender, File > Import > glTF.")
        else:
            warnings.append(".blend precisa do Blender instalado (blender.org). "
                            "O GLB foi salvo: no Blender, File > Import > glTF e salve como .blend.")
            if "GLB" not in formats:
                files.append(glb_path)

    if "GMOD" in formats:
        say("Montando player model do GMod (ValveBiped)...")
        gd = os.path.join(folder, "gmod_playermodel")
        qc, mname = export_gmod(src, gd, name, say)
        compiled = False
        if auto_compile_gmod:
            gmod_dir, smdl = find_gmod()
            if smdl:
                say("Compilando com o studiomdl do Garry's Mod...")
                try:
                    compiled = compile_gmod(qc, gmod_dir, smdl, gd)
                except Exception as e:
                    warnings.append(f"Compilação automática falhou: {e}")
        zp = os.path.join(folder, f"{base}_gmod_playermodel.zip")
        _zip_dir(gd, zp)
        files.append(zp)
        if compiled:
            warnings.append("Player model instalado no Garry's Mod! Menu C > Player Model > "
                            f"'Roblox - {name}'.")
        else:
            warnings.append("Pacote do GMod gerado. Compile o .qc com o Crowbar "
                            "(veja COMO_USAR_NO_GMOD.txt dentro do zip).")

    say("Pronto!")
    return folder, files, warnings
