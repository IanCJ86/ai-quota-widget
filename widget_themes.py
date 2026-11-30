"""Bento Cockpit surface controller wrapping widget_canvas_ui.

Zero timers, zero network I/O, zero background animation loops.
Redraws only when theme, DPI scale, hover target, or view model changes.
"""
import json
import tkinter as tk
from PIL import ImageTk
from widget_style import DEFAULT_LAYOUT, THEMES, resolve_layout, resolve_theme
from widget_canvas_ui import render_cockpit


class ThemePainter:
    def __init__(self, app):
        self.app = app
        self.scale = max(1.0, float(app.root.tk.call("tk", "scaling")) / (96.0 / 72.0))
        self.canvas = tk.Canvas(
            app.content, width=324, height=220,
            highlightthickness=0, bd=0, bg=THEMES["obsidian"]["BG"],
        )
        self.canvas.grid(row=0, column=0, sticky="nw")
        self._photo = None
        self._draw_key = None
        self._hit_boxes = []
        self._hovered = None
        self._logical_size = (324, 220)
        self._image_item = None
        self.snapshot = ("", None, True)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", lambda e: app._drag_move(e))
        self.canvas.bind("<ButtonRelease-1>", lambda e: app._drag_end(e))
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Button-3>", lambda e: app._menu(e))

    def _hit(self, x, y):
        lx, ly = x / self.scale, y / self.scale
        for x1, y1, x2, y2, action_id, cursor in self._hit_boxes:
            if x1 <= lx <= x2 and y1 <= ly <= y2:
                return action_id, cursor
        return None, ""

    def _on_motion(self, event):
        action_id, cursor = self._hit(event.x, event.y)
        try:
            self.canvas.configure(cursor=cursor)
        except tk.TclError:
            pass
        if action_id != self._hovered:
            self._hovered = action_id
            self.draw()

    def _on_leave(self, _event=None):
        if self._hovered is not None:
            self._hovered = None
            try:
                self.canvas.configure(cursor="")
            except tk.TclError:
                pass
            self.draw()

    def _on_press(self, event):
        action_id, _ = self._hit(event.x, event.y)
        if action_id is not None:
            self._dispatch_action(action_id)
            return "break"
        self.app._drag_start(event)

    def _on_double_click(self, event):
        action_id, _ = self._hit(event.x, event.y)
        if action_id is not None:
            return "break"
        self.app.refresh_async()

    def _dispatch_action(self, action_id):
        a = self.app
        if action_id == "refresh":
            a.refresh_async()
        elif action_id == "cycle_layout":
            a._cycle_layout()
        elif action_id == "cycle_theme":
            a._cycle_theme()
        elif action_id == "alpha_down":
            a._alpha_step(-4)
        elif action_id == "alpha_up":
            a._alpha_step(4)
        elif action_id == "close":
            a._minimize_to_tray()
        elif action_id == "setup_agy":
            a.settings._setup_agy_bridge()
        elif action_id == "open_setup":
            a._setup_sources()

    def apply(self, palette):
        a = self.app
        bg = palette["BG"]
        a.root.configure(bg=bg)
        a.viewport.canvas.configure(bg=bg)
        a.content.configure(bg=bg)
        self.canvas.configure(bg=bg)
        self._menu(a.menu, palette)
        self._draw_key = None
        self.draw()

    def _menu(self, menu, palette):
        menu.configure(
            bg=palette["BG_CARD"],
            fg=palette["FG_TEXT"],
            activebackground=palette["BG_BTN_HOVER"],
            activeforeground=palette["ACCENT"],
            disabledforeground=palette["FG_DIM"],
            selectcolor=palette["ACCENT"],
        )
        for child in menu.winfo_children():
            if isinstance(child, tk.Menu):
                self._menu(child, palette)

    def update(self):
        a = self.app
        source, value, stale = "", None, True
        for name, prefix, title in (
            ("codex", "cw", "Codex"),
            ("antigravity", "aw", "Antigravity"),
            ("kimi", "kw", "Kimi"),
            ("glm", "gw", "GLM"),
        ):
            shown = getattr(a, "show_" + name, None)
            if shown is not None and shown.get():
                source = title + " 周余量"
                legacy_expired = (
                    name == "codex"
                    and not any(a.data.get(k + "_reset") for k in ("c5", "cw"))
                    and a.data.get("c_window_expired", False)
                )
                stale = a._transport_stale(name) or a._window_expired(prefix) or legacy_expired
                value = a.data.get(prefix + "_pct")
                break
        self.snapshot = source, value, stale
        self.draw()

    def draw(self):
        a = self.app
        vm = getattr(a, "view_model", None) or {"status_text": "初始化…", "status_tone": "busy", "cards": [], "egress": ""}
        theme_id = resolve_theme(getattr(a, "theme", "obsidian"))
        layout_id = resolve_layout(getattr(a, "layout", vm.get("layout", DEFAULT_LAYOUT)))
        scale = max(1.0, float(self.scale))
        key = (theme_id, layout_id, round(scale, 3), self._hovered, json.dumps(vm, sort_keys=True, ensure_ascii=False))
        if key == self._draw_key:
            return
        self._draw_key = key
        pil_img, lw, lh, hit_boxes = render_cockpit(vm, theme_id, scale=scale, hovered=self._hovered, layout_name=layout_id)
        self._hit_boxes = hit_boxes
        self._logical_size = (lw, lh)
        photo = ImageTk.PhotoImage(pil_img, master=a.root)
        self._photo = photo  # hold strong reference so Tk never GCs the bitmap
        pw, ph = pil_img.size
        if int(float(self.canvas.cget("width"))) != pw or int(float(self.canvas.cget("height"))) != ph:
            self.canvas.configure(width=pw, height=ph)
        if self._image_item is None:
            self._image_item = self.canvas.create_image(0, 0, anchor="nw", image=photo)
        else:
            self.canvas.itemconfigure(self._image_item, image=photo)
