"""imporblox - importar avatares do Roblox (versão PC / Windows .exe)."""
import io
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog

from PIL import Image, ImageDraw, ImageTk

import avatarcore

# ---------- paleta ----------
BG = "#0e1016"
CARD = "#171a23"
FIELD = "#212532"
LINE = "#2a2f3d"
FG = "#f1f3f8"
MUTED = "#8b93a7"
ACC = "#1fa3ff"
ACC_DK = "#0b84d9"
OK = "#3ddc84"
ERR = "#ff5d6c"
FONT = "Segoe UI" if sys.platform.startswith("win") else "Helvetica"

FMT_LABELS = [("GLB", "GLB"), ("FBX", "FBX"), ("OBJ", "OBJ"),
              ("BLEND", ".blend"), ("GMOD", "GMod Player Model")]


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def placeholder_img(size):
    img = Image.new("RGBA", (size, size), FIELD)
    d = ImageDraw.Draw(img)
    c = size // 2
    d.ellipse((c - size * 0.13, size * 0.22, c + size * 0.13, size * 0.48), fill=LINE)
    d.rounded_rectangle((c - size * 0.24, size * 0.52, c + size * 0.24, size * 0.86),
                        radius=int(size * 0.08), fill=LINE)
    return img


def rounded(img, size, radius=22, bg=FIELD):
    img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
    base = Image.new("RGBA", (size, size), bg)
    base.alpha_composite(img)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    card = Image.new("RGBA", (size, size), CARD)
    card.alpha_composite(out)
    return card


class Button(tk.Label):
    """Botão plano com hover (tk.Button fica feio no Windows)."""

    def __init__(self, master, text, command, bg=ACC, hover=ACC_DK, fg="white", size=11, bold=True, **kw):
        super().__init__(master, text=text, bg=bg, fg=fg, cursor="hand2",
                         font=(FONT, size, "bold" if bold else "normal"), **kw)
        self._bg, self._hover, self._cmd, self._enabled = bg, hover, command, True
        self.bind("<Enter>", lambda e: self._enabled and self.configure(bg=self._hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self._bg if self._enabled else LINE))
        self.bind("<Button-1>", lambda e: self._enabled and self._cmd())

    def enable(self, on=True):
        self._enabled = on
        self.configure(bg=self._bg if on else LINE, fg="white" if on else MUTED,
                       cursor="hand2" if on else "arrow")


class Chip(tk.Label):
    def __init__(self, master, text, var):
        super().__init__(master, text=text, cursor="hand2", font=(FONT, 10, "bold"), padx=14, pady=7)
        self.var = var
        self.bind("<Button-1>", lambda e: (var.set(not var.get()), self.paint()))
        self.paint()

    def paint(self):
        on = self.var.get()
        self.configure(bg=ACC if on else FIELD, fg="white" if on else MUTED,
                       text=("✓ " if on else "") + self.cget("text").lstrip("✓ "))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("imporblox")
        self.geometry("940x600")
        self.minsize(880, 580)
        self.configure(bg=BG)
        try:
            self.iconphoto(True, ImageTk.PhotoImage(Image.open(resource("assets/icon.png")).resize((64, 64))))
        except Exception:
            pass
        self.q = queue.Queue()
        self.user = None
        self.last_folder = None
        self.out_dir = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Downloads", "imporblox"))
        self.query = tk.StringVar()
        self.fmt = {f: tk.BooleanVar(value=f in ("GLB", "FBX", "GMOD")) for f, _ in FMT_LABELS}
        self._build()
        self.after(80, self._poll)

    # ---------------- layout ----------------
    def _build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=28, pady=(22, 14))
        try:
            self._logo = ImageTk.PhotoImage(Image.open(resource("assets/icon.png")).resize((44, 44), Image.LANCZOS))
            tk.Label(head, image=self._logo, bg=BG).pack(side="left", padx=(0, 12))
        except Exception:
            pass
        t = tk.Frame(head, bg=BG); t.pack(side="left")
        title = tk.Frame(t, bg=BG); title.pack(anchor="w")
        tk.Label(title, text="impor", bg=BG, fg=FG, font=(FONT, 22, "bold")).pack(side="left")
        tk.Label(title, text="blox", bg=BG, fg=ACC, font=(FONT, 22, "bold")).pack(side="left")
        tk.Label(t, text="Importe qualquer avatar do Roblox para GLB, FBX, OBJ, Blender e GMod",
                 bg=BG, fg=MUTED, font=(FONT, 10)).pack(anchor="w")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=28, pady=(0, 24))
        left = tk.Frame(body, bg=CARD, highlightthickness=1, highlightbackground=LINE)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=CARD, width=320, highlightthickness=1, highlightbackground=LINE)
        right.pack(side="left", fill="y", padx=(16, 0))
        right.pack_propagate(False)

        pad = dict(padx=22)
        # --- busca ---
        self._label(left, "JOGADOR").pack(anchor="w", pady=(20, 6), **pad)
        row = tk.Frame(left, bg=CARD); row.pack(fill="x", **pad)
        box = tk.Frame(row, bg=FIELD); box.pack(side="left", fill="x", expand=True)
        self.entry = tk.Entry(box, textvariable=self.query, bg=FIELD, fg=FG, insertbackground=FG,
                              relief="flat", font=(FONT, 14), bd=0)
        self.entry.pack(fill="x", padx=14, pady=11)
        self.entry.bind("<Return>", lambda e: self.search())
        self.entry.focus_set()
        self.btn_search = Button(row, "Buscar", self.search, padx=22, pady=11)
        self.btn_search.pack(side="left", padx=(10, 0))
        tk.Label(left, text="Nick (ex: builderman) ou número de user (ex: 4810140546)",
                 bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", pady=(6, 0), **pad)

        # --- formatos ---
        self._label(left, "FORMATOS").pack(anchor="w", pady=(22, 8), **pad)
        chips = tk.Frame(left, bg=CARD); chips.pack(fill="x", **pad)
        for i, (k, txt) in enumerate(FMT_LABELS):
            Chip(chips, txt, self.fmt[k]).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 8), pady=4)

        has_blender = bool(avatarcore.find_blender())
        has_gmod = bool(avatarcore.find_gmod()[1])
        info = []
        info.append(("●", OK if has_blender else MUTED,
                     "Blender encontrado" if has_blender else "Blender não encontrado (.blend sai como GLB)"))
        info.append(("●", OK if has_gmod else MUTED,
                     "Garry's Mod encontrado: instala direto no jogo" if has_gmod
                     else "GMod não encontrado: sai pacote .zip para o Crowbar"))
        for dot, col, txt in info:
            r = tk.Frame(left, bg=CARD); r.pack(anchor="w", pady=(4, 0), **pad)
            tk.Label(r, text=dot, bg=CARD, fg=col, font=(FONT, 9)).pack(side="left")
            tk.Label(r, text=" " + txt, bg=CARD, fg=MUTED, font=(FONT, 9)).pack(side="left")

        # --- destino ---
        self._label(left, "SALVAR EM").pack(anchor="w", pady=(22, 6), **pad)
        drow = tk.Frame(left, bg=CARD); drow.pack(fill="x", **pad)
        dbox = tk.Frame(drow, bg=FIELD); dbox.pack(side="left", fill="x", expand=True)
        tk.Entry(dbox, textvariable=self.out_dir, bg=FIELD, fg=MUTED, insertbackground=FG,
                 relief="flat", font=(FONT, 10), bd=0).pack(fill="x", padx=12, pady=9)
        Button(drow, "Alterar", self._pick, bg=FIELD, hover=LINE, fg=FG, size=10,
               padx=16, pady=9).pack(side="left", padx=(10, 0))

        # --- ação ---
        bottom = tk.Frame(left, bg=CARD); bottom.pack(side="bottom", fill="x", pady=(0, 20), **pad)
        self.btn_go = Button(bottom, "Importar avatar", self.start, size=13, pady=13)
        self.btn_go.pack(fill="x")
        self.btn_go.enable(False)
        self.bar = tk.Canvas(bottom, height=4, bg=FIELD, highlightthickness=0)
        self.bar.pack(fill="x", pady=(12, 8))
        self._bar_x, self._busy = 0, False
        srow = tk.Frame(bottom, bg=CARD); srow.pack(fill="x")
        self.status = tk.Label(srow, text="Busque um jogador para começar.", bg=CARD, fg=MUTED,
                               font=(FONT, 10), anchor="w", justify="left", wraplength=470)
        self.status.pack(side="left", fill="x", expand=True)
        self.btn_open = Button(srow, "Abrir pasta", self._open, bg=FIELD, hover=LINE, fg=FG,
                               size=10, padx=14, pady=6)

        # --- pré-visualização ---
        self._label(right, "PRÉ-VISUALIZAÇÃO").pack(anchor="w", padx=20, pady=(20, 10))
        self._ph = ImageTk.PhotoImage(rounded(placeholder_img(280), 280))
        self.pic = tk.Label(right, image=self._ph, bg=CARD)
        self.pic.pack(padx=20)
        self.p_name = tk.Label(right, text="Nenhum jogador", bg=CARD, fg=FG,
                               font=(FONT, 15, "bold"), wraplength=280)
        self.p_name.pack(pady=(14, 0))
        self.p_user = tk.Label(right, text="", bg=CARD, fg=MUTED, font=(FONT, 10))
        self.p_user.pack()
        self.p_badge = tk.Label(right, text="", bg=CARD, fg=OK, font=(FONT, 9, "bold"))
        self.p_badge.pack(pady=(10, 0))

    def _label(self, parent, text):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=MUTED, font=(FONT, 8, "bold"))

    # ---------------- animação da barra ----------------
    def _anim(self):
        if not self._busy:
            self.bar.delete("all")
            return
        w = self.bar.winfo_width() or 400
        self._bar_x = (self._bar_x + 8) % (w + 120)
        self.bar.delete("all")
        self.bar.create_rectangle(self._bar_x - 120, 0, self._bar_x, 4, fill=ACC, width=0)
        self.after(16, self._anim)

    def _busy_on(self, on):
        self._busy = on
        if on:
            self._anim()
        self.btn_search.enable(not on)
        self.btn_go.enable(not on and self.user is not None)

    def _set_status(self, text, color=MUTED):
        self.status.configure(text=text, fg=color)

    # ---------------- ações ----------------
    def search(self):
        q = self.query.get().strip()
        if not q:
            self._set_status("Digite um nick ou número de user.", ERR)
            return
        self.user = None
        self.btn_open.pack_forget()
        self._busy_on(True)
        self._set_status("Procurando jogador...")
        threading.Thread(target=self._t_search, args=(q,), daemon=True).start()

    def _t_search(self, q):
        try:
            self.q.put(("found", avatarcore.lookup(q)))
        except Exception as e:
            self.q.put(("err", str(e) or e.__class__.__name__))

    def start(self):
        if not self.user:
            return
        fmts = [f for f, v in self.fmt.items() if v.get()]
        if not fmts:
            self._set_status("Escolha pelo menos um formato.", ERR)
            return
        self.btn_open.pack_forget()
        self._busy_on(True)
        threading.Thread(target=self._t_work, args=(str(self.user["id"]), fmts), daemon=True).start()

    def _t_work(self, uid, fmts):
        try:
            res = avatarcore.download(uid, self.out_dir.get(), fmts, lambda m: self.q.put(("log", m)))
            self.q.put(("done", res))
        except Exception as e:
            self.q.put(("err", str(e) or e.__class__.__name__))

    def _show_user(self, u):
        self.user = u
        img = None
        if u.get("image"):
            try:
                img = Image.open(io.BytesIO(u["image"]))
            except Exception:
                img = None
        self._pic = ImageTk.PhotoImage(rounded(img if img else placeholder_img(280), 280))
        self.pic.configure(image=self._pic)
        self.p_name.configure(text=u["displayName"])
        self.p_user.configure(text=f"@{u['name']}  ·  ID {u['id']}")
        self.p_badge.configure(text="É esse avatar? Então é só importar.")

    def _poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self._set_status(val)
                    continue
                self._busy_on(False)
                if kind == "found":
                    self._show_user(val)
                    self.btn_go.enable(True)
                    self._set_status(f"Jogador encontrado: {val['displayName']}.", OK)
                elif kind == "err":
                    self._set_status("Erro: " + val, ERR)
                elif kind == "done":
                    folder, files, warns = val
                    self.last_folder = folder
                    names = ", ".join(os.path.basename(f) for f in files)
                    msg = f"Pronto! {names}"
                    if warns:
                        msg += "\n" + "\n".join(warns)
                    self._set_status(msg, OK)
                    self.btn_open.pack(side="right", padx=(10, 0))
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _pick(self):
        d = filedialog.askdirectory(initialdir=self.out_dir.get())
        if d:
            self.out_dir.set(d)

    def _open(self):
        if not self.last_folder:
            return
        if sys.platform.startswith("win"):
            os.startfile(self.last_folder)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", self.last_folder])
        else:
            subprocess.Popen(["xdg-open", self.last_folder])


if __name__ == "__main__":
    App().mainloop()
