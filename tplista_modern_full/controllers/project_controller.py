# -*- coding: utf-8 -*-
"""Projektlogik: öppna, skapa, spara och läsa projektinformation."""
import os
from .. import db
from ..dialogs import show_error, ask_yes_no, prompt_string
from ..ui.project_list import ProjectListPanel
from ..ui.user_dialogs import create_project_wizard, open_project_info_dialog
from ..ui.customer_manager import CustomerManagerWindow


def _looks_like_fictive_customer_name(name) -> bool:
    text = str(name or "").strip().lower()
    if not text or text == "—":
        return True
    return "fiktiv" in text


def _refresh_step_buttons_if_possible(app):
    try:
        callback = getattr(app, "_update_step_buttons_ui", None)
        if callable(callback):
            callback()
    except Exception:
        pass


def show_project_list(app):
    try:
        db.ensure_db(app.db_path)
        with db.open_conn(app.db_path) as conn:
            projekt_rader = db.list_projects(conn)
    except Exception as e:
        app.log_error(f"Kunde inte läsa projekt:\n\n{e}")
        show_error(app, "Projekt", f"Kunde inte läsa projekt:\n\n{e}")
        return
    app.hide_work_area()
    app.hide_start_panel()
    panel = ProjectListPanel(
        app,
        projekt_rader,
        open_cb=app._project_open_selected,
        delete_cb=app._delete_selected_project,
        close_cb=app._close_project_panel,
    )
    app._project_panel = panel
    panel.show()


def project_open_selected(app, pid: int, values: tuple):
    try:
        with db.open_conn(app.db_path) as conn:
            prislista_namn = db.get_project_price_list(conn, pid)
            app.default_price_list = prislista_namn or app.default_price_list
        with db.open_conn(app.db_path) as conn:
            projekt_rader = db.load_project_state(conn, pid)
        app.current_project_id = pid
        app.current_project_name = values[0] if values else None
        app._load_catalog_from_source()
        app.order.rows.clear()
        app.billable_row_counter = 0
        for index, raddata in enumerate(projekt_rader):
            rad_id = raddata.get("RadID") or raddata.get("Artikelnummer") or f"line-{index + 1}"
            raddata["RadID"] = rad_id
            app.order.rows[rad_id] = raddata
        app._close_project_panel()
        app._update_title()
        app._load_project_info_from_db()
        app.show_work_area()
        app.refresh_tree()
        app.log_success(f"Öppnade projekt: {app.current_project_name or '-'}")
    except Exception as e:
        app.log_error(f"Kunde inte öppna valt projekt:\n\n{e}")
        show_error(app, "Projekt", f"Kunde inte öppna valt projekt:\n\n{e}")


def delete_selected_project(app, pid: int, name_display: str):
    if not ask_yes_no(
        app,
        "Radera projekt",
        f"Är du säker på att du vill radera projektet:\n\n{name_display}\n\nDetta går inte att ångra.",
    ):
        return
    try:
        with db.open_conn(app.db_path) as conn:
            db.delete_project(conn, pid)
        if app._project_panel:
            app._project_panel.remove_row(pid)
        app.log_success(f"Raderade projekt: {name_display}")
    except Exception as e:
        app.log_error(f"Kunde inte radera projekt:\n\n{e}")
        show_error(app, "Radera projekt", f"Kunde inte radera projektet:\n\n{e}")


def close_project_panel(app):
    if app._project_panel:
        app._project_panel.hide()
        app._project_panel = None
    if app.current_project_id:
        app.show_work_area()
    else:
        app.show_start_panel()


def next_step_clicked(app):
    if not app.current_project_id:
        app.log_warn("Inget projekt är öppet.")
        return
    if not app.storage_root:
        app.log_warn("Ingen lagringsplats vald. Välj under Inställningar → Lagringsplatser.")
        return
    try:
        with db.open_conn(app.db_path) as conn:
            rad = conn.execute("SELECT value FROM app_setting WHERE key='last_project_number'").fetchone()
            senaste_nummer = int(rad[0]) if rad and rad[0] else 0
            projekt_rad = conn.execute(
                "SELECT project_number, name FROM project WHERE id=?",
                (app.current_project_id,),
            ).fetchone()
            befintligt_nummer = projekt_rad[0] if projekt_rad and projekt_rad[0] else None
            projektnamn = projekt_rad[1] if projekt_rad else "Projekt"
            if befintligt_nummer:
                projekt_nummer = befintligt_nummer.zfill(8)
            else:
                nytt_nummer = senaste_nummer + 1
                projekt_nummer = str(nytt_nummer).zfill(8)
                conn.execute(
                    "UPDATE project SET project_number=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (projekt_nummer, app.current_project_id),
                )
                conn.execute(
                    "INSERT INTO app_setting(key, value) VALUES('last_project_number', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (projekt_nummer,),
                )
                conn.commit()
                app.log_success(f"Nytt projektnummer genererat: {projekt_nummer}")
            app.proj_no_var.set(projekt_nummer)
    except Exception as e:
        app.log_error(f"Fel vid hantering av projektnummer: {e}")
        return
    try:
        projektmapp_namn = f"{projekt_nummer} - {projektnamn}"
        projektmapp_sokvag = os.path.join(app.storage_root, "Projekt", projektmapp_namn)
        os.makedirs(projektmapp_sokvag, exist_ok=True)
        app.log_success(f"Projektmapp klar: {projektmapp_sokvag}")
    except Exception as e:
        app.log_error(f"Kunde inte skapa projektmapp: {e}")


def reflect_agreement_from_customer(app, customer_id: int):
    har_avtal = False
    try:
        with db.open_conn(app.db_path) as conn:
            rad = conn.execute(
                "SELECT has_agreement FROM customer WHERE id=?",
                (int(customer_id),),
            ).fetchone()
            if rad:
                har_avtal = bool(rad[0])
    except Exception:
        har_avtal = False
    try:
        app.avtalskund_var.set(True if har_avtal else False)
    except Exception:
        pass


def get_customer_disciplines(app, customer_id):
    if customer_id is None:
        return list(app.DISCIPLINE_OPTIONS)
    try:
        with db.open_conn(app.db_path) as conn:
            rader = conn.execute(
                "SELECT DISTINCT discipline FROM customer_discipline WHERE customer_id=? ORDER BY discipline COLLATE NOCASE",
                (int(customer_id),),
            ).fetchall()
            valbara_disciplines = [str(rad[0]) for rad in rader if rad and rad[0]]
    except Exception:
        valbara_disciplines = []
    return valbara_disciplines or list(app.DISCIPLINE_OPTIONS)


def new_project(app):
    guide_data = create_project_wizard(app)
    if not guide_data:
        return
    projektnamn = guide_data["name"]
    kund = guide_data["customer"] or {"id": None, "name": None, "address": None, "is_fictive": True}
    disciplin = (guide_data.get("discipline") or app.DISCIPLINE_OPTIONS[0]).strip()
    kort_beskrivning = guide_data.get("description")
    try:
        with db.open_conn(app.db_path) as conn:
            prislista_namn = db.get_active_price_list(conn)
    except Exception:
        prislista_namn = app.default_price_list
    try:
        with db.open_conn(app.db_path) as conn:
            db.migrate(conn)
            pid = db.create_project(conn, projektnamn, prislista_namn)
            app._ensure_project_info_columns()
            conn.execute(
                "UPDATE project SET customer_name=?, customer_address=?, discipline=?, short_description=?, status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (kund.get("name"), kund.get("address"), disciplin, kort_beskrivning, 1, pid),
            )
            conn.commit()
        app.current_project_id = pid
        app.current_project_name = projektnamn
        app.current_customer_is_fictive = bool(kund.get("is_fictive", False))
        app.default_price_list = prislista_namn
        app.proj_name_var.set(projektnamn)
        app.proj_no_var.set("—")
        app.cust_name_var.set(kund.get("name") or "—")
        app.cust_addr_var.set(kund.get("address") or "—")
        app.project_status_var.set(app.PROJECT_STATUS[1])
        try:
            app.discipline_var.set(disciplin)
        except Exception:
            pass
        if kund.get("id") is not None:
            try:
                app.reflect_agreement_from_customer(int(kund["id"]))
            except Exception:
                pass
        else:
            try:
                app.avtalskund_var.set(False)
            except Exception:
                pass
        app._load_catalog_from_source()
        app.order.rows.clear()
        app.billable_row_counter = 0
        app.refresh_article_list()
        app.refresh_tree()
        _refresh_step_buttons_if_possible(app)
        app._update_title()
        app.log_success(f"Skapade nytt projekt: {projektnamn} (prislista: {prislista_namn}, disciplin: {disciplin})")
        if kort_beskrivning:
            app.log_info(f"Beskrivning: {kort_beskrivning}")
    except Exception as e:
        app.log_error(f"Kunde inte skapa projekt:\n\n{e}")
        show_error(app, "Projekt", f"Kunde inte skapa projekt:\n\n{e}")


def save_project(app):
    if not app.current_project_id:
        app.log_warn("Inget projekt är öppet.")
        return
    try:
        with db.open_conn(app.db_path) as conn:
            db.save_project_state(conn, app.current_project_id, app.order.rows)
        app.log_success("Projektet har sparats.")
    except Exception as e:
        app.log_error(f"Kunde inte spara projekt:\n\n{e}")
        show_error(app, "Projekt", f"Kunde inte spara projekt:\n\n{e}")


def save_project_as(app):
    projektnamn = prompt_string(app, "Spara som", "Nytt projektnamn:")
    if not projektnamn:
        return
    try:
        with db.open_conn(app.db_path) as conn:
            nytt_pid = db.create_project(conn, projektnamn, app.default_price_list)
            db.save_project_state(conn, nytt_pid, app.order.rows)
            db.set_project_status(conn, nytt_pid, app._status_label_to_id(app.project_status_var.get()))
        app.current_project_id = nytt_pid
        app.current_project_name = projektnamn
        app.proj_name_var.set(projektnamn)
        app._update_title()
        app.log_success(f"Sparade som nytt projekt: {projektnamn}")
    except Exception as e:
        app.log_error(f"Kunde inte spara som:\n\n{e}")
        show_error(app, "Projekt", f"Kunde inte spara som:\n\n{e}")


def update_title(app):
    titel = "TP-lista 2.0"
    if app.current_project_name:
        titel += f" – {app.current_project_name}"
    try:
        app.title(titel)
    except Exception:
        pass


def load_project_info_from_db(app):
    if not app.current_project_id:
        app.current_customer_is_fictive = False
        app.proj_name_var.set(app.current_project_name or "—")
        app.proj_no_var.set("—")
        app.cust_name_var.set("—")
        app.cust_addr_var.set("—")
        app.project_status_var.set(app.PROJECT_STATUS[1])
        _refresh_step_buttons_if_possible(app)
        return
    try:
        with db.open_conn(app.db_path) as conn:
            rad = conn.execute(
                "SELECT name, project_number, customer_name, customer_address, discipline, short_description, status FROM project WHERE id=?",
                (app.current_project_id,),
            ).fetchone()
        if rad:
            app.current_project_name = rad[0] or app.current_project_name
            app.proj_name_var.set(app.current_project_name or "—")
            app.proj_no_var.set(rad[1] or "—")
            app.cust_name_var.set(rad[2] or "—")
            app.cust_addr_var.set(rad[3] or "—")
            app.current_customer_is_fictive = _looks_like_fictive_customer_name(rad[2])
            app.project_status_var.set(app._status_id_to_label(rad[6] if len(rad) > 6 else 1))
            try:
                if rad[4]:
                    app.discipline_var.set(rad[4])
            except Exception:
                pass
            _refresh_step_buttons_if_possible(app)
            if rad[5]:
                app.log_info(f"Beskrivning: {rad[5]}")
        else:
            app.current_customer_is_fictive = False
            app.proj_name_var.set(app.current_project_name or "—")
            app.proj_no_var.set("—")
            app.cust_name_var.set("—")
            app.cust_addr_var.set("—")
            app.project_status_var.set(app.PROJECT_STATUS[1])
            _refresh_step_buttons_if_possible(app)
    except Exception as e:
        app.log_warn(f"Kunde inte läsa projektinfo: {e}")


def edit_project_info(app):
    open_project_info_dialog(app)


def open_customer_manager(app):
    try:
        if getattr(app, "_customer_win", None) and app._customer_win.winfo_exists():
            app._customer_win.deiconify()
            app._customer_win.lift()
            app._customer_win.focus_set()
            return
    except Exception:
        pass
    app._customer_win = CustomerManagerWindow(app)
