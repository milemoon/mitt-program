# -*- coding: utf-8 -*-
import math
import tkinter as tk
import ttkbootstrap as ttk
from ..utils import format_currency, format_percent, format_qty
from .. import db

def _as_discount_fraction(v: float) -> float:
    try:
        x = float(v or 0.0)
    except Exception:
        return 0.0
    if x <= 0:
        return 0.0
    # 0.05 betyder 5%, 5 betyder 5%
    if 0 < x < 1:
        return x
    if 1 <= x <= 100:
        return x / 100.0
    return 0.0

def _apply_staffling(unit_price: float, qty: float, staff4: float, staff10: float) -> float:
    d10 = _as_discount_fraction(staff10)
    d4 = _as_discount_fraction(staff4)
    disc = d10 if qty >= 10 and d10 > 0 else (d4 if qty >= 4 and d4 > 0 else 0.0)
    if disc <= 0:
        return unit_price
    return max(0.0, float(unit_price) * (1.0 - disc))

def current_totals(app):
    R = 0.0
    C = 0.0
    for row in app.order.rows.values():
        is_bill = bool(row.get("IsBillableRow", False))
        unit = (row.get("Unit") or "").lower() if is_bill else ""
        qty = float(row.get("Antal", 0.0))
        if is_bill:
            if unit in ("h", "st"):
                listpris = float(row.get("Listpris", 0.0))
                avtalspris = float(row.get("AvtalsPris", row.get("Avtalspris", 0.0)))
                kostpris = float(row.get("Kostpris", 0.0))
                sell_unit = avtalspris if (app.avtalskund_var.get() and avtalspris > 0.0) else listpris
                name = (row.get("Benämning") or "").strip().lower()
                if unit == "h" and name in app.WHOLE_HOUR_NAMES:
                    qty = float(int(qty))
                    row["Antal"] = qty
                row["SellUnitCache"] = sell_unit
                line_sum = sell_unit * qty + float(row.get("SetupPrice", 0.0))
                line_cost = kostpris * qty
            else:
                sell_amount = float(row.get("SellUnitCache", 0.0))
                line_sum = sell_amount * qty
                line_cost = 0.0
        else:
            listpris = float(row.get("Listpris", 0.0))
            avtalspris = float(row.get("AvtalsPris", row.get("Avtalspris", 0.0)))
            kostpris = float(row.get("Kostpris", 0.0))
            sell_unit = avtalspris if (app.avtalskund_var.get() and avtalspris > 0.0) else listpris
            sell_unit = _apply_staffling(
                sell_unit,
                qty,
                float(row.get("Staffling 4st", 0.0) or 0.0),
                float(row.get("Staffling 10st", 0.0) or 0.0),
            )
            line_sum = sell_unit * qty
            line_cost = kostpris * qty
        R += line_sum
        C += line_cost
    return R, C

def refresh_tree(app):
    for iid in app.tree.get_children():
        app.tree.delete(iid)
    items_total = 0.0
    items_cost_total = 0.0
    row_index = 0
    colors = getattr(app.style, "colors", None)
    odd_bg = colors.light if colors else None
    even_bg = colors.bg if colors else None
    for row_id, row in app.order.rows.items():
        is_bill = bool(row.get("IsBillableRow", False))
        unit = (row.get("Unit") or "").lower() if is_bill else ""
        qty = float(row.get("Antal", 0.0))
        if is_bill:
            if unit in ("h", "st"):
                listpris = float(row.get("Listpris", 0.0))
                avtalspris = float(row.get("AvtalsPris", row.get("Avtalspris", 0.0)))
                kostpris = float(row.get("Kostpris", 0.0))
                sell_unit = avtalspris if (app.avtalskund_var.get() and avtalspris > 0.0) else listpris
                name = (row.get("Benämning") or "").strip().lower()
                if unit == "h" and name in app.WHOLE_HOUR_NAMES:
                    qty = float(int(qty))
                    row["Antal"] = qty
                row["SellUnitCache"] = sell_unit
                line_sum = sell_unit * qty + float(row.get("SetupPrice", 0.0))
                line_cost = kostpris * qty
                price_display = format_currency(sell_unit)
            else:
                sell_amount = float(row.get("SellUnitCache", 0.0))
                line_sum = sell_amount * qty
                line_cost = 0.0
                price_display = format_currency(sell_amount)
        else:
            listpris = float(row.get("Listpris", 0.0))
            avtalspris = float(row.get("AvtalsPris", row.get("Avtalspris", 0.0)))
            kostpris = float(row.get("Kostpris", 0.0))
            sell_unit = avtalspris if (app.avtalskund_var.get() and avtalspris > 0.0) else listpris
            sell_unit = _apply_staffling(
                sell_unit,
                qty,
                float(row.get("Staffling 4st", 0.0) or 0.0),
                float(row.get("Staffling 10st", 0.0) or 0.0),
            )
            line_sum = sell_unit * qty
            line_cost = kostpris * qty
            price_display = format_currency(sell_unit)
        items_total += line_sum
        items_cost_total += line_cost
        art_disp = "" if is_bill else row.get("Artikelnummer", "")
        tag = "oddrow" if (row_index % 2) else "evenrow"
        app.tree.insert(
            "",
            tk.END,
            iid=row_id,
            values=(
                art_disp,
                row.get("Benämning", ""),
                "−",
                format_qty(qty),
                "＋",
                price_display,
                format_currency(line_sum),
                "✖",
            ),
            tags=(tag,),
        )
        row_index += 1
    try:
        if odd_bg:
            app.tree.tag_configure("oddrow", background=odd_bg)
        if even_bg:
            app.tree.tag_configure("evenrow", background=even_bg)
    except Exception:
        pass
    prev_sell, prev_cost, setup, unit = app._billable_preview_prices()
    amount = app._parse_amount()
    if app.selected_billable:
        name = app.selected_billable.get("Benämning", "")
        if unit in ("h", "st"):
            preview_sum = prev_sell * amount + setup
            enhet_text = "h" if unit == "h" else "st"
            app.hours_sum_var.set(
                f"Debiterbart ({name}): {format_qty(amount)} {enhet_text} × {format_currency(prev_sell)}"
                + (f" + uppstart {format_currency(setup)}" if setup else "")
                + f" = {format_currency(preview_sum)}"
            )
        else:
            markup = float(app.selected_billable.get("Pålägg i procent", 0.0))
            if 0 < markup < 1:
                markup *= 100.0
            app.hours_sum_var.set(
                f"Debiterbart ({name}): {format_currency(amount)} + {markup:0.0f}% = {format_currency(prev_sell)}"
            )
    else:
        app.hours_sum_var.set("Debiterbart: 0.00 kr")
    total_revenue = items_total
    total_cost = items_cost_total
    tg = (total_revenue - total_cost) / total_revenue * 100.0 if total_revenue > 0 else 0.0
    if tg >= 50.0:
        emoji, color = " 👍", "#1F7A1F"
    else:
        emoji, color = ((" 👎" if tg > 0 else ""), ("#CC0000" if tg > 0 else ""))
    app.tg_var.set(f"Förväntad TG: {format_percent(tg)}{emoji}")
    try:
        app.tg_lbl.configure(foreground=color)
    except Exception:
        pass
    bonus = 0
    if total_revenue < 1500 or tg < 50:
        bonus = 0
    elif 1500 <= total_revenue <= 6999 and tg >= 50:
        bonus = 400
    elif total_revenue >= 7000 and tg >= 50:
        bonus = 800
    app.bonus_var.set(f"Bonus: {format_currency(bonus)}")
    total_with_bonus = total_revenue + bonus
    app.total_var.set(f"Totalsumma: {format_currency(total_with_bonus)}")
    hour_cost = app._get_hour_cost_for_free()
    allowed_extra = int(math.floor(max(0.0, (0.5 * total_revenue - total_cost) / hour_cost))) if (total_revenue > 0 and hour_cost > 0 and tg >= 50.0) else 0
    app._update_free_hours_ui(allowed_extra)

def db_upsert_line(app, row_id: str):
    if not app.current_project_id:
        return
    row = app.order.rows.get(row_id)
    if not row:
        return
    name = row.get("Benämning") or row.get("BenÃ¤mning", "")
    is_bill = 1 if row.get("IsBillableRow", False) else 0
    is_free = 1 if row.get("IsFreeHoursRow", False) else 0
    artnr = row.get("Artikelnummer") or None
    unit = (row.get("Unit") or "").lower() if is_bill else None
    lp = float(row.get("Listpris", 0.0) or 0.0)
    ap = float(row.get("Avtalspris", 0.0) or 0.0)
    kp = float(row.get("Kostpris", 0.0) or 0.0)
    qty = float(row.get("Antal", 0.0) or 0.0)
    setup = float(row.get("SetupPrice", 0.0) or 0.0)
    markup = float(row.get("MarkupPercent", 0.0) or 0.0)
    base_amount = float(row.get("BaseAmount", 0.0) or 0.0)
    try:
        with db.open_conn(app.db_path) as conn:
            db.upsert_project_line(conn, app.current_project_id, row_id, is_bill, is_free, artnr, name, unit, lp, ap, kp, qty, setup, markup, base_amount)
    except Exception as e:
        app.log_error(f"Persist upsert misslyckades:\n\n{e}")

def db_delete_line(app, row_id: str):
    if not app.current_project_id:
        return
    try:
        with db.open_conn(app.db_path) as conn:
            conn.execute("DELETE FROM project_line WHERE project_id=? AND row_key=?", (app.current_project_id, row_id))
            conn.execute("UPDATE project SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (app.current_project_id,))
            conn.commit()
    except Exception as e:
        app.log_error(f"Persist delete misslyckades:\n\n{e}")

def db_save_full_snapshot(app):
    if not app.current_project_id:
        return
    try:
        with db.open_conn(app.db_path) as conn:
            db.save_project_state(conn, app.current_project_id, app.order.rows)
    except Exception as e:
        app.log_error(f"Persist snapshot misslyckades:\n\n{e}")

def on_tree_click(app, event):
    region = app.tree.identify("region", event.x, event.y)
    if region != "cell":
        return
    row_id = app.tree.identify_row(event.y)
    col_id = app.tree.identify_column(event.x)
    if not row_id:
        return
    app._cancel_inline_editor()
    if col_id == "#8":
        app.order.delete(row_id)
        app.refresh_tree()
        app._db_delete_line(row_id)
        return
    if row_id in app.order.rows:
        if col_id == "#3":
            app.order.increment(row_id, step=-1.0)
        elif col_id == "#5":
            app.order.increment(row_id, step=+1.0)
        else:
            return
        app.refresh_tree()
        app._db_upsert_line(row_id)

def on_tree_right_click(app, event):
    row_id = app.tree.identify_row(event.y)
    if not row_id:
        return
    try:
        app.tree.selection_set(row_id)
    except Exception:
        pass
    app._cancel_inline_editor()
    if row_id in app.order.rows:
        app.order.increment(row_id, step=-1.0)
        app.refresh_tree()
        app._db_upsert_line(row_id)

def on_tree_double_click(app, event):
    region = app.tree.identify("region", event.x, event.y)
    if region != "cell":
        return
    row_id = app.tree.identify_row(event.y)
    col_id = app.tree.identify_column(event.x)
    if not row_id or col_id != "#4":
        return
    app._start_edit_quantity(row_id)

def start_edit_quantity(app, row_id: str):
    bbox = app.tree.bbox(row_id, column="#4")
    if not bbox:
        return
    x, y, w, h = bbox
    app._cancel_inline_editor()
    app.edit_target = (row_id, "#3")
    app.edit_entry = ttk.Entry(app.tree, justify="center")
    current_qty = app.tree.set(row_id, "Antal")
    app.edit_entry.insert(0, str(current_qty))
    app.edit_entry.place(x=x, y=y, width=w, height=h)
    app.edit_entry.focus_set()
    app.edit_entry.select_range(0, tk.END)
    app.edit_entry.bind("<Return>", app._commit_edit)
    app.edit_entry.bind("<Escape>", app._cancel_edit)
    app.edit_entry.bind("<FocusOut>", app._commit_edit)

def cancel_edit(app, event=None):
    app._cancel_inline_editor()

def commit_edit(app, event=None):
    if not app.edit_entry or not app.edit_target:
        return
    row_id, _ = app.edit_target
    val = app.edit_entry.get().strip().replace(",", ".")
    is_bill = bool(app.order.rows.get(row_id, {}).get("IsBillableRow", False))
    force_int = False
    if is_bill:
        nm = (app.order.rows.get(row_id, {}).get("Benämning") or "").strip().lower()
        unit = (app.order.rows.get(row_id, {}).get("Unit") or "").strip().lower()
        if unit == "h" and nm in app.WHOLE_HOUR_NAMES:
            force_int = True
    try:
        if is_bill:
            qty = float(val)
            if qty < 0:
                raise ValueError
            if force_int:
                qty = float(int(math.floor(qty + 1e-9)))
        else:
            qty = int(float(val))
            if qty < 0:
                raise ValueError
    except Exception:
        app.log_warn("Ange ett giltigt antal.")
        app.edit_entry.focus_set()
        return
    if qty == 0:
        app.order.delete(row_id)
        app._db_delete_line(row_id)
    else:
        app.order.set_quantity(row_id, float(qty))
        app._db_upsert_line(row_id)
    app._cancel_inline_editor()
    app.refresh_tree()

def cancel_inline_editor(app, event=None):
    if app.edit_entry:
        try:
            app.edit_entry.destroy()
        except Exception:
            pass
    app.edit_entry = None
    app.edit_target = None

def get_selected_row(app):
    sel = app.tree.selection()
    return sel[0] if sel else None

def on_key_plus(app, event=None):
    row_id = app._get_selected_row()
    if not row_id or row_id not in app.order.rows:
        return
    app._cancel_inline_editor()
    app.order.increment(row_id, step=1.0)
    app.refresh_tree()
    app._db_upsert_line(row_id)

def on_key_minus(app, event=None):
    row_id = app._get_selected_row()
    if not row_id or row_id not in app.order.rows:
        return
    app._cancel_inline_editor()
    app.order.increment(row_id, step=-1.0)
    app.refresh_tree()
    app._db_upsert_line(row_id)

def on_key_delete(app, event=None):
    row_id = app._get_selected_row()
    if not row_id:
        return
    app._cancel_inline_editor()
    app.order.delete(row_id)
    app.refresh_tree()
    app._db_delete_line(row_id)

def on_key_enter(app, event=None):
    row_id = app._get_selected_row()
    if not row_id:
        return
    app._start_edit_quantity(row_id)
