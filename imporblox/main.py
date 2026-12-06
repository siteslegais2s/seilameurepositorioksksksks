"""imporblox - importar avatares do Roblox (versão Android / Kivy -> .apk)."""
import io
import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.properties import (BooleanProperty, ListProperty, NumericProperty,
                             ObjectProperty, StringProperty)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.label import Label
from kivy.utils import platform

import avatarcore

KV = """
#:import dp kivy.metrics.dp
#:set BG (0.055, 0.063, 0.086, 1)
#:set CARD (0.09, 0.102, 0.137, 1)
#:set FIELD (0.129, 0.145, 0.196, 1)
#:set ACC (0.122, 0.639, 1, 1)
#:set FG (0.945, 0.953, 0.973, 1)
#:set MUTED (0.545, 0.576, 0.655, 1)

<Card@BoxLayout>:
    canvas.before:
        Color:
            rgba: CARD
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]

<Caption@Label>:
    color: MUTED
    font_size: "11sp"
    bold: True
    size_hint_y: None
    height: dp(20)
    text_size: self.size
    halign: "left"
    valign: "middle"

<FlatButton>:
    bg: ACC
    color: 1, 1, 1, 1
    bold: True
    font_size: "16sp"
    canvas.before:
        Color:
            rgba: (0.17, 0.19, 0.24, 1) if self.disabled else ((0.04, 0.52, 0.85, 1) if self.state == "down" else self.bg)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]

<Chip>:
    font_size: "14sp"
    bold: True
    color: (1, 1, 1, 1) if self.active else MUTED
    text: self.label
    canvas.before:
        Color:
            rgba: ACC if self.active else FIELD
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(20)]

BoxLayout:
    orientation: "vertical"
    padding: dp(18), dp(22), dp(18), dp(18)
    spacing: dp(14)
    canvas.before:
        Color:
            rgba: BG
        Rectangle:
            pos: self.pos
            size: self.size

    BoxLayout:
        size_hint_y: None
        height: dp(58)
        spacing: dp(12)
        Image:
            source: "assets/icon.png"
            size_hint_x: None
            width: dp(50)
        BoxLayout:
            orientation: "vertical"
            Label:
                markup: True
                text: "[b]impor[color=1fa3ff]blox[/color][/b]"
                font_size: "26sp"
                color: FG
                text_size: self.size
                halign: "left"
                valign: "bottom"
            Label:
                text: "Avatares do Roblox para GLB, FBX, OBJ e GMod"
                font_size: "12sp"
                color: MUTED
                text_size: self.size
                halign: "left"
                valign: "top"

    BoxLayout:
        size_hint_y: None
        height: dp(54)
        spacing: dp(10)
        TextInput:
            id: q
            hint_text: "Nick ou número de user"
            multiline: False
            font_size: "17sp"
            padding: dp(16), (self.height - self.line_height) / 2
            background_normal: ""
            background_active: ""
            background_color: FIELD
            foreground_color: FG
            hint_text_color: MUTED
            cursor_color: ACC
            on_text_validate: app.search()
        FlatButton:
            id: btn_search
            text: "Buscar"
            size_hint_x: None
            width: dp(104)
            on_release: app.search()

    Card:
        size_hint_y: None
        height: dp(150)
        padding: dp(14)
        spacing: dp(14)
        Widget:
            size_hint_x: None
            width: dp(122)
            canvas:
                Color:
                    rgba: FIELD
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
                Color:
                    rgba: (1, 1, 1, 1) if app.avatar_tex else (0, 0, 0, 0)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
                    texture: app.avatar_tex
        BoxLayout:
            orientation: "vertical"
            Label:
                text: app.p_name
                font_size: "19sp"
                bold: True
                color: FG
                text_size: self.size
                halign: "left"
                valign: "bottom"
                shorten: True
            Label:
                text: app.p_user
                font_size: "13sp"
                color: MUTED
                text_size: self.size
                halign: "left"
                valign: "top"
            Label:
                text: app.p_badge
                font_size: "12sp"
                bold: True
                color: 0.24, 0.86, 0.52, 1
                text_size: self.size
                halign: "left"
                valign: "middle"

    Caption:
        text: "FORMATOS"
    GridLayout:
        cols: 2
        spacing: dp(8)
        size_hint_y: None
        height: dp(44) * 2 + dp(8)
        Chip:
            label: "GLB"
            key: "GLB"
            active: True
        Chip:
            label: "FBX"
            key: "FBX"
            active: True
        Chip:
            label: "OBJ"
            key: "OBJ"
        Chip:
            label: "GMod Player Model"
            key: "GMOD"
            active: True

    Widget:

    Label:
        id: status
        text: app.status
        color: app.status_color
        font_size: "13sp"
        text_size: self.width, None
        size_hint_y: None
        height: self.texture_size[1]
        halign: "left"
    ProgressBar:
        size_hint_y: None
        height: dp(6)
        max: 100
        value: app.progress
        opacity: 1 if app.busy else 0
    FlatButton:
        id: btn_go
        text: "Importar avatar"
        size_hint_y: None
        height: dp(58)
        font_size: "18sp"
        disabled: not app.has_user or app.busy
        on_release: app.start()
"""


class FlatButton(ButtonBehavior, Label):
    bg = ListProperty([0.122, 0.639, 1, 1])


class Chip(ButtonBehavior, Label):
    active = BooleanProperty(False)
    label = StringProperty("")
    key = StringProperty("")

    def on_release(self):
        self.active = not self.active

    def on_active(self, *_):
        App.get_running_app().fmts[self.key] = self.active


class ImporbloxApp(App):
    title = "imporblox"
    p_name = StringProperty("Nenhum jogador")
    p_user = StringProperty("Busque pelo nick ou pelo número")
    p_badge = StringProperty("")
    status = StringProperty("")
    busy = BooleanProperty(False)
    has_user = BooleanProperty(False)
    avatar_tex = ObjectProperty(None, allownone=True)
    progress = NumericProperty(0)
    status_color = ListProperty([0.545, 0.576, 0.655, 1])

    def build(self):
        self.icon = "assets/icon.png"
        Window.clearcolor = (0.055, 0.063, 0.086, 1)
        Window.softinput_mode = "below_target"
        self.fmts = {"GLB": True, "FBX": True, "OBJ": False, "GMOD": True}
        self.user = None
        if platform == "android":
            try:
                from android.permissions import request_permissions, Permission
                request_permissions([Permission.WRITE_EXTERNAL_STORAGE, Permission.READ_EXTERNAL_STORAGE])
            except Exception:
                pass
        Clock.schedule_interval(self._tick, 1 / 30)
        return Builder.load_string(KV)

    def _tick(self, dt):
        if self.busy:
            self.progress = (self.progress + 2) % 100

    def set_status(self, text, kind="info"):
        colors = {"info": [0.545, 0.576, 0.655, 1], "ok": [0.24, 0.86, 0.52, 1], "err": [1, 0.36, 0.42, 1]}

        def _f(*_):
            self.status = text
            self.status_color = colors[kind]
        Clock.schedule_once(_f)

    def out_dir(self):
        cands = []
        if platform == "android":
            try:
                from android.storage import primary_external_storage_path
                cands.append(os.path.join(primary_external_storage_path(), "Download", "imporblox"))
            except Exception:
                pass
        cands.append(os.path.join(self.user_data_dir, "imporblox"))
        for c in cands:
            try:
                os.makedirs(c, exist_ok=True)
                test = os.path.join(c, ".w")
                open(test, "w").close()
                os.remove(test)
                return c
            except Exception:
                continue
        return cands[-1]

    # ---------- busca ----------
    def search(self):
        q = self.root.ids.q.text.strip()
        if not q:
            self.set_status("Digite um nick ou número de user.", "err")
            return
        self.busy = True
        self.has_user = False
        self.set_status("Procurando jogador...")
        threading.Thread(target=self._t_search, args=(q,), daemon=True).start()

    def _t_search(self, q):
        try:
            u = avatarcore.lookup(q)
            Clock.schedule_once(lambda *_: self._show_user(u))
        except Exception as e:
            msg = str(e) or e.__class__.__name__
            Clock.schedule_once(lambda *_: setattr(self, "busy", False))
            self.set_status("Erro: " + msg, "err")

    def _show_user(self, u):
        self.user = u
        self.busy = False
        self.has_user = True
        self.p_name = u["displayName"]
        self.p_user = f"@{u['name']}  ·  ID {u['id']}"
        self.p_badge = "É esse avatar? Então importe!"
        self.avatar_tex = None
        if u.get("image"):
            try:
                self.avatar_tex = CoreImage(io.BytesIO(u["image"]), ext="png").texture
            except Exception:
                pass
        self.set_status("Jogador encontrado.", "ok")

    # ---------- importação ----------
    def start(self):
        if not self.user:
            return
        fmts = [k for k, v in self.fmts.items() if v]
        if not fmts:
            self.set_status("Escolha pelo menos um formato.", "err")
            return
        self.busy = True
        threading.Thread(target=self._t_work, args=(str(self.user["id"]), fmts), daemon=True).start()

    def _t_work(self, uid, fmts):
        try:
            folder, files, warns = avatarcore.download(uid, self.out_dir(), fmts, self.set_status,
                                                       auto_compile_gmod=False)
            names = ", ".join(os.path.basename(f) for f in files)
            self.set_status(f"Pronto! Salvo em {folder}\n{names}\n" + "\n".join(warns), "ok")
        except Exception as e:
            self.set_status("Erro: " + (str(e) or e.__class__.__name__), "err")
        finally:
            Clock.schedule_once(lambda *_: setattr(self, "busy", False))


if __name__ == "__main__":
    ImporbloxApp().run()
