# -*- coding: utf-8 -*-
import tkinter as tk
def build_menubar(app):
    menubar = tk.Menu(app)
    # Arkiv
    fil_menu = tk.Menu(menubar, tearoff=0)
    fil_menu.add_separator()
    fil_menu.add_command(label="Avsluta", command=app.destroy)
    menubar.add_cascade(label="Arkiv", menu=fil_menu)
    # Tema
    tema_menu = tk.Menu(menubar, tearoff=0)
    for t in ("flatly", "cosmo", "journal", "litera", "minty",
             "pulse", "sandstone", "simplex", "yeti", "darkly"):
        tema_menu.add_command(label=t, command=lambda tn=t: app.cmd_switch_theme(tn))
    menubar.add_cascade(label="Tema", menu=tema_menu)
    # Databas
    db_menu = tk.Menu(menubar, tearoff=0)
    db_menu.add_command(label="Importera prislista (Excel → DB)…", command=app._import_price_excel_to_db if hasattr(app,'_import_price_excel_to_db') else lambda: None)
    menubar.add_cascade(label="Databas", menu=db_menu)
    # Projekt
    proj_menu = tk.Menu(menubar, tearoff=0)
    proj_menu.add_command(label="Nytt projekt…", command=app.cmd_new_project)
    proj_menu.add_command(label="Öppna projekt…", command=app.cmd_open_project)
    proj_menu.add_separator()
    proj_menu.add_command(label="Spara projekt", command=app.cmd_save_project)
    proj_menu.add_command(label="Spara projekt som…", command=app.cmd_save_as)
    proj_menu.add_separator()
    proj_menu.add_command(label="Projektinformation…", command=app.cmd_project_info)
    proj_menu.add_separator()
    proj_menu.add_command(label="Visa Startpanel", command=app.cmd_show_start)
    menubar.add_cascade(label="Projekt", menu=proj_menu)
    # Inställningar
    settings_menu = tk.Menu(menubar, tearoff=0)
    settings_menu.add_command(label="Användare…", command=app.cmd_open_user)
    settings_menu.add_command(label="Lagringsplatser…", command=app.cmd_storage_locations)
    menubar.add_cascade(label="Inställningar", menu=settings_menu)
    # Kund
    kund_menu = tk.Menu(menubar, tearoff=0)
    kund_menu.add_command(label="Kundhantering", command=app.cmd_open_customer_manager)
    menubar.add_cascade(label="Kund", menu=kund_menu)
    # Import
    import_menu = tk.Menu(menubar, tearoff=0)
    import_menu.add_command(label="Importera stämplar…", command=app.cmd_import_stamps)
    menubar.add_cascade(label="Import", menu=import_menu)
    return menubar
