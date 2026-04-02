# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Optional, Any, Dict, Tuple
try:
    import ttkbootstrap as ttk
except Exception:
    import tkinter.ttk as ttk  # type: ignore

# Lazy imports to avoid circular loads at import-time
try:
    from ..controllers.stamplar_controller import load_pdf, extract_stamps, StampObject, load_saved_links, load_all_saved_links_full, _bytes_to_image, clear_all_saved_links  # type: ignore
    try:
        from ..controllers.stamplar_controller import get_stamp_preview  # type: ignore
    except Exception:
        get_stamp_preview = None  # type: ignore
except Exception:
    load_pdf = None  # type: ignore
    extract_stamps = None  # type: ignore
    StampObject = object  # type: ignore
    get_stamp_preview = None  # type: ignore
    load_saved_links = None  # type: ignore
    load_all_saved_links_full = None  # type: ignore
    _bytes_to_image = None  # type: ignore
    clear_all_saved_links = None  # type: ignore

# Try import MiniArticleProvider as fallback
try:
    from ..services.articles_provider import MiniArticleProvider  # type: ignore
except Exception:
    try:
        from tplista_modern_full.services.articles_provider import MiniArticleProvider  # type: ignore
    except Exception:
        MiniArticleProvider = None  # type: ignore

# --- UI preference: how to render labels in combobox
#   'nr_only'  -> "artnr" (strict; skips rows without number)
#   'name_only'-> "Benämning" (fallback: artnr)
#   'nr_name'  -> "artnr – Benämning"
DISPLAY_COMBO_LABEL_MODE = 'nr_only'

class StampImportDialog(tk.Toplevel):
    """Visual + Grouped + Name (image-only left, fixed-size thumbnails @ 29x29)
    - Left: image-only list of grouped stamps; header '#0'='Stämpel', 'info'='Namn'
    - Right: Per-token rows with labels (Artikelnummer, Benämning) + a Combobox populated from the FULL price list
    - Prefetch tries app providers; if 0 items, falls back to MiniArticleProvider against SQLite directly
    - Exact nr==token preselects and fills name on the row
    - Comment format: 'Name; TOKEN1 + TOKEN2 + ...'
    """

    THUMB_SIZE: Tuple[int, int] = (29, 29)  # pixels
    THUMB_MODE: str = 'contain'  # 'contain' or 'cover'
    THUMB_BG = (255, 255, 255, 0)  # transparent background (RGBA)

    def __init__(self, app, on_import=None):
        super().__init__(master=app)
        self.app = app
        self.on_import = on_import
        self.title("Importera stämplar (Visual – Image Only)")
        self.resizable(True, True)
        self.transient(app)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self.bind("<Escape>", lambda e: self._on_cancel())

        # State
        self.pdf_path: Optional[str] = None
        self.page_count_var = tk.StringVar(value="–")
        self.status_var = tk.StringVar(value="Välj en PDF-fil för analys…")
        self.stamps: List[StampObject] = []
        self.groups: List[Dict[str, Any]] = []
        self._thumb_refs: List[Any] = []

        # Article cache (prefetched)
        self._all_articles: List[dict] = []
        self._all_numbers: List[str] = []
        self._nr_index: Dict[str, dict] = {}
        # labels for combobox display (now numbers only by default)
        self._all_labels: List[str] = []
        self._label_index: Dict[str, dict] = {}
        self._prefetch_log: List[str] = []

        # Global selections (persistent across group switching)
        # format: token_upper -> article_dict {'nr': '...', 'namn': '...', 'pris': ...}
        self.all_selections: Dict[str, dict] = {}
        
        # Stamp images (PIL Image objects)
        self.all_stamp_images: Dict[str, Any] = {}
        # Persistent cache for PhotoImage objects to prevent garbage collection
        self._photo_cache: List[Any] = []

        # Right pane (rows with labels + combobox)
        self._rows_frame = None
        self._row_combo_vars: List[tk.StringVar] = []
        self._row_combo_widgets: List[ttk.Combobox] = []
        self._row_nr_vars: List[tk.StringVar] = []
        self._row_name_vars: List[tk.StringVar] = []
        self._row_items: List[List[dict]] = []  # items per row (dicts)
        self.selected_map: Dict[int, Optional[dict]] = {}  # local mapping for current view (row index -> item)

        self._build_ui()
        self._center_on_parent()

        # NEW: Initial load of all articles and saved links
        self.after(50, self._initial_data_load)

    def _initial_data_load(self):
        """Laddar artiklar och sparade länkar direkt vid start."""
        try:
            self._prefetch_all_articles_with_fallback()
            self._load_saved_links_as_groups()
            
            # Rita ut direkt och sedan en extra gång för säkerhets skull
            self._populate_groups()
            self.update_idletasks()
            self.after(100, self._populate_groups)
            self.after(300, self._populate_groups)
            
            n_groups = len(self.groups)
            n_articles = len(self._all_articles)
            
            # Aktivera import-knappen om vi har laddat sparade stämplar
            if n_groups > 0:
                self.btn_import.configure(state="normal")
            
            if n_articles > 0:
                self.status_var.set(f"Redo. {n_groups} sparade kopplingar laddade. {n_articles} artiklar tillgängliga.")
            else:
                self.status_var.set(f"Varning: Inga artiklar laddades. Kontrollera databasen.")
        except Exception as e:
            self.status_var.set(f"Ett fel uppstod vid start: {e}")

    def _load_saved_links_as_groups(self):
        """Hämtar alla sparade länkar från DB och grupperar dem per stämpel."""
        if not load_all_saved_links_full: 
            return
        
        saved = load_all_saved_links_full(self.app)
        if not saved:
            return

        # Gruppera sparade rader efter group_label eller token
        groups_by_label: Dict[str, Dict[str, Any]] = {}
        
        for row in saved:
            token = str(row['token']).strip().upper()
            db_label = str(row.get('group_label') or "").strip()
            
            # NY LOGIK: Vi normaliserar etiketten så att den matchar sparningen
            if not db_label or "(okänd grupp)" in db_label.lower():
                label = token
            else:
                label = db_label.upper() # Tvinga till versaler för konsekvens
                
            name = row['article_name'] or ""
            nr = row['article_nr']
            img_data = row.get('stamp_image')
            
            if label not in groups_by_label:
                groups_by_label[label] = {
                    'label': label,
                    'tokens': [],
                    'name': name,
                    'rep_index': -1,
                    'is_saved': True,
                    'pil_img': None,
                    'annot_subj': row.get('annot_subj'),
                    'annot_name': row.get('annot_name')
                }
            
            # NYCKEL: Vi använder samma unika kombination som för urvalen
            selection_key = f"{label}_{token}"
            
            # Spara PIL-bilden om den finns
            if img_data and _bytes_to_image:
                try:
                    raw_bytes = bytes(img_data)
                    pil_img = _bytes_to_image(raw_bytes)
                    if pil_img:
                        # Spara bilden specifikt för denna kombination av grupp och token
                        self.all_stamp_images[selection_key] = pil_img
                        # Om gruppen inte har någon huvudbild än, använd denna
                        if not groups_by_label[label]['pil_img']:
                            groups_by_label[label]['pil_img'] = pil_img
                except Exception as e:
                    print(f"[IMG] Kunde inte ladda bild för {selection_key}: {e}")
            
            if token not in groups_by_label[label]['tokens']:
                groups_by_label[label]['tokens'].append(token)
            
            # För grupper med flera artiklar, bygg ett kombinerat namn om de skiljer sig
            existing_name = groups_by_label[label]['name']
            if name and existing_name and name != existing_name:
                if name not in existing_name:
                    groups_by_label[label]['name'] = f"{existing_name} + {name}"
            elif name and not existing_name:
                groups_by_label[label]['name'] = name
            
            # Spara kopplingen för högerfönstret
            article_dict = self._nr_index.get(nr.upper()) or {'artnr': nr, 'namn': name}
            article_dict = article_dict.copy()
            article_dict['group_label'] = label
            article_dict['raw_token'] = token
            # Spara metadata även på artikelnivå för säkerhet
            article_dict['annot_subj'] = row.get('annot_subj')
            article_dict['annot_name'] = row.get('annot_name')
            self.all_selections[selection_key] = article_dict

        new_groups = list(groups_by_label.values())
        self.groups = new_groups + self.groups
        
        # Vi nollställer _thumb_refs här, de kommer att fyllas i _populate_groups eller _build_thumbnails
        self._thumb_refs = [None] * len(self.groups)

    def _build_ui(self):
        pad = dict(padx=12, pady=8)
        header = ttk.Label(self, text="Importera stämplar (PDF)", font=("Segoe UI", 12, "bold"))
        header.grid(row=0, column=0, columnspan=5, sticky="w", **pad)

        ttk.Label(self, text="Vald fil:").grid(row=1, column=0, sticky="w", **pad)
        self.path_entry = ttk.Entry(self, width=60, state="readonly")
        self.path_entry.grid(row=1, column=1, columnspan=2, sticky="we", **pad)
        self.columnconfigure(1, weight=1)
        self.btn_browse = ttk.Button(self, text="Välj PDF…", command=self._on_browse)
        self.btn_browse.grid(row=1, column=3, sticky="e", **pad)

        ttk.Label(self, text="Sidor:").grid(row=2, column=0, sticky="w", **pad)
        ttk.Label(self, textvariable=self.page_count_var).grid(row=2, column=1, sticky="w", **pad)
        ttk.Label(self, textvariable=self.status_var, foreground="#666").grid(row=3, column=0, columnspan=5, sticky="we", **pad)

        # Left: grouped visual list (Hybrid mode: images + stable columns)
        self.tree = ttk.Treeview(self, columns=("name", "status"), show="tree headings", height=18)
        self.tree.heading('#0', text='Bild', anchor='center')
        self.tree.heading("name", text="Benämning", anchor='w')
        self.tree.heading("status", text="Status", anchor='center')
        
        self.tree.column('#0', width=100, minwidth=80, stretch=False, anchor='w')
        self.tree.column('name', width=330, stretch=True, anchor='w')
        self.tree.column('status', width=90, stretch=False, anchor='center')
        
        try:
            style = ttk.Style()
            style.configure("GroupedStampTV", rowheight=40)
            self.tree.configure(style="GroupedStampTV")
        except Exception:
            pass
        tree_scroll_y = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=tree_scroll_y.set)
        self.tree.grid(row=4, column=0, columnspan=2, sticky="nsew", padx=(12, 0), pady=(4, 8))
        tree_scroll_y.grid(row=4, column=2, sticky="ns", padx=(0, 8), pady=(4, 8))
        self.rowconfigure(4, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self._on_group_selected)

        # Right: Articles with labels + combobox per row
        right = ttk.Frame(self)
        right.grid(row=4, column=3, columnspan=2, sticky="nsew", padx=(0, 12), pady=(4, 8))
        right.rowconfigure(2, weight=1)
        right.columnconfigure(0, weight=1)

        a_box = ttk.Labelframe(right, text="Artiklar (för vald stämpel)")
        a_box.grid(row=1, column=0, sticky="nsew")
        right.rowconfigure(1, weight=1)

        # Header grid: Artikelnummer | Benämning | Välj ur prislista
        header_grid = ttk.Frame(a_box)
        header_grid.pack(fill='x', padx=8, pady=(8, 2))
        h1 = ttk.Label(header_grid, text="Artikelnummer", anchor='w')
        h2 = ttk.Label(header_grid, text="Benämning", anchor='w')
        h3 = ttk.Label(header_grid, text="Välj ur prislista", anchor='w')
        header_grid.columnconfigure(0, weight=0)
        header_grid.columnconfigure(1, weight=1)
        header_grid.columnconfigure(2, weight=1)
        h1.grid(row=0, column=0, sticky='w', padx=(0, 8))
        h2.grid(row=0, column=1, sticky='w', padx=(0, 8))
        h3.grid(row=0, column=2, sticky='w')

        # Scrollable rows
        canvas = tk.Canvas(a_box, borderwidth=0, highlightthickness=0)
        vsb = ttk.Scrollbar(a_box, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        rows_frame = ttk.Frame(canvas)
        self._rows_frame = rows_frame
        win = canvas.create_window((0, 0), window=rows_frame, anchor="nw")

        def _on_frame_config(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
            try:
                canvas_width = canvas.winfo_width()
                canvas.itemconfigure(win, width=canvas_width)
            except Exception:
                pass

        rows_frame.bind("<Configure>", _on_frame_config)
        canvas.bind('<Configure>', _on_frame_config)

        # Bottom buttons
        btns = ttk.Frame(self)
        btns.grid(row=5, column=0, columnspan=5, sticky="we", **pad)
        
        # New Refresh and Clear buttons
        self.btn_refresh = ttk.Button(btns, text="🔄 Uppdatera lista", command=self._initial_data_load)
        self.btn_refresh.grid(row=0, column=0, sticky="w")
        
        self.btn_clear = ttk.Button(btns, text="🗑️ Rensa bibliotek", command=self._on_clear_library)
        self.btn_clear.grid(row=0, column=1, sticky="w", padx=(8, 0))
        
        self.btn_import = ttk.Button(btns, text="Importera", command=self._on_import, state="disabled")
        self.btn_import.grid(row=0, column=3, padx=(0, 8), sticky="e")
        self.btn_cancel = ttk.Button(btns, text="Avbryt", command=self._on_cancel)
        self.btn_cancel.grid(row=0, column=4, sticky="e")
        btns.columnconfigure(2, weight=1) # Spacer (updated index from 1 to 2)

    def _center_on_parent(self):
        try:
            self.update_idletasks()
            if self.app is None:
                return
            pw = self.app.winfo_width()
            ph = self.app.winfo_height()
            px = self.app.winfo_rootx()
            py = self.app.winfo_rooty()
            w = max(1120, int(pw * 0.85))
            h = max(640, int(ph * 0.75))
            x = px + (pw - w) // 2
            y = py + (ph - h) // 2
            self.geometry(f"{w}x{h}+{x}+{y}")
        except Exception:
            pass

    # --------------------- Actions ---------------------
    def _on_browse(self):
        if load_pdf is None or extract_stamps is None:
            messagebox.showwarning("Import", "Controllern för stämpelimport är inte tillgänglig ännu.")
            return
        initial_dir = os.getcwd()
        try:
            if getattr(self.app, 'storage_root', None):
                initial_dir = self.app.storage_root
        except Exception:
            pass
        path = filedialog.askopenfilename(
            title="Välj PDF med stämplar",
            filetypes=(("PDF-filer", "*.pdf"), ("Alla filer", "*.*")),
            initialdir=initial_dir,
        )
        if not path:
            return
        self._load_pdf_and_scan(path)

    def _load_pdf_and_scan(self, path: str):
        try:
            reader = load_pdf(path)  # type: ignore
            try:
                page_count = len(getattr(reader, 'pages', []))
                self.page_count_var.set(str(page_count))
            except Exception:
                self.page_count_var.set("?")

            self.pdf_path = path
            self.path_entry.configure(state="normal")
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, path)
            self.path_entry.configure(state="readonly")

            stamps: List[StampObject] = extract_stamps(reader)  # type: ignore
            self.stamps = stamps
            self._build_groups()
            self._build_thumbnails()
            self._populate_groups()

            # Prefetch ALL articles now so dropdowns are always populated
            self._prefetch_all_articles_with_fallback()

            self.status_var.set(f"Hittade {len(self.groups)} stämpel-typer • Laddade {len(self._all_articles)} artiklar.")
            self.btn_import.configure(state=("normal" if self.pdf_path else "disabled"))
        except Exception as e:
            messagebox.showerror("Importera stämplar", f"Kunde inte läsa PDF: {e}")
            self.status_var.set("Fel vid läsning av PDF.")

    def _prefetch_all_articles_with_fallback(self):
        """Hämtar alla artiklar från appens provider och indexerar dem för snabb uppslagning."""
        arts = []
        db_path = getattr(self.app, 'db_path', 'data/tplista.db')
        active_pl = None
        try:
            from .. import db as _dbm  # type: ignore
            try:
                with _dbm.open_conn(db_path) as con:
                    active_pl = _dbm.get_active_price_list(con)
            except Exception:
                active_pl = getattr(self.app, 'default_price_list', None)
        except Exception:
            active_pl = getattr(self.app, 'default_price_list', None)

        if MiniArticleProvider is not None:
            try:
                provider = MiniArticleProvider(db_path=db_path, default_price_list=active_pl)
                arts = provider.get_all() or []
            except Exception:
                arts = []

        if not arts:
            try:
                fn = getattr(self.app, 'all_articles_provider', None)
                if callable(fn):
                    arts = fn() or []
            except Exception:
                arts = []
        if not arts:
            try:
                svc = getattr(self.app, 'article_service', None)
                if svc is not None:
                    for mn in ('get_all', 'all', 'list', 'list_all', 'fetch_all', 'load_all', 'get_all_articles', 'list_articles'):
                        m = getattr(svc, mn, None)
                        if callable(m):
                            arts = m() or []
                            if arts:
                                break
            except Exception:
                arts = []
        if not arts:
            try:
                fn = getattr(self.app, 'find_articles', None)
                if callable(fn):
                    arts = fn('') or []
            except Exception:
                arts = []

        # Normalize/index: prefer explicit 'artnr' + 'name'
        all_items: List[dict] = []
        for it in (arts or []):
            try:
                if isinstance(it, dict):
                    artnr = it.get('artnr') or it.get('nr') or it.get('code') or it.get('article_no') or it.get('artikelnummer') or ''
                    name  = it.get('name') or it.get('namn') or it.get('benamning') or it.get('benämning') or ''
                    price = it.get('pris') or it.get('price') or 0
                elif isinstance(it, (list, tuple)):
                    artnr = it[0] if len(it) > 0 else ''
                    name  = it[1] if len(it) > 1 else ''
                    price = it[2] if len(it) > 2 else 0
                else:
                    artnr = getattr(it, 'artnr', '') or getattr(it, 'nr', '') or getattr(it, 'code', '')
                    name  = getattr(it, 'name', '') or getattr(it, 'namn', '')
                    price = getattr(it, 'pris', 0) or getattr(it, 'price', 0)
                if artnr:  # STRICT: only keep rows with a number (so combobox lists only numbers)
                    all_items.append({'nr': str(artnr), 'namn': str(name or ''), 'pris': float(price or 0)})
            except Exception:
                continue
        # Sort by nr for numeric-first UX in nr-only mode
        all_items.sort(key=lambda d: d.get('nr',''))
        self._all_articles = all_items
        self._all_numbers = [d['nr'] for d in all_items]
        self._nr_index = {d['nr'].strip().upper(): d for d in all_items}

        # Build label list per UI preference
        labels: List[str] = []
        label_map: Dict[str, dict] = {}
        for d in all_items:
            nr = (d.get('nr') or '').strip()
            nm = (d.get('namn') or '').strip()
            # Etikett för combobox: Nummer - Namn
            lbl = f"{nr} - {nm}" if nm else nr
            if not lbl:
                continue
            labels.append(lbl)
            up = lbl.upper()
            if up not in label_map:
                label_map[up] = d
        self._all_labels = labels
        self._label_index = label_map

    # --------------------- Grouping & thumbnails ---------------------
    def _split_name_and_tokens(self, text: str) -> Tuple[str, str]:
        if not text:
            return ('', '')
        parts = text.split(';', 1)
        if len(parts) == 2:
            return (parts[0].strip(), parts[1].strip())
        return ('', text.strip())

    def _normalize_tokens(self, tokens_part: str) -> List[str]:
        tokens = []
        seen = set()
        for part in (tokens_part or '').split('+'):
            t = part.strip().upper()
            if ',' in t:
                t = t.split(',', 1)[0].strip()
            if not t:
                continue
            if t not in seen:
                tokens.append(t)
                seen.add(t)
        return tokens
    
    def _parse_pairs(self, tokens_part: str) -> Tuple[List[str], Dict[str, str]]:
        tokens: List[str] = []
        prefill: Dict[str, str] = {}
        seen = set()
        for part in (tokens_part or '').split('+'):
            p = part.strip()
            if not p:
                continue
            if ',' in p:
                left, right = p.split(',', 1)
                tok = left.strip().upper()
                nr = right.strip().upper()
                if tok and tok not in seen:
                    tokens.append(tok)
                    seen.add(tok)
                if tok and nr:
                    prefill[tok] = nr
            else:
                tok = p.strip().upper()
                if tok and tok not in seen:
                    tokens.append(tok)
                    seen.add(tok)
        return tokens, prefill

    def _build_groups(self):
        groups: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for idx, s in enumerate(self.stamps):
            raw = getattr(s, 'content', '') or ''
            name, tokens_part = self._split_name_and_tokens(raw)
            tokens, prefill = self._parse_pairs(tokens_part)
            if not tokens:
                if raw.strip():
                    tokens = [raw.strip().upper()]
                else:
                    tokens = [f"SIDA {getattr(s,'page',0)+1}"]
            
            tokens_label = ' + '.join(tokens)
            # NY LOGIK: Vi tvingar alla etiketter till versaler för att undvika casing-fel vid sparning/laddning
            group_key = f"{name}; {tokens_label}" if name else tokens_label
            group_key = group_key.strip().upper()
            
            if group_key not in groups:
                groups[group_key] = {
                    'label': group_key, 
                    'tokens': tokens, 
                    'name': name, 
                    'rep_index': idx,
                    'annot_subj': getattr(s, 'annot_subj', None),
                    'annot_name': getattr(s, 'annot_name', None),
                    'prefill': prefill
                }
                order.append(group_key)
            else:
                if not groups[group_key].get('name') and name:
                    groups[group_key]['name'] = name
        
        # Preserve existing (saved) groups
        saved_groups = [g for g in self.groups if g.get('is_saved')]
        self.groups = saved_groups + [groups[k] for k in order]

    def _build_thumbnails(self):
        # Vi vill bygga thumbnails för alla grupper som har en representation i PDF:en,
        # även om de redan är sparade, för att säkerställa att vi har en aktuell bild.
        try:
            from PIL import Image, ImageTk, ImageOps
        except Exception:
            return
        
        W, H = self.THUMB_SIZE
        for i, g in enumerate(self.groups):
            rep_idx = g.get('rep_index', -1)
            if rep_idx == -1:
                # Om det är en sparad grupp utan PDF-representation, se till att vi har plats i listan
                while len(self._thumb_refs) <= i:
                    self._thumb_refs.append(None)
                continue
                
            try:
                rep = self.stamps[rep_idx]
                if get_stamp_preview and getattr(rep, 'bbox', None) and self.pdf_path is not None:
                    pil_img = get_stamp_preview(self.pdf_path, rep.page, rep.bbox)
                    if pil_img:
                        # NY LOGIK: Spara bilden med samma unika nyckel som används för urval (ALLTID UPPERCASE)
                        label = str(g.get('label', '')).strip().upper()
                        for tok in g.get('tokens', []):
                            tok_up = tok.strip().upper()
                            selection_key = f"{label}_{tok_up}"
                            self.all_stamp_images[selection_key] = pil_img
                        
                        # Skapa thumbnail för trädet
                        pil_thumb = pil_img.copy()
                        pil_thumb.thumbnail((W, H), Image.LANCZOS)
                        img = ImageTk.PhotoImage(pil_thumb)
                        
                        # Spara referens
                        while len(self._thumb_refs) <= i:
                            self._thumb_refs.append(None)
                        self._thumb_refs[i] = img
                        self._photo_cache.append(img)
            except Exception as e:
                print(f"[UI] Fel vid skapande av thumbnail {i}: {e}")

    def _populate_groups(self):
        # Rensa alla rader
        for iid in self.tree.get_children(""):
            self.tree.delete(iid)
            
        # Rensa gammal cache
        self._photo_cache.clear()
        try:
            from PIL import Image, ImageTk
        except ImportError:
            print("[UI] PIL saknas, kan inte visa bilder.")
            return

        # Lägg till grupperna
        for i, g in enumerate(self.groups):
            try:
                # NY LOGIK: Om name saknas, använd label (som innehåller tokens)
                info_name = str(g.get('name', '') or g.get('label', ''))
                is_saved = bool(g.get('is_saved', False))
                status_text = "Sparad" if is_saved else "Ny"
                
                # Hämta eller skapa bild-objektet
                img = None
                
                # 1. Kolla om vi har en förgenererad thumbnail
                if i < len(self._thumb_refs) and self._thumb_refs[i]:
                    img = self._thumb_refs[i]
                # 2. Om det är en sparad grupp, skapa bilden från PIL-objektet nu
                elif is_saved and g.get('pil_img'):
                    try:
                        pil_img = g['pil_img'].copy()
                        pil_img.thumbnail(self.THUMB_SIZE, Image.LANCZOS)
                        img = ImageTk.PhotoImage(pil_img)
                        # Spara i cache så att den inte försvinner och i _thumb_refs för snabbhet
                        self._photo_cache.append(img)
                        # Se till att _thumb_refs är tillräckligt lång
                        while len(self._thumb_refs) <= i:
                            self._thumb_refs.append(None)
                        self._thumb_refs[i] = img
                    except Exception as e:
                        print(f"[UI] Fel vid skapande av thumbnail för sparad grupp: {e}")
                
                # Om ingen bild finns för sparade stämplar, visa en ikon
                icon_text = "" if img else ("📁" if is_saved else "❓")
                
                # VIKTIGT: Spara en referens till bilden i widgeten för att undvika GC
                item_id = self.tree.insert(
                    '', 
                    'end', 
                    text=icon_text, 
                    image=img if img else '',
                    values=(info_name, status_text)
                )
                
                # Dubbel säkerhet för att behålla bilden i minnet
                if img:
                    if not hasattr(self.tree, '_img_refs'):
                        self.tree._img_refs = {}
                    self.tree._img_refs[item_id] = img
                    
            except Exception as e:
                print(f"[UI] Fel vid ifyllning av rad {i}: {e}")
                continue
        
        self.tree.update_idletasks()

    # --------------------- Right: rows with labels + combobox ---------------------
    def _on_group_selected(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        if not (0 <= idx < len(self.groups)):
            return
        g = self.groups[idx]
        tokens = g['tokens']
        # Vi skickar med gruppens etikett så att den kan sparas ner för varje artikel i gruppen
        self._populate_rows_from_tokens(tokens, group_label=g.get('label'))
        
        # Om det är en sparad grupp kan vi visa en status för användaren
        if g.get('is_saved'):
            self.status_var.set(f"Visar sparad koppling för '{g['label']}'.")
        elif self.pdf_path:
            self.status_var.set(f"Visar stämpel från PDF: '{g['label']}'.")

    def _populate_rows_from_tokens(self, tokens: List[str], group_label: Optional[str] = None):
        if self._rows_frame is None:
            return
        
        # Tvinga grupp-etikett till versaler för konsekvens
        g_lab_up = str(group_label or "").strip().upper() if group_label else None
        prefill_map: Dict[str, str] = {}
        if g_lab_up:
            for g in self.groups:
                if g.get('label') == g_lab_up and g.get('prefill'):
                    prefill_map = g.get('prefill') or {}
                    break
        missing_prefills: List[str] = []

        # clear existing rows
        for w in list(self._rows_frame.children.values()):
            try:
                w.destroy()
            except Exception:
                pass
        self._row_combo_vars.clear()
        self._row_combo_widgets.clear()
        self._row_nr_vars.clear()
        self._row_name_vars.clear()
        self._row_items.clear()
        self.selected_map = {} # Local row mapping for this view

        # grid config
        self._rows_frame.columnconfigure(0, weight=0)
        self._rows_frame.columnconfigure(1, weight=1)
        self._rows_frame.columnconfigure(2, weight=1)

        for i, token in enumerate(tokens):
            tok_up = (token or '').strip().upper()

            # labels (nr + namn)
            nr_var = tk.StringVar(value=token)
            name_var = tk.StringVar(value="")
            self._row_nr_vars.append(nr_var)
            self._row_name_vars.append(name_var)
            ttk.Label(self._rows_frame, textvariable=nr_var, anchor='w').grid(row=i, column=0, sticky='w', padx=(8, 8), pady=4)
            ttk.Label(self._rows_frame, textvariable=name_var, anchor='w').grid(row=i, column=1, sticky='w', padx=(0, 8), pady=4)

            # use pre-fetched ALL articles for dropdown values (numbers only)
            values = list(self._all_labels)
            var = tk.StringVar(value='')
            combo = ttk.Combobox(self._rows_frame, textvariable=var, values=values, state='readonly')
            combo.grid(row=i, column=2, sticky='we', padx=(0, 8), pady=2)
            self._row_combo_vars.append(var)
            self._row_combo_widgets.append(combo)

            # 1. Check if we already have a selection for this token in all_selections
            selection_key = f"{g_lab_up}_{tok_up}" if g_lab_up else tok_up
            item = self.all_selections.get(selection_key)
            
            # 2. Fallback: preselect exact match by article number
            if not item and tok_up in self._nr_index:
                item = self._nr_index[tok_up]
                # Vi vill inte spara den i all_selections automatiskt här
                # eftersom det kan orsaka oönskade sparningar av fel artiklar.
            
            # 3. Prefill via kommentarer: tok_up -> artikelnummer
            if not item and prefill_map:
                nr_prefill = prefill_map.get(tok_up)
                if nr_prefill:
                    nr_cand = str(nr_prefill).strip().upper()
                    art = self._nr_index.get(nr_cand)
                    if not art:
                        nr_cand2 = "".join(nr_cand.split())
                        if nr_cand2 != nr_cand:
                            art = self._nr_index.get(nr_cand2)
                    if art:
                        item = art
                    else:
                        missing_prefills.append(nr_cand)
                        nr_var.set(nr_cand)

            if item:
                # Se till att item har rätt group_label och raw_token
                item = item.copy()
                if g_lab_up and not item.get('group_label'):
                    item['group_label'] = g_lab_up
                if not item.get('raw_token'):
                    item['raw_token'] = tok_up
                self.all_selections[selection_key] = item

                nr = str(item.get('artnr') or item.get('code') or item.get('nr') or '').strip()
                nm = str(item.get('namn') or item.get('name') or '').strip()
                try:
                    # Vi försöker hitta etiketten som matchar numret
                    label_to_set = next((l for l in values if l.startswith(nr + " -") or l == nr), nr)
                    combo.set(label_to_set)
                except Exception:
                    pass
                name_var.set(nm or nr)
                # NY LOGIK: Visa artikelnumret istället för den tekniska token om vi har en koppling
                nr_var.set(nr or token)
                self.selected_map[i] = item

            def _on_sel(event, row=i, name_var=name_var, nr_var=nr_var, tok_up=tok_up, g_lab=g_lab_up):
                try:
                    sel_label = (self._row_combo_vars[row].get() or '').strip()
                    found = self._label_index.get(sel_label.strip().upper())
                    
                    selection_key = f"{g_lab}_{tok_up}" if g_lab else tok_up
                    
                    if found:
                        found = found.copy()
                        if g_lab:
                            found['group_label'] = g_lab
                        found['raw_token'] = tok_up
                        
                        # Update local map
                        self.selected_map[row] = found
                        # Update GLOBAL map
                        self.all_selections[selection_key] = found
                        
                        nr = str(found.get('artnr') or found.get('code') or found.get('nr') or '').strip()
                        nm = str(found.get('namn') or found.get('name') or found.get('artnr') or '').strip()
                        name_var.set(nm)
                        nr_var.set(nr)
                    else:
                        self.selected_map[row] = None
                        self.all_selections.pop(selection_key, None)
                        name_var.set("")
                        nr_var.set(tok_up)
                except Exception:
                    selection_key = f"{g_lab}_{tok_up}" if g_lab else tok_up
                    self.selected_map[row] = None
                    self.all_selections.pop(selection_key, None)
                    name_var.set("")

            combo.bind('<<ComboboxSelected>>', _on_sel)
        
        if missing_prefills:
            uniq = sorted({x for x in missing_prefills if x})
            if uniq:
                self.status_var.set(f"{len(uniq)} artikelnummer i kommentarer saknas i prislistan: {', '.join(uniq[:4])}{'…' if len(uniq) > 4 else ''}")

    def _on_clear_library(self):
        """Callback för att rensa hela stämpelbiblioteket."""
        if not clear_all_saved_links:
            return
            
        ans = messagebox.askyesno(
            "Rensa bibliotek", 
            "Är du säker på att du vill rensa hela stämpelbiblioteket?\nDetta går inte att ångra."
        )
        if ans:
            if clear_all_saved_links(self.app):
                # Rensa lokala listor
                self.groups = [g for g in self.groups if not g.get('is_saved')]
                self.all_selections.clear()
                self.all_stamp_images.clear()
                
                # Uppdatera UI
                self._populate_groups()
                # Rensa högerfönstret
                if self._rows_frame:
                    for w in list(self._rows_frame.children.values()):
                        w.destroy()
                
                self.status_var.set("Stämpelbiblioteket har rensats.")
                messagebox.showinfo("Rensa bibliotek", "Biblioteket har rensats.")
            else:
                messagebox.showerror("Rensa bibliotek", "Kunde inte rensa biblioteket. Se loggen för detaljer.")

    # --------------------- Import / Cancel ---------------------
    def _on_import(self):
        if callable(self.on_import):
            try:
                all_keys = list(self.all_selections.keys())
                idx_map = {i: self.all_selections[k] for i, k in enumerate(all_keys)}
                
                # NY LOGIK: Vi skickar med de faktiska tokens (inte de kombinerade nycklarna)
                # så att databasen blir ren och korrekt.
                raw_tokens = []
                for key in all_keys:
                    item = self.all_selections.get(key)
                    if item and item.get('raw_token'):
                        raw_tokens.append(item['raw_token'])
                    else:
                        parts = key.rsplit('_', 1)
                        raw_tokens.append(parts[-1] if len(parts) > 1 else key)
                
                import_images = {}
                import_meta = {}
                for i, key in enumerate(all_keys):
                    item = self.all_selections.get(key)
                    if item:
                        # Hitta vilken grupp denna nyckel hör till för att få metadata
                        # (Nyckeln är oftast "GroupLabel_Token")
                        g_label = item.get('group_label')
                        if g_label:
                            for g in self.groups:
                                if g.get('label') == g_label:
                                    import_meta[i] = { # Använd index 'i' som matchar idx_map
                                        'subj': g.get('annot_subj'),
                                        'name': g.get('annot_name')
                                    }
                                    break
                    
                    # För bilder använder controllern f"{gl}_{token}" så vi kan behålla de gamla nycklarna där,
                    # men vi kan också skicka med dem per index för extra säkerhet.
                    if key in self.all_stamp_images:
                        import_images[key] = self.all_stamp_images[key]
                    else:
                        parts = key.rsplit('_', 1)
                        raw_token = parts[-1] if len(parts) > 1 else key
                        if raw_token in self.all_stamp_images:
                            import_images[key] = self.all_stamp_images[raw_token]
                
                # Vi skickar raw_tokens istället för all_keys som tokens-lista
                # och inkluderar metadata (indexerad per rad)
                self.on_import(self.app, self.pdf_path or "", idx_map, None, raw_tokens, import_images, import_meta)
            except Exception as e:
                print(f"[UI] Fel vid förberedelse av import: {e}")
                try:
                    self.on_import(self.app, self.pdf_path or "", self.all_selections)
                except TypeError:
                    self.on_import(self.pdf_path or "")  # type: ignore
        self.destroy()

    def _on_cancel(self):
        self.destroy()

__all__ = ["StampImportDialog"]
