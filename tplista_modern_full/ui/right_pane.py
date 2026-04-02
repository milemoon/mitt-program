# -*- coding: utf-8 -*-
import tkinter as tk
import tkinter.font as tkfont
import ttkbootstrap as ttk
from ttkbootstrap.constants import *


class RightPane:
    def __init__(self, parent, user_name_var, proj_name_var, proj_no_var, cust_name_var, cust_addr_var,
                 project_status_var, project_status_values, on_status_changed, on_tree_click, on_tree_double,
                 on_tree_right, on_key_plus, on_key_minus, on_key_del, on_key_enter):
        self.frame = ttk.Frame(parent, padding=8)
        info_font = ("Segoe UI", 10)
        self._proj_name_var = proj_name_var
        self._proj_no_var = proj_no_var
        self._cust_name_var = cust_name_var
        self._user_name_var = user_name_var
        self._project_status_var = project_status_var
        values = list(project_status_values or [])
        self._first_status_label = values[0] if values else "Kalkyl"
        self._offer_status_label = values[1] if len(values) > 1 else "Offert"

        top_row = ttk.Frame(self.frame)
        top_row.pack(fill=tk.X, pady=(0, 4))
        top_row.columnconfigure(0, weight=1)
        top_row.columnconfigure(1, weight=0)

        info_panel = ttk.Frame(top_row)
        info_panel.grid(row=0, column=0, sticky="nw", padx=(0, 10))
        ttk.Label(info_panel, text="Info", bootstyle="secondary").grid(row=0, column=0, sticky="w")
        info_inner = ttk.Frame(info_panel)
        info_inner.grid(row=1, column=0, sticky="nsew", pady=(2, 0))
        info_inner.rowconfigure(0, weight=1)
        info_inner.columnconfigure(0, weight=1)
        self.info_text = tk.Text(info_inner, width=48, height=5, wrap="none", relief="solid", borderwidth=1, highlightthickness=0, font=info_font, padx=6, pady=4)
        self.info_text.grid(row=0, column=0, sticky="nsew")
        info_scroll = ttk.Scrollbar(info_inner, orient="vertical", command=self.info_text.yview, bootstyle="round")
        info_scroll.grid(row=0, column=1, sticky="ns")
        self.info_text.configure(yscrollcommand=info_scroll.set)
        font_obj = tkfont.Font(font=self.info_text.cget("font"))
        label_texts = ["Projekt:", "Nr:", "Kund:", "Användare:"]
        self.info_text.configure(tabs=(max(font_obj.measure(t) for t in label_texts) + 16,))
        self.top_right_host = ttk.Frame(top_row)
        self.top_right_host.grid(row=0, column=1, sticky="ne")
        self._refresh_info_text()
        for var in (self._proj_name_var, self._proj_no_var, self._cust_name_var, self._user_name_var):
            try:
                var.trace_add("write", lambda *args: self._refresh_info_text())
            except Exception:
                pass

        self.status_center_host = ttk.Frame(top_row)
        self.status_center_host.place(relx=0.5, y=0, anchor="n")
        self.status_canvas_host = ttk.Frame(self.status_center_host)
        self.status_canvas_host.pack(anchor="center")
        self.status_button_row = ttk.Frame(self.status_center_host)
        self.status_button_row.pack(anchor="center", pady=(12, 0))
        self.back_btn = ttk.Button(self.status_button_row, text="Tillbaka", bootstyle="secondary", width=12, command=None)
        self.back_btn.pack(side=tk.LEFT, padx=(0, 8))
        self.next_step_btn = ttk.Button(self.status_button_row, text="Nästa Steg", bootstyle="primary", width=12, command=None)
        self.next_step_btn.pack(side=tk.LEFT)

        ttk.Label(self.frame, text="Order / plocklista:", bootstyle="secondary").pack(anchor="w", pady=(8, 0))
        tree_container = ttk.Frame(self.frame)
        tree_container.pack(fill=tk.BOTH, expand=True)
        cols = ("Typbeteckning", "Benämning", "−", "Antal", "＋", "A'Pris", "Summa", "Ta bort")
        self.tree = ttk.Treeview(tree_container, columns=cols, show="headings", selectmode="browse", bootstyle="info")
        for c in cols:
            self.tree.heading(c, text=c)
        self.tree.column("Typbeteckning", width=150, anchor="w")
        self.tree.column("Benämning", width=380, anchor="w")
        self.tree.column("−", width=40, anchor="center")
        self.tree.column("Antal", width=90, anchor="center")
        self.tree.column("＋", width=40, anchor="center")
        self.tree.column("A'Pris", width=110, anchor="e")
        self.tree.column("Summa", width=140, anchor="e")
        self.tree.column("Ta bort", width=60, anchor="center")
        yscroll = ttk.Scrollbar(tree_container, orient="vertical", command=self.tree.yview, bootstyle="round")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll = ttk.Scrollbar(tree_container, orient="horizontal", command=self.tree.xview, bootstyle="round")
        xscroll.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self._tree_yscroll = yscroll
        self._tree_xscroll = xscroll
        tree_container.rowconfigure(0, weight=1)
        tree_container.columnconfigure(0, weight=1)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.bind("<Double-1>", on_tree_double)
        self.tree.bind("<Button-1>", on_tree_click)
        self.tree.bind("<Button-3>", on_tree_right)
        self.tree.bind("<Button-2>", on_tree_right)
        self.tree.bind("<Delete>", on_key_del)
        self.tree.bind("<BackSpace>", on_key_del)
        self.tree.bind("<Return>", on_key_enter)
        self.tree.bind("<KP_Add>", on_key_plus)
        self.tree.bind("<KP_Subtract>", on_key_minus)
        self.tree.bind("+", on_key_plus)
        self.tree.bind("-", on_key_minus)

        self._hidden_status_host = ttk.Frame(self.frame)
        self.status_combo = ttk.Combobox(self._hidden_status_host, textvariable=project_status_var, values=tuple(values), state="readonly", width=16, font=info_font, bootstyle="secondary")
        if on_status_changed:
            self.status_combo.bind("<<ComboboxSelected>>", on_status_changed)

        aux = ttk.Frame(self.frame)
        aux.pack(fill=tk.X, pady=(8, 0))
        left_aux = ttk.Frame(aux)
        left_aux.pack(side=tk.LEFT)
        self.avtalskund_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(left_aux, text="Avtalskund", variable=self.avtalskund_var, bootstyle="round-toggle").pack(side=tk.LEFT)
        self.hours_sum_var = tk.StringVar(value="Debiterbart: 0.00 kr")
        ttk.Label(aux, textvariable=self.hours_sum_var, bootstyle="secondary").pack(side=tk.RIGHT)

        bottom = ttk.Frame(self.frame)
        bottom.pack(fill=tk.X, pady=(10, 0))
        self.free_hours_var = tk.StringVar(value="0")
        self.free_frame = ttk.Frame(bottom)
        ttk.Label(self.free_frame, text=" Extratimmar:")
        self.free_entry = ttk.Entry(self.free_frame, textvariable=self.free_hours_var, width=6, justify="right", bootstyle="secondary")
        self.free_add_btn = ttk.Button(self.free_frame, text="Lägg till", bootstyle="warning-outline")

        right_group = ttk.Frame(bottom)
        right_group.pack(side=tk.RIGHT, anchor="e")
        self.values_col = ttk.Frame(right_group)
        self.values_col.pack(side=tk.LEFT, anchor="n")
        self.action_buttons_col = ttk.Frame(right_group)
        self.create_tp_list_btn = ttk.Button(self.action_buttons_col, text="Skapa TP-lista", bootstyle="secondary-outline", width=16, command=None)
        self.send_tp_list_btn = ttk.Button(self.action_buttons_col, text="Skicka TP-lista", bootstyle="secondary-outline", width=16, command=None)
        self.create_offer_btn = ttk.Button(self.action_buttons_col, text="Skapa Offert", bootstyle="secondary-outline", width=16, command=None)
        self.send_offer_btn = ttk.Button(self.action_buttons_col, text="Skicka Offert", bootstyle="secondary-outline", width=16, command=None)

        value_font = ("Segoe UI", 12, "bold")
        self.bonus_var = tk.StringVar(value="Bonus: 0 kr")
        self.tg_var = tk.StringVar(value="Förväntad TG: 0.00 %")
        self.total_var = tk.StringVar(value="Totalsumma: 0.00 kr")
        self._bonus_label_var = tk.StringVar(value="Bonus:")
        self._bonus_value_var = tk.StringVar(value="0 kr")
        self._tg_label_var = tk.StringVar(value="Förväntad TG:")
        self._tg_value_var = tk.StringVar(value="0.00 %")
        self._total_label_var = tk.StringVar(value="Totalsumma:")
        self._total_value_var = tk.StringVar(value="0.00 kr")
        self._sync_metric_vars()
        try:
            self.bonus_var.trace_add("write", lambda *args: self._sync_metric_vars())
            self.tg_var.trace_add("write", lambda *args: self._sync_metric_vars())
            self.total_var.trace_add("write", lambda *args: self._sync_metric_vars())
        except Exception:
            pass
        self._make_metric_row(self.values_col, 0, self._tg_label_var, self._tg_value_var, 14, 12, None, "secondary", value_font, register_tg=True)
        self._make_metric_row(self.values_col, 1, self._bonus_label_var, self._bonus_value_var, 14, 12, None, None, value_font)
        self._make_metric_row(self.values_col, 2, self._total_label_var, self._total_value_var, 14, 12, None, None, value_font)
        self.tg_lbl = self._metric_row_tg_value
        self._update_action_buttons_visibility()
        try:
            self._project_status_var.trace_add("write", lambda *args: self._update_action_buttons_visibility())
        except Exception:
            pass

    def _refresh_info_text(self):
        lines = [f"Projekt:\t{self._proj_name_var.get()}", f"Nr:\t{self._proj_no_var.get()}", f"Kund:\t{self._cust_name_var.get()}", f"Användare:\t{self._user_name_var.get()}"]
        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", tk.END)
        self.info_text.insert("1.0", "\n".join(lines))
        self.info_text.configure(state="disabled")

    def _clear_action_buttons(self):
        for btn in (self.create_tp_list_btn, self.send_tp_list_btn, self.create_offer_btn, self.send_offer_btn):
            try:
                btn.grid_forget()
            except Exception:
                pass

    def _layout_kalkyl_buttons(self):
        self._clear_action_buttons()
        self.create_tp_list_btn.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))

    def _layout_offert_buttons(self):
        self._clear_action_buttons()
        self.create_tp_list_btn.grid(row=0, column=0, sticky="w", padx=(0, 8), pady=(0, 4))
        self.create_offer_btn.grid(row=0, column=1, sticky="w", pady=(0, 4))
        self.send_tp_list_btn.grid(row=1, column=0, sticky="w", padx=(0, 8))
        self.send_offer_btn.grid(row=1, column=1, sticky="w")

    def _update_action_buttons_visibility(self):
        current_status = (self._project_status_var.get() or "").strip()
        if current_status == self._first_status_label:
            if not self.action_buttons_col.winfo_manager():
                self.action_buttons_col.pack(side=tk.LEFT, padx=(0, 12), anchor="n", before=self.values_col)
            self._layout_kalkyl_buttons()
        elif current_status == self._offer_status_label:
            if not self.action_buttons_col.winfo_manager():
                self.action_buttons_col.pack(side=tk.LEFT, padx=(0, 12), anchor="n", before=self.values_col)
            self._layout_offert_buttons()
        else:
            self._clear_action_buttons()
            try:
                self.action_buttons_col.pack_forget()
            except Exception:
                pass

    def _split_metric(self, raw_text, default_label):
        txt = (raw_text or "").strip()
        if not txt:
            return default_label, ""
        if ":" in txt:
            left, right = txt.split(":", 1)
            return (left.strip() + ":"), right.strip()
        return default_label, txt

    def _strip_leading_symbols(self, value):
        txt = (value or "").strip()
        prefixes = ["👍", "👎", "✅", "❌", "+", "-"]
        changed = True
        while changed and txt:
            changed = False
            for p in prefixes:
                if txt.startswith(p):
                    txt = txt[len(p):].strip()
                    changed = True
        return txt

    def _sync_metric_vars(self):
        bonus_label, bonus_value = self._split_metric(self.bonus_var.get(), "Bonus:")
        tg_label, tg_value = self._split_metric(self.tg_var.get(), "Förväntad TG:")
        total_label, total_value = self._split_metric(self.total_var.get(), "Totalsumma:")
        tg_value = self._strip_leading_symbols(tg_value)
        self._bonus_label_var.set(bonus_label)
        self._bonus_value_var.set(bonus_value)
        self._tg_label_var.set(tg_label)
        self._tg_value_var.set(tg_value)
        self._total_label_var.set(total_label)
        self._total_value_var.set(total_value)

    def _make_metric_row(self, parent, row, label_var, value_var, label_width, value_width, label_bootstyle, value_bootstyle, font, register_tg=False):
        row_frame = ttk.Frame(parent)
        row_frame.grid(row=row, column=0, sticky="e")
        label_kwargs = dict(textvariable=label_var, width=label_width, font=font, anchor="w", justify="left")
        if label_bootstyle:
            label_kwargs["bootstyle"] = label_bootstyle
        label_widget = ttk.Label(row_frame, **label_kwargs)
        label_widget.pack(side=tk.LEFT)
        value_kwargs = dict(textvariable=value_var, width=value_width, font=font, anchor="e", justify="right")
        if value_bootstyle:
            value_kwargs["bootstyle"] = value_bootstyle
        value_widget = ttk.Label(row_frame, **value_kwargs)
        value_widget.pack(side=tk.LEFT)
        if register_tg:
            self._metric_row_tg_label = label_widget
            self._metric_row_tg_value = value_widget
