# -*- coding: utf-8 -*-
"""
services/diagnostics.py – avancerad, detaljerad loggning (TRACE)
Placerar loggar i <storage_root>/Loggar/ eller data/Logs/.
Funktioner:
- diag_set_level(level), diag_get_level()
- diag_log(app, level, message, data=None)
- enable_verbose_tracing(app): slår på TRACE, SQL-tracing, wrapper på AppWindow-metoder
- open_log_dir(app): öppnar loggmappen i OS
"""
from __future__ import annotations
import os, io, json, sys, functools, contextlib, inspect, webbrowser, subprocess
from datetime import datetime
from typing import Any, Callable

_LEVELS = { 'ERROR':10, 'WARN':20, 'OK':25, 'INFO':30, 'DEBUG':40, 'TRACE':50 }
_state = { 'level': _LEVELS['INFO'] }

__all__ = ['diag_set_level','diag_get_level','diag_log','trace_call','enable_verbose_tracing','open_log_dir']

def diag_set_level(level: str|int):
    if isinstance(level, str):
        level = _LEVELS.get(level.upper(), _LEVELS['INFO'])
    _state['level'] = int(level)

def diag_get_level():
    return _state['level']

# --- File path helpers ---

def _log_dir(app=None) -> str:
    try:
        if app is not None:
            sr = getattr(app, 'storage_root', None)
            if sr:
                p = os.path.join(sr, 'Loggar'); os.makedirs(p, exist_ok=True); return p
    except Exception:
        pass
    p = os.path.join('data','Logs'); os.makedirs(p, exist_ok=True); return p

def _log_path(app=None, prefix='tp-stamplar') -> str:
    d = datetime.now().strftime('%Y-%m-%d')
    return os.path.join(_log_dir(app), f"{prefix}-{d}.log")

# --- JSON safe ---

def _safe_json(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), default=str)
    except Exception:
        try:
            return json.dumps(str(obj), ensure_ascii=False)
        except Exception:
            return '{}'

# --- Core logging ---

def diag_log(app, level: str|int, message: str, *, data: dict|None=None, prefix='tp-stamplar') -> None:
    try:
        lvl = _LEVELS.get(str(level).upper(), level if isinstance(level,int) else _LEVELS['INFO'])
        if lvl > _state['level']:
            return
        path = _log_path(app, prefix)
        ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        extra = f" {_safe_json(data)}" if data else ''
        line = f"{ts} [{[k for k,v in _LEVELS.items() if v==lvl][0]}] {message}{extra}\n"
        with io.open(path, 'a', encoding='utf-8') as f:
            f.write(line)
    except Exception:
        pass

# --- Decorator for function tracing ---

def trace_call(name: str|None=None, level='TRACE'):
    def _wrap(fn: Callable):
        @functools.wraps(fn)
        def _inner(*args, **kwargs):
            app = None
            if args:
                # find first arg that looks like AppWindow
                for a in args:
                    if hasattr(a, 'db_path') and hasattr(a, 'title'):
                        app = a; break
            diag_log(app, level, f"CALL {name or fn.__name__}", data={'args': _short(args), 'kwargs': _short(kwargs)})
            try:
                res = fn(*args, **kwargs)
                diag_log(app, level, f"RET  {name or fn.__name__}", data={'result': _short(res)})
                return res
            except Exception as e:
                diag_log(app, 'ERROR', f"EXC  {name or fn.__name__}", data={'error': str(e)})
                raise
        return _inner
    return _wrap

# make arguments short to keep files reasonable

def _short(o: Any):
    try:
        s = str(o)
        if len(s) > 200: s = s[:200] + '…'
        return s
    except Exception:
        return '<obj>'

# --- SQL tracing ---

def _attach_sql_trace_to_conn(app, conn):
    try:
        conn.set_trace_callback(lambda s: diag_log(app, 'TRACE', 'SQL', data={'sql': s}))
    except Exception:
        pass

def _patch_db_open_conn(app):
    try:
        # late import to avoid cycles
        from .. import db as dbmod  # type: ignore
    except Exception:
        return
    if hasattr(dbmod, '_open_conn_traced'):
        return
    original = dbmod.open_conn
    @contextlib.contextmanager
    def _open_conn_traced(*args, **kwargs):
        with original(*args, **kwargs) as conn:
            _attach_sql_trace_to_conn(app, conn)
            yield conn
    dbmod.open_conn = _open_conn_traced
    dbmod._open_conn_traced = True

# --- Wrap App methods ---

def _wrap_app_methods(app):
    try:
        for attr in dir(app):
            if attr.startswith('_'): continue
            if attr in ('log','style','tk','nametowidget'): continue
            try:
                val = getattr(app, attr)
            except Exception:
                continue
            if not callable(val):
                continue
            # only wrap methods declared on class (AppWindow) not tk
            try:
                src = inspect.getsource(val)
                if 'def ' not in src:  # skip builtins
                    continue
            except Exception:
                # if we can't read source, still try but skip tkinter builtins by name
                pass
            try:
                wrapped = trace_call(attr)(val)
                setattr(app, attr, wrapped)
            except Exception:
                continue
    except Exception:
        pass

# --- Public switch ---

def enable_verbose_tracing(app, level='TRACE'):
    """Enables TRACE-level logging, SQL tracing, and wraps app methods."""
    try:
        diag_set_level(level)
        _patch_db_open_conn(app)
        _wrap_app_methods(app)
        diag_log(app, 'OK', 'verbose_tracing_enabled', data={'level': level})
    except Exception:
        pass

# --- Utilities ---

def open_log_dir(app):
    path = _log_dir(app)
    try:
        if sys.platform.startswith('win'):
            os.startfile(path)  # type: ignore
        elif sys.platform == 'darwin':
            subprocess.call(['open', path])
        else:
            subprocess.call(['xdg-open', path])
    except Exception:
        webbrowser.open('file://' + os.path.abspath(path))
