# tplista_modern_full/utils.py
import os, sys, math, re

def resource_path(relative_path: str) -> str:
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base_path = os.path.abspath('.')
    return os.path.join(base_path, relative_path)

def format_currency(value: float) -> str:
    try:
        return f"{float(value):.2f} kr"
    except Exception:
        return "0.00 kr"

def format_percent(value: float) -> str:
    try:
        return f"{float(value):.2f} %"
    except Exception:
        return "0.00 %"

def format_qty(q):
    try:
        qf=float(q)
        if math.isclose(qf, round(qf)):
            return str(int(round(qf)))
        s=f"{qf:.2f}".rstrip('0').rstrip('.')
        return s if s else "0"
    except Exception:
        return str(q)

def parse_discipline_cell(value):
    if value is None:
        return set()
    try:
        s=str(value).strip()
        if not s:
            return set()
        nums=re.findall(r"\d+", s)
        return {int(n) for n in nums}
    except Exception:
        return set()
