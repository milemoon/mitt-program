# -*- coding: utf-8 -*-
import tkinter as tk
import ttkbootstrap as ttk

class StartPanel:
    def __init__(self, app):
        self.app = app
        self.container = ttk.Frame(app, padding=24)
        ttk.Label(self.container, text="Välkommen till TP‑lista 2.0", font=("Segoe UI", 16, "bold")).pack(pady=(0, 6))
        ttk.Label(self.container, text="Välj ett alternativ för att börja", bootstyle="secondary").pack(pady=(0, 16))
        ttk.Button(self.container, text="Nytt projekt", bootstyle="primary", command=app.cmd_new_project).pack(fill=tk.X, pady=6)
        ttk.Button(self.container, text="Öppna projekt", bootstyle="info", command=app.cmd_open_project).pack(fill=tk.X, pady=6)
        self.db_label_var = tk.StringVar(value=f"Aktiv DB: {app.db_path}")
        ttk.Label(self.container, textvariable=self.db_label_var, bootstyle="secondary").pack(pady=(16, 0))

    def show(self):
        self.container.place(relx=0.5, rely=0.5, anchor="center")

    def hide(self):
        try:
            self.container.place_forget()
        except Exception:
            pass
