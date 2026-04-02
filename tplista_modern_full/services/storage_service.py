# -*- coding: utf-8 -*-
import os
from .. import db
from ..dialogs import show_error

SETTINGS_KEY = 'storage_root'

def _get_setting(db_path, key, default=None):
    try:
        with db.open_conn(db_path) as conn:
            row = conn.execute("SELECT value FROM app_setting WHERE key=?", (key,)).fetchone()
        return (row[0] if row else default)
    except Exception:
        return default

def _set_setting(db_path, key, value):
    try:
        with db.open_conn(db_path) as conn:
            conn.execute(
                "INSERT INTO app_setting(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value)
            )
            conn.commit()
            return True
    except Exception:
        return False

def ensure_structure(root):
    if not root:
        return None
    os.makedirs(root, exist_ok=True)
    for sub in ("Projekt", "Loggar", "Temp"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    return root

def init_storage_root(app):
    root = _get_setting(app.db_path, SETTINGS_KEY)
    if root:
        root = os.path.expanduser(root)
        try:
            ensure_structure(root)
            app.log_info(f"Lagringsplats: {root}")
            return root
        except Exception as e:
            app.log_warn(f"Kunde inte förbereda lagringsplats '{root}': {e}")
            return None
    else:
        app.log_info("Ingen lagringsplats vald ännu. Välj via Inställningar → Lagringsplatser…")
        return None

def choose_and_set_storage_root(app):
    try:
        initial = app.storage_root or os.path.expanduser('~')
        # Tkinter native askdirectory via tk command för att undvika extra imports
        path = app.tk.call('tk_chooseDirectory', '-mustexist', True, '-title', 'Välj lagringsplats (rotmapp)', '-initialdir', initial)
        if not path:
            return app.storage_root
        root = os.path.abspath(os.path.expanduser(path))
        ensure_structure(root)
        if _set_setting(app.db_path, SETTINGS_KEY, root):
            app.log_success(f"Lagringsplats satt: {root}")
            return root
        else:
            app.log_warn("Kunde inte spara lagringsplats i DB.")
            return app.storage_root
    except Exception as e:
        app.log_error(f"Kunde inte sätta lagringsplats: {e}")
        # FIX: korrekt f-string med radbrytning
        show_error(app, "Lagringsplatser", f"Kunde inte sätta lagringsplats:\n\n{e}")
        return app.storage_root

# -----------------------------------------------------------
# Skapa projektmapp enligt formatet: <root>/Projekt/<nr> - <namn>/
# -----------------------------------------------------------
def ensure_project_folder(root: str, project_number: str, project_name: str):
    """
    Ser till att projektmappen finns och returnerar sökvägen.
    Skapar mappen om den inte redan finns.
    """
    if not root:
        return None

    try:
        projekt_root = os.path.join(root, "Projekt")
        os.makedirs(projekt_root, exist_ok=True)

        folder_name = f"{project_number} - {project_name}"
        folder_path = os.path.join(projekt_root, folder_name)

        os.makedirs(folder_path, exist_ok=True)
        return folder_path

    except Exception:
        return None