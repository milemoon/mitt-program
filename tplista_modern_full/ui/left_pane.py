# -*- coding: utf-8 -*-
import tkinter as tk
import ttkbootstrap as ttk


class LeftPane:
    def __init__(self, parent, on_filter, on_double_add, get_discipline, set_discipline, disciplines):
        self.frame = ttk.Frame(parent, padding=8)
        self.on_filter = on_filter
        self.on_double_add = on_double_add
        self.get_discipline = get_discipline
        self.set_discipline = set_discipline

        header = ttk.Frame(self.frame)
        header.pack(fill=tk.X)
        header.columnconfigure(1, weight=1)

        ttk.Label(header, text="Disciplin:").grid(row=0, column=0, sticky="w")
        self.discipline_var = tk.StringVar(value=disciplines[0])
        self.discipline_combo = ttk.Combobox(
            header,
            textvariable=self.discipline_var,
            state="readonly",
            values=disciplines,
            bootstyle="secondary",
        )
        self.discipline_combo.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.discipline_combo.bind("<<ComboboxSelected>>", lambda e: self.on_filter())

        ttk.Label(header, text="Filter:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.search_var = tk.StringVar()
        entry = ttk.Entry(header, textvariable=self.search_var, bootstyle="secondary")
        entry.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        entry.bind("<KeyRelease>", self.on_filter)

        ttk.Label(self.frame, text="Artiklar (dubbelklicka för att lägga till):").pack(anchor="w", pady=(6, 0))
        list_container = ttk.Frame(self.frame)
        list_container.pack(fill=tk.BOTH, expand=True)

        self.article_list = tk.Listbox(list_container, height=20, exportselection=False)
        self.article_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(list_container, orient="vertical", command=self.article_list.yview, bootstyle="round")
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.article_list.config(yscrollcommand=sb.set)
        self.article_list.bind("<Double-Button-1>", lambda e: self.on_double_add())

        # Debiterbart under artikellistan
        billable_frame = ttk.Frame(self.frame)
        billable_frame.pack(fill=tk.X, pady=(8, 0))

        self.billable_var = tk.StringVar(value="Debiterbart")
        self.billable_combo = ttk.Combobox(
            billable_frame,
            textvariable=self.billable_var,
            state="readonly",
            width=26,
            style="Bold.TCombobox",
            bootstyle="secondary",
        )
        self.billable_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.amount_label_var = tk.StringVar(value="Antal")
        ttk.Label(billable_frame, textvariable=self.amount_label_var).pack(side=tk.LEFT, padx=(8, 6))

        self.hours_var = tk.StringVar(value="0")
        self.hours_entry = ttk.Entry(
            billable_frame,
            textvariable=self.hours_var,
            width=10,
            justify="right",
            bootstyle="secondary",
        )
        self.hours_entry.pack(side=tk.LEFT)

        self.add_btn = ttk.Button(
            self.frame,
            text="Lägg till vald artikel",
            command=self.on_double_add,
            bootstyle="primary",
        )
        self.add_btn.pack(fill=tk.X, pady=(6, 0))
