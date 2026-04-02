# -*- coding: utf-8 -*-
# patched_app.py – patched version of tplista_modern_full/app.py
import tkinter as tk
from tkinter import messagebox
import ttkbootstrap as ttk
from .main_window import AppWindow

# Alias so main.py can import App
App = AppWindow

def attach_import_menu(app):
    """Säker anslutning av menyn 'Import' till huvudfönstret."""
    try:
        menubar = getattr(app, 'menubar', None)
        if menubar is None:
            existing = None
            try:
                menu_name = app['menu']
                if menu_name:
                    existing = app.nametowidget(menu_name)
            except Exception:
                existing = None
            menubar = existing or tk.Menu(app)
            app.config(menu=menubar)
            setattr(app, 'menubar', menubar)
        if getattr(app, '_import_menu_attached', False):
            return
        import_menu = tk.Menu(menubar, tearoff=False)
        menubar.add_cascade(label="Import", menu=import_menu)
        def _cb_import_stamplar_pdf():
            try:
                if hasattr(app, 'controller') and hasattr(app.controller, 'open_stamp_import_dialog'):
                    return app.controller.open_stamp_import_dialog()
            except Exception:
                pass
            if hasattr(app, 'on_import_stamplar_pdf_original'):
                return app.on_import_stamplar_pdf_original()
            messagebox.showinfo("Import", "Här öppnar vi import av stämplar (PDF).")

        def _cb_import_prickad_pdf():
            if hasattr(app, 'on_import_prickad_pdf'):
                return app.on_import_prickad_pdf()
            messagebox.showinfo("Import", "Här laddar vi upp en prickad PDF.")

        def _cb_import_prislista():
            messagebox.showinfo("Import", "Här importerar vi prislista.")
        def _cb_import_orderlista():
            messagebox.showinfo("Import", "Här importerar vi orderlista.")
        if not hasattr(app, 'on_import_stamplar_pdf'):
            app.on_import_stamplar_pdf = _cb_import_stamplar_pdf
        if not hasattr(app, 'on_import_prislista'):
            app.on_import_prislista = _cb_import_prislista
        if not hasattr(app, 'on_import_orderlista'):
            app.on_import_orderlista = _cb_import_orderlista
        import_menu.add_command(label="Importera stämplar (PDF)…", accelerator="Ctrl+I", command=app.on_import_stamplar_pdf)
        import_menu.add_command(label="Ladda upp prickad PDF…", command=_cb_import_prickad_pdf)
        import_menu.add_separator()
        import_menu.add_command(label="Importera prislista…", command=app.on_import_prislista)
        import_menu.add_command(label="Importera orderlista…", command=app.on_import_orderlista)
        try:
            app.bind_all("<Control-i>", lambda e: app.on_import_stamplar_pdf())
        except Exception:
            pass
        app._import_menu_attached = True
    except Exception:
        pass

def run():
    app = AppWindow(title="TP-lista 2.0", themename="flatly")
    attach_import_menu(app)
    app.mainloop()

if __name__ == '__main__':
    run()
