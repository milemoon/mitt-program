# -*- coding: utf-8 -*-
import csv
import getpass
import io
import os
import socket
import sqlite3
import subprocess

from .. import db
from ..dialogs import show_error
from ..ui.user_dialogs import open_user_form_dialog
from ..services.storage_service import init_storage_root


def _upsert_setting(conn, key: str, value: str):
    conn.execute(
        "INSERT INTO app_setting(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value or ""),
    )


def _detect_windows_identity():
    username = (getpass.getuser() or "").strip()
    domain = (os.environ.get("USERDOMAIN") or "").strip()
    computer = (os.environ.get("COMPUTERNAME") or socket.gethostname() or "").strip()
    domain_user = ""
    sid = ""

    try:
        domain_user = subprocess.check_output(
            ["whoami"], text=True, encoding="utf-8", errors="replace"
        ).strip()
    except Exception:
        domain_user = f"{domain}\\{username}" if domain and username else username

    try:
        raw = subprocess.check_output(
            ["whoami", "/user", "/fo", "csv", "/nh"],
            text=True,
            encoding="utf-8",
            errors="replace",
        ).strip()
        rows = list(csv.reader(io.StringIO(raw)))
        if rows and rows[0]:
            if len(rows[0]) >= 1 and not domain_user:
                domain_user = (rows[0][0] or "").strip()
            if len(rows[0]) >= 2:
                sid = (rows[0][1] or "").strip()
    except Exception:
        pass

    if not domain and domain_user and "\\" in domain_user:
        domain = domain_user.split("\\", 1)[0].strip()
    if not username and domain_user and "\\" in domain_user:
        username = domain_user.split("\\", 1)[1].strip()
    if not domain_user and username:
        domain_user = f"{domain}\\{username}" if domain else username

    return {
        "username": username,
        "domain": domain,
        "domain_user": domain_user,
        "computer": computer,
        "sid": sid,
    }


def _store_windows_identity(conn, ident: dict):
    _upsert_setting(conn, "current_windows_username", ident.get("username", ""))
    _upsert_setting(conn, "current_windows_domain", ident.get("domain", ""))
    _upsert_setting(conn, "current_windows_domain_user", ident.get("domain_user", ""))
    _upsert_setting(conn, "current_windows_computer", ident.get("computer", ""))
    _upsert_setting(conn, "current_windows_sid", ident.get("sid", ""))


def _ensure_current_user_without_overwrite(app) -> bool:
    """
    Viktigt beteende:
    - Windows-identitet får alltid sparas i app_setting för visning/spårbarhet.
    - Manuella fält i app_user får ALDRIG skrivas över automatiskt när ett current_user redan finns.
    - Automatisk koppling till app_user sker därför ENDAST första gången om current_user saknas.
    """
    ident = _detect_windows_identity()
    if not ident.get("username"):
        return False

    try:
        with db.open_conn(app.db_path) as conn:
            _store_windows_identity(conn, ident)

            existing = db.get_current_user(conn)
            if existing:
                # Rör aldrig manuella uppgifter när en användare redan är vald/sparad.
                conn.commit()
                app.log_info(
                    f"Windows-identitet avläst utan överskrivning av användare: {ident.get('domain_user') or ident.get('username')}"
                )
                return True

            # Endast första gången: skapa en enkel initial användare från Windows-namnet.
            # Efter att användaren manuellt ändrat Namn/E-post/Telefon/Roll/Org. enhet
            # ska startup INTE längre påverka app_user.
            display_name = ident.get("username") or ident.get("domain_user") or "Användare"
            uid = db.upsert_user(
                conn,
                full_name=display_name,
                email=None,
                phone=None,
                role="user",
                org_unit=None,
            )
            db.set_current_user(conn, uid)
            conn.commit()

        app.log_success(
            f"Windows-identitet satt första gången: {ident.get('domain_user') or ident.get('username')}"
        )
        return True
    except Exception as e:
        app.log_warn(f"Kunde inte läsa/spara Windows-identitet automatiskt: {e}")
        return False


def startup_gate(app):
    try:
        db.ensure_db(app.db_path)
        app._ensure_project_info_columns()
        app._ensure_settings_table()
        try:
            with db.open_conn(app.db_path) as conn:
                app.default_price_list = db.get_active_price_list(conn)
        except Exception:
            pass
        app.storage_root = init_storage_root(app)
    except Exception as e:
        app.log_error(f"Kunde inte initiera DB:\n\n{e}")
        show_error(app, "Databas", f"Kunde inte initiera databasen:\n\n{e}")
        return

    auto_ok = _ensure_current_user_without_overwrite(app)
    if not auto_ok:
        if not app.ensure_user_exists():
            return

    app.show_start_panel()
    app.log_info("Program startat.")


def ensure_project_info_columns(app):
    try:
        with db.open_conn(app.db_path) as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(project)")}
            need = []
            if "project_number" not in cols:
                need.append(("project_number", "TEXT"))
            if "customer_name" not in cols:
                need.append(("customer_name", "TEXT"))
            if "customer_address" not in cols:
                need.append(("customer_address", "TEXT"))
            if "discipline" not in cols:
                need.append(("discipline", "TEXT"))
            if "short_description" not in cols:
                need.append(("short_description", "TEXT"))
            if "status" not in cols:
                need.append(("status", "INTEGER NOT NULL DEFAULT 1"))
            for col, typ in need:
                conn.execute(f"ALTER TABLE project ADD COLUMN {col} {typ}")
            if need:
                conn.execute("UPDATE project SET updated_at=CURRENT_TIMESTAMP")
                conn.commit()
    except sqlite3.OperationalError as e:
        app.log_warn(f"Projektkolumner läggs till efter init: {e}")
    except Exception as e:
        app.log_warn(f"Kunde inte säkerställa projektkolumner: {e}")


def ensure_settings_table(app):
    try:
        with db.open_conn(app.db_path) as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS app_setting (key TEXT PRIMARY KEY, value TEXT)")
            conn.commit()
    except Exception as e:
        app.log_warn(f"Kunde inte säkerställa app_setting: {e}")


def ensure_user_exists(app) -> bool:
    try:
        with db.open_conn(app.db_path) as conn:
            cur = db.get_current_user(conn)
    except Exception:
        cur = None
    if cur:
        return True
    open_user_form_dialog(app, require_complete=True)
    try:
        with db.open_conn(app.db_path) as conn:
            cur = db.get_current_user(conn)
    except Exception:
        cur = None
    if cur:
        app.log_success(f"Inloggad/användare satt: {cur[1]}")
    return bool(cur)
