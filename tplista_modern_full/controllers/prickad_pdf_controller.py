# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
import tkinter as tk
import hashlib
from tkinter import filedialog, messagebox
from typing import List, Dict, Any, Optional, Tuple

try:
    import ttkbootstrap as ttk
except ImportError:
    import tkinter.ttk as ttk

from .stamplar_controller import load_pdf, extract_stamps, StampObject, get_stamp_preview, _bytes_to_image

def open_prickad_pdf_dialog(app) -> None:
    """Öppnar fildialog för att välja en prickad PDF och startar analysen."""
    initial_dir = os.getcwd()
    try:
        if hasattr(app, 'storage_root') and app.storage_root:
            initial_dir = app.storage_root
    except Exception:
        pass
        
    pdf_path = filedialog.askopenfilename(
        title="Välj prickad PDF-ritning",
        filetypes=(("PDF-filer", "*.pdf"), ("Alla filer", "*.*")),
        initialdir=initial_dir
    )
    
    if not pdf_path:
        return
        
    process_prickad_pdf(app, pdf_path)

def process_prickad_pdf(app, pdf_path: str) -> None:
    """Extraherar stämplar, mappar till artiklar och visar sammanfattning."""
    try:
        # 1. Ladda PDF och extrahera stämplar
        reader = load_pdf(pdf_path)
        stamps = extract_stamps(reader)
        
        if not stamps:
            messagebox.showinfo("Prickad PDF", "Inga stämplar hittades i PDF-filen.")
            return
            
        # 2. Samla alla stämpelträffar
        # Vi räknar varje enskild stämpel-instans
        raw_stamps_found: List[Dict[str, Any]] = []
        for s in stamps:
            raw = getattr(s, 'content', '') or ''
            name, tokens_part = _split_name_and_tokens(raw)
            tokens = _normalize_tokens(tokens_part)
            if not tokens and raw.strip():
                tokens = [raw.strip().upper()]
            
            tokens_label = ' + '.join(tokens)
            group_key = f"{name}; {tokens_label}" if name else tokens_label
            group_key = group_key.strip().upper()
            
            raw_stamps_found.append({
                'group_key': group_key,
                'tokens': tokens,
                'subj': str(getattr(s, 'annot_subj', '') or '').strip(),
                'name': str(getattr(s, 'annot_name', '') or '').strip(),
                'bbox': getattr(s, 'bbox', None),
                'page': getattr(s, 'page', 0)
            })
            
        # 3. Mappa varje stämpel till artiklar via databasen
        articles_to_add: Dict[str, Dict[str, Any]] = {} # artnr -> {item, count}
        stamp_summary: Dict[str, int] = {} # Beskrivning -> antal stämplar
        
        db_path = getattr(app, 'db_path', 'data/tplista.db')
        with sqlite3.connect(db_path) as con:
            con.row_factory = sqlite3.Row
            
            # Hämta HELA biblioteket en gång
            cur = con.execute("SELECT group_label, token, article_nr, article_name, stamp_image, annot_subj, annot_name FROM stamp_links")
            library_rows = cur.fetchall()
            
            # Skapa index för snabb uppslagning
            by_group_label: Dict[str, List[sqlite3.Row]] = {}
            by_token: Dict[str, List[sqlite3.Row]] = {}
            by_subj: Dict[str, List[sqlite3.Row]] = {}
            by_annot_name: Dict[str, List[sqlite3.Row]] = {}
            
            # För visuell matchning
            visual_library: List[Tuple[Any, List[sqlite3.Row]]] = [] 
            processed_groups_for_visual = {} 
            
            for row in library_rows:
                gl = str(row['group_label'] or "").strip().upper()
                tok = str(row['token'] or "").strip().upper()
                subj = str(row['annot_subj'] or "").strip()
                a_name = str(row['annot_name'] or "").strip()
                img_data = row['stamp_image']
                
                if gl:
                    if gl not in by_group_label: by_group_label[gl] = []
                    by_group_label[gl].append(row)
                if tok:
                    if tok not in by_token: by_token[tok] = []
                    by_token[tok].append(row)
                if subj:
                    if subj not in by_subj: by_subj[subj] = []
                    by_subj[subj].append(row)
                if a_name:
                    if a_name not in by_annot_name: by_annot_name[a_name] = []
                    by_annot_name[a_name].append(row)
                
                if img_data and gl and gl not in processed_groups_for_visual:
                    try:
                        pil_img = _bytes_to_image(bytes(img_data))
                        if pil_img:
                            processed_groups_for_visual[gl] = pil_img
                            group_rows = [r for r in library_rows if str(r['group_label'] or "").strip().upper() == gl]
                            visual_library.append((pil_img, group_rows))
                    except Exception:
                        pass

            # Cache för visuell matchning
            visual_match_cache: Dict[str, List[sqlite3.Row]] = {}

            # Nu mappar vi varje hittad stämpel till dess artiklar
            for stamp in raw_stamps_found:
                target_group = stamp['group_key']
                target_tokens = stamp['tokens']
                target_subj = stamp['subj']
                target_name = stamp['name']
                
                matched_rows = None
                
                # Strategi A: Matcha på Subj eller Name (BÄST & SNABBAST)
                if target_subj and target_subj != "None" and target_subj in by_subj:
                    matched_rows = by_subj[target_subj]
                elif target_name and target_name != "None" and target_name in by_annot_name:
                    matched_rows = by_annot_name[target_name]
                
                # Strategi B: Matcha på hela grupp-etiketten
                if not matched_rows and target_group and not target_group.startswith("VISUELL_STÄMPEL_"):
                    matched_rows = by_group_label.get(target_group)
                
                # Strategi C: Matcha på enskilda tokens
                if not matched_rows and target_tokens:
                    matched_rows = []
                    seen_artnrs = set()
                    for t in target_tokens:
                        if t in by_token:
                            for row in by_token[t]:
                                if row['article_nr'] not in seen_artnrs:
                                    matched_rows.append(row)
                                    seen_artnrs.add(row['article_nr'])
                
                # Strategi D: VISUELL MATCHNING
                if (not matched_rows or (isinstance(matched_rows, list) and len(matched_rows) == 0)) and visual_library:
                    if stamp['bbox']:
                        pdf_img = get_stamp_preview(pdf_path, stamp['page'], stamp['bbox'])
                        if pdf_img:
                            img_hash = _get_image_fingerprint(pdf_img)
                            if img_hash in visual_match_cache:
                                matched_rows = visual_match_cache[img_hash]
                            else:
                                best_match_rows = None
                                min_diff = 999999
                                for lib_img, rows in visual_library:
                                    diff = _compare_images_simple(pdf_img, lib_img)
                                    if diff < 20.0: # Något mer tillåtande tröskelvärde
                                        if diff < min_diff:
                                            min_diff = diff
                                            best_match_rows = rows
                                if best_match_rows:
                                    matched_rows = best_match_rows
                                    visual_match_cache[img_hash] = matched_rows
                
                if matched_rows:
                    # Uppdatera stämpelsammanfattningen (för UI)
                    desc = matched_rows[0]['group_label'] or matched_rows[0]['article_name'] or "Okänd stämpel"
                    stamp_summary[desc] = stamp_summary.get(desc, 0) + 1
                    
                    for row in matched_rows:
                        artnr = row['article_nr']
                        if not artnr: continue
                        
                        if artnr not in articles_to_add:
                            full_item = app.catalog.items.get(artnr)
                            if not full_item:
                                full_item = {
                                    'Artikelnummer': artnr,
                                    'Benämning': row['article_name'] or artnr,
                                    'Listpris': 0.0,
                                    'Kostpris': 0.0,
                                    'Avtalspris': 0.0
                                }
                            
                            articles_to_add[artnr] = {
                                'item': full_item,
                                'count': 0
                            }
                        
                        articles_to_add[artnr]['count'] += 1
                    
        if not articles_to_add:
            messagebox.showwarning(
                "Prickad PDF", 
                "Hittade stämplar, men inga av dem finns sparade i ditt bibliotek.\n"
                "Koppla stämplarna till artiklar först via 'Importera stämplar (PDF)'."
            )
            return
            
        _show_import_summary(app, pdf_path, articles_to_add, stamp_summary)
        
    except Exception as e:
        messagebox.showerror("Fel vid PDF-analys", f"Ett fel uppstod: {e}")

def _show_import_summary(app, pdf_path: str, articles_to_add: Dict[str, Dict[str, Any]], stamp_summary: Dict[str, int]) -> None:
    """Visar en dialog med alla artiklar som hittats och låter användaren godkänna import."""
    dialog = tk.Toplevel(app)
    dialog.title("Sammanfattning - Prickad PDF")
    dialog.geometry("800x650")
    dialog.transient(app)
    dialog.grab_set()
    
    main_frame = ttk.Frame(dialog, padding=15)
    main_frame.pack(fill=tk.BOTH, expand=True)
    
    ttk.Label(
        main_frame, 
        text=f"PDF: {os.path.basename(pdf_path)}", 
        font=("Segoe UI", 10, "bold")
    ).pack(anchor='w', pady=(0, 10))

    # Sektion 1: Hittade stämplar
    ttk.Label(main_frame, text="Identifierade stämplar på ritningen:", font=("Segoe UI", 9, "italic")).pack(anchor='w')
    
    s_frame = ttk.Frame(main_frame)
    s_frame.pack(fill=tk.X, pady=(5, 15))
    
    # Visa stämplar i ett litet rutnät eller lista
    s_text = ", ".join([f"{count}st {name}" for name, count in sorted(stamp_summary.items())]) if stamp_summary else "-"
    s_label = ttk.Label(s_frame, text=s_text, wraplength=750, justify='left')
    s_label.pack(fill=tk.X)

    # Sektion 2: Artiklar som ska läggas till
    ttk.Label(main_frame, text="Artiklar som kommer läggas till i order:", font=("Segoe UI", 9, "italic")).pack(anchor='w')
    
    columns = ("artnr", "name", "count", "price", "total")
    tree = ttk.Treeview(main_frame, columns=columns, show="headings", height=15)
    tree.heading("artnr", text="Artikelnr")
    tree.heading("name", text="Benämning")
    tree.heading("count", text="Antal")
    tree.heading("price", text="Pris")
    tree.heading("total", text="Summa")
    
    tree.column("artnr", width=100)
    tree.column("name", width=300)
    tree.column("count", width=60, anchor='center')
    tree.column("price", width=100, anchor='e')
    tree.column("total", width=120, anchor='e')
    
    tree.pack(fill=tk.BOTH, expand=True)
    
    total_sum = 0.0
    for artnr, data in sorted(articles_to_add.items()):
        item = data['item']
        count = data['count']
        price = float(item.get('Listpris') or 0.0)
        line_total = price * count
        total_sum += line_total
        
        tree.insert('', 'end', values=(
            artnr,
            item.get('Benämning', ''),
            count,
            f"{price:.2f} kr",
            f"{line_total:.2f} kr"
        ))
        
    ttk.Label(
        main_frame, 
        text=f"Totalt antal artiklar: {sum(d['count'] for d in articles_to_add.values())}   |   Total summa: {total_sum:.2f} kr",
        font=("Segoe UI", 10, "bold")
    ).pack(anchor='e', pady=10)
    
    btn_frame = ttk.Frame(main_frame)
    btn_frame.pack(fill=tk.X, pady=(10, 0))
    
    def _do_import():
        count_added = 0
        for artnr, data in articles_to_add.items():
            item = data['item']
            count = data['count']
            # För varje artikel, lägg till rätt antal
            for _ in range(int(count)):
                app.order.add_or_increment(item)
                app._db_upsert_line(item.get("Artikelnummer"))
                count_added += 1
        
        app.refresh_tree()
        app.log_success(f"Importerade {count_added} artiklar från prickad PDF.")
        dialog.destroy()
        messagebox.showinfo("Import klar", f"Importerade {count_added} artiklar till plocklistan.")
        
    ttk.Button(btn_frame, text="Lägg till i order", command=_do_import, bootstyle="success").pack(side=tk.RIGHT, padx=5)
    ttk.Button(btn_frame, text="Avbryt", command=dialog.destroy, bootstyle="secondary").pack(side=tk.RIGHT)

def _split_name_and_tokens(text: str) -> Tuple[str, str]:
    if not text:
        return ('', '')
    parts = text.split(';', 1)
    if len(parts) == 2:
        return (parts[0].strip(), parts[1].strip())
    return ('', text.strip())

def _normalize_tokens(tokens_part: str) -> List[str]:
    tokens = []
    seen = set()
    for part in (tokens_part or '').split('+'):
        t = part.strip().upper()
        if not t:
            continue
        if t not in seen:
            tokens.append(t)
            seen.add(t)
    return tokens

def _get_image_fingerprint(img) -> str:
    """Skapar ett snabbt hash-fingeravtryck av en bild."""
    try:
        from PIL import Image
        # Mycket liten bild för snabb hash
        thumb = img.convert('L').resize((16, 16), Image.Resampling.NEAREST)
        return hashlib.md5(thumb.tobytes()).hexdigest()
    except Exception:
        return str(hash(img))

def _compare_images_simple(img1, img2) -> float:
    """Jämför två PIL-bilder och returnerar en differens (0-100)."""
    try:
        from PIL import Image, ImageChops, ImageStat
        size = (64, 64)
        i1 = img1.convert('L').resize(size, Image.Resampling.LANCZOS)
        i2 = img2.convert('L').resize(size, Image.Resampling.LANCZOS)
        diff = ImageChops.difference(i1, i2)
        stat = ImageStat.Stat(diff)
        return (stat.mean[0] / 255.0) * 100.0
    except Exception:
        return 100.0
