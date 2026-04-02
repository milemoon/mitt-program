# -*- coding: utf-8 -*-
"""Statuslogik för projekt och översättning mellan status-id och statusnamn."""

from .. import db


def status_id_to_label(app, status_id: int) -> str:
    try:
        return app.PROJECT_STATUS.get(int(status_id), app.PROJECT_STATUS[1])
    except Exception:
        return app.PROJECT_STATUS[1]


def status_label_to_id(app, label: str) -> int:
    return int(app.PROJECT_STATUS_LABEL_TO_ID.get((label or "").strip(), 1))


def on_project_status_changed(app, event=None):
    if not app.current_project_id:
        return

    vald_status = (app.project_status_var.get() or "").strip()
    status_id = app._status_label_to_id(vald_status)

    try:
        with db.open_conn(app.db_path) as conn:
            db.set_project_status(conn, app.current_project_id, status_id)
        app.log_info(f"Projektstatus ändrad till: {app._status_id_to_label(status_id)}")
    except Exception as e:
        app.log_error(f"Kunde inte uppdatera projektstatus: {e}")
