
# -*- coding: utf-8 -*-
from __future__ import annotations
import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from typing import Optional, Callable, Tuple
from .. import db

class CustomerPickerPanel(ttk.Frame):
    """
    Inbäddat panel (ingen modal dialog) för att välja kund i samband med "Nytt projekt".
    Innehåller även knappen "Fiktiv kund (Endast kalkyl)".

    on_pick: Callable[[Optional[int], str, bool], None]
        anropas med (customer_id, customer_name, is_fictive)
    on_cancel: Callable[[], None]
    """
    def __init__(self, master, db_path: str, on_pick: Callable[[Optional[int], str, bool], None], on_cancel: Callable[[], None]):
        super().__init__(master, padding=12)
        self.db_path = db_path
        self.on_pick = on_pick
        self.on_cancel = on_cancel

        # Rubrik
        ttk.Label(self, text='Välj kund till nytt projekt', font=('TkDefaultFont', 11, 'bold')).pack(anchor='w')
        ttk.Label(self, text='Du måste välja kund för att fortsätta. Alternativt kan du välja Fiktiv kund (Endast kalkyl).',
                  bootstyle='secondary').pack(anchor='w', pady=(0,8))

        # Sökfält
        sr = ttk.Frame(self)
        sr.pack(fill=tk.X)
        ttk.Label(sr, text='Sök:').pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        ent = ttk.Entry(sr, textvariable=self.search_var)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6,0))
        ent.bind('<KeyRelease>', lambda e: self._refresh())

        # Lista
        cols = ('name','city','agreement')
        self.tv = ttk.Treeview(self, columns=cols, show='headings', height=12, bootstyle='info')
        self.tv.heading('name', text='Kund')
        self.tv.heading('city', text='Stad')
        self.tv.heading('agreement', text='Avtal')
        self.tv.column('name', width=280, anchor='w')
        self.tv.column('city', width=140, anchor='w')
        self.tv.column('agreement', width=80, anchor='center')
        self.tv.pack(fill=tk.BOTH, expand=True, pady=(8,8))
        self.tv.bind('<Double-1>', lambda e: self._select_current())

        # Knapprad
        kb = ttk.Frame(self)
        kb.pack(fill=tk.X)
        ttk.Button(kb, text='Fiktiv kund (Endast kalkyl)', bootstyle='warning', command=self._pick_fictive).pack(side=tk.LEFT)
        ttk.Button(kb, text='Ny kund…', bootstyle='secondary', command=self._open_customer_manager).pack(side=tk.LEFT, padx=(8,0))
        ttk.Button(kb, text='Välj', bootstyle='primary', command=self._select_current).pack(side=tk.RIGHT)
        ttk.Button(kb, text='Avbryt', command=self._cancel).pack(side=tk.RIGHT, padx=(0,8))

        self._refresh()

    def _cancel(self):
        try:
            if self.on_cancel: self.on_cancel()
        except Exception:
            pass

    def _pick_fictive(self):
        try:
            if self.on_pick:
                self.on_pick(None, 'Fiktiv kund (Endast kalkyl)', True)
        except Exception:
            pass

    def _select_current(self):
        sel = self.tv.selection()
        if not sel:
            return
        iid = sel[0]
        cid = int(iid)
        name = self.tv.set(iid, 'name')
        try:
            if self.on_pick:
                self.on_pick(cid, name, False)
        except Exception:
            pass

    def _open_customer_manager(self):
        # Förutsätter att master har metod _open_customer_manager()
        try:
            self.master._open_customer_manager()
        except Exception:
            pass

    def _refresh(self):
        q = (self.search_var.get() or '').strip().lower()
        for iid in self.tv.get_children():
            self.tv.delete(iid)
        try:
            with db.open_conn(self.db_path) as conn:
                like = f'%{q}%'
                rows = conn.execute(
                    """
                    SELECT id, name, city, has_agreement
                    FROM customer
                    WHERE lower(COALESCE(name,'')) LIKE ? OR lower(COALESCE(city,'')) LIKE ?
                    ORDER BY name COLLATE NOCASE
                    """, (like, like)
                ).fetchall()
            for cid, name, city, avt in rows:
                self.tv.insert('', tk.END, iid=str(int(cid)), values=(name or '', city or '', 'Ja' if (avt or 0) else 'Nej'))
        except Exception:
            pass
