# tplista_modern_full/dialogs.py
import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *

__all__ = [
    'show_info', 'show_warning', 'show_error', 'ask_yes_no', 'prompt_string', 'create_overlay'
]

# ---- Helpers ----

def _update_overlay_geometry(overlay, parent):
    try:
        parent.update_idletasks()
        x = parent.winfo_rootx()
        y = parent.winfo_rooty()
        w = parent.winfo_width()
        h = parent.winfo_height()
        overlay.geometry(f"{w}x{h}+{x}+{y}")
        overlay.lift()
    except Exception:
        pass


def create_overlay(parent, alpha: float = 0.25, color: str = "#000000"):
    """Create a semi-transparent overlay over parent and track its geometry."""
    ov = tk.Toplevel(parent)
    ov.overrideredirect(True)
    try:
        ov.attributes('-alpha', alpha)
    except Exception:
        pass
    try:
        ov.transient(parent)
    except Exception:
        pass
    f = tk.Frame(ov, bg=color)
    f.pack(fill=tk.BOTH, expand=True)
    _update_overlay_geometry(ov, parent)
    def _track(_e=None):
        _update_overlay_geometry(ov, parent)
    parent.bind('<Configure>', _track, add=True)
    return ov


def _center_to_parent(win, parent):
    try:
        parent.update_idletasks(); win.update_idletasks()
        px = parent.winfo_rootx(); py = parent.winfo_rooty()
        pw = parent.winfo_width(); ph = parent.winfo_height()
        ww = win.winfo_width(); wh = win.winfo_height()
        x = px + max(0, (pw - ww) // 2)
        y = py + max(0, (ph - wh) // 2)
        win.geometry(f"+{x}+{y}")
    except Exception:
        pass


def _build_dialog(parent, title, body_builder, buttons, icon_style=None):
    overlay = create_overlay(parent)
    dlg = ttk.Toplevel(parent)
    dlg.title(title)
    dlg.transient(parent)
    dlg.resizable(False, False)
    dlg.grab_set()

    outer = ttk.Frame(dlg, padding=16); outer.pack(fill=tk.BOTH, expand=True)
    if icon_style:
        titlebar = ttk.Frame(outer); titlebar.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(titlebar, text=title, bootstyle=f"{icon_style}-inverse", anchor='w').pack(side=tk.LEFT, fill=tk.X, expand=True)
    else:
        ttk.Label(outer, text=title, font=("Segoe UI", 12, "bold")).pack(anchor='w', pady=(0, 8))

    body = ttk.Frame(outer); body.pack(fill=tk.BOTH, expand=True)
    ctx = {}
    body_builder(body, ctx)

    btnrow = ttk.Frame(outer); btnrow.pack(fill=tk.X, pady=(12, 0))
    for spec in buttons:
        text, style, callback = spec
        ttk.Button(btnrow, text=text, bootstyle=style, command=callback).pack(side=tk.RIGHT, padx=(6, 0))

    dlg.update_idletasks(); _center_to_parent(dlg, parent)

    def close_dialog():
        try: dlg.grab_release()
        except Exception: pass
        try: dlg.destroy()
        except Exception: pass
        try: overlay.destroy()
        except Exception: pass

    dlg._close_dialog = close_dialog
    return dlg, overlay

# ---- Public API ----

def show_info(parent, title, message):
    def build(body, ctx):
        ttk.Label(body, text=message, wraplength=460).pack(anchor='w')
    def _ok(): dlg._close_dialog()
    dlg, _ov = _build_dialog(parent, title, build, [("OK", "primary", _ok)], icon_style="info")
    dlg.bind('<Return>', lambda e: _ok()); dlg.bind('<Escape>', lambda e: _ok())
    parent.wait_window(dlg)


def show_warning(parent, title, message):
    def build(body, ctx):
        ttk.Label(body, text=message, wraplength=460).pack(anchor='w')
    def _ok(): dlg._close_dialog()
    dlg, _ov = _build_dialog(parent, title, build, [("OK", "warning", _ok)], icon_style="warning")
    dlg.bind('<Return>', lambda e: _ok()); dlg.bind('<Escape>', lambda e: _ok())
    parent.wait_window(dlg)


def show_error(parent, title, message):
    def build(body, ctx):
        ttk.Label(body, text=message, wraplength=460).pack(anchor='w')
    def _ok(): dlg._close_dialog()
    dlg, _ov = _build_dialog(parent, title, build, [("OK", "danger", _ok)], icon_style="danger")
    dlg.bind('<Return>', lambda e: _ok()); dlg.bind('<Escape>', lambda e: _ok())
    parent.wait_window(dlg)


def ask_yes_no(parent, title, message, yes_text="Ja", no_text="Nej"):
    result = {'val': False}
    def build(body, ctx):
        ttk.Label(body, text=message, wraplength=460).pack(anchor='w')
    def _yes(): result['val'] = True; dlg._close_dialog()
    def _no():  result['val'] = False; dlg._close_dialog()
    dlg, _ov = _build_dialog(parent, title, build,
                             [(no_text, "secondary", _no), (yes_text, "primary", _yes)], icon_style="info")
    dlg.bind('<Return>', lambda e: _yes()); dlg.bind('<Escape>', lambda e: _no())
    parent.wait_window(dlg)
    return result['val']


def prompt_string(parent, title, prompt, initial=""):
    result = {'val': None}
    state = {}  # <-- håller widgets/variabler för callbacks
    def build(body, ctx):
        ttk.Label(body, text=prompt, wraplength=460).pack(anchor='w')
        state['var'] = tk.StringVar(value=initial)
        ent = ttk.Entry(body, textvariable=state['var'], width=46)
        ent.pack(fill=tk.X, pady=(6, 0))
        ent.focus_set()
        state['entry'] = ent
    def _ok():
        result['val'] = state.get('var').get() if state.get('var') else None
        dlg._close_dialog()
    def _cancel():
        result['val'] = None
        dlg._close_dialog()
    dlg, _ov = _build_dialog(parent, title, build,
                             [("Avbryt", "secondary", _cancel), ("OK", "primary", _ok)], icon_style="primary")
    dlg.bind('<Return>', lambda e: _ok()); dlg.bind('<Escape>', lambda e: _cancel())
    parent.wait_window(dlg)
    return result['val']
