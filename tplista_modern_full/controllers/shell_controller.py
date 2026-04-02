# -*- coding: utf-8 -*-
"""Shell/controller för huvudfönstrets övergripande UI-flöde."""
import os
import re
import tkinter as tk
from datetime import datetime

import ttkbootstrap as ttk

from .. import db
from ..dialogs import show_error
from ..logger import LogPanel
from ..services.storage_service import choose_and_set_storage_root
from ..ui.left_pane import LeftPane
from ..ui.menu import build_menubar
from ..ui.right_pane import RightPane
from ..ui.start_panel import StartPanel
from ..ui.user_dialogs import open_user_form_dialog

STATUS_STEPS = ["Kalkyl", "Offert", "Pågående", "Avslutad"]
OFFER_STATUS_LABEL = "Offert"


def _get_canvas_bg(widget):
    try:
        style = ttk.Style()
        value = style.lookup("TFrame", "background")
        if value:
            return value
    except Exception:
        pass
    try:
        return widget.master.cget("bg")
    except Exception:
        pass
    try:
        return widget.winfo_toplevel().cget("bg")
    except Exception:
        pass
    return "#F8F9FA"


def _draw_status_indicator(app):
    canvas = getattr(app, "status_canvas", None)
    if canvas is None:
        return
    try:
        canvas.delete("all")
    except Exception:
        return
    current = (app.project_status_var.get() or "").strip()
    idx = STATUS_STEPS.index(current) if current in STATUS_STEPS else 0
    line_y = 30
    radius = 6
    start_x = 20
    step_dist = 60
    centers = [start_x + i * step_dist for i in range(len(STATUS_STEPS))]
    canvas.create_text(centers[idx], 10, text=STATUS_STEPS[idx], font=("Segoe UI", 9), fill="#374151")
    for i in range(len(centers) - 1):
        canvas.create_line(centers[i] + radius + 3, line_y, centers[i + 1] - radius - 3, line_y, fill="#AEB8C2", width=2)
    for i, x in enumerate(centers):
        is_active = i == idx
        canvas.create_oval(
            x - radius, line_y - radius, x + radius, line_y + radius,
            outline=("#2563EB" if is_active else "#8A96A3"), width=2,
            fill=("#3B82F6" if is_active else "#FFFFFF"),
        )


def _get_status_index(app):
    current = (app.project_status_var.get() or "").strip()
    return STATUS_STEPS.index(current) if current in STATUS_STEPS else 0


def _is_fictive_customer_selected(app):
    try:
        if bool(getattr(app, "current_customer_is_fictive", False)):
            return True
    except Exception:
        pass
    try:
        name = str(app.cust_name_var.get() or "").strip().lower()
    except Exception:
        name = ""
    return (not name) or (name == "—") or ("fiktiv" in name)


def _should_disable_next_step(app):
    idx = _get_status_index(app)
    if idx >= len(STATUS_STEPS) - 1:
        return True
    return idx == 0 and _is_fictive_customer_selected(app)


def _update_step_buttons(app):
    idx = _get_status_index(app)
    try:
        if hasattr(app.right_pane, "back_btn"):
            app.right_pane.back_btn.state(["disabled"] if idx <= 0 else ["!disabled"])
        if hasattr(app.right_pane, "next_step_btn"):
            app.right_pane.next_step_btn.state(["disabled"] if _should_disable_next_step(app) else ["!disabled"])
    except Exception:
        pass


def _digits_only_to_int(value):
    text = str(value or "").strip()
    if not text:
        return None
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    try:
        return int(digits)
    except Exception:
        return None


def _format_project_number(number):
    return f"{int(number):08d}"


def _get_highest_project_number(conn):
    highest = 0
    try:
        rows = conn.execute("SELECT project_number FROM project").fetchall()
    except Exception:
        rows = []
    for row in rows:
        number = _digits_only_to_int(row[0] if row else None)
        if number is not None and number > highest:
            highest = number
    return highest


def _get_current_project_number_from_db(app):
    if not getattr(app, "current_project_id", None):
        return None
    try:
        with db.open_conn(app.db_path) as conn:
            row = conn.execute("SELECT project_number FROM project WHERE id=?", (app.current_project_id,)).fetchone()
            return row[0] if row else None
    except Exception:
        return None


def _ensure_current_project_id(app):
    if getattr(app, "current_project_id", None):
        return True
    try:
        app._save_project()
    except Exception:
        pass
    return bool(getattr(app, "current_project_id", None))


def _get_project_base_dir(app):
    root = getattr(app, "storage_root", None)
    if not root:
        return None
    candidates = [
        os.path.join(root, "Projekt"),
        os.path.join(root, "projekt"),
        os.path.join(root, "Projects"),
        os.path.join(root, "projects"),
    ]
    for path in candidates:
        if os.path.isdir(path):
            return path
    try:
        os.makedirs(candidates[0], exist_ok=True)
        return candidates[0]
    except Exception:
        return root


def _sanitize_folder_part(value):
    text = str(value or "").strip()
    if not text:
        return "Projekt"
    for ch in '<>:"/\\|?*':
        text = text.replace(ch, '_')
    text = re.sub(r"\s+", " ", text).strip().rstrip('.')
    return text or "Projekt"


def _get_project_folder_name(app, project_number):
    number_int = _digits_only_to_int(project_number)
    number_part = _format_project_number(number_int or 0) if number_int is not None else str(project_number).strip()
    project_name = _sanitize_folder_part(app.proj_name_var.get() or getattr(app, "current_project_name", None) or "Projekt")
    return f"{number_part} - {project_name}"


def _ensure_project_number_folder(app, project_number):
    base_dir = _get_project_base_dir(app)
    if not base_dir or not project_number:
        return None
    folder = os.path.join(base_dir, _get_project_folder_name(app, project_number))
    os.makedirs(folder, exist_ok=True)
    return folder


def _write_project_number_to_db(app, project_number):
    if not getattr(app, "current_project_id", None):
        return False
    try:
        with db.open_conn(app.db_path) as conn:
            conn.execute("UPDATE project SET project_number=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (project_number, app.current_project_id))
            conn.commit()
        return True
    except Exception:
        return False


def _ensure_offer_number_when_needed(app):
    if getattr(app, "_offer_number_syncing", False):
        return
    if (app.project_status_var.get() or "").strip() != OFFER_STATUS_LABEL:
        return
    app._offer_number_syncing = True
    try:
        if not _ensure_current_project_id(app):
            return
        current_ui = (app.proj_no_var.get() or "").strip()
        current_db = (_get_current_project_number_from_db(app) or "").strip()
        existing = current_db or current_ui
        existing_int = _digits_only_to_int(existing)
        if existing_int and existing_int > 0:
            formatted = _format_project_number(existing_int)
            if formatted != current_db:
                _write_project_number_to_db(app, formatted)
            if formatted != current_ui:
                app.proj_no_var.set(formatted)
            _ensure_project_number_folder(app, formatted)
            return
        with db.open_conn(app.db_path) as conn:
            new_number = _format_project_number(_get_highest_project_number(conn) + 1)
            conn.execute("UPDATE project SET project_number=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_number, app.current_project_id))
            conn.commit()
        app.proj_no_var.set(new_number)
        _ensure_project_number_folder(app, new_number)
    except Exception as error:
        try:
            app.log_error(f"Kunde inte skapa offertnummer: {error}")
        except Exception:
            pass
    finally:
        app._offer_number_syncing = False


def _ensure_tp_list_storage_folder(app):
    if _is_fictive_customer_selected(app):
        if not getattr(app, "storage_root", None):
            return None
        target = os.path.join(app.storage_root, "TP-listor")
        os.makedirs(target, exist_ok=True)
        return target
    current_number = (_get_current_project_number_from_db(app) or app.proj_no_var.get() or "").strip()
    current_int = _digits_only_to_int(current_number)
    if current_int is not None and current_int > 0:
        return _ensure_project_number_folder(app, _format_project_number(current_int))
    base_dir = _get_project_base_dir(app)
    if not base_dir:
        return None
    target = os.path.join(base_dir, _sanitize_folder_part(app.proj_name_var.get() or getattr(app, "current_project_name", None) or "Projekt"))
    os.makedirs(target, exist_ok=True)
    return target


def _extract_metric_value(raw_text, fallback=""):
    text = str(raw_text or "").strip()
    if not text:
        return fallback
    return text.split(":", 1)[1].strip() if ":" in text else text


def _collect_tp_list_rows(app):
    rows = []
    try:
        for item_id in app.tree.get_children():
            values = list(app.tree.item(item_id, "values") or [])
            if not values:
                continue
            rows.append([
                str(values[0]).strip() if len(values) > 0 else "",
                str(values[1]).strip() if len(values) > 1 else "",
                str(values[3]).strip() if len(values) > 3 else "",
                str(values[5]).strip() if len(values) > 5 else "",
                str(values[6]).strip() if len(values) > 6 else "",
            ])
    except Exception:
        pass
    return rows


def _create_tp_list_pdf(app):
    if not getattr(app, "current_project_id", None):
        app.log_warn("Inget projekt är öppet.")
        return None
    if not getattr(app, "storage_root", None):
        app.log_warn("Ingen lagringsplats vald. Välj under Inställningar → Lagringsplatser.")
        return None
    try:
        app._save_project()
    except Exception:
        pass
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    except Exception as error:
        app.log_error(f"Kunde inte skapa PDF eftersom reportlab saknas eller inte kan laddas: {error}")
        show_error(app, "PDF", "Kunde inte skapa PDF eftersom paketet 'reportlab' saknas eller inte kan laddas. Installera reportlab och försök igen.")
        return None
    try:
        target_dir = _ensure_tp_list_storage_folder(app)
        if not target_dir:
            raise RuntimeError("Kunde inte fastställa målmapp för TP-listan.")
        project_name = _sanitize_folder_part(app.proj_name_var.get() or getattr(app, "current_project_name", None) or "Projekt")
        project_number = (app.proj_no_var.get() or "").strip()
        stamp = datetime.now().strftime("%Y-%m-%d %H.%M")
        filename = f"TP-lista - {project_name} - {stamp}.pdf" if not project_number or project_number == "—" else f"TP-lista - {project_number} - {project_name} - {stamp}.pdf"
        pdf_path = os.path.join(target_dir, _sanitize_folder_part(filename))

        styles = getSampleStyleSheet()
        story = [Paragraph("TP-lista", styles["Title"]), Spacer(1, 6 * mm)]
        info_lines = [
            ["Projekt", app.proj_name_var.get() or "—"],
            ["Nr", app.proj_no_var.get() or "—"],
            ["Kund", app.cust_name_var.get() or "—"],
            ["Adress", app.cust_addr_var.get() or "—"],
            ["Datum", datetime.now().strftime("%Y-%m-%d %H:%M")],
            ["Status", app.project_status_var.get() or "—"],
        ]
        info_table = Table(info_lines, colWidths=[35 * mm, 130 * mm])
        info_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#374151")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.extend([info_table, Spacer(1, 6 * mm)])

        rows = _collect_tp_list_rows(app)
        table_data = [["Artikelnummer", "Benämning", "Antal", "Pris", "Summa"]]
        table_data.extend(rows if rows else [["", "Inga rader i plocklistan.", "", "", ""]])
        rows_table = Table(table_data, colWidths=[28 * mm, 85 * mm, 18 * mm, 28 * mm, 28 * mm], repeatRows=1)
        rows_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
            ("ALIGN", (2, 1), (4, -1), "RIGHT"),
        ]))
        story.extend([rows_table, Spacer(1, 6 * mm)])

        summary_data = [
            ["Förväntad TG", _extract_metric_value(app.tg_var.get(), "0.00 %")],
            ["Bonus", _extract_metric_value(app.bonus_var.get(), "0 kr")],
            ["Totalsumma", _extract_metric_value(app.total_var.get(), "0.00 kr")],
        ]
        summary_table = Table(summary_data, colWidths=[45 * mm, 35 * mm])
        summary_table.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ]))
        story.append(summary_table)

        doc = SimpleDocTemplate(pdf_path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
        doc.build(story)
        app.last_tp_list_pdf_path = pdf_path
        app.log_success(f"TP-lista skapad: {pdf_path}")
        return pdf_path
    except Exception as error:
        app.log_error(f"Kunde inte skapa TP-lista som PDF: {error}")
        show_error(app, "TP-lista", "Kunde inte skapa TP-lista som PDF:\n\n" + str(error))
        return None


def _send_tp_list_via_outlook(app):
    pdf_path = getattr(app, "last_tp_list_pdf_path", None)
    if not pdf_path or not os.path.isfile(pdf_path):
        pdf_path = _create_tp_list_pdf(app)
    if not pdf_path or not os.path.isfile(pdf_path):
        app.log_warn("Kunde inte hitta någon TP-lista att bifoga.")
        return
    try:
        import win32com.client
    except Exception as error:
        app.log_error(f"Kunde inte öppna Outlook. win32com saknas eller kunde inte laddas: {error}")
        show_error(app, "Outlook", "Kunde inte öppna Outlook eftersom win32com saknas eller inte kan laddas. Installera pywin32 och försök igen.")
        return
    try:
        outlook = win32com.client.Dispatch("Outlook.Application")
        mail = outlook.CreateItem(0)
        mail.To = "apelfjord@gmail.com"
        mail.CC = "apelfjord@hotmail.com"
        mail.Subject = "TP-Lista"
        mail.Body = "Hej!\n\nJag skulle vilja registrera bifogad TP-Lista. Se bifogat.\n\nTack på förhand!\n\nMvh,\nEmil Apelfjord"
        mail.Attachments.Add(os.path.abspath(pdf_path))
        mail.Display()
        app.log_success("Outlook öppnades med förifyllt mail för TP-lista.")
    except Exception as error:
        app.log_error(f"Kunde inte skapa Outlook-mail för TP-lista: {error}")
        show_error(app, "Outlook", "Kunde inte skapa Outlook-mail för TP-lista:\n\n" + str(error))


def _set_status_index(app, index):
    index = max(0, min(len(STATUS_STEPS) - 1, index))
    new_status = STATUS_STEPS[index]
    old_status = (app.project_status_var.get() or "").strip()
    if new_status == old_status:
        _update_step_buttons(app)
        return
    if new_status == OFFER_STATUS_LABEL and old_status != OFFER_STATUS_LABEL:
        try:
            app._save_project()
        except Exception:
            pass
        if _is_fictive_customer_selected(app):
            try:
                app.log_warn("Fiktiv kund är vald. Projektet sparades, men du kan inte gå vidare till Offert förrän en riktig kund är vald.")
            except Exception:
                pass
            try:
                show_error(app, "Offert spärrad", "Fiktiv kund är vald. Projektet har sparats, men du kan inte gå vidare till Offert förrän en riktig kund är vald.")
            except Exception:
                pass
            _draw_status_indicator(app)
            _update_step_buttons(app)
            return
    app.project_status_var.set(new_status)
    try:
        app.on_project_status_changed(None)
    except Exception:
        pass
    _ensure_offer_number_when_needed(app)
    _draw_status_indicator(app)
    _update_step_buttons(app)


def _step_status(app, delta):
    new_index = _get_status_index(app) + delta
    if 0 <= new_index < len(STATUS_STEPS):
        _set_status_index(app, new_index)
    else:
        _update_step_buttons(app)


def _load_current_user_name(app):
    try:
        with db.open_conn(app.db_path) as conn:
            current_user = db.get_current_user(conn)
            return current_user[1] if current_user and current_user[1] else "—"
    except Exception:
        return "—"


def refresh_current_user_display(app):
    try:
        app.current_user_name_var.set(_load_current_user_name(app))
    except Exception:
        pass


def _has_article_selection(app):
    try:
        return bool(app.left_pane.article_list.curselection())
    except Exception:
        return False


def _has_valid_billable(app):
    try:
        if not app.selected_billable:
            return False
        name = (app.selected_billable.get("Benämning", "") or "").strip()
        if app._has_billable_row(name):
            return False
        return app._parse_amount() > 0
    except Exception:
        return False


def _smart_add(app):
    mode = getattr(app, "_add_source_mode", None)
    if mode == "article" and _has_article_selection(app):
        return app.add_selected_article()
    if mode == "billable" and _has_valid_billable(app):
        return app.on_add_billable_clicked()
    if _has_article_selection(app):
        return app.add_selected_article()
    if _has_valid_billable(app):
        return app.on_add_billable_clicked()
    app.log_warn("Välj en artikel i listan eller ett Debiterbart-val med antal.")


def _on_status_var_changed(app):
    _draw_status_indicator(app)
    _update_step_buttons(app)
    _ensure_offer_number_when_needed(app)


def init_shell(app):
    menyrad = build_menubar(app)
    app.config(menu=menyrad)
    container = ttk.Frame(app, padding=6)
    container.pack(fill=tk.BOTH, expand=True)
    container.columnconfigure(0, weight=1)
    container.rowconfigure(0, weight=1)
    arbetsyta = ttk.Frame(container)
    arbetsyta.grid(row=0, column=0, sticky="nsew")
    app.left_pane = LeftPane(
        arbetsyta,
        on_filter=app.refresh_article_list,
        on_double_add=app.add_selected_article,
        get_discipline=lambda: app.discipline_var.get(),
        set_discipline=lambda value: app.discipline_var.set(value),
        disciplines=app.DISCIPLINE_OPTIONS,
    )
    app.left_pane.frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
    app.discipline_var = app.left_pane.discipline_var
    app.current_user_name_var = tk.StringVar(value=_load_current_user_name(app))
    app._offer_number_syncing = False
    app._update_step_buttons_ui = lambda: _update_step_buttons(app)
    app.right_pane = RightPane(
        arbetsyta,
        user_name_var=app.current_user_name_var,
        proj_name_var=app.proj_name_var,
        proj_no_var=app.proj_no_var,
        cust_name_var=app.cust_name_var,
        cust_addr_var=app.cust_addr_var,
        project_status_var=app.project_status_var,
        project_status_values=list(app.PROJECT_STATUS.values()),
        on_status_changed=app.on_project_status_changed,
        on_tree_click=app.on_tree_click,
        on_tree_double=app.on_tree_double_click,
        on_tree_right=app.on_tree_right_click,
        on_key_plus=app.on_key_plus,
        on_key_minus=app.on_key_minus,
        on_key_del=app.on_key_delete,
        on_key_enter=app.on_key_enter,
    )
    app.right_pane.frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
    app.tree = app.right_pane.tree
    app.status_combo = app.right_pane.status_combo
    app.billable_combo = getattr(app.left_pane, 'billable_combo', None)
    app.billable_var = getattr(app.left_pane, 'billable_var', None)
    app.amount_label_var = getattr(app.left_pane, 'amount_label_var', None)
    app.hours_var = getattr(app.left_pane, 'hours_var', None)
    app.hours_entry = getattr(app.left_pane, 'hours_entry', None)
    app.add_billable_btn = getattr(app.left_pane, 'add_btn', None)
    app.avtalskund_var = app.right_pane.avtalskund_var
    app.hours_sum_var = app.right_pane.hours_sum_var
    app.tg_var = app.right_pane.tg_var
    app.tg_lbl = app.right_pane.tg_lbl
    app.total_var = app.right_pane.total_var
    app.bonus_var = app.right_pane.bonus_var
    app.free_frame = app.right_pane.free_frame
    app.free_hours_var = app.right_pane.free_hours_var
    app.free_add_btn = app.right_pane.free_add_btn
    status_host = getattr(app.right_pane, 'status_canvas_host', app.right_pane.status_center_host)
    app.status_canvas = tk.Canvas(status_host, width=220, height=40, highlightthickness=0, bd=0, bg=_get_canvas_bg(status_host))
    app.status_canvas.pack(anchor="center")
    _draw_status_indicator(app)
    try:
        app.project_status_var.trace_add("write", lambda *args: _on_status_var_changed(app))
    except Exception:
        pass
    log_host = app.right_pane.top_right_host
    app.log = LogPanel(log_host, width=48, height=5)
    app.log.pack(anchor="ne")
    app._add_source_mode = None
    if app.billable_combo is not None:
        app.billable_combo.bind("<<ComboboxSelected>>", lambda event: (setattr(app, "_add_source_mode", "billable"), app.on_billable_changed(event)))
        app.billable_combo.configure(postcommand=lambda: app._populate_billable_values())
    if app.hours_var is not None:
        app.hours_var.trace_add("write", lambda *args: (setattr(app, "_add_source_mode", "billable"), app._update_add_button_state(), app.refresh_tree()))
    app.left_pane.article_list.bind("<<ListboxSelect>>", lambda event: (setattr(app, "_add_source_mode", "article"), app._update_add_button_state()))
    if app.free_add_btn is not None:
        app.free_add_btn.configure(command=app.on_add_free_hours_clicked)
    if hasattr(app.right_pane, "create_tp_list_btn"):
        app.right_pane.create_tp_list_btn.configure(command=lambda: _create_tp_list_pdf(app))
    if hasattr(app.right_pane, "send_tp_list_btn"):
        app.right_pane.send_tp_list_btn.configure(command=lambda: _send_tp_list_via_outlook(app))
    try:
        app.right_pane.next_step_btn.configure(command=lambda: _step_status(app, +1))
    except Exception:
        pass
    try:
        app.right_pane.back_btn.configure(command=lambda: _step_status(app, -1))
    except Exception:
        pass
    if app.add_billable_btn is not None:
        app.add_billable_btn.configure(command=lambda: _smart_add(app))
    try:
        app._update_add_button_state()
    except Exception:
        pass
    _update_step_buttons(app)
    _ensure_offer_number_when_needed(app)


def cmd_new_project(app):
    app._new_project()
    if app.current_project_id:
        app.hide_start_panel()
        app.show_work_area()


def cmd_open_project(app):
    return app.show_project_list()


def cmd_save_project(app):
    return app._save_project()


def cmd_save_as(app):
    return app._save_project_as()


def cmd_project_info(app):
    return app._edit_project_info()


def cmd_show_start(app):
    app.hide_work_area()
    app.show_start_panel()


def cmd_open_user(app):
    open_user_form_dialog(app, require_complete=False)
    refresh_current_user_display(app)


def cmd_storage_locations(app):
    app.storage_root = choose_and_set_storage_root(app)


def cmd_open_customer_manager(app):
    return app._open_customer_manager()


def cmd_switch_theme(app, name):
    try:
        app.style.theme_use(name)
        try:
            app.status_canvas.configure(bg=_get_canvas_bg(app.status_canvas))
        except Exception:
            pass
        _draw_status_indicator(app)
        app.log_info(f"Bytte tema till: {name}")
    except Exception as error:
        app.log_error(f"Kunde inte byta tema: {error}")
        show_error(app, "Tema", f"Kunde inte byta tema till '{name}':\n{error}")


def show_start_panel(app):
    app.hide_work_area()
    if not app._start_panel:
        app._start_panel = StartPanel(app)
    app._start_panel.show()


def hide_start_panel(app):
    if app._start_panel:
        app._start_panel.hide()


def hide_work_area(app):
    try:
        app.left_pane.frame.pack_forget()
        app.right_pane.frame.pack_forget()
    except Exception:
        pass


def show_work_area(app):
    try:
        app.left_pane.frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False)
        app.right_pane.frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
    except Exception:
        pass
