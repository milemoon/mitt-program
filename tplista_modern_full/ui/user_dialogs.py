# -*- coding: utf-8 -*-
import tkinter as tk
import ttkbootstrap as ttk

from .. import db
from ..dialogs import show_error, ask_yes_no
from ..dialogs import create_overlay


# --- Mina uppgifter ---
def open_user_form_dialog(app, require_complete: bool = False):
    try:
        with db.open_conn(app.db_path) as conn:
            current = db.get_current_user(conn)
            settings_rows = conn.execute(
                "SELECT key, value FROM app_setting WHERE key IN (?, ?)",
                (
                    'current_windows_domain_user',
                    'current_windows_sid',
                ),
            ).fetchall()
            ident = {k: (v or "") for k, v in settings_rows}
    except Exception:
        current = None
        ident = {}

    if current and not require_complete:
        init_name, init_email, init_phone, init_role, init_org = current[1], current[2], current[3], current[4], current[5]
    else:
        init_name = current[1] if current else ""
        init_email = current[2] if current else ""
        init_phone = current[3] if current else ""
        init_role = (current[4] if current and current[4] else 'user') if current else 'user'
        init_org = current[5] if current else ""

    overlay = create_overlay(app) if require_complete else None
    win = ttk.Toplevel(app)
    win.title("Mina uppgifter")
    win.geometry("700x460")
    win.transient(app)
    win.grab_set()

    outer = ttk.Frame(win, padding=16)
    outer.pack(fill=tk.BOTH, expand=True)
    outer.columnconfigure(0, weight=1)

    frm = ttk.Frame(outer)
    frm.grid(row=0, column=0, sticky="nsew")
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text="Namn *").grid(row=0, column=0, sticky="w", pady=(0, 6))
    name_var = tk.StringVar(value=init_name)
    ttk.Entry(frm, textvariable=name_var, width=42).grid(row=0, column=1, sticky="ew", pady=(0, 6))

    ttk.Label(frm, text="E-post").grid(row=1, column=0, sticky="w", pady=(0, 6))
    email_var = tk.StringVar(value=init_email)
    ttk.Entry(frm, textvariable=email_var, width=42).grid(row=1, column=1, sticky="ew", pady=(0, 6))

    ttk.Label(frm, text="Telefon").grid(row=2, column=0, sticky="w", pady=(0, 6))
    phone_var = tk.StringVar(value=init_phone)
    ttk.Entry(frm, textvariable=phone_var, width=42).grid(row=2, column=1, sticky="ew", pady=(0, 6))

    ttk.Label(frm, text="Roll").grid(row=3, column=0, sticky="w", pady=(0, 6))
    role_var = tk.StringVar(value=init_role)
    ttk.Combobox(
        frm,
        textvariable=role_var,
        state="readonly",
        values=["user", "sales", "tech", "admin"],
        width=39,
    ).grid(row=3, column=1, sticky="w", pady=(0, 6))

    ttk.Label(frm, text="Org. enhet").grid(row=4, column=0, sticky="w", pady=(0, 6))
    org_var = tk.StringVar(value=init_org)
    ttk.Entry(frm, textvariable=org_var, width=42).grid(row=4, column=1, sticky="ew", pady=(0, 6))

    current_row = 5
    domain_user = (ident.get('current_windows_domain_user') or '').strip()
    sid = (ident.get('current_windows_sid') or '').strip()

    ttk.Label(frm, text="Användare").grid(row=current_row, column=0, sticky="w", pady=(0, 6))
    user_box = ttk.Entry(frm, width=42)
    user_box.grid(row=current_row, column=1, sticky="ew", pady=(0, 6))
    user_box.insert(0, domain_user)
    user_box.configure(state="readonly")
    current_row += 1

    ttk.Label(frm, text="SID").grid(row=current_row, column=0, sticky="w", pady=(0, 6))
    sid_box = ttk.Entry(frm, width=42)
    sid_box.grid(row=current_row, column=1, sticky="ew", pady=(0, 6))
    sid_box.insert(0, sid)
    sid_box.configure(state="readonly")
    current_row += 1

    ttk.Label(frm, text="Uppgifterna sparas lokalt i databasen.", bootstyle="secondary").grid(
        row=current_row, column=0, columnspan=2, sticky="w", pady=(10, 8)
    )

    btns = ttk.Frame(outer)
    btns.grid(row=1, column=0, sticky="e", pady=(14, 0))

    def do_save():
        full_name = (name_var.get() or "").strip()
        email = (email_var.get() or "").strip() or None
        phone = (phone_var.get() or "").strip() or None
        role = (role_var.get() or "").strip() or "user"
        org_unit = (org_var.get() or "").strip() or None
        if not full_name:
            app.log_warn("Ange åtminstone Namn.")
            return
        try:
            with db.open_conn(app.db_path) as conn:
                uid = db.upsert_user(conn, full_name, email=email, phone=phone, role=role, org_unit=org_unit)
                db.set_current_user(conn, uid)
            try:
                if hasattr(app, "current_user_name_var"):
                    app.current_user_name_var.set(full_name)
            except Exception:
                pass
            app.log_success("Uppgifterna har sparats.")
            try:
                win.grab_release()
            except Exception:
                pass
            win.destroy()
            if overlay:
                try:
                    overlay.destroy()
                except Exception:
                    pass
        except Exception as e:
            show_error(app, "Mina uppgifter", f"Kunde inte spara uppgifterna:\n\n{e}")
            app.log_error(f"Kunde inte spara uppgifterna: {e}")

    def do_cancel():
        if require_complete:
            if ask_yes_no(
                app,
                "Avsluta",
                "Du måste ange dina uppgifter för att kunna använda programmet. Vill du avsluta?",
                yes_text="Avsluta",
                no_text="Tillbaka",
            ):
                try:
                    app.destroy()
                except Exception:
                    pass
                return
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()
        if overlay:
            try:
                overlay.destroy()
            except Exception:
                pass

    ttk.Button(btns, text="Spara", bootstyle="primary", command=do_save).pack(side=tk.RIGHT)
    ttk.Button(btns, text=("Avsluta" if require_complete else "Avbryt"), command=do_cancel).pack(side=tk.RIGHT, padx=(0, 8))

    def on_close():
        do_cancel()

    win.protocol("WM_DELETE_WINDOW", on_close)
    try:
        name_entry = frm.grid_slaves(row=0, column=1)[0]
        name_entry.focus_set()
    except Exception:
        pass
    app.wait_window(win)


# --- Projektinformation ---
def open_project_info_dialog(app):
    if not app.current_project_id:
        app.log_warn("Öppna ett projekt först.")
        return

    name_var = tk.StringVar(value=app.proj_name_var.get())
    no_var = tk.StringVar(value=app.proj_no_var.get() if app.proj_no_var.get() != "—" else "")
    cust_var = tk.StringVar(value=app.cust_name_var.get() if app.cust_name_var.get() != "—" else "")
    addr_var = tk.StringVar(value=app.cust_addr_var.get() if app.cust_addr_var.get() != "—" else "")
    disc_var = tk.StringVar(value=app.discipline_var.get())
    desc_var = tk.StringVar(value="")

    win = ttk.Toplevel(app)
    win.title("Projektinformation")
    win.geometry("560x320")
    win.transient(app)
    win.grab_set()

    frm = ttk.Frame(win, padding=16)
    frm.pack(fill=tk.BOTH, expand=True)

    ttk.Label(frm, text="Projektnamn").grid(row=0, column=0, sticky="w", pady=(0, 6))
    ttk.Entry(frm, textvariable=name_var, width=46).grid(row=0, column=1, sticky="w", pady=(0, 6))
    ttk.Label(frm, text="Projektnummer").grid(row=1, column=0, sticky="w", pady=(0, 6))
    ttk.Entry(frm, textvariable=no_var, width=46).grid(row=1, column=1, sticky="w", pady=(0, 6))
    ttk.Label(frm, text="Kundnamn").grid(row=2, column=0, sticky="w", pady=(0, 6))
    ttk.Entry(frm, textvariable=cust_var, width=46).grid(row=2, column=1, sticky="w", pady=(0, 6))
    ttk.Label(frm, text="Adress").grid(row=3, column=0, sticky="w", pady=(0, 6))
    ttk.Entry(frm, textvariable=addr_var, width=46).grid(row=3, column=1, sticky="w", pady=(0, 6))
    ttk.Label(frm, text="Disciplin").grid(row=4, column=0, sticky="w", pady=(0, 6))
    ttk.Combobox(frm, textvariable=disc_var, state="readonly", values=app.DISCIPLINE_OPTIONS, width=44).grid(row=4, column=1, sticky="w", pady=(0, 6))
    ttk.Label(frm, text="Kort beskrivning").grid(row=5, column=0, sticky="w", pady=(0, 6))
    ttk.Entry(frm, textvariable=desc_var, width=46).grid(row=5, column=1, sticky="w", pady=(0, 6))

    btns = ttk.Frame(frm)
    btns.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))

    def do_save():
        name = (name_var.get() or '').strip() or None
        number = (no_var.get() or '').strip() or None
        cust = (cust_var.get() or '').strip() or None
        addr = (addr_var.get() or '').strip() or None
        disc = (disc_var.get() or '').strip() or None
        dshort = (desc_var.get() or '').strip() or None
        try:
            with db.open_conn(app.db_path) as conn:
                app._ensure_project_info_columns()
                conn.execute(
                    "UPDATE project SET name=COALESCE(?, name), project_number=?, customer_name=?, customer_address=?, discipline=?, short_description=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (name, number, cust, addr, disc, dshort, app.current_project_id),
                )
                conn.commit()
            if name:
                app.current_project_name = name
            try:
                if disc:
                    app.discipline_var.set(disc)
            except Exception:
                pass
            app._load_project_info_from_db()
            app._update_title()
            try:
                win.grab_release()
            except Exception:
                pass
            win.destroy()
            app.log_success("Projektinformationen sparades.")
        except Exception as e:
            show_error(app, "Projektinformation", f"Kunde inte spara projektinformationen:\n\n{e}")
            app.log_error(f"Projektinfo: {e}")

    def do_cancel():
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()

    ttk.Button(btns, text="Spara", bootstyle="primary", command=do_save).pack(side=tk.RIGHT)
    ttk.Button(btns, text="Avbryt", command=do_cancel).pack(side=tk.RIGHT, padx=(0, 8))

    def on_close():
        do_cancel()

    win.protocol("WM_DELETE_WINDOW", on_close)


# --- Wizard för nytt projekt ---
def create_project_wizard(app):
    res = {"name": None, "customer": None, "discipline": None, "description": None}

    win = ttk.Toplevel(app)
    win.title("Nytt projekt")
    win.geometry("760x560")
    win.transient(app)
    win.grab_set()

    container = ttk.Frame(win, padding=12)
    container.pack(fill=tk.BOTH, expand=True)

    step_lbl = ttk.Label(container, text="Steg 1 av 4: Projektnamn", font=("Segoe UI", 12, "bold"))
    step_lbl.pack(anchor="w")

    pages = {}

    # Steg 1: Projektnamn
    p1 = ttk.Frame(container)
    pages[1] = p1
    p1.pack(fill=tk.BOTH, expand=True)
    ttk.Label(p1, text="Ange projektnamn:").pack(anchor="w", pady=(12, 6))
    name_var = tk.StringVar()
    name_entry = ttk.Entry(p1, textvariable=name_var)
    name_entry.pack(fill=tk.X)

    # Steg 2: Kundval
    p2 = ttk.Frame(container)
    pages[2] = p2
    ttk.Label(p2, text="Välj kund till projektet", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(6, 4))
    sf = ttk.Frame(p2)
    sf.pack(fill=tk.X)
    ttk.Label(sf, text="Sök:").pack(side=tk.LEFT)
    q_var = tk.StringVar()
    q_entry = ttk.Entry(sf, textvariable=q_var)
    q_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))

    cols = ("name", "city", "agreement")
    tv = ttk.Treeview(p2, columns=cols, show="headings", bootstyle="info", height=12)
    tv.heading("name", text="Kund")
    tv.heading("city", text="Stad")
    tv.heading("agreement", text="Avtal")
    tv.column("name", width=360, anchor="w")
    tv.column("city", width=160, anchor="w")
    tv.column("agreement", width=80, anchor="center")
    tv.pack(fill=tk.BOTH, expand=True, pady=(8, 8))

    cust_btns = ttk.Frame(p2)
    cust_btns.pack(fill=tk.X)
    selected_customer = {"id": None, "name": None, "address": None, "is_fictive": False}

    def pick_fictive():
        selected_customer.update({"id": None, "name": "Fiktiv kund (Endast kalkyl)", "address": None, "is_fictive": True})
        for iid in tv.get_children():
            tv.selection_remove(iid)

    def select_current():
        sel = tv.selection()
        if not sel:
            return
        iid = sel[0]
        cid = int(iid)
        name = tv.set(iid, "name")
        address = None
        try:
            with db.open_conn(app.db_path) as conn:
                r = conn.execute(
                    "SELECT street, postal_code, city, has_agreement FROM customer WHERE id=?",
                    (cid,),
                ).fetchone()
                if r:
                    street, postal, city, has = r
                    parts = [x for x in [(street or ""), (postal or ""), (city or "")] if x]
                    address = " ".join(parts).strip() or None
                    try:
                        app.avtalskund_var.set(True if has else False)
                    except Exception:
                        pass
        except Exception:
            address = None
        selected_customer.update({"id": cid, "name": name, "address": address, "is_fictive": False})

    ttk.Button(cust_btns, text="Fiktiv kund (Endast kalkyl)", bootstyle="warning", command=pick_fictive).pack(side=tk.LEFT)
    ttk.Button(cust_btns, text="Ny kund…", bootstyle="secondary", command=app.cmd_open_customer_manager).pack(side=tk.LEFT, padx=(8, 0))
    ttk.Button(cust_btns, text="Välj markerad", bootstyle="primary", command=select_current).pack(side=tk.RIGHT)

    def fill_customer_list():
        q = (q_var.get() or "").strip().lower()
        for iid in tv.get_children():
            tv.delete(iid)
        try:
            with db.open_conn(app.db_path) as conn:
                like = f"%{q}%"
                rows = conn.execute(
                    "SELECT id, name, city, has_agreement FROM customer "
                    "WHERE lower(COALESCE(name,'')) LIKE ? OR lower(COALESCE(city,'')) LIKE ? "
                    "ORDER BY name COLLATE NOCASE",
                    (like, like),
                ).fetchall()
                for cid, name, city, avt in rows:
                    tv.insert("", tk.END, iid=str(int(cid)), values=(name or "", city or "", "Ja" if (avt or 0) else "Nej"))
        except Exception:
            pass

    q_var.trace_add("write", lambda *args: fill_customer_list())

    # Steg 3: Disciplin
    p3 = ttk.Frame(container)
    pages[3] = p3
    ttk.Label(p3, text="Välj disciplin för projektet", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(8, 6))
    disc_var = tk.StringVar(value=app.DISCIPLINE_OPTIONS[0])
    disc_combo = ttk.Combobox(p3, textvariable=disc_var, state="readonly", values=app.DISCIPLINE_OPTIONS, width=32)
    disc_combo.pack(anchor="w")

    # Steg 4: Kort beskrivning
    p4 = ttk.Frame(container)
    pages[4] = p4
    ttk.Label(p4, text="Kortfattad beskrivning (valfri)").pack(anchor="w", pady=(8, 6))
    desc = tk.Text(p4, height=4)
    desc.pack(fill=tk.BOTH, expand=True)

    # Navigationsknappar
    nav = ttk.Frame(container)
    nav.pack(fill=tk.X, pady=(8, 0))
    back_btn = ttk.Button(nav, text="◀ Tillbaka")
    next_btn = ttk.Button(nav, text="Nästa ▶")
    cancel_btn = ttk.Button(nav, text="Avbryt")
    finish_btn = ttk.Button(nav, text="Skapa", bootstyle="success")
    back_btn.pack(side=tk.LEFT)
    cancel_btn.pack(side=tk.RIGHT)
    finish_btn.pack(side=tk.RIGHT, padx=(0, 8))
    next_btn.pack(side=tk.RIGHT, padx=(0, 8))

    state = {"step": 1}

    def show_step(step: int):
        for _i, frame in pages.items():
            try:
                frame.pack_forget()
            except Exception:
                pass
        pages[step].pack(fill=tk.BOTH, expand=True)
        state["step"] = step
        back_btn.configure(state=("normal" if step > 1 else "disabled"))
        next_btn.configure(state=("normal" if step < 4 else "disabled"))
        finish_btn.configure(state=("normal" if step == 4 else "disabled"))
        titles = {
            1: "Steg 1 av 4: Projektnamn",
            2: "Steg 2 av 4: Kund",
            3: "Steg 3 av 4: Disciplin",
            4: "Steg 4 av 4: Beskrivning",
        }
        step_lbl.configure(text=titles.get(step, "Nytt projekt"))
        if step == 2:
            fill_customer_list()
            q_entry.focus_set()
        elif step == 3:
            options = app._get_customer_disciplines(selected_customer.get('id'))
            try:
                disc_combo.configure(values=options)
            except Exception:
                pass
            if options:
                disc_var.set(options[0])
        elif step == 4:
            try:
                desc.focus_set()
            except Exception:
                pass

    def can_go_next(step: int) -> bool:
        if step == 1:
            return bool((name_var.get() or "").strip())
        if step == 2:
            return bool(selected_customer.get('is_fictive') or tv.selection())
        if step == 3:
            return bool((disc_var.get() or "").strip())
        return True

    def do_next():
        s = state["step"]
        if not can_go_next(s):
            if s == 1:
                app.log_warn("Ange ett projektnamn.")
            elif s == 2:
                app.log_warn("Välj kund eller fiktiv kund.")
            elif s == 3:
                app.log_warn("Välj disciplin.")
            return
        if s == 2 and not selected_customer.get('is_fictive'):
            sel = tv.selection()
            if sel:
                iid = sel[0]
                cid = int(iid)
                name = tv.set(iid, "name")
                address = None
                try:
                    with db.open_conn(app.db_path) as conn:
                        r = conn.execute(
                            "SELECT street, postal_code, city, has_agreement FROM customer WHERE id=?",
                            (cid,),
                        ).fetchone()
                        if r:
                            street, postal, city, has = r
                            parts = [x for x in [(street or ""), (postal or ""), (city or "")] if x]
                            address = " ".join(parts).strip() or None
                            try:
                                app.avtalskund_var.set(True if has else False)
                            except Exception:
                                pass
                except Exception:
                    address = None
                selected_customer.update({"id": cid, "name": name, "address": address, "is_fictive": False})
        show_step(min(4, s + 1))

    def do_back():
        show_step(max(1, state["step"] - 1))

    def do_cancel():
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()

    def do_finish():
        if not can_go_next(3):
            return
        res["name"] = (name_var.get() or "").strip()
        res["customer"] = dict(selected_customer)
        res["discipline"] = (disc_var.get() or app.DISCIPLINE_OPTIONS[0]).strip()
        res["description"] = (desc.get("1.0", tk.END).strip() or None)
        try:
            win.grab_release()
        except Exception:
            pass
        win.destroy()

    back_btn.configure(command=do_back)
    next_btn.configure(command=do_next)
    cancel_btn.configure(command=do_cancel)
    finish_btn.configure(command=do_finish)
    name_entry.focus_set()
    show_step(1)
    app.wait_window(win)
    if res["name"]:
        return res
    return None
