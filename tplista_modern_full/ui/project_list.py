# -*- coding: utf-8 -*-
import tkinter as tk
import ttkbootstrap as ttk


class ProjectListPanel:
    def __init__(self, app, rows, open_cb, delete_cb, close_cb):
        self.app = app
        self.rows = rows or []
        self.open_cb = open_cb
        self.delete_cb = delete_cb
        self.close_cb = close_cb

        self.frame = ttk.Frame(app, padding=16)
        ttk.Label(self.frame, text="Öppna projekt", font=("Segoe UI", 14, "bold")).pack(anchor="w")

        sf = ttk.Frame(self.frame)
        sf.pack(fill=tk.X, pady=(8, 6))
        ttk.Label(sf, text="Sök:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        se = ttk.Entry(sf, textvariable=self.search_var, bootstyle="secondary")
        se.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        se.bind("<KeyRelease>", lambda e: self._filter())

        tv = ttk.Treeview(
            self.frame,
            columns=("name", "status", "pl", "updated"),
            show="headings",
            bootstyle="info",
            selectmode="browse",
        )
        tv.heading("name", text="Projektnamn", command=lambda: self._sort("name"))
        tv.heading("status", text="Status", command=lambda: self._sort("status"))
        tv.heading("pl", text="Prislista", command=lambda: self._sort("pl"))
        tv.heading("updated", text="Senast uppdaterad", command=lambda: self._sort("updated"))

        tv.column("name", width=320, anchor="w")
        tv.column("status", width=120, anchor="w")
        tv.column("pl", width=160, anchor="w")
        tv.column("updated", width=200, anchor="w")
        tv.pack(fill=tk.BOTH, expand=True)
        tv.bind("<<TreeviewSelect>>", lambda e: self._update_buttons())
        tv.bind("<Double-1>", lambda e: self._open_selected())
        self.tv = tv

        kb = ttk.Frame(self.frame)
        kb.pack(fill=tk.X, pady=(8, 0))
        self.btn_open = ttk.Button(kb, text="Öppna", bootstyle="primary", command=self._open_selected, state="disabled")
        self.btn_open.pack(side=tk.RIGHT)
        self.btn_delete = ttk.Button(kb, text="Radera", bootstyle="danger-outline", command=self._delete_selected, state="disabled")
        self.btn_delete.pack(side=tk.RIGHT, padx=(0, 8))
        ttk.Button(kb, text="Avbryt", command=self._close).pack(side=tk.RIGHT, padx=(0, 8))

        self._rows_cache = [self._normalize_row(row) for row in self.rows]
        self._sort_col = "updated"
        self._sort_reverse = True
        self._apply_sort_fill()
        self._update_buttons()

    def _normalize_row(self, row):
        """
        Stöd för både gammalt format:
            (pid, name, updated, plname)
        och nytt format:
            (pid, name, updated, plname, status)
        """
        if len(row) >= 5:
            pid, name, updated, plname, status = row[:5]
        else:
            pid, name, updated, plname = row[:4]
            status = "-"
        return (pid, name, updated, plname, status)

    def show(self):
        self.frame.pack(fill=tk.BOTH, expand=True)

    def hide(self):
        try:
            self.frame.pack_forget()
        except Exception:
            pass

    def remove_row(self, pid: int):
        self._rows_cache = [t for t in self._rows_cache if t[0] != pid]
        self._apply_sort_fill()
        self._update_buttons()

    def _fill(self, rows):
        tv = self.tv
        for iid in tv.get_children():
            tv.delete(iid)
        for pid, name, updated, plname, status in rows:
            tv.insert(
                "",
                tk.END,
                iid=str(pid),
                values=(name or "-", status or "-", plname or "-", updated or "-"),
            )

    def _filter(self):
        q = (self.search_var.get() or "").strip().lower()
        if not q:
            self._apply_sort_fill()
            self._update_buttons()
            return

        filt = []
        for pid, name, updated, plname, status in self._rows_cache:
            s = f"{name or ''} {status or ''} {plname or ''} {updated or ''}".lower()
            if q in s:
                filt.append((pid, name, updated, plname, status))

        rows = self._sorted_rows(filt)
        self._fill(rows)
        self._update_buttons()

    def _sorted_rows(self, rows):
        col_map = {"name": 1, "updated": 2, "pl": 3, "status": 4}
        idx = col_map.get(self._sort_col, 2)

        def keyfunc(t):
            v = t[idx]
            return "" if v is None else str(v).lower()

        return sorted(rows, key=keyfunc, reverse=self._sort_reverse)

    def _apply_sort_fill(self):
        rows = self._sorted_rows(self._rows_cache)
        self._fill(rows)

    def _sort(self, col):
        if self._sort_col == col:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = col
            self._sort_reverse = (col != "name")
        self._apply_sort_fill()
        self._update_buttons()

    def _update_buttons(self):
        has_sel = bool(self.tv.selection()) if self.tv else False
        self.btn_open.configure(state=("normal" if has_sel else "disabled"))
        self.btn_delete.configure(state=("normal" if has_sel else "disabled"))

    def _open_selected(self):
        sel = self.tv.selection()
        if not sel:
            return
        iid = sel[0]
        pid = int(iid)
        vals = self.tv.item(iid, "values")
        self.open_cb(pid, vals)

    def _delete_selected(self):
        sel = self.tv.selection()
        if not sel:
            return
        iid = sel[0]
        pid = int(iid)
        vals = self.tv.item(iid, "values")
        name = vals[0] if vals else str(pid)
        self.delete_cb(pid, name)

    def _close(self):
        self.close_cb()
