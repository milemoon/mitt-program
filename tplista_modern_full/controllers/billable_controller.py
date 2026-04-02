# -*- coding: utf-8 -*-
"""Logik för Debiterbart, prisförhandsvisning och extratimmar."""
import math
import tkinter as tk

from .. import db

EXTRA_HOURS_NAME = "Extratimmar"


def _get_allowed_extra_hours(app) -> int:
    try:
        return max(0, int(float(getattr(app, "allowed_extra_hours", 0) or 0)))
    except Exception:
        return 0


def _build_extra_hours_selection(app):
    return {
        "Benämning": EXTRA_HOURS_NAME,
        "Enhet": "h",
        "Listpris": 0.0,
        "Avtalspris": 0.0,
        "Kostpris": app._get_hour_cost_for_free(),
        "Uppstartspris": 0.0,
        "Pålägg i procent": 0.0,
        "IsExtraHoursSelection": True,
    }


def _calculate_allowed_extra_hours(app, timkostnad: float = None) -> int:
    nuvarande_intakt, nuvarande_kostnad = app._current_totals()
    if timkostnad is None:
        timkostnad = app._get_hour_cost_for_free()
    if nuvarande_intakt <= 0 or timkostnad <= 0:
        return 0
    return int(math.floor(max(0.0, (0.5 * nuvarande_intakt - nuvarande_kostnad) / timkostnad)))


def load_catalog_from_source(app):
    try:
        db.ensure_db(app.db_path)
        app.catalog.load_from_db(app.db_path, app.default_price_list)
        app._populate_billable_values()
        app.billable_var.set(EXTRA_HOURS_NAME)
        app.selected_billable = _build_extra_hours_selection(app)
        app._set_billable_style(False)
        app._set_hours_enabled(True)
        app.hours_var.set(str(_get_allowed_extra_hours(app)))
        app.amount_label_var.set("Antal (h)")
        app.avtalskund_var.set(False)
        app.refresh_article_list()
        app._update_add_button_state()
        app.refresh_tree()
        app.log_success(f"Prislista laddad: {app.default_price_list}")
    except Exception as e:
        app.log_warn(
            f"Prislista saknas ({app.default_price_list}). Importera via Databas-menyn. Detaljer: {e}"
        )


def populate_billable_values(app):
    try:
        def rensa_unika(varden):
            varden = [str((varde or "")).strip() for varde in varden]
            return list(dict.fromkeys([varde for varde in varden if varde]))

        benamningar = rensa_unika([rad.get("Benämning") for rad in (app.catalog.billable or [])])
        benamningar = [v for v in benamningar if v != app.PLACEHOLDER_TEXT and v != EXTRA_HOURS_NAME]
        valbara_varden = [EXTRA_HOURS_NAME] + list(benamningar)
        app.billable_combo["values"] = tuple(valbara_varden)
        if app.billable_var.get() not in valbara_varden:
            app.billable_var.set(EXTRA_HOURS_NAME)
        app._auto_size_billable_combo(valbara_varden)
        return True
    except Exception as e:
        app.log_error(f"Kunde inte fylla Debiterbart-listan: {e}")
        return False


def auto_size_billable_combo(app, values):
    max_bredd_px = 0
    for varde in values:
        font = app.font_normal
        max_bredd_px = max(max_bredd_px, font.measure(str(varde)))
    padding_px = 40
    total_bredd_px = max_bredd_px + padding_px
    snittbredd_tecken = app.font_normal.measure("0") or 8
    bredd_tecken = max(10, min(60, int(total_bredd_px / snittbredd_tecken + 1)))
    try:
        app.billable_combo.configure(width=bredd_tecken)
    except Exception:
        pass


def on_billable_changed(app, event=None):
    valt_varde = (app.billable_var.get() or "").strip()
    if not valt_varde:
        app.billable_var.set(EXTRA_HOURS_NAME)
        valt_varde = EXTRA_HOURS_NAME

    if valt_varde == EXTRA_HOURS_NAME:
        tillatna_extratimmar = _get_allowed_extra_hours(app)
        app.selected_billable = _build_extra_hours_selection(app)
        app.amount_label_var.set("Antal (h)")
        app._set_billable_style(False)
        app._set_hours_enabled(True)
        app.hours_var.set(str(tillatna_extratimmar if tillatna_extratimmar > 0 else 0))
        app._update_add_button_state()
        app.refresh_tree()
        return

    vald_post = None
    for rad in getattr(app.catalog, "billable", []) or []:
        if rad.get("Benämning", "") == valt_varde:
            vald_post = rad
            break

    if vald_post:
        app.selected_billable = vald_post
        enhet = (vald_post.get("Enhet") or "").lower()
        app.amount_label_var.set(
            "Antal (h)" if enhet == "h" else "Antal (st)" if enhet == "st" else "Summa (kr)" if enhet == "kr" else "Antal"
        )
        app._set_billable_style(False)
        app._set_hours_enabled(True)
        app.hours_var.set("1")
    else:
        app.billable_var.set(EXTRA_HOURS_NAME)
        app.selected_billable = _build_extra_hours_selection(app)
        app.amount_label_var.set("Antal (h)")
        app._set_billable_style(False)
        app._set_hours_enabled(True)
        app.hours_var.set(str(_get_allowed_extra_hours(app)))
    app._update_add_button_state()
    app.refresh_tree()


def set_hours_enabled(app, enabled: bool):
    try:
        app.hours_entry.configure(state=("normal" if enabled else "disabled"))
    except Exception:
        pass


def set_billable_style(app, is_placeholder: bool):
    try:
        app.billable_combo.configure(style="Normal.TCombobox")
    except Exception:
        pass


def parse_amount(app) -> float:
    text = (app.hours_var.get() or "").strip().replace(",", ".")
    try:
        antal = float(text)
        antal = 0.0 if antal < 0 else antal
    except Exception:
        return 0.0
    if app.selected_billable:
        namn = (app.selected_billable.get("Benämning") or "").strip().lower()
        enhet = (app.selected_billable.get("Enhet") or "").strip().lower()
        if enhet == "h" and namn in app.WHOLE_HOUR_NAMES:
            return float(int(math.floor(antal + 1e-9)))
    return antal


def billable_preview_prices(app):
    vald_post = app.selected_billable
    if not vald_post:
        return 0.0, 0.0, 0.0, ""
    enhet = (vald_post.get("Enhet") or "").lower()
    listpris = float(vald_post.get("Listpris", 0.0))
    avtalspris = float(vald_post.get("Avtalspris", 0.0))
    kostpris = float(vald_post.get("Kostpris", 0.0))
    uppstartspris = float(vald_post.get("Uppstartspris", 0.0))
    palagg_procent = float(vald_post.get("Pålägg i procent", 0.0))
    if enhet in ("h", "st"):
        saljpris_per_enhet = avtalspris if (app.avtalskund_var.get() and avtalspris > 0.0) else listpris
        return saljpris_per_enhet, kostpris, uppstartspris, enhet
    grundbelopp = app._parse_amount()
    if 0 < palagg_procent < 1:
        palagg_procent *= 100.0
    saljbelopp = grundbelopp * (1.0 + palagg_procent / 100.0) if palagg_procent else grundbelopp
    return saljbelopp, 0.0, 0.0, "kr"


def update_add_button_state(app):
    try:
        artikel_vald = False
        try:
            artikel_vald = bool(app.left_pane.article_list.curselection())
        except Exception:
            artikel_vald = False

        debiterbart_ok = False
        if app.selected_billable:
            namn = (app.selected_billable.get("Benämning", "") or "").strip()
            if namn == EXTRA_HOURS_NAME:
                debiterbart_ok = _get_allowed_extra_hours(app) > 0 and app._parse_amount() > 0
            elif not app._has_billable_row(namn) and app._parse_amount() > 0:
                debiterbart_ok = True

        lagtill_lage = getattr(app, "_add_source_mode", None)
        if lagtill_lage == "article":
            aktiverad = artikel_vald
        elif lagtill_lage == "billable":
            aktiverad = debiterbart_ok
        else:
            aktiverad = artikel_vald or debiterbart_ok

        app.add_billable_btn.configure(state=("normal" if aktiverad else "disabled"))
    except Exception:
        pass


def has_billable_row(app, name: str) -> bool:
    for rad in app.order.rows.values():
        if rad.get("IsBillableRow", False) and rad.get("Benämning", "") == name and not rad.get("IsFreeHoursRow", False):
            return True
    return False


def on_add_billable_clicked(app):
    if not app.selected_billable:
        app.log_warn('Välj en post i "Debiterbart" först.')
        return

    namn = (app.selected_billable.get("Benämning", "") or "").strip()
    if namn == EXTRA_HOURS_NAME:
        on_add_free_hours_clicked(app)
        return

    if app._has_billable_row(namn):
        app.log_info(f"'{namn}' finns redan i listan. Ta bort raden för att lägga till igen.")
        app._update_add_button_state()
        return

    vald_post = app.selected_billable
    enhet = (vald_post.get("Enhet") or "").lower()
    antal = app._parse_amount()
    if enhet == "h" and (namn.strip().lower() in app.WHOLE_HOUR_NAMES):
        antal = float(int(antal))

    if enhet in ("h", "st"):
        if antal <= 0:
            app.log_warn("Ange ett antal större än 0.")
            return
        listpris = float(vald_post.get("Listpris", 0.0))
        avtalspris = float(vald_post.get("Avtalspris", 0.0))
        kostpris = float(vald_post.get("Kostpris", 0.0))
        uppstartspris = float(vald_post.get("Uppstartspris", 0.0))
        app.billable_row_counter += 1
        rad_id = f"billable-{app.billable_row_counter}"
        app.order.add_billable_row(
            rad_id,
            namn,
            enhet,
            listpris,
            avtalspris,
            kostpris,
            antal,
            uppstartspris,
            0.0,
            app.avtalskund_var.get(),
        )
    else:
        if antal <= 0:
            app.log_warn("Ange en summa i kronor större än 0.")
            return
        palagg_procent = float(vald_post.get("Pålägg i procent", 0.0))
        app.billable_row_counter += 1
        rad_id = f"billable-{app.billable_row_counter}"
        app.order.add_billable_row(
            rad_id,
            namn,
            "kr",
            0.0,
            0.0,
            0.0,
            antal,
            0.0,
            palagg_procent,
            app.avtalskund_var.get(),
        )

    app._db_upsert_line(rad_id)
    app.hours_var.set("0")
    app._update_add_button_state()
    app.refresh_tree()
    app.log_success(f"Lade till Debiterbart: {namn}")


def get_hour_cost_for_free(app) -> float:
    for rad in app.order.rows.values():
        if rad.get("IsBillableRow", False) and (rad.get("Unit") or "").lower() == "h":
            return float(rad.get("Kostpris", 0.0)) or 0.0
    if app.selected_billable and (app.selected_billable.get("Enhet") or "").lower() == "h":
        return float(app.selected_billable.get("Kostpris", 0.0)) or 0.0
    gratis_rad_id = app.order.find_free_hours_row_id() if hasattr(app.order, "find_free_hours_row_id") else None
    if gratis_rad_id:
        return float(app.order.rows[gratis_rad_id].get("Kostpris", 0.0)) or 0.0
    return 0.0


def update_free_hours_ui(app, allowed_extra_hours: int):
    tidigare_tillatna = _get_allowed_extra_hours(app)
    tillatna_extratimmar = max(0, int(allowed_extra_hours or 0))
    app.allowed_extra_hours = tillatna_extratimmar

    try:
        app.free_hours_var.set(str(tillatna_extratimmar))
    except Exception:
        pass

    app._populate_billable_values()

    # Byt bara till Extratimmar och fyll antal när det uträknade värdet faktiskt förändras.
    if tillatna_extratimmar != tidigare_tillatna:
        app.billable_var.set(EXTRA_HOURS_NAME)
        app.selected_billable = _build_extra_hours_selection(app)
        app.amount_label_var.set("Antal (h)")
        app._set_billable_style(False)
        app._set_hours_enabled(True)
        app.hours_var.set(str(tillatna_extratimmar if tillatna_extratimmar > 0 else 0))

    app._update_add_button_state()


def on_add_free_hours_clicked(app):
    nuvarande_intakt, nuvarande_kostnad = app._current_totals()
    timkostnad = app._get_hour_cost_for_free()
    if nuvarande_intakt <= 0 or timkostnad <= 0:
        app.log_warn("Saknar timkostnad eller intäkt för att räkna fram extratimmar.")
        return

    tillatna_extra_timmar = _calculate_allowed_extra_hours(app, timkostnad)
    if tillatna_extra_timmar <= 0:
        app.log_info("TG ligger inte tillräckligt högt för att lägga till fler extratimmar.")
        return

    try:
        if (app.billable_var.get() or "").strip() == EXTRA_HOURS_NAME:
            onskat_text = app.hours_var.get()
        else:
            onskat_text = app.free_hours_var.get()
        onskat_antal = int(float((onskat_text or "0").replace(",", ".")))
    except Exception:
        onskat_antal = 0

    antal_att_lagga_till = min(onskat_antal or tillatna_extra_timmar, tillatna_extra_timmar)
    gratis_rad_id = app.order.find_free_hours_row_id() if hasattr(app.order, "find_free_hours_row_id") else None

    if gratis_rad_id:
        app.order.rows[gratis_rad_id]["Antal"] = float(app.order.rows[gratis_rad_id].get("Antal", 0.0)) + antal_att_lagga_till
        try:
            app.order.rows[gratis_rad_id]["Benämning"] = EXTRA_HOURS_NAME
        except Exception:
            pass
    else:
        app.billable_row_counter += 1
        rad_id = f"free-{app.billable_row_counter}"
        if hasattr(app.order, "add_free_hours_row"):
            app.order.add_free_hours_row(rad_id, EXTRA_HOURS_NAME, timkostnad, antal_att_lagga_till)

    ny_intakt, ny_kostnad = app._current_totals()
    if ny_intakt > 0 and ((ny_intakt - ny_kostnad) / ny_intakt) * 100.0 < 50.0:
        gratis_rad_id_2 = app.order.find_free_hours_row_id() if hasattr(app.order, "find_free_hours_row_id") else None
        if gratis_rad_id_2:
            nytt_antal = float(app.order.rows[gratis_rad_id_2].get("Antal", 0.0)) - antal_att_lagga_till
            if nytt_antal > 0:
                app.order.rows[gratis_rad_id_2]["Antal"] = nytt_antal
            else:
                app.order.delete(gratis_rad_id_2)
        app.log_warn("Avbrutet: kunde inte lägga till fler extratimmar utan att TG sjunker under 50%.")
        app.refresh_tree()
        app._db_save_full_snapshot()
        return

    app.refresh_tree()
    app._db_save_full_snapshot()
    nya_tillatna_extratimmar = _calculate_allowed_extra_hours(app, timkostnad)
    update_free_hours_ui(app, nya_tillatna_extratimmar)
    app._update_add_button_state()
    app.log_success(f"Lade till extratimmar: {antal_att_lagga_till}")
