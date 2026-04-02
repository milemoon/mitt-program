# -*- coding: utf-8 -*-
"""Katalogcontroller för import av prislistor och hantering av artikellistan.

Modulen ansvarar för att importera prislista från Excel till databasen,
lägga till valda artiklar i ordern samt uppdatera listan över tillgängliga
artiklar utifrån disciplin, pris och sökfilter.
"""

from tkinter import filedialog
import tkinter as tk
from datetime import datetime

from .. import db
from ..dialogs import show_error


def import_price_excel_to_db(app):
    excel_fil = filedialog.askopenfilename(
        title="Välj Excel (prislista)",
        filetypes=[("Excel-filer", "*.xlsx *.xls"), ("Alla filer", "*.*")],
    )
    if not excel_fil:
        return

    try:
        db.ensure_db(app.db_path)
        base_name = str(app.default_price_list or "Standard").strip()
        if " @ " in base_name:
            base_name = base_name.split(" @ ", 1)[0].strip() or "Standard"
        version = datetime.now().strftime("%Y-%m-%d %H%M%S")
        new_name = f"{base_name} @ {version}"
        with db.open_conn(app.db_path) as conn:
            exists = conn.execute("SELECT 1 FROM price_list WHERE name=? LIMIT 1", (new_name,)).fetchone()
            i = 2
            while exists:
                cand = f"{new_name}-{i}"
                exists = conn.execute("SELECT 1 FROM price_list WHERE name=? LIMIT 1", (cand,)).fetchone()
                if not exists:
                    new_name = cand
                    break
                i += 1
            db.set_setting(conn, "active_price_list", new_name)
            conn.commit()

        app.catalog.import_excel_to_db(excel_fil, app.db_path, new_name)
        app.default_price_list = new_name
        app.log_success(f"Prislista importerad som ny version: {new_name}")
        app._load_catalog_from_source()
    except Exception as error:
        app.log_error(f"Fel vid import: {error}")
        show_error(app, "Import", f"Kunde inte importera prislista:\n\n{error}")


def add_selected_article(app):
    try:
        valt_index = app.left_pane.article_list.curselection()
        if not valt_index:
            return

        visningstext = app.left_pane.article_list.get(valt_index[0])
        artikelnummer = visningstext.split(" – ", 1)[0].strip()
        artikel = app.catalog.items.get(artikelnummer)
        if not artikel:
            return

        app.order.add_or_increment(artikel)
        app._db_upsert_line(artikel.get("Artikelnummer"))
        app.refresh_tree()
        app.log_info(f"Lade till artikel: {artikelnummer}")
    except Exception as error:
        app.log_error(f"Kunde inte lägga till artikel:\n\n{error}")
        show_error(app, "Fel", f"Kunde inte lägga till artikel:\n\n{error}")


def refresh_article_list(app, *_):
    artikel_lista = app.left_pane.article_list
    artikel_lista.delete(0, tk.END)

    if app.catalog.df is None or getattr(app.catalog, "df", None) is None:
        return
    if getattr(app.catalog, "df", None) is not None and getattr(app.catalog.df, "empty", True):
        return

    vald_disciplin = app.discipline_var.get()
    tillatna_discipliner = app.DISCIPLINE_MAP.get(vald_disciplin, set())
    soktext = (app.left_pane.search_var.get() or "").lower()

    for _, rad in app.catalog.df.iterrows():
        if str(rad.get("Artikelnummer", "")) == "$":
            continue

        listpris = float(rad.get("Listpris", 0.0) or 0.0)
        avtalspris = float(rad.get("Avtalspris", 0.0) or 0.0)
        if listpris <= 0.0 and avtalspris <= 0.0:
            continue

        disciplin_set = rad.get("_DiciplinSet", set()) or set()
        if not disciplin_set.intersection(tillatna_discipliner):
            continue

        visningstext = f"{str(rad.get('Artikelnummer', ''))} – {rad.get('Benämning', '')}"
        if soktext and soktext not in visningstext.lower():
            continue

        artikel_lista.insert(tk.END, visningstext)
