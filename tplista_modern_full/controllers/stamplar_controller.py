# -*- coding: utf-8 -*-
"""
controllers/stamplar_controller.py (patched v10 – Fix multi-page extract + stable annotation merge)
- FIX: extract_stamps() returnerade inuti första sidloopen; nu processar den alla sidor och returnerar sist.
- FIX: annoteringsutvinning kördes inuti sidloopen; nu körs den en gång och läggs till efter textträffar.
- Övrigt: oförändrat jämfört med v9 (sticky selections + robust fallback).
"""
from __future__ import annotations
import os, re, sqlite3
from dataclasses import dataclass
from typing import List, Optional, Tuple, Literal, Dict
from tkinter import filedialog, messagebox
try:
    from pypdf import PdfReader  # type: ignore
except Exception:
    try:
        from PyPDF2 import PdfReader  # type: ignore
    except Exception:
        PdfReader = None  # type: ignore
try:
    from ..services.diagnostics import diag_log as _diag
except Exception:
    def _diag(app, level, msg, **kw):
        pass

StampType = Literal["text", "circle", "rect", "line", "unknown"]

@dataclass
class StampObject:
    type: StampType
    page: int
    content: Optional[str] = None
    bbox: Optional[Tuple[float, float, float, float]] = None
    meta: Optional[dict] = None
    annot_subj: Optional[str] = None
    annot_name: Optional[str] = None

    def display_tuple(self) -> Tuple[str, str, str, str]:
        t = self.type.capitalize()
        c = self.content or "-"
        p = str(self.page + 1)
        if self.bbox:
            x0, y0, x1, y1 = self.bbox
            pos = "({:.1f}, {:.1f}, {:.1f}, {:.1f})".format(x0, y0, x1, y1)
        else:
            pos = "-"
        return (t, c, p, pos)

def clear_all_saved_links(app) -> bool:
    """Rensar alla sparade stämpelkopplingar från databasen."""
    dbp = _db_path(app)
    if not os.path.isfile(dbp):
        return True
    try:
        with sqlite3.connect(dbp) as con:
            con.execute("DELETE FROM stamp_links")
            con.commit()
        _log_success(app, "Stämpelbiblioteket har rensats.")
        return True
    except Exception as e:
        _log_error(app, f"Kunde inte rensa stämpelbiblioteket: {e}")
        return False

__all__ = [
    "open_import_dialog",
    "load_pdf",
    "extract_stamps",
    "StampObject",
    "get_stamp_preview",
    "load_saved_links",
    "load_all_saved_links_full",
    "clear_all_saved_links",
    "_bytes_to_image",
]

_SQL_CREATE = (
    "CREATE TABLE IF NOT EXISTS stamp_links (\n"
    " id INTEGER PRIMARY KEY AUTOINCREMENT,\n"
    " project_id INTEGER,\n"
    " pdf_path TEXT,\n"
    " group_label TEXT,\n"
    " token TEXT,\n"
    " article_nr TEXT NOT NULL,\n"
    " article_name TEXT,\n"
    " stamp_image BLOB,\n"
    " updated_at TEXT DEFAULT CURRENT_TIMESTAMP\n"
    ")"
)

def _db_path(app) -> str:
    try:
        p = getattr(app, 'db_path', None)
        if p:
            return p
    except Exception:
        pass
    return os.path.join(os.getcwd(), 'data', 'tplista.db')

def _image_to_bytes(img) -> Optional[bytes]:
    if img is None:
        return None
    try:
        import io
        from PIL import Image
        # Konvertera till RGBA för att behålla transparens och undvika färgfel
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception as e:
        print(f"[IMG] Fel vid konvertering: {e}")
        return None

def _bytes_to_image(data: bytes):
    if not data:
        return None
    try:
        import io
        from PIL import Image
        return Image.open(io.BytesIO(data))
    except Exception as e:
        print(f"[IMG] Fel vid konvertering från bytes: {e}")
        return None

def _ensure_table(con: sqlite3.Connection) -> None:
    """Säkerställer att tabellen stamp_links finns och har rätt kolumner."""
    try:
        # Skapa tabellen med bas-kolumner om den inte finns
        con.execute(
            "CREATE TABLE IF NOT EXISTS stamp_links ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "token TEXT, "
            "article_nr TEXT NOT NULL, "
            "article_name TEXT, "
            "updated_at TEXT DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
        
        # Kolla befintliga kolumner
        cur = con.execute("PRAGMA table_info(stamp_links)")
        cols = {r[1].lower() for r in cur.fetchall()}
        
        # Lista på kolumner vi vill ha
        needed = [
            ("stamp_image", "BLOB"),
            ("group_label", "TEXT"),
            ("pdf_path", "TEXT"),
            ("project_id", "INTEGER"),
            ("annot_subj", "TEXT"),
            ("annot_name", "TEXT")
        ]
        
        for col_name, col_type in needed:
            if col_name.lower() not in cols:
                try:
                    con.execute(f"ALTER TABLE stamp_links ADD COLUMN {col_name} {col_type}")
                except Exception as e:
                    print(f"[DB] Kunde inte lägga till kolumn {col_name}: {e}")
                    
        # VIKTIGT: Vi tar bort UNIQUE constraint på token om det fanns förut.
        # SQLite tillåter inte att man tar bort constraints direkt, 
        # men vi kan hantera det i vår UPDATE/INSERT logik istället genom att vara mer specifika.
        
    except Exception as e:
        print(f"[DB] Fel vid tabell-validering: {e}")

def _save_links_global(app, *, sel_map: Dict[Any, dict], tokens: List[str], images: Optional[Dict[str, Any]] = None, meta: Optional[Dict[str, Dict[str, str]]] = None) -> int:
    if not sel_map:
        return 0
        
    dbp = _db_path(app)
    os.makedirs(os.path.dirname(dbp), exist_ok=True)
    n = 0
    
    # Förbered bilder som rena bytes (vi behåller dem som PIL-bilder i images-dicten)
    # för att kunna matcha mot de sammansatta nycklarna i loopen nedan.

    try:
        with sqlite3.connect(dbp) as con:
            con.execute('PRAGMA journal_mode=WAL;')
            _ensure_table(con)
            
            for idx_key, item in sel_map.items():
                try:
                    if not item: continue
                    
                    # Konvertera index till token
                    try:
                        idx = int(idx_key)
                        token = str(tokens[idx] if 0 <= idx < len(tokens) else idx_key).strip().upper()
                    except (ValueError, TypeError):
                        token = str(idx_key).strip().upper()
                    
                    nr = str(item.get('artnr') or item.get('code') or item.get('nr') or '').strip()
                    nm = str(item.get('namn') or item.get('name') or '').strip()
                    if not nr: continue
                    
                    gl = str(item.get('group_label') or token).strip().upper()
                    
                    # NY LOGIK: Hämta metadata (Subj/Name) om det finns
                    subj = None
                    annot_name = None
                    if meta and idx_key in meta:
                        subj = meta[idx_key].get('subj')
                        annot_name = meta[idx_key].get('name')
                    
                    # NY LOGIK: Hitta bilddata baserat på både grupp och token
                    img_data = None
                    if images:
                        # 1. Prova sammansatt nyckel (Grupp_Token)
                        selection_key = f"{gl}_{token}"
                        img_obj = images.get(selection_key)
                        # 2. Prova bara token (bakåtkompatibilitet)
                        if img_obj is None:
                            img_obj = images.get(token)
                        # 3. Prova index (om det skickats med så)
                        if img_obj is None and idx_key in images:
                            img_obj = images[idx_key]
                        
                        if img_obj:
                            img_data = _image_to_bytes(img_obj)
                            if img_data:
                                img_data = sqlite3.Binary(img_data)
                    
                    if img_data:
                        _diag(app, 'DEBUG', 'saving_with_image', data={'token': token, 'group': gl, 'size': len(img_data)})
                    else:
                        _diag(app, 'DEBUG', 'saving_without_image', data={'token': token, 'group': gl})
                        
                    # NY LOGIK: Vi identifierar en unik koppling genom kombinationen (group_label, token)
                    # Vi uppdaterar även metadata om den skickas med
                    cur = con.execute(
                        "UPDATE stamp_links SET article_nr=?, article_name=?, "
                        "stamp_image=COALESCE(?, stamp_image), "
                        "annot_subj=COALESCE(?, annot_subj), "
                        "annot_name=COALESCE(?, annot_name), "
                        "updated_at=CURRENT_TIMESTAMP "
                        "WHERE group_label=? AND token=?", 
                        (nr, nm, img_data, subj, annot_name, gl, token)
                    )
                    
                    if cur.rowcount == 0:
                        con.execute(
                            "INSERT INTO stamp_links (token, article_nr, article_name, group_label, stamp_image, annot_subj, annot_name) VALUES (?,?,?,?,?,?,?)",
                            (token, nr, nm, gl, img_data, subj, annot_name)
                        )
                    n += 1
                except Exception as e:
                    _log_error(app, f"Kunde inte spara stämpel {idx_key}: {e}")
                    continue
            con.commit()
    except Exception as e:
        _log_error(app, f"Databasfel vid sparning: {e}")
        return 0
        
    return n

def load_saved_links(app, *, tokens: Optional[List[str]] = None) -> Dict[str, str]:
    """Hämtar sparade kopplingar (token -> artikel_nr)."""
    dbp = _db_path(app)
    if not os.path.isfile(dbp):
        return {}
    try:
        with sqlite3.connect(dbp) as con:
            con.row_factory = sqlite3.Row
            cur = con.execute("SELECT token, article_nr FROM stamp_links")
            rows = cur.fetchall()
            out = {str(r["token"]): str(r["article_nr"]) for r in rows}
            if tokens:
                tset = {t.strip().upper() for t in tokens}
                out = {k: v for k, v in out.items() if k.strip().upper() in tset}
            return out
    except Exception as e:
        _diag(app, 'WARN', 'load_saved_links_failed', data={'error': str(e)})
        return {}

def load_all_saved_links_full(app) -> List[dict]:
    """Hämtar alla sparade stämpelkopplingar med de kolumner som faktiskt finns."""
    dbp = _db_path(app)
    if not os.path.isfile(dbp):
        return []
    try:
        with sqlite3.connect(dbp) as con:
            con.row_factory = sqlite3.Row
            # Säkerställ att tabellen har alla kolumner
            _ensure_table(con)
            # Kolla vilka kolumner som faktiskt finns för att undvika krasch
            cur = con.execute("PRAGMA table_info(stamp_links)")
            cols = {r[1].lower() for r in cur.fetchall()}
            
            # Bygg SQL dynamiskt
            fields = ["token", "article_nr", "article_name"]
            if "group_label" in cols: fields.append("group_label")
            if "stamp_image" in cols: fields.append("stamp_image")
            if "updated_at" in cols: fields.append("updated_at")
            if "annot_subj" in cols: fields.append("annot_subj")
            if "annot_name" in cols: fields.append("annot_name")
            
            sql = f"SELECT {', '.join(fields)} FROM stamp_links"
            if "updated_at" in cols:
                sql += " ORDER BY updated_at DESC"
                
            cur = con.execute(sql)
            return [dict(r) for r in cur.fetchall()]
    except Exception as e:
        _diag(app, 'WARN', 'load_all_saved_links_full_failed', data={'error': str(e)})
        return []

# --- Helpers: artikel-uppslagningar ---

def _fetch_article_names_by_numbers(app, artnrs: List[str]) -> Dict[str, str]:
    if not artnrs:
        return {}
    dbp = _db_path(app)
    if not os.path.isfile(dbp):
        return {}
    uniq = sorted({a for a in artnrs if a})
    if not uniq:
        return {}
    placeholders = ",".join(["?"] * len(uniq))
    mp: Dict[str, str] = {}
    try:
        with sqlite3.connect(dbp) as con:
            con.row_factory = sqlite3.Row
            for row in con.execute(f"SELECT artnr, name FROM article WHERE artnr IN ({placeholders})", tuple(uniq)):
                mp[str(row["artnr"]) or ""] = str(row["name"]) or ""
    except Exception as e:
        _diag(app, 'WARN', 'fetch_article_names_failed', data={'error': str(e)})
        return {}
    return mp

def _fetch_article_numbers_by_names(app, names: List[str]) -> Dict[str, str]:
    if not names:
        return {}
    dbp = _db_path(app)
    if not os.path.isfile(dbp):
        return {}
    uniq = sorted({n for n in names if n})
    placeholders = ",".join(["?"] * len(uniq))
    mp: Dict[str, str] = {}
    try:
        with sqlite3.connect(dbp) as con:
            con.row_factory = sqlite3.Row
            # Tar första träffen per namn
            for row in con.execute(f"SELECT name, artnr FROM article WHERE name IN ({placeholders})", tuple(uniq)):
                nm = str(row["name"]) or ""
                nr = str(row["artnr"]) or ""
                if nm and nm not in mp:
                    mp[nm] = nr
    except Exception as e:
        _diag(app, 'WARN', 'fetch_article_numbers_failed', data={'error': str(e)})
        return {}
    return mp

# --- Hjälpare för artikel-listor ---

def _article_names_from_app(app) -> List[str]:
    try:
        prov = getattr(app, 'all_articles_provider', None)
        if callable(prov):
            data = prov() or []
            names = [(a.get("name") or a.get("code") or "").strip() for a in data]
            return [n for n in names if n]
    except Exception:
        pass
    try:
        try:
            from ..services.articles_provider import MiniArticleProvider  # type: ignore
        except Exception:
            from tplista_modern_full.services.articles_provider import MiniArticleProvider  # type: ignore
        db_path = getattr(app, "db_path", "data/tplista.db")
        default_price_list = getattr(app, "default_price_list", None)
        provider = MiniArticleProvider(db_path=db_path, default_price_list=default_price_list)
        data = provider.get_all()
        names = [(a.get("name") or a.get("code") or "").strip() for a in (data or [])]
        return [n for n in names if n]
    except Exception:
        return []

# --- UI-fyllning och sticky val ---

def _looks_like_placeholder(s: str) -> bool:
    s2 = s.strip().lower()
    return (s2 == "" or s2 in {"-", "—", "välj", "valj", "select", "choose"})

def _should_update_combo(w) -> bool:
    try:
        vals = w.cget("values")
        seq = list(vals) if isinstance(vals, (list, tuple)) else []
    except Exception:
        seq = []
    if not seq:
        return True
    if len(seq) < 5:
        return True
    try:
        if all(_looks_like_placeholder(str(x)) for x in seq):
            return True
    except Exception:
        pass
    return False

def _ensure_sticky(dialog):
    if not hasattr(dialog, '_stamp_sticky'):
        dialog._stamp_sticky = {}  # token -> artikelNamn
    return dialog._stamp_sticky

def _extract_token_candidates(text: str) -> List[str]:
    if not text:
        return []
    s = str(text)
    parts = re.split(r"[;+]\s*\n\s+", s)
    out: List[str] = []
    for p in parts:
        p2 = re.sub(r"[^A-Za-zÅÄÖåäö0-9-]", "", p).upper()
        if len(p2) >= 2:
            out.append(p2)
    seen = set(); uniq = []
    for v in out:
        if v not in seen:
            uniq.append(v); seen.add(v)
    return uniq

def _normalize_token(t: str) -> str:
    return (t or "").strip().upper()

def _attach_row_binding(dialog, label, combo, token):
    try:
        def _on_sel(event=None, dlg=dialog, tok=token, cmb=combo):
            val = ''
            try:
                val = str(cmb.get() or '').strip()
            except Exception:
                val = ''
            sticky = _ensure_sticky(dlg)
            if val:
                sticky[_normalize_token(tok)] = val
            _diag(getattr(dlg, 'app', None), 'DEBUG', 'sticky_set', data={'token': tok, 'val': val})
        combo.bind('<<ComboboxSelected>>', _on_sel, add='+')
    except Exception:
        pass

def _iter_widgets(w):
    try:
        for c in w.winfo_children():
            yield c
            yield from _iter_widgets(c)
    except Exception:
        return

def _fill_article_combos_in_dialog(app, dialog) -> int:
    try:
        from tkinter import ttk
    except Exception:
        return 0
    names = _article_names_from_app(app)
    updated = 0
    # Sätt values där det behövs – men rör inte redan valda .get()
    for w in _iter_widgets(dialog):
        try:
            if isinstance(w, ttk.Combobox) or str(w.winfo_class()).upper() == 'TCOMBOBOX':
                if _should_update_combo(w):
                    w.configure(values=tuple(names))
                    updated += 1
        except Exception:
            pass
    # Bind comboboxer till respektive etikett/token en gång
    try:
        import tkinter as tk
        from tkinter import ttk
        for w in _iter_widgets(dialog):
            if isinstance(w, tk.Label):
                txt = str(w.cget('text') or '')
                toks = _extract_token_candidates(txt)
                if not toks:
                    continue
                parent = w.master
                if not parent:
                    continue
                local_boxes = [c for c in getattr(parent, 'children', {}).values() if isinstance(c, ttk.Combobox) or (hasattr(c,'winfo_class') and str(c.winfo_class()).upper()=="TCOMBOBOX")]
                if not local_boxes:
                    continue
                token = toks[0]
                _attach_row_binding(dialog, w, local_boxes[0], token)
    except Exception:
        pass
    # Återställ sticky och sparade länkar
    try:
        _apply_saved_links_to_dialog(app, dialog)
    except Exception:
        pass
    return updated

def _apply_saved_links_to_dialog(app, dialog) -> int:
    # saved från DB
    saved = load_saved_links(app)
    # sticky från session – låt sticky vinna över DB
    sticky = _ensure_sticky(dialog)
    applied = 0
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return 0
    nr_to_name = {}
    if saved:
        nr_to_name = _fetch_article_names_by_numbers(app, list(saved.values()))
    for w in _iter_widgets(dialog):
        try:
            if isinstance(w, tk.Label):
                txt = str(w.cget('text') or '')
                toks = _extract_token_candidates(txt)
                if not toks:
                    continue
                token = _normalize_token(toks[0])
                parent = w.master
                if not parent:
                    continue
                local_boxes = [c for c in getattr(parent, 'children', {}).values() if hasattr(c,'winfo_class') and str(c.winfo_class()).upper()=="TCOMBOBOX"]
                if not local_boxes:
                    continue
                combo = local_boxes[0]
                # Bestäm vilket namn som ska in
                chosen_name = None
                if token in sticky and sticky[token]:
                    chosen_name = sticky[token]
                else:
                    nr = saved.get(token)
                    if nr:
                        chosen_name = nr_to_name.get(nr)
                if not chosen_name:
                    continue
                # Sätt endast om värdet skiljer sig och chosen finns i values
                try:
                    vals = list(combo.cget('values')) if combo.cget('values') else []
                except Exception:
                    vals = []
                try:
                    current = str(combo.get() or '')
                except Exception:
                    current = ''
                if vals and chosen_name in vals and current != chosen_name:
                    try:
                        combo.set(chosen_name)
                        applied += 1
                        if '✔' not in txt:
                            try:
                                w.configure(text=txt + ' (✔)')
                            except Exception:
                                pass
                    except Exception:
                        pass
        except Exception:
            continue
    return applied

# --- Fallback: skanna dialogen när Import trycks ---

def _scan_dialog_tokens_and_selections(app, dialog):
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return [], {}
    tokens: List[str] = []
    sel_map: Dict[int, dict] = {}
    name_candidates: List[str] = []
    rows = []  # (index, token, combo)
    idx = 0
    for w in _iter_widgets(dialog):
        try:
            if isinstance(w, tk.Label):
                txt = str(w.cget('text') or '')
                toks = _extract_token_candidates(txt)
                if not toks:
                    continue
                token = _normalize_token(toks[0])
                parent = w.master
                if not parent:
                    continue
                from tkinter import ttk
                local_boxes = [c for c in getattr(parent, 'children', {}).values() if isinstance(c, ttk.Combobox) or (hasattr(c,'winfo_class') and str(c.winfo_class()).upper()=="TCOMBOBOX")]
                if not local_boxes:
                    continue
                combo = local_boxes[0]
                tokens.append(token)
                rows.append((idx, token, combo))
                idx += 1
        except Exception:
            continue
    # Läs ut valda namn
    for i, tok, combo in rows:
        try:
            val = str(combo.get() or '').strip()
        except Exception:
            val = ''
        if val:
            name_candidates.append(val)
    # Mappa namn->nummer
    name_to_nr = _fetch_article_numbers_by_names(app, name_candidates)
    for i, tok, combo in rows:
        try:
            val = str(combo.get() or '').strip()
        except Exception:
            val = ''
        if val:
            nr = name_to_nr.get(val)
            if nr:
                sel_map[i] = {'nr': nr, 'namn': val}
    return tokens, sel_map

# --- UI: Importdialog ---

def open_import_dialog(app) -> None:
    try:
        from ..views.stamp_import_dialog import StampImportDialog  # type: ignore
        _log_info(app, "Öppnar stämpel-importdialog…")
        
        # Skapa dialogen med vår nya callback
        dlg = StampImportDialog(app, on_import=_on_dialog_import)
        
        # Vi låter dialogen sköta sin egen initiering av sparade länkar och artiklar
        # (Detta görs nu i dialogens _initial_data_load)
        
        dlg.wait_window()
        return
    except Exception as ui_err:
        _log_warn(app, f"Kunde inte öppna importdialog: {ui_err}")
        # Fallback till enkel filväljare om dialogen kraschar
        pdf_path = filedialog.askopenfilename(
            title="Välj PDF med stämplar",
            filetypes=[("PDF-filer", "*.pdf"), ("Alla filer", "*.*")],
            initialdir=_initial_dir(app),
        )
        if not pdf_path:
            return
        try:
            reader = load_pdf(pdf_path)
            stamps = extract_stamps(reader)
            _show_summary(app, pdf_path, stamps)
        except Exception as e:
            _log_error(app, f"Misslyckades analysera PDF: {e}")
            messagebox.showerror("Importera stämplar", f"Fel vid analys: {e}")

# --- Parser & analys ---

def load_pdf(path: str):
    if PdfReader is None:
        raise RuntimeError("PDF-läsare saknas. Installera med: py -m pip install pypdf")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Hittar inte filen: {path}")
    reader = PdfReader(path)
    try:
        page_count = len(getattr(reader, 'pages', []))
    except Exception:
        page_count = 0
    _log_success(None, f"PDF laddad ({page_count} sidor).")
    return reader

def extract_stamps(reader) -> List[StampObject]:
    """Extrahera stämplar från textlager över alla sidor och lägg sedan till annoteringar."""
    stamps: List[StampObject] = []
    # 1) Textlager – gå igenom alla sidor
    for page_idx, page in enumerate(getattr(reader, "pages", [])):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        text_hits = _find_text_stamps(text)
        for hit in text_hits:
            stamps.append(StampObject(type="text", page=page_idx, content=hit, bbox=None, meta={"src": "text"}))
    # 2) Annoteringar – hämta en gång och extend
    try:
        ann = _extract_annotation_stamps(reader)
        if ann:
            stamps.extend(ann)
    except Exception:
        pass
    _diag(None, 'INFO', 'extract_stamps_done', data={'count': len(stamps)})
    return stamps

def _find_text_stamps(text: str) -> List[str]:
    hits: List[str] = []
    pat_a = re.compile(r"\b([A-ZÅÄÖ]{1,6}-\d{1,4})\b", re.IGNORECASE)
    pat_b = re.compile(r"\b([A-ZÅÄÖ0-9]{3,12})\b", re.IGNORECASE)
    pat_c = re.compile(r"\b(\d{1,3}(mm|cm|m|V|v))\b")
    for pat in (pat_a, pat_b, pat_c):
        for m in pat.finditer(text):
            token = (m.group(1) if m.groups() else m.group(0)).strip()
            if token and not _looks_like_common_word(token):
                hits.append(token)
    # NY LOGIK: Vi returnerar ALLA träffar så att de kan räknas i prickad PDF.
    # StampImportDialog sköter sin egen gruppering i _build_groups.
    return hits

def _extract_annotation_stamps(reader) -> List[StampObject]:
    out: List[StampObject] = []
    pages = getattr(reader, "pages", [])
    for page_idx, page in enumerate(pages):
        try:
            annots = page.get("/Annots", None)
        except Exception:
            annots = None
        if not annots:
            continue
        for a in annots:
            try:
                annot = a.get_object()
            except Exception:
                annot = a
            if not annot:
                continue
            
            # NY LOGIK: Vi vill även ha med annoteringar som saknar text/kommentarer
            # om de har en giltig Rect (för att kunna jämföra dem visuellt senare).
            subtype = str(annot.get("/Subtype", "")).strip()
            subj = str(annot.get("/Subj", "")).strip()
            annot_name = str(annot.get("/Name", "")).strip()
            
            # Normalisera subtyp för jämförelse
            subtype_lower = subtype.lower()
            
            try:
                contents = annot.get("/Contents") or annot.get("/RC")
                if isinstance(contents, bytes):
                    raw = contents.decode("utf-8", errors="ignore")
                else:
                    raw = str(contents) if contents is not None else ""
            except Exception:
                raw = ""
            
            # Om vi varken har text eller en intressant subtyp, hoppa över (för att undvika brus)
            # Vi inkluderar nu ALLA typer av annoteringar som har en position (bbox)
            is_visual_candidate = subtype_lower in {"/stamp", "/square", "/circle", "/polygon", "/polyline", "/line", "/ink", "/freetext", "/highlight"}
            
            if not raw and not is_visual_candidate:
                continue
                
            raw_norm = " ".join(raw.replace("\n", " ").split())
            name = ""; tokens_part = raw_norm
            if ";" in raw_norm:
                parts = raw_norm.split(";", 1)
                name = parts[0].strip(); tokens_part = parts[1].strip()
            content = f"{name}; {tokens_part}" if name else tokens_part
            
            # Om vi fortfarande inte har något innehåll men det är en visuell kandidat,
            # sätt ett placeholder-namn så att den inte tappas bort.
            if not content and is_visual_candidate:
                content = f"VISUELL_STÄMPEL_{subtype.replace('/','')}"
            
            bbox = None
            try:
                rect = annot.get("/Rect")
                if rect and len(rect) >= 4:
                    x0, y0, x1, y1 = [float(r) for r in rect[:4]]
                    bbox = (x0, y0, x1, y1)
            except Exception:
                bbox = None
            
            if not content and not bbox:
                continue
                
            out.append(StampObject(
                type="text", 
                page=page_idx, 
                content=content, 
                bbox=bbox, 
                annot_subj=subj if subj != "None" else None,
                annot_name=annot_name if annot_name != "None" else None,
                meta={
                    "src": "comment", 
                    "raw": raw, 
                    "name": name, 
                    "subtype": subtype
                }
            ))
    return out

def _looks_like_common_word(token: str) -> bool:
    common = {"projekt", "en", "ett", "av", "for", "med", "till", "eller", "och", "summa", "del", "text", "larm", "brand", "kabel", "kamera"}
    return token.lower() in common

# --- Importcallback ---

def _on_dialog_import(app, pdf_path: str, selected_map: Optional[Dict[int, dict]] = None, group: Optional[dict] = None, tokens: Optional[List[str]] = None, images: Optional[Dict[str, Any]] = None, meta: Optional[Dict[str, Any]] = None) -> None:
    try:
        # Optimized: Only show summary if we don't have tokens/map already
        # and don't re-extract everything if we just want to save.
        if not selected_map:
            try:
                reader = load_pdf(pdf_path)
                stamps = extract_stamps(reader)
                _show_summary(app, pdf_path, stamps)
            except Exception as e:
                _diag(app, 'WARN', 'preview_failed', data={'error': str(e)})
        
        # Fallback if dialog didn't send data (e.g. old dialog version or monkey patch)
        if (not selected_map) or (selected_map is None) or (tokens is None):
            try:
                # We try to scan the dialog if it's still alive (it might not be)
                dlg = getattr(app, '_current_stamp_dialog', None) or group or app
                dtokens, dsel = _scan_dialog_tokens_and_selections(app, dlg)
                if dtokens and dsel:
                    n = _save_links_global(app, sel_map=dsel, tokens=dtokens)
                    _log_success(app, f"Sparade {n} val via fallback-skanning.")
            except Exception as e:
                _diag(app, 'WARN', 'scan_dialog_fallback_failed', data={'error': str(e)})
        
        # Normal saving (from the new StampImportDialog)
        if selected_map and tokens:
            try:
                n = _save_links_global(app, sel_map=selected_map, tokens=list(tokens), images=images, meta=meta)
                _log_success(app, f"Importerat och sparat {n} stämpel-kopplingar.")
            except Exception as e:
                _log_warn(app, f"Kunde inte spara kopplingar: {e}")
                
    except Exception as e:
        _log_error(app, f"Import misslyckades: {e}")
        messagebox.showerror("Importera stämplar", f"Ett fel uppstod vid import: {e}")


def _show_summary(app, pdf_path: str, stamps: List[StampObject]) -> None:
    n_total = len(stamps)
    n_text = sum(1 for s in stamps if s.meta and s.meta.get("src") == "text")
    n_comment = sum(1 for s in stamps if s.meta and s.meta.get("src") == "comment")
    msg = (f"Fil: {os.path.basename(pdf_path)}\n"
           f"Hittade totalt: {n_total}\n"
           f"- Textlager (regex): {n_text}\n"
           f"- Kommentarer/annoteringar: {n_comment}")
    _log_success(app, f"Import klar: {n_total} stämplar (textlager: {n_text}, kommentarer: {n_comment}).")
    messagebox.showinfo("Importera stämplar (förhandsvisning)", msg)

# --- Preview & scaling helpers ---

def _img_and_scales(pdf_path: str, page_index: int):
    pdf_w_pt = pdf_h_pt = None
    try:
        if PdfReader is not None:
            _r = PdfReader(pdf_path)
            _p = _r.pages[page_index]
            pdf_w_pt = float(getattr(_p.mediabox, 'width', _p.mediabox[2] - _p.mediabox[0]))
            pdf_h_pt = float(getattr(_p.mediabox, 'height', _p.mediabox[3] - _p.mediabox[1]))
    except Exception:
        pass
    img = None
    try:
        from pdf2image import convert_from_path
        from PIL import Image  # noqa: F401
        pages = convert_from_path(pdf_path, dpi=150)
        img = pages[page_index]
    except Exception:
        try:
            import fitz  # PyMuPDF
            from PIL import Image  # noqa: F401
            doc = fitz.open(pdf_path)
            page = doc.load_page(page_index)
            zoom = 150.0 / 72.0
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            mode = "RGBA" if pix.alpha else "RGB"
            from PIL import Image
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
        except Exception:
            return None
    if img is None:
        return None
    if pdf_w_pt and pdf_h_pt and pdf_w_pt > 0 and pdf_h_pt > 0:
        sx = img.width / pdf_w_pt
        sy = img.height / pdf_h_pt
        return img, sx, sy, pdf_h_pt
    else:
        sx = sy = 150.0 / 72.0
        pdf_h_pt = img.height / sy
        return img, sx, sy, pdf_h_pt

def get_stamp_preview(pdf_path: str, page_index: int, bbox):
    try:
        tmp = _img_and_scales(pdf_path, page_index)
        if not tmp:
            return None
        img, sx, sy, pdf_h_pt = tmp
        if not bbox:
            return None
        x0, y0, x1, y1 = bbox
        x0p = int(x0 * sx)
        x1p = int(x1 * sx)
        y0p = int(y0 * sy)
        y1p = int(y1 * sy)
        top = img.height - y1p
        bottom = img.height - y0p
        crop_box = (max(0, x0p), max(0, top), min(img.width, x1p), min(img.height, bottom))
        if crop_box[2] <= crop_box[0] or crop_box[3] <= crop_box[1]:
            return None
        cropped = img.crop(crop_box)
        try:
            cropped.thumbnail((220, 220))
        except Exception:
            pass
        return cropped
    except Exception as e:
        _diag(None, 'WARN', 'preview_exception', data={'error': str(e)})
        return None

# --- misc helpers ---

def _initial_dir(app) -> str:
    try:
        sr = getattr(app, "storage_root", None)
        if sr:
            return sr
    except Exception:
        pass
    return os.getcwd()

def _log_info(app, msg: str) -> None:
    try:
        if app and hasattr(app, "log") and app.log:
            app.log.info(msg)
        else:
            print(f"[INFO] {msg}")
    finally:
        _diag(app, 'INFO', msg)

def _log_success(app, msg: str) -> None:
    try:
        if app and hasattr(app, "log") and app.log:
            app.log.success(msg)
        else:
            print(f"[OK] {msg}")
    finally:
        _diag(app, 'OK', msg)

def _log_warn(app, msg: str) -> None:
    try:
        if app and hasattr(app, "log") and app.log:
            app.log.warn(msg)
        else:
            print(f"[WARN] {msg}")
    finally:
        _diag(app, 'WARN', msg)

def _log_error(app, msg: str) -> None:
    try:
        if app and hasattr(app, "log") and app.log:
            app.log.error(msg)
        else:
            print(f"[ERROR] {msg}")
    finally:
        _diag(app, 'ERROR', msg)
