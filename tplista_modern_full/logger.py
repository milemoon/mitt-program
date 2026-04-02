
# tplista_modern_full/logger.py
import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from datetime import datetime
from typing import Optional

class LogPanel(ttk.Frame):
    """
    Minimal loggpanel utan knappar (ingen 'Rensa'/'Kopiera').
    Exponerar metoder: info, success, warn, error, clear (för ev. programmatisk rensning).
    """
    def __init__(self, master, width=30, height=10):
        super().__init__(master)
        # Rubrik
        self._title = ttk.Label(self, text="Logg", bootstyle="secondary")
        self._title.pack(anchor='w', padx=(0, 0))
        # Text + scrollbar
        container = ttk.Frame(self)
        container.pack(fill=tk.BOTH, expand=True)
        self._ys = ttk.Scrollbar(container, orient='vertical')
        self._text = tk.Text(
            container,
            width=width,
            height=height,
            wrap='word',
            padx=6,
            pady=4,
            borderwidth=1,
            relief='solid'
        )
        self._text.configure(state='disabled')
        self._text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._ys.pack(side=tk.RIGHT, fill=tk.Y)
        self._text.configure(yscrollcommand=self._ys.set)
        self._ys.configure(command=self._text.yview)
        # Färgtaggar
        self._text.tag_configure('INFO', foreground='#5b5b5b')  # grå
        self._text.tag_configure('SUCCESS', foreground='#1F7A1F')  # grön
        self._text.tag_configure('WARN', foreground='#b36b00')  # orange
        self._text.tag_configure('ERROR', foreground='#CC0000')  # röd

    # --- Publika API ---
    def info(self, msg: str):
        self._append(msg, 'INFO')

    def success(self, msg: str):
        self._append(msg, 'SUCCESS')

    def warn(self, msg: str):
        self._append(msg, 'WARN')

    def error(self, msg: str):
        self._append(msg, 'ERROR')

    def clear(self):
        self._set_text('')

    # --- Interna ---
    def _append(self, msg: str, tag: Optional[str] = None):
        if msg is None:
            msg = ''
        # Avstå från tidsstämplar om man vill ha ren logg; lämnar kodrad kommenterad:
        # ts = datetime.now().strftime('%H:%M:%S ')
        ts = ''
        self._text.configure(state='normal')
        if tag:
            self._text.insert('end', ts + str(msg) + '', (tag,))
        else:
            self._text.insert('end', ts + str(msg) + '')
        self._text.configure(state='disabled')
        self._text.see('end')

    def _set_text(self, value: str):
        self._text.configure(state='normal')
        self._text.delete('1.0', 'end')
        if value:
            self._text.insert('end', value)
        self._text.configure(state='disabled')
        self._text.see('end')
