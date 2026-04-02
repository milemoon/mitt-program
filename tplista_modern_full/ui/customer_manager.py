
# -*- coding: utf-8 -*-
# tplista_modern_full/ui/customer_manager.py
"""
Kundhantering – Avtal (Ja/Nej), flera discipliner per kund, anläggningsnummer per disciplin,
och separata kontaktpersoner per kund+disciplin. **Utan** stöd för Anläggningar (sites).
Innehåller autospar för ny kund när kontakter öppnas.
"""
from __future__ import annotations
import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from dataclasses import dataclass
from typing import Optional, Dict, Any, List, Tuple

from .. import db
from ..dialogs import ask_yes_no, show_error


@dataclass
class Customer:
    id: Optional[int]
    name: str
    orgnr: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    has_agreement: bool = False
    street: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None


class CustomerManagerWindow(ttk.Toplevel):
    DISCIPLINE_DEFAULTS: Tuple[Tuple[str, str], ...] = (
        ("Brandlarm", "FIRE"),
        ("Inbrottslarm", "INTR"),
        ("Passérsystem", "ACCESS"),
        ("CCTV", "CCTV"),
    )

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Kundhantering")
        self.geometry("1020x640")
        self.transient(app)

        container = ttk.Frame(self, padding=12)
        container.pack(fill=tk.BOTH, expand=True)

        # Sökfält
        sr = ttk.Frame(container)
        sr.pack(fill=tk.X)
        ttk.Label(sr, text="Sök:").pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        se = ttk.Entry(sr, textvariable=self.search_var, bootstyle="secondary")
        se.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
        se.bind("<KeyRelease>", lambda e: self.refresh())

        # Lista
        cols = ("name", "orgnr", "email", "phone", "city", "agreement", "disciplines")
        self.tv = ttk.Treeview(container, columns=cols, show="headings", bootstyle="info")
        self.tv.heading("name", text="Kundnamn")
        self.tv.heading("orgnr", text="Org.nr")
        self.tv.heading("email", text="E‑post")
        self.tv.heading("phone", text="Telefon")
        self.tv.heading("city", text="Stad")
        self.tv.heading("agreement", text="Avtal")
        self.tv.heading("disciplines", text="Discipliner")
        self.tv.column("name", width=240, anchor="w")
        self.tv.column("orgnr", width=120, anchor="w")
        self.tv.column("email", width=200, anchor="w")
        self.tv.column("phone", width=120, anchor="w")
        self.tv.column("city", width=120, anchor="w")
        self.tv.column("agreement", width=80, anchor="center")
        self.tv.column("disciplines", width=260, anchor="w")
        self.tv.pack(fill=tk.BOTH, expand=True, pady=(8, 8))
        self.tv.bind("<Double-1>", lambda e: self._edit_selected())
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._update_buttons())

        # Knappbar
        kb = ttk.Frame(container)
        kb.pack(fill=tk.X)
        self.btn_new = ttk.Button(kb, text="Ny kund", bootstyle="primary", command=self._new)
        self.btn_edit = ttk.Button(kb, text="Redigera", command=self._edit_selected, state="disabled")
        self.btn_del = ttk.Button(kb, text="Ta bort", bootstyle="danger-outline", command=self._delete_selected, state="disabled")
        self.btn_close = ttk.Button(kb, text="Stäng", command=self.destroy)
        self.btn_new.pack(side=tk.LEFT)
        self.btn_edit.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_del.pack(side=tk.LEFT, padx=(8, 0))
        self.btn_close.pack(side=tk.RIGHT)

        # Schema & data
        self._ensure_schema()
        self._ensure_indexes()
        self.refresh()

    # ----- Schema helpers -----
    def _ensure_schema(self):
        try:
            with db.open_conn(self.app.db_path) as conn:
                # has_agreement på customer
                cols = {r[1] for r in conn.execute("PRAGMA table_info(customer)")}
                if 'has_agreement' not in cols:
                    conn.execute("ALTER TABLE customer ADD COLUMN has_agreement INTEGER DEFAULT 0")

                # discipline
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS discipline (
                        id INTEGER PRIMARY KEY,
                        name TEXT UNIQUE NOT NULL,
                        code TEXT UNIQUE
                    )
                """)
                count = conn.execute("SELECT COUNT(*) FROM discipline").fetchone()[0]
                if not count:
                    for name, code in self.DISCIPLINE_DEFAULTS:
                        conn.execute("INSERT OR IGNORE INTO discipline(name, code) VALUES (?,?)", (name, code))

                # customer_discipline
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS customer_discipline (
                        id INTEGER PRIMARY KEY,
                        customer_id INTEGER NOT NULL,
                        discipline_id INTEGER NOT NULL,
                        facility_no TEXT,
                        UNIQUE(customer_id, discipline_id),
                        FOREIGN KEY(customer_id) REFERENCES customer(id) ON DELETE CASCADE,
                        FOREIGN KEY(discipline_id) REFERENCES discipline(id) ON DELETE CASCADE
                    )
                """)

                # contacts per kund+disciplin
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS customer_discipline_contact (
                        id INTEGER PRIMARY KEY,
                        customer_discipline_id INTEGER NOT NULL,
                        name TEXT NOT NULL,
                        email TEXT,
                        phone TEXT,
                        role TEXT,
                        notes TEXT,
                        FOREIGN KEY(customer_discipline_id) REFERENCES customer_discipline(id) ON DELETE CASCADE
                    )
                """)

                conn.commit()
        except Exception as e:
            show_error(self, "Kund", f"Kunde inte säkerställa schema: {e}")

    def _ensure_indexes(self):
        try:
            with db.open_conn(self.app.db_path) as conn:
                conn.execute("CREATE INDEX IF NOT EXISTS idx_customer_name ON customer(name)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_custdisc_cid ON customer_discipline(customer_id)")
                conn.commit()
        except Exception:
            pass

    # ----- Data helpers -----
    def _get_disciplines_map(self) -> Dict[int, str]:
        mp: Dict[int, str] = {}
        try:
            with db.open_conn(self.app.db_path) as conn:
                for did, name in conn.execute("SELECT id, name FROM discipline ORDER BY name"):
                    mp[int(did)] = name
        except Exception:
            pass
        return mp

    def _get_customer_disciplines(self, customer_id: int) -> Dict[int, Dict[str, Any]]:
        out: Dict[int, Dict[str, Any]] = {}
        try:
            with db.open_conn(self.app.db_path) as conn:
                rows = conn.execute(
                    """
                    SELECT cd.id, cd.discipline_id, d.name, cd.facility_no
                    FROM customer_discipline cd
                    JOIN discipline d ON d.id = cd.discipline_id
                    WHERE cd.customer_id=?
                    ORDER BY d.name
                    """,
                    (customer_id,)
                ).fetchall()
            for cd_id, did, dname, fac in rows:
                out[int(did)] = {"name": dname, "facility_no": (fac or ""), "cd_id": int(cd_id)}
        except Exception:
            pass
        return out

    def _list_customers(self, q: str) -> List[Tuple[Customer, str]]:
        like = "%" + (q or "").lower() + "%"
        data: List[Tuple[Customer, str]] = []
        try:
            with db.open_conn(self.app.db_path) as conn:
                rows = conn.execute(
                    """
                    SELECT id, name, orgnr, email, phone, has_agreement, street, postal_code, city
                    FROM customer
                    WHERE lower(COALESCE(name,'')) LIKE ?
                       OR lower(COALESCE(orgnr,'')) LIKE ?
                       OR lower(COALESCE(email,'')) LIKE ?
                       OR lower(COALESCE(phone,'')) LIKE ?
                       OR lower(COALESCE(city,'')) LIKE ?
                    ORDER BY name COLLATE NOCASE
                    """,
                    (like, like, like, like, like)
                ).fetchall()
            for r in rows:
                cust = Customer(
                    id=r[0], name=r[1] or "",
                    orgnr=r[2], email=r[3], phone=r[4], has_agreement=bool(r[5] or 0),
                    street=r[6], postal_code=r[7], city=r[8]
                )
                discs = self._get_customer_disciplines(cust.id or 0)
                disc_str = ", ".join(v["name"] for _, v in sorted(discs.items(), key=lambda kv: kv[1]["name"]))
                data.append((cust, disc_str))
        except Exception as e:
            show_error(self, "Kund", f"Kunde inte läsa kunder: {e}")
        return data

    def refresh(self):
        q = (self.search_var.get() or "").strip()
        data = self._list_customers(q)
        for iid in self.tv.get_children():
            self.tv.delete(iid)
        for cust, disc_str in data:
            avt = "Ja" if cust.has_agreement else "Nej"
            self.tv.insert("", tk.END, iid=str(cust.id), values=(cust.name, cust.orgnr or "", cust.email or "", cust.phone or "", cust.city or "", avt, disc_str))
        self._update_buttons()

    def _get_selected_id(self) -> Optional[int]:
        sel = self.tv.selection()
        return int(sel[0]) if sel else None

    def _update_buttons(self):
        has = bool(self.tv.selection())
        try:
            self.btn_edit.configure(state=("normal" if has else "disabled"))
            self.btn_del.configure(state=("normal" if has else "disabled"))
        except Exception:
            pass

    # ----- CRUD actions -----
    def _new(self):
        CustomerForm(self, on_save=self._create_customer)

    def _edit_selected(self):
        cid = self._get_selected_id()
        if not cid:
            return
        cust = self._get_customer(cid)
        if not cust:
            return
        CustomerForm(self, on_save=lambda d: self._update_customer(cid, d), initial=cust)

    def _delete_selected(self):
        cid = self._get_selected_id()
        if not cid:
            return
        if not ask_yes_no(self, "Ta bort kund", "Vill du ta bort den markerade kunden? Detta går inte att ångra."):
            return
        try:
            with db.open_conn(self.app.db_path) as conn:
                conn.execute("DELETE FROM customer_discipline_contact WHERE customer_discipline_id IN (SELECT id FROM customer_discipline WHERE customer_id=?)", (cid,))
                conn.execute("DELETE FROM customer_discipline WHERE customer_id=?", (cid,))
                conn.execute("DELETE FROM customer WHERE id=?", (cid,))
                conn.commit()
            self.refresh()
        except Exception as e:
            show_error(self, "Ta bort kund", f"Kunde inte ta bort kund: {e}")

    def _get_customer(self, cid: int) -> Optional[Customer]:
        try:
            with db.open_conn(self.app.db_path) as conn:
                r = conn.execute(
                    "SELECT id, name, orgnr, email, phone, has_agreement, street, postal_code, city FROM customer WHERE id=?",
                    (cid,)
                ).fetchone()
            if not r:
                return None
            return Customer(id=r[0], name=r[1] or "", orgnr=r[2], email=r[3], phone=r[4], has_agreement=bool(r[5] or 0), street=r[6], postal_code=r[7], city=r[8])
        except Exception as e:
            show_error(self, "Kund", f"Kunde inte läsa kund: {e}")
            return None

    # ----- Persist helpers -----
    def _upsert_customer(self, data: Dict[str, Any], cid: Optional[int] = None) -> int:
        with db.open_conn(self.app.db_path) as conn:
            if cid is None:
                cur = conn.execute(
                    """
                    INSERT INTO customer(name, orgnr, email, phone, has_agreement, street, postal_code, city)
                    VALUES (?,?,?,?,?,?,?,?)
                    """,
                    (
                        data['name'], data.get('orgnr'), data.get('email'), data.get('phone'),
                        1 if data.get('has_agreement') else 0,
                        data.get('street'), data.get('postal_code'), data.get('city')
                    )
                )
                cid = int(cur.lastrowid)
            else:
                conn.execute(
                    """
                    UPDATE customer SET name=?, orgnr=?, email=?, phone=?, has_agreement=?, street=?, postal_code=?, city=?
                    WHERE id=?
                    """,
                    (
                        data['name'], data.get('orgnr'), data.get('email'), data.get('phone'),
                        1 if data.get('has_agreement') else 0,
                        data.get('street'), data.get('postal_code'), data.get('city'), cid
                    )
                )
            conn.commit()
            return cid

    def _sync_customer_disciplines(self, cid: int, selected_dids: List[int], facility_by_did: Dict[int, str]):
        with db.open_conn(self.app.db_path) as conn:
            rows = conn.execute("SELECT id, discipline_id FROM customer_discipline WHERE customer_id=?", (cid,)).fetchall()
            existing = {int(did): int(cd_id) for cd_id, did in rows}

            for did in selected_dids:
                if did in existing:
                    conn.execute("UPDATE customer_discipline SET facility_no=? WHERE id=?", (facility_by_did.get(did) or None, existing[did]))
                else:
                    conn.execute("INSERT INTO customer_discipline(customer_id, discipline_id, facility_no) VALUES (?,?,?)", (cid, did, facility_by_did.get(did) or None))

            to_remove = [existing[d] for d in existing.keys() - set(selected_dids)]
            if to_remove:
                qmarks = ",".join(["?"]*len(to_remove))
                conn.execute(f"DELETE FROM customer_discipline_contact WHERE customer_discipline_id IN ({qmarks})", to_remove)
                conn.execute(f"DELETE FROM customer_discipline WHERE id IN ({qmarks})", to_remove)
            conn.commit()

    # ----- Create/Update callbacks -----
    def _create_customer(self, data: Dict[str, Any]):
        try:
            name = (data.get('name') or '').strip()
            if not name:
                raise ValueError("Ange kundnamn")
            cid = self._upsert_customer(data, cid=None)
            self._sync_customer_disciplines(cid, data.get('selected_discipline_ids') or [], data.get('facility_by_did') or {})
            self.refresh()
        except Exception as e:
            show_error(self, "Ny kund", f"Kunde inte skapa kund: {e}")

    def _update_customer(self, cid: int, data: Dict[str, Any]):
        try:
            name = (data.get('name') or '').strip()
            if not name:
                raise ValueError("Ange kundnamn")
            self._upsert_customer(data, cid=cid)
            self._sync_customer_disciplines(cid, data.get('selected_discipline_ids') or [], data.get('facility_by_did') or {})
            self.refresh()
        except Exception as e:
            show_error(self, "Redigera kund", f"Kunde inte uppdatera kund: {e}")


class ContactsDialog(ttk.Toplevel):
    def __init__(self, parent: CustomerManagerWindow, cd_id: int, discipline_name: str):
        super().__init__(parent)
        self.parent = parent
        self.cd_id = cd_id
        self.title(f"Kontakter – {discipline_name}")
        self.geometry("620x420")
        self.transient(parent)
        self.grab_set()

        frm = ttk.Frame(self, padding=12)
        frm.pack(fill=tk.BOTH, expand=True)

        cols = ("name", "role", "email", "phone")
        self.tv = ttk.Treeview(frm, columns=cols, show="headings", bootstyle="info")
        for c, text in zip(cols, ("Namn", "Roll", "E‑post", "Telefon")):
            self.tv.heading(c, text=text)
            self.tv.column(c, anchor="w", width=140 if c != 'email' else 180)
        self.tv.pack(fill=tk.BOTH, expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._update_buttons())
        self.tv.bind("<Double-1>", lambda e: self._edit())

        kb = ttk.Frame(frm)
        kb.pack(fill=tk.X, pady=(8, 0))
        self.btn_new = ttk.Button(kb, text="Ny", bootstyle="primary", command=self._new)
        self.btn_edit = ttk.Button(kb, text="Redigera", command=self._edit, state="disabled")
        self.btn_del = ttk.Button(kb, text="Ta bort", bootstyle="danger-outline", command=self._delete, state="disabled")
        ttk.Button(kb, text="Stäng", command=self._close).pack(side=tk.RIGHT)
        self.btn_new.pack(side=tk.LEFT)
        self.btn_edit.pack(side=tk.LEFT, padx=(8,0))
        self.btn_del.pack(side=tk.LEFT, padx=(8,0))

        self._load()

    def _update_buttons(self):
        sel = bool(self.tv.selection())
        self.btn_edit.configure(state=("normal" if sel else "disabled"))
        self.btn_del.configure(state=("normal" if sel else "disabled"))

    def _load(self):
        try:
            with db.open_conn(self.parent.app.db_path) as conn:
                rows = conn.execute(
                    "SELECT id, name, role, email, phone FROM customer_discipline_contact WHERE customer_discipline_id=? ORDER BY name",
                    (self.cd_id,)
                ).fetchall()
            for iid in self.tv.get_children():
                self.tv.delete(iid)
            for rid, name, role, email, phone in rows:
                self.tv.insert("", tk.END, iid=str(rid), values=(name or "", role or "", email or "", phone or ""))
        except Exception as e:
            show_error(self, "Kontakter", f"Kunde inte läsa kontakter: {e}")

    def _get_sel(self) -> Optional[int]:
        sel = self.tv.selection()
        return int(sel[0]) if sel else None

    def _new(self):
        ContactForm(self, on_save=lambda d: self._create(d))

    def _edit(self):
        rid = self._get_sel()
        if not rid:
            return
        data = self._get_contact(rid)
        if not data:
            return
        ContactForm(self, on_save=lambda d: self._update(rid, d), initial=data)

    def _delete(self):
        rid = self._get_sel()
        if not rid:
            return
        if not ask_yes_no(self, "Ta bort kontakt", "Vill du ta bort den markerade kontakten?"):
            return
        try:
            with db.open_conn(self.parent.app.db_path) as conn:
                conn.execute("DELETE FROM customer_discipline_contact WHERE id=?", (rid,))
                conn.commit()
            self._load()
        except Exception as e:
            show_error(self, "Kontakter", f"Kunde inte ta bort kontakt: {e}")

    def _get_contact(self, rid: int) -> Optional[Dict[str, Any]]:
        try:
            with db.open_conn(self.parent.app.db_path) as conn:
                r = conn.execute(
                    "SELECT name, role, email, phone, notes FROM customer_discipline_contact WHERE id=?",
                    (rid,)
                ).fetchone()
            if not r:
                return None
            return {"name": r[0] or "", "role": r[1] or "", "email": r[2] or "", "phone": r[3] or "", "notes": r[4] or ""}
        except Exception as e:
            show_error(self, "Kontakter", f"Kunde inte läsa kontakt: {e}")
            return None

    def _create(self, data: Dict[str, Any]):
        try:
            with db.open_conn(self.parent.app.db_path) as conn:
                conn.execute(
                    "INSERT INTO customer_discipline_contact(customer_discipline_id, name, role, email, phone, notes) VALUES (?,?,?,?,?,?)",
                    (self.cd_id, data.get('name'), data.get('role'), data.get('email'), data.get('phone'), data.get('notes'))
                )
                conn.commit()
            self._load()
        except Exception as e:
            show_error(self, "Kontakter", f"Kunde inte skapa kontakt: {e}")

    def _update(self, rid: int, data: Dict[str, Any]):
        try:
            with db.open_conn(self.parent.app.db_path) as conn:
                conn.execute(
                    "UPDATE customer_discipline_contact SET name=?, role=?, email=?, phone=?, notes=? WHERE id=?",
                    (data.get('name'), data.get('role'), data.get('email'), data.get('phone'), data.get('notes'), rid)
                )
                conn.commit()
            self._load()
        except Exception as e:
            show_error(self, "Kontakter", f"Kunde inte uppdatera kontakt: {e}")

    def _close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


class ContactForm(ttk.Toplevel):
    def __init__(self, parent: ContactsDialog, on_save, initial: Optional[Dict[str, Any]] = None):
        super().__init__(parent)
        self.parent = parent
        self.on_save = on_save
        self.title("Ny kontakt" if initial is None else "Redigera kontakt")
        self.geometry("520x360")
        self.transient(parent)
        self.grab_set()

        frm = ttk.Frame(self, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="Namn *").grid(row=0, column=0, sticky="w", pady=(0,6))
        self.name_var = tk.StringVar(value=((initial or {}).get('name') if initial else ""))
        ttk.Entry(frm, textvariable=self.name_var, width=42).grid(row=0, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Roll").grid(row=1, column=0, sticky="w", pady=(0,6))
        self.role_var = tk.StringVar(value=((initial or {}).get('role') if initial else ""))
        ttk.Entry(frm, textvariable=self.role_var, width=42).grid(row=1, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="E‑post").grid(row=2, column=0, sticky="w", pady=(0,6))
        self.email_var = tk.StringVar(value=((initial or {}).get('email') if initial else ""))
        ttk.Entry(frm, textvariable=self.email_var, width=42).grid(row=2, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Telefon").grid(row=3, column=0, sticky="w", pady=(0,6))
        self.phone_var = tk.StringVar(value=((initial or {}).get('phone') if initial else ""))
        ttk.Entry(frm, textvariable=self.phone_var, width=42).grid(row=3, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Anteckningar").grid(row=4, column=0, sticky="w", pady=(0,6))
        self.notes_var = tk.StringVar(value=((initial or {}).get('notes') if initial else ""))
        ttk.Entry(frm, textvariable=self.notes_var, width=42).grid(row=4, column=1, sticky="w", pady=(0,6))

        kb = ttk.Frame(frm)
        kb.grid(row=5, column=0, columnspan=2, sticky="e", pady=(12,0))
        ttk.Button(kb, text="Spara", bootstyle="primary", command=self._do_save).pack(side=tk.RIGHT)
        ttk.Button(kb, text="Avbryt", command=self._do_cancel).pack(side=tk.RIGHT, padx=(0,8))

        def on_close():
            self._do_cancel()
        self.protocol("WM_DELETE_WINDOW", on_close)

    def _do_cancel(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def _do_save(self):
        name = (self.name_var.get() or '').strip()
        if not name:
            show_error(self, "Validering", "Ange namn")
            return
        data = {
            'name': name,
            'role': (self.role_var.get() or '').strip() or None,
            'email': (self.email_var.get() or '').strip() or None,
            'phone': (self.phone_var.get() or '').strip() or None,
            'notes': (self.notes_var.get() or '').strip() or None,
        }
        try:
            self.on_save(data)
            self._do_cancel()
        except Exception as e:
            show_error(self, "Spara", f"Kunde inte spara kontakt: {e}")


class CustomerForm(ttk.Toplevel):
    def __init__(self, parent: CustomerManagerWindow, on_save, initial: Optional[Customer] = None):
        super().__init__(parent)
        self.parent = parent
        self.on_save = on_save
        self.title("Ny kund" if initial is None else "Redigera kund")
        self.geometry("780x700")
        self.transient(parent)
        self.grab_set()

        self.disc_map = self.parent._get_disciplines_map()   # {id: name}
        self.facility_by_did: Dict[int, str] = {}
        self.selected_discipline_ids: List[int] = []

        # Kund-ID om vi redigerar
        self._editing_customer_id: Optional[int] = (initial.id if (initial and initial.id) else None)

        # Befintliga discipliner->facility
        self._existing_cd: Dict[int, Dict[str, Any]] = {}
        if self._editing_customer_id:
            self._existing_cd = self.parent._get_customer_disciplines(self._editing_customer_id)
            for did, info in self._existing_cd.items():
                self.facility_by_did[did] = info.get('facility_no', '')

        frm = ttk.Frame(self, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        # Basdata
        ttk.Label(frm, text="Kundnamn *").grid(row=0, column=0, sticky="w", pady=(0,6))
        self.name_var = tk.StringVar(value=(initial.name if initial else ""))
        ttk.Entry(frm, textvariable=self.name_var, width=50).grid(row=0, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Org.nr").grid(row=1, column=0, sticky="w", pady=(0,6))
        self.org_var = tk.StringVar(value=(initial.orgnr if initial else ""))
        ttk.Entry(frm, textvariable=self.org_var, width=50).grid(row=1, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="E‑post").grid(row=2, column=0, sticky="w", pady=(0,6))
        self.email_var = tk.StringVar(value=(initial.email if initial else ""))
        ttk.Entry(frm, textvariable=self.email_var, width=50).grid(row=2, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Telefon").grid(row=3, column=0, sticky="w", pady=(0,6))
        self.phone_var = tk.StringVar(value=(initial.phone if initial else ""))
        ttk.Entry(frm, textvariable=self.phone_var, width=50).grid(row=3, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Gatuadress").grid(row=4, column=0, sticky="w", pady=(0,6))
        self.street_var = tk.StringVar(value=(initial.street if initial else ""))
        ttk.Entry(frm, textvariable=self.street_var, width=50).grid(row=4, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Postnr").grid(row=5, column=0, sticky="w", pady=(0,6))
        self.postal_var = tk.StringVar(value=(initial.postal_code if initial else ""))
        ttk.Entry(frm, textvariable=self.postal_var, width=20).grid(row=5, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Stad").grid(row=6, column=0, sticky="w", pady=(0,6))
        self.city_var = tk.StringVar(value=(initial.city if initial else ""))
        ttk.Entry(frm, textvariable=self.city_var, width=50).grid(row=6, column=1, sticky="w", pady=(0,6))

        ttk.Label(frm, text="Avtal").grid(row=7, column=0, sticky="w", pady=(0,6))
        self.agreement_var = tk.StringVar(value=("Ja" if (initial and initial.has_agreement) else "Nej"))
        ttk.Combobox(frm, textvariable=self.agreement_var, state="readonly", values=["Ja","Nej"], width=47).grid(row=7, column=1, sticky="w", pady=(0,6))

        # Discipliner
        sep = ttk.Separator(frm)
        sep.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(10, 8))
        ttk.Label(frm, text="Discipliner (välj en eller flera)").grid(row=9, column=0, sticky="w")

        disc_names = [self.disc_map[d] for d in sorted(self.disc_map.keys(), key=lambda i: self.disc_map[i].lower())]
        disc_ids_sorted = [did for did in sorted(self.disc_map.keys(), key=lambda i: self.disc_map[i].lower())]

        self.disc_list = tk.Listbox(frm, selectmode=tk.MULTIPLE, height=min(8, len(disc_names)))
        for name in disc_names:
            self.disc_list.insert(tk.END, name)
        self.disc_list.grid(row=9, column=1, sticky="w")

        # Förifyll
        preselect = set(self._existing_cd.keys()) if self._existing_cd else set()
        for idx, did in enumerate(disc_ids_sorted):
            if did in preselect:
                self.disc_list.selection_set(idx)
        self.selected_discipline_ids = [disc_ids_sorted[i] for i in self.disc_list.curselection()]

        # Per‑disciplin inställningar
        self.per_disc_frame = ttk.Frame(frm)
        self.per_disc_frame.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(8,0))
        self.per_disc_frame.columnconfigure(1, weight=1)

        def on_sel_change(event=None):
            self.selected_discipline_ids = [disc_ids_sorted[i] for i in self.disc_list.curselection()]
            self._render_per_discipline_rows()
        self.disc_list.bind("<<ListboxSelect>>", on_sel_change)

        self._render_per_discipline_rows()

        # Knappbar
        kb = ttk.Frame(frm)
        kb.grid(row=99, column=0, columnspan=2, sticky="e", pady=(12,0))
        ttk.Button(kb, text="Spara", bootstyle="primary", command=self._do_save).pack(side=tk.RIGHT)
        ttk.Button(kb, text="Avbryt", command=self._do_cancel).pack(side=tk.RIGHT, padx=(0,8))

        def on_close():
            self._do_cancel()
        self.protocol("WM_DELETE_WINDOW", on_close)

        try:
            frm.grid_columnconfigure(1, weight=1)
            self.after(50, lambda: self.focus_force())
        except Exception:
            pass

    def _render_per_discipline_rows(self):
        for w in self.per_disc_frame.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        r = 0
        ttk.Label(self.per_disc_frame, text="Per-disciplin inställningar:").grid(row=r, column=0, columnspan=3, sticky="w")
        r += 1
        for did in self.selected_discipline_ids:
            name = self.disc_map.get(did, f"ID {did}")
            ttk.Label(self.per_disc_frame, text=name).grid(row=r, column=0, sticky="w", padx=(0,6), pady=(4,2))
            # Anläggningsnummer
            var = tk.StringVar(value=self.facility_by_did.get(did, self._existing_cd.get(did, {}).get('facility_no', '')))
            entry = ttk.Entry(self.per_disc_frame, textvariable=var, width=32)
            entry.grid(row=r, column=1, sticky="w", pady=(4,2))
            def _make_update(did_local:int, var_local:tk.StringVar):
                return lambda *args: self.facility_by_did.__setitem__(did_local, (var_local.get() or '').strip() or None)
            var.trace_add('write', _make_update(did, var))

            # Kontakter-knapp
            def open_contacts(did_local:int=did, name_local:str=name):
                try:
                    cust_id = self._editing_customer_id
                    if not cust_id:
                        base = self._collect_base_customer()
                        if not base['name']:
                            show_error(self, "Kontakter", "Ange kundnamn innan du lägger till kontakter.")
                            return
                        cust_id = self.parent._upsert_customer(base, cid=None)
                        self._editing_customer_id = cust_id
                        self._existing_cd = self.parent._get_customer_disciplines(cust_id)
                    with db.open_conn(self.parent.app.db_path) as conn:
                        row = conn.execute(
                            "SELECT id FROM customer_discipline WHERE customer_id=? AND discipline_id=?",
                            (cust_id, did_local)
                        ).fetchone()
                        if row:
                            local_cd_id = int(row[0])
                            conn.execute(
                                "UPDATE customer_discipline SET facility_no=? WHERE id=?",
                                (self.facility_by_did.get(did_local) or None, local_cd_id)
                            )
                            conn.commit()
                        else:
                            cur = conn.execute(
                                "INSERT INTO customer_discipline(customer_id, discipline_id, facility_no) VALUES (?,?,?)",
                                (cust_id, did_local, self.facility_by_did.get(did_local) or None)
                            )
                            conn.commit()
                            local_cd_id = int(cur.lastrowid)
                    ContactsDialog(self.parent, local_cd_id, name_local)
                except Exception as e:
                    show_error(self, "Kontakter", f"Kunde inte öppna kontakter: {e}")
            ttk.Button(self.per_disc_frame, text="Kontakter…", command=open_contacts).grid(row=r, column=2, sticky="w", padx=(8,0))
            r += 1

    def _collect_base_customer(self) -> Dict[str, Any]:
        return {
            'name': (self.name_var.get() or '').strip(),
            'orgnr': (self.org_var.get() or '').strip() or None,
            'email': (self.email_var.get() or '').strip() or None,
            'phone': (self.phone_var.get() or '').strip() or None,
            'street': (self.street_var.get() or '').strip() or None,
            'postal_code': (self.postal_var.get() or '').strip() or None,
            'city': (self.city_var.get() or '').strip() or None,
            'has_agreement': (self.agreement_var.get() == 'Ja'),
        }

    def _do_cancel(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()

    def _do_save(self):
        name = (self.name_var.get() or "").strip()
        if not name:
            show_error(self, "Validering", "Ange kundnamn.")
            return
        data = self._collect_base_customer()
        data['selected_discipline_ids'] = list(self.selected_discipline_ids)
        data['facility_by_did'] = dict(self.facility_by_did)
        try:
            self.on_save(data)
            self._do_cancel()
        except Exception as e:
            show_error(self, "Spara", f"Kunde inte spara: {e}")
