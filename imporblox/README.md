# imporblox (PC .exe + Android .apk)

*impor*tar + Ro*blox*: importe avatares do Roblox para outros programas e jogos.

Digite o **nick** ou o **número de user** (ex: `4810140546`), clique em **Buscar** e confira a foto do avatar na tela. Se for o avatar certo, clique em **Importar**. Formatos:

| Formato | PC (.exe) | Android (.apk) |
|---|---|---|
| GLB (glTF, com texturas embutidas) | ✅ | ✅ |
| FBX (binário, com texturas embutidas) | ✅ | ✅ |
| OBJ + MTL + texturas (original do Roblox) | ✅ | ✅ |
| .blend | ✅ se o Blender estiver instalado | ❌ (use o GLB) |
| Player model do GMod (esqueleto ValveBiped + animações do GMod) | ✅ e instala direto no jogo se o GMod estiver instalado | ✅ pacote .zip pronto para compilar |

## Como gerar o .exe e o .apk (sem instalar nada no PC)

1. Crie um repositório no GitHub e envie todos os arquivos desta pasta (inclusive a pasta `.github`).
2. Abra a aba **Actions** do repositório. O build **"Build imporblox (EXE e APK)"** roda sozinho.
   - .exe: ~3 minutos
   - .apk: ~25 minutos na primeira vez
3. Quando terminar, clique no build e baixe os **Artifacts**:
   - `imporblox-Windows` → `imporblox.exe`
   - `imporblox-Android` → `.apk` (no celular, permita "instalar apps de fontes desconhecidas")

### Gerar o .exe localmente (Windows)
Instale o Python 3.10+ (python.org, marque "Add to PATH") e clique duas vezes em `build_exe.bat`.
O .exe sai em `dist\`.

### Gerar o .apk localmente (Linux ou WSL)
```
pip install buildozer cython==0.29.37
buildozer android debug
```

## Player model do GMod
- O avatar é dividido por partes (cabeça, tronco, braços, pernas) e cada parte é presa a um osso
  `ValveBiped.Bip01_*`. O `.qc` inclui `m_anm.mdl` etc., então o modelo usa as animações de
  jogador do próprio GMod (andar, correr, pular, agachar, segurar armas).
- **No PC com o Garry's Mod instalado:** o app acha o `studiomdl.exe` do GMod, compila e copia
  tudo para a pasta do jogo. No jogo: menu **C → Player Model → "Roblox - nick"**.
- **Sem GMod / no celular:** sai um `.zip` com `modelsrc/` (SMD + QC), `materials/` (VMT + VTF) e
  `lua/autorun/` (registro do player model). Compile com o **Crowbar** (instruções no
  `COMO_USAR_NO_GMOD.txt` dentro do zip).
- Avatares do Roblox têm proporções diferentes de um humano do Source. As animações funcionam,
  mas podem aparecer pequenas aberturas ou torções nas juntas. Se quiser deixar perfeito, abra o
  SMD no Blender (addon Blender Source Tools) e aplique o "proportion trick".

## Estrutura
```
avatarcore/        núcleo compartilhado (API do Roblox + exportadores, só Python puro + Pillow)
  roblox_api.py    nick/ID -> userId -> modelo 3D (thumbnails.roblox.com + CDN rbxcdn)
  mesh.py          leitura do OBJ/MTL
  export_glb.py    GLB
  export_fbx.py    FBX 7.4 binário
  export_gmod.py   rig ValveBiped, SMD, QC, VMT, lua
  vtf.py           texturas VTF do Source
desktop_app.py     interface do PC (tkinter) -> imporblox.exe
assets/            ícone do app
main.py            interface Android (Kivy) -> .apk
buildozer.spec     configuração do APK
build_exe.bat      build local do .exe
.github/workflows/build.yml   build automático dos dois
```

Usa só as APIs públicas do Roblox (sem login). Só funciona para avatares cujo modelo 3D o Roblox
libera publicamente.
