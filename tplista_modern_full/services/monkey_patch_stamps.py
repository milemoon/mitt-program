# -*- coding: utf-8 -*-
"""
services/monkey_patch_stamps.py – säkerställer sticky-val + import-sparning
utan att vara beroende av hur StampImportDialog anropas i appen.
"""
from __future__ import annotations
import re

try:
    from ..controllers.stamplar_controller import (
        _apply_saved_links_to_dialog,
        _fill_article_combos_in_dialog,
        _scan_dialog_tokens_and_selections,
        _save_links_global,
        _normalize_token,
    )
except Exception:
    # Soft fallback – om controller-API saknas gör vi inget
    _apply_saved_links_to_dialog = lambda app, dlg: 0  # type: ignore
    _fill_article_combos_in_dialog = lambda app, dlg: 0  # type: ignore
    def _scan_dialog_tokens_and_selections(app, dlg):
        return [], {}
    def _save_links_global(app, sel_map, tokens):
        return 0
    def _normalize_token(t: str) -> str:
        return (t or '').strip().upper()

try:
    from .diagnostics import diag_log as _diag
except Exception:
    def _diag(app, level, msg, **kw):
        pass


def _iter_widgets(w):
    try:
        for c in w.winfo_children():
            yield c
            yield from _iter_widgets(c)
    except Exception:
        return


def _attach_sticky_to_dialog(app, dlg):
    # låt controller sköta sticky via sina callbacks om möjligt
    try:
        _fill_article_combos_in_dialog(app, dlg)
    except Exception:
        pass
    try:
        _apply_saved_links_to_dialog(app, dlg)
    except Exception:
        pass


def _wrap_import_like_methods(app, dlg):
    """Wrappar alla metoder i dialogen som ser ut att göra import.
    Efter original körs vår sparning (fallback)."""
    cand_names = [n for n in dir(dlg) if ('import' in n.lower() and not n.startswith('_'))]
    for name in cand_names:
        try:
            fn = getattr(dlg, name)
            if not callable(fn):
                continue
            if getattr(fn, '_patched_by_monkey', False):
                continue
            def _mkwrap(orig):
                def _inner(*a, **k):
                    try:
                        res = orig(*a, **k)
                    finally:
                        try:
                            tokens, sel_map = _scan_dialog_tokens_and_selections(app, dlg)
                            if tokens and sel_map:
                                n = _save_links_global(app, sel_map=sel_map, tokens=tokens)
                                _diag(app, 'OK', 'monkey_saved_links_after_import', data={'count': n})
                        except Exception as e:
                            _diag(app, 'WARN', 'monkey_save_failed', data={'error': str(e)})
                    return res
                _inner._patched_by_monkey = True
                return _inner
            setattr(dlg, name, _mkwrap(fn))
            _diag(app, 'DEBUG', 'monkey_wrapped', data={'method': name})
        except Exception as e:
            _diag(app, 'WARN', 'monkey_wrap_failed', data={'method': name, 'error': str(e)})


def _try_hook_import_button(app, dlg):
    """Plan B: hitta en knapp med text som innehåller 'Import' och bind <<Invoke>>."""
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return
    for w in _iter_widgets(dlg):
        try:
            if isinstance(w, (tk.Button, ttk.Button)):
                txt = (w.cget('text') or '').lower()
                if 'import' in txt:
                    def _on_invoke(ev=None):
                        try:
                            tokens, sel_map = _scan_dialog_tokens_and_selections(app, dlg)
                            if tokens and sel_map:
                                n = _save_links_global(app, sel_map=sel_map, tokens=tokens)
                                _diag(app, 'OK', 'monkey_saved_links_button', data={'count': n})
                        except Exception as e:
                            _diag(app, 'WARN', 'monkey_button_save_failed', data={'error': str(e)})
                    try:
                        w.bind('<<Invoke>>', lambda e: _on_invoke(e), add='+')
                    except Exception:
                        w.bind('<ButtonRelease-1>', lambda e: _on_invoke(e), add='+')
                    _diag(app, 'DEBUG', 'monkey_button_hooked', data={'text': w.cget('text')})
        except Exception:
            continue


def enable_stamp_dialog_monkeypatch(app):
    """Aktivera monkey patch som alltid lägger sticky/fallback på dialogen."""
    try:
        from tplista_modern_full.views.stamp_import_dialog import StampImportDialog
    except Exception as e:
        _diag(app, 'WARN', 'no_stamp_import_dialog', data={'error': str(e)})
        return
    if getattr(StampImportDialog, '_patched_by_monkey', False):
        return

    orig_init = StampImportDialog.__init__
    def _init_wrap(self, *a, **k):
        self.app = getattr(self, 'app', getattr(app, 'root', app))
        res = orig_init(self, *a, **k)
        try:
            # make dialog discoverable by controller fallback
            try:
                setattr(app, '_current_stamp_dialog', self)
            except Exception:
                pass
            self.after(150, lambda: _attach_sticky_to_dialog(app, self))
            self.after(300, lambda: _wrap_import_like_methods(app, self))
            self.after(350, lambda: _try_hook_import_button(app, self))
            _diag(app, 'OK', 'monkey_init_done', data={'class': 'StampImportDialog'})
        except Exception as e:
            _diag(app, 'WARN', 'monkey_init_failed', data={'error': str(e)})
        return res

    StampImportDialog.__init__ = _init_wrap
    StampImportDialog._patched_by_monkey = True
    _diag(app, 'OK', 'stamp_dialog_monkey_enabled', data={})
