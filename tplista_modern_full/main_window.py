# -*- coding: utf-8 -*-
# tplista_modern_full/main_window.py
"""Huvudfönster för TP-lista 2.0.
Filen fungerar främst som nav mellan UI och controllers genom att exponera
wrapper-metoder som delegerar vidare till respektive controller.
"""
import tkinter as tk
from tkinter import messagebox
import tkinter.font as tkfont
import ttkbootstrap as ttk
from ttkbootstrap.constants import *

from . import db
from .catalog import ArticleCatalog
from .models import OrderModel

from .controllers.startup_controller import (
    startup_gate as startup_startup_gate,
    ensure_project_info_columns as startup_ensure_project_info_columns,
    ensure_settings_table as startup_ensure_settings_table,
    ensure_user_exists as startup_ensure_user_exists,
)
from .controllers.shell_controller import (
    init_shell as shell_init_shell,
    cmd_new_project as shell_cmd_new_project,
    cmd_open_project as shell_cmd_open_project,
    cmd_save_project as shell_cmd_save_project,
    cmd_save_as as shell_cmd_save_as,
    cmd_project_info as shell_cmd_project_info,
    cmd_show_start as shell_cmd_show_start,
    cmd_open_user as shell_cmd_open_user,
    cmd_storage_locations as shell_cmd_storage_locations,
    cmd_open_customer_manager as shell_cmd_open_customer_manager,
    cmd_switch_theme as shell_cmd_switch_theme,
    show_start_panel as shell_show_start_panel,
    hide_start_panel as shell_hide_start_panel,
    hide_work_area as shell_hide_work_area,
    show_work_area as shell_show_work_area,
)
from .controllers.tree_controller import (
    current_totals as tree_current_totals,
    refresh_tree as tree_refresh_tree,
    db_upsert_line as tree_db_upsert_line,
    db_delete_line as tree_db_delete_line,
    db_save_full_snapshot as tree_db_save_full_snapshot,
    on_tree_click as tree_on_tree_click,
    on_tree_right_click as tree_on_tree_right_click,
    on_tree_double_click as tree_on_tree_double_click,
    start_edit_quantity as tree_start_edit_quantity,
    cancel_edit as tree_cancel_edit,
    commit_edit as tree_commit_edit,
    cancel_inline_editor as tree_cancel_inline_editor,
    get_selected_row as tree_get_selected_row,
    on_key_plus as tree_on_key_plus,
    on_key_minus as tree_on_key_minus,
    on_key_delete as tree_on_key_delete,
    on_key_enter as tree_on_key_enter,
)
from .controllers.project_controller import (
    show_project_list as project_show_project_list,
    project_open_selected as project_open_selected,
    delete_selected_project as project_delete_selected_project,
    close_project_panel as project_close_project_panel,
    next_step_clicked as project_next_step_clicked,
    reflect_agreement_from_customer as project_reflect_agreement_from_customer,
    get_customer_disciplines as project_get_customer_disciplines,
    new_project as project_new_project,
    save_project as project_save_project,
    save_project_as as project_save_project_as,
    update_title as project_update_title,
    load_project_info_from_db as project_load_project_info_from_db,
    edit_project_info as project_edit_project_info,
    open_customer_manager as project_open_customer_manager,
)
from .controllers.billable_controller import (
    load_catalog_from_source as billable_load_catalog_from_source,
    populate_billable_values as billable_populate_billable_values,
    auto_size_billable_combo as billable_auto_size_billable_combo,
    on_billable_changed as billable_on_billable_changed,
    set_hours_enabled as billable_set_hours_enabled,
    set_billable_style as billable_set_billable_style,
    parse_amount as billable_parse_amount,
    billable_preview_prices as billable_preview_prices,
    update_add_button_state as billable_update_add_button_state,
    has_billable_row as billable_has_billable_row,
    on_add_billable_clicked as billable_on_add_billable_clicked,
    get_hour_cost_for_free as billable_get_hour_cost_for_free,
    update_free_hours_ui as billable_update_free_hours_ui,
    on_add_free_hours_clicked as billable_on_add_free_hours_clicked,
)
from .controllers.catalog_controller import (
    import_price_excel_to_db as catalog_import_price_excel_to_db,
    add_selected_article as catalog_add_selected_article,
    refresh_article_list as catalog_refresh_article_list,
)
from .controllers.status_controller import (
    status_id_to_label as status_status_id_to_label,
    status_label_to_id as status_status_label_to_id,
    on_project_status_changed as status_on_project_status_changed,
)

from .controllers.stamplar_controller import open_import_dialog as stamplar_open_import_dialog
from .controllers.prickad_pdf_controller import open_prickad_pdf_dialog as prickad_open_import_dialog

class AppWindow(ttk.Window):
    """Applikationens huvudfönster och sammanhållande klass."""

    PLACEHOLDER_TEXT = "Debiterbart"
    DISCIPLINE_OPTIONS = ["Brandlarm", "Inbrottslarm", "Passérsystem", "CCTV"]
    DISCIPLINE_MAP = {
        "Brandlarm": {1, 10},
        "Inbrottslarm": {2, 10},
        "Passérsystem": {3, 10},
        "CCTV": {4},
    }
    WHOLE_HOUR_NAMES = {"teknikertid", "projektledartid"}
    PROJECT_STATUS = {1: "Kalkyl", 2: "Offert", 3: "Pågående", 4: "Avslutad"}
    PROJECT_STATUS_LABEL_TO_ID = {label: status_id for status_id, label in PROJECT_STATUS.items()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.geometry("1280x800")
        self.minsize(1200, 720)
        try:
            self.tk.call("tk", "scaling", 1.15)
        except Exception:
            pass
        self._set_window_icon()

        self.catalog = ArticleCatalog()
        self.order = OrderModel()
        self.selected_billable = None
        self.billable_row_counter = 0
        self.db_path = db.DB_DEFAULT_PATH
        self.default_price_list = "Standard"
        self.current_project_id = None
        self.current_project_name = None
        self.storage_root = None

        self.proj_name_var = tk.StringVar(value="—")
        self.proj_no_var = tk.StringVar(value="—")
        self.cust_name_var = tk.StringVar(value="—")
        self.cust_addr_var = tk.StringVar(value="—")
        self.project_status_var = tk.StringVar(value=self.PROJECT_STATUS[1])

        self._start_panel = None
        self._project_panel = None
        self._project_list_tv = None
        self._project_rows_cache = []
        self._project_sort_col = "updated"
        self._project_sort_reverse = True

        self.edit_entry = None
        self.edit_target = None
        self._customer_win = None
        self.log = None

        self._init_fonts_and_styles()
        self._init_shell()
        # Lägg på Import-menyn efter att shell har byggt grundmenyer
        self.after(0, self._ensure_import_menu)

        self.after(50, self._startup_gate)

    def _set_window_icon(self):
        try:
            from PIL import Image, ImageDraw, ImageFont, ImageTk
        except Exception:
            return
        import sys
        import tempfile

        size = 256
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        def _load_font(names, px):
            for n in names:
                try:
                    return ImageFont.truetype(n, px)
                except Exception:
                    pass
            try:
                return ImageFont.load_default()
            except Exception:
                return None

        font = _load_font(
            [
                "C:\\Windows\\Fonts\\segoeuib.ttf",
                "C:\\Windows\\Fonts\\segoeui.ttf",
                "arialbd.ttf",
                "arial.ttf",
            ],
            110,
        )

        dark = (11, 18, 32, 255)
        cyan = (34, 195, 238, 255)

        try:
            draw.rounded_rectangle((18, 18, 238, 238), radius=44, fill=dark)
        except Exception:
            draw.rectangle((18, 18, 238, 238), fill=dark)

        def _t(x, y, s, color, fnt):
            if fnt is None:
                return
            draw.text((x, y), s, font=fnt, fill=color, anchor="mm")

        font_e = _load_font(
            [
                "C:\\Windows\\Fonts\\segoeuib.ttf",
                "C:\\Windows\\Fonts\\segoeui.ttf",
                "arialbd.ttf",
                "arial.ttf",
            ],
            120,
        )
        font_sp = _load_font(
            [
                "C:\\Windows\\Fonts\\segoeuib.ttf",
                "C:\\Windows\\Fonts\\segoeui.ttf",
                "arialbd.ttf",
                "arial.ttf",
            ],
            120,
        )

        _t(128, 120, "E", (255, 255, 255, 255), font_e)
        _t(128, 182, "SP", cyan, font_sp)

        tk_img = ImageTk.PhotoImage(img.resize((64, 64), Image.Resampling.LANCZOS))
        self._app_icon_img = tk_img
        try:
            self.iconphoto(True, tk_img)
        except Exception:
            pass
        try:
            if sys.platform.startswith("win"):
                tmp = tempfile.NamedTemporaryFile(prefix="tplista_icon_", suffix=".ico", delete=False)
                tmp.close()
                img.save(tmp.name, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
                self._app_icon_ico_path = tmp.name
                self.iconbitmap(tmp.name)
        except Exception:
            pass

    def _init_fonts_and_styles(self):
        try:
            standard_font = tkfont.nametofont("TkDefaultFont")
            standard_font.configure(family="Segoe UI", size=10)
        except Exception:
            standard_font = tkfont.Font(self, family="Segoe UI", size=10)
        self.font_normal = standard_font
        self.font_bold = tkfont.Font(self, family="Segoe UI", size=10, weight="bold")
        stil = self.style
        stil.configure("Treeview", rowheight=28, font=("Segoe UI", 10))
        stil.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        stil.configure("Normal.TCombobox", font=("Segoe UI", 10))
        stil.configure("Bold.TCombobox", font=("Segoe UI", 10, "bold"))

    def log_info(self, message):
        try:
            self.log.info(message)
        except Exception:
            pass

    def log_success(self, message):
        try:
            self.log.success(message)
        except Exception:
            pass

    def log_warn(self, message):
        try:
            self.log.warn(message)
        except Exception:
            pass

    def log_error(self, message):
        try:
            self.log.error(message)
        except Exception:
            pass

    # --- Startup-wrappers ---
    def _startup_gate(self):
        return startup_startup_gate(self)

    def _ensure_project_info_columns(self):
        return startup_ensure_project_info_columns(self)

    def _ensure_settings_table(self):
        return startup_ensure_settings_table(self)

    def ensure_user_exists(self) -> bool:
        return startup_ensure_user_exists(self)

    # --- Shell-wrappers ---
    def _init_shell(self):
        return shell_init_shell(self)

    def cmd_new_project(self):
        return shell_cmd_new_project(self)

    def cmd_open_project(self):
        return shell_cmd_open_project(self)

    def cmd_save_project(self):
        return shell_cmd_save_project(self)

    def cmd_save_as(self):
        return shell_cmd_save_as(self)

    def cmd_project_info(self):
        return shell_cmd_project_info(self)

    def cmd_show_start(self):
        return shell_cmd_show_start(self)

    def cmd_open_user(self):
        return shell_cmd_open_user(self)

    def cmd_storage_locations(self):
        return shell_cmd_storage_locations(self)

    def cmd_open_customer_manager(self):
        return shell_cmd_open_customer_manager(self)
    
    def cmd_import_stamps(self):
        # Återanvänd redan befintlig funktionalitet
        return self.on_import_stamplar_pdf()

    def cmd_switch_theme(self, name: str):
        return shell_cmd_switch_theme(self, name)

    def show_start_panel(self):
        return shell_show_start_panel(self)

    def hide_start_panel(self):
        return shell_hide_start_panel(self)

    def hide_work_area(self):
        return shell_hide_work_area(self)

    def show_work_area(self):
        return shell_show_work_area(self)

    # --- Status-wrappers ---
    def _status_id_to_label(self, status_id: int) -> str:
        return status_status_id_to_label(self, status_id)

    def _status_label_to_id(self, label: str) -> int:
        return status_status_label_to_id(self, label)

    def on_project_status_changed(self, event=None):
        return status_on_project_status_changed(self, event)

    # --- Katalog-wrappers ---
    def _import_price_excel_to_db(self):
        return catalog_import_price_excel_to_db(self)

    def add_selected_article(self):
        return catalog_add_selected_article(self)

    def refresh_article_list(self, *args):
        return catalog_refresh_article_list(self, *args)

    # --- Debiterbart-wrappers ---
    def _load_catalog_from_source(self):
        return billable_load_catalog_from_source(self)

    def _populate_billable_values(self):
        return billable_populate_billable_values(self)

    def _auto_size_billable_combo(self, values):
        return billable_auto_size_billable_combo(self, values)

    def on_billable_changed(self, event=None):
        return billable_on_billable_changed(self, event)

    def _set_hours_enabled(self, enabled: bool):
        return billable_set_hours_enabled(self, enabled)

    def _set_billable_style(self, is_placeholder: bool):
        return billable_set_billable_style(self, is_placeholder)

    def _parse_amount(self) -> float:
        return billable_parse_amount(self)

    def _billable_preview_prices(self):
        return billable_preview_prices(self)

    def _update_add_button_state(self):
        return billable_update_add_button_state(self)

    def _has_billable_row(self, name: str) -> bool:
        return billable_has_billable_row(self, name)

    def on_add_billable_clicked(self):
        return billable_on_add_billable_clicked(self)

    def _get_hour_cost_for_free(self) -> float:
        return billable_get_hour_cost_for_free(self)

    def _update_free_hours_ui(self, allowed_extra_hours: int):
        return billable_update_free_hours_ui(self, allowed_extra_hours)

    def on_add_free_hours_clicked(self):
        return billable_on_add_free_hours_clicked(self)

    # --- Projekt-wrappers ---
    def show_project_list(self):
        return project_show_project_list(self)

    def _project_open_selected(self, pid: int, values: tuple):
        return project_open_selected(self, pid, values)

    def _delete_selected_project(self, pid: int, name_display: str):
        return project_delete_selected_project(self, pid, name_display)

    def _close_project_panel(self):
        return project_close_project_panel(self)

    def _on_next_step_clicked(self):
        return project_next_step_clicked(self)

    def reflect_agreement_from_customer(self, customer_id: int):
        return project_reflect_agreement_from_customer(self, customer_id)

    def _get_customer_disciplines(self, customer_id):
        return project_get_customer_disciplines(self, customer_id)

    def _new_project(self):
        return project_new_project(self)

    def _save_project(self):
        return project_save_project(self)

    def _save_project_as(self):
        return project_save_project_as(self)

    def _update_title(self):
        return project_update_title(self)

    def _load_project_info_from_db(self):
        return project_load_project_info_from_db(self)

    def _edit_project_info(self):
        return project_edit_project_info(self)

    def _open_customer_manager(self):
        return project_open_customer_manager(self)

    # --- Tree-wrappers ---
    def _current_totals(self):
        return tree_current_totals(self)

    def refresh_tree(self):
        return tree_refresh_tree(self)

    def _db_upsert_line(self, row_id: str):
        return tree_db_upsert_line(self, row_id)

    def _db_delete_line(self, row_id: str):
        return tree_db_delete_line(self, row_id)

    def _db_save_full_snapshot(self):
        return tree_db_save_full_snapshot(self)

    def on_tree_click(self, event):
        return tree_on_tree_click(self, event)

    def on_tree_right_click(self, event):
        return tree_on_tree_right_click(self, event)

    def on_tree_double_click(self, event):
        return tree_on_tree_double_click(self, event)

    def _start_edit_quantity(self, row_id: str):
        return tree_start_edit_quantity(self, row_id)

    def _cancel_edit(self, event=None):
        return tree_cancel_edit(self, event)

    def _commit_edit(self, event=None):
        return tree_commit_edit(self, event)

    def _cancel_inline_editor(self, event=None):
        return tree_cancel_inline_editor(self, event)

    def _get_selected_row(self):
        return tree_get_selected_row(self)

    def on_key_plus(self, event=None):
        return tree_on_key_plus(self, event)

    def on_key_minus(self, event=None):
        return tree_on_key_minus(self, event)

    def on_key_delete(self, event=None):
        return tree_on_key_delete(self, event)

    def on_key_enter(self, event=None):
        return tree_on_key_enter(self, event)

    # --- Import-menyn (NY) ---
    def _ensure_import_menu(self):
        """Skapa/återanvänd toppmeny och lägg till 'Import'. Körs efter shell-init."""
        try:
            # Försök läsa befintlig menyrad som shell ev. skapat
            menubar = getattr(self, 'menubar', None)
            if menubar is None:
                existing = None
                try:
                    menu_name = self['menu']  # kan vara tom sträng
                    if menu_name:
                        existing = self.nametowidget(menu_name)
                except Exception:
                    existing = None
                menubar = existing or tk.Menu(self)
                self.config(menu=menubar)
                self.menubar = menubar

            # Skapa Import-menyn en gång
            if getattr(self, '_import_menu_attached', False):
                return

            import_menu = tk.Menu(menubar, tearoff=False)
            menubar.add_cascade(label="Import", menu=import_menu)

            import_menu.add_command(
                label="Importera stämplar (PDF)…",
                accelerator="Ctrl+I",
                command=self.on_import_stamplar_pdf,
            )
            import_menu.add_command(
                label="Ladda upp prickad PDF…",
                command=self.on_import_prickad_pdf,
            )
            import_menu.add_separator()
            import_menu.add_command(
                label="Importera prislista…",
                command=self.on_import_prislista,
            )
            import_menu.add_command(
                label="Importera orderlista…",
                command=self.on_import_orderlista,
            )

            # Kortkommando
            try:
                self.bind_all("<Control-i>", lambda e: self.on_import_stamplar_pdf())
            except Exception:
                pass

            self._import_menu_attached = True
        except Exception:
            # Menyn får aldrig hindra appen
            pass

    # --- Placeholder-callbacks (byt till riktiga controller-anrop när du vill) ---
    def on_import_stamplar_pdf(self):
        stamplar_open_import_dialog(self)

    def on_import_prickad_pdf(self):
        prickad_open_import_dialog(self)

    def on_import_prislista(self):
        messagebox.showinfo("Import", "Här importerar vi prislista.")

    def on_import_orderlista(self):
        messagebox.showinfo("Import", "Här importerar vi orderlista.")
