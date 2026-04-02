
# -*- coding: utf-8 -*-
"""
MiniArticleProvider – v2
- Stöd för tabellnamn: 'articles', 'article', 'catalog', 'item' (första som finns)
- Heuristisk kolumnmappning (svenska/engelska varianter)
- Prislista via textkolumn (price_list/pricelist/prislista) ELLER via foreign key 'price_list_id' + join mot 'price_list'
- Projektets prislista kan hämtas via db-modul eller via 'project' tabell (join mot 'price_list' om id-kolumn används)
"""
from __future__ import annotations
import sqlite3
from typing import Any, Dict, List, Optional

try:
    from .. import db as dbm  # type: ignore
except Exception:  # pragma: no cover
    dbm = None  # type: ignore


class MiniArticleProvider:
    def __init__(self, *, db_path: str, default_price_list: Optional[str] = None) -> None:
        self.db_path = db_path
        self.default_price_list = default_price_list

    # --- Publika API ---
    def get_all(self) -> List[Dict[str, Any]]:
        return self._load_articles(price_list=self.default_price_list)

    def get_all_for_project(self, project_id: int) -> List[Dict[str, Any]]:
        price_list = self._resolve_project_price_list(project_id)
        if price_list:
            return self._load_articles(price_list=price_list)
        return self.get_all()

    def search(self, query: Optional[str], price_list_name: Optional[str] = None) -> List[Dict[str, Any]]:
        base = self._load_articles(price_list=price_list_name or self.default_price_list)
        if not query:
            return base
        q = str(query).strip().lower()
        def match(a: Dict[str, Any]) -> bool:
            for key in ("code", "name", "description"):
                val = str(a.get(key, "")).lower()
                if q in val:
                    return True
            return False
        return [a for a in base if match(a)]

    # --- Interna hjälpare ---
    def _resolve_project_price_list(self, project_id: int) -> Optional[str]:
        # 1) Försök via db-modulen
        if dbm is not None:
            for fn_name in ("get_project_price_list", "project_price_list", "fetch_project_price_list"):
                fn = getattr(dbm, fn_name, None)
                if callable(fn):
                    for sig in ((project_id,), (self.db_path, project_id)):
                        try:
                            value = fn(*sig)  # type: ignore
                            if value:
                                return str(value)
                        except Exception:
                            pass
        # 2) Försök via SQLite – 'project' + ev. 'price_list'
        try:
            with sqlite3.connect(self.db_path) as con:
                con.row_factory = sqlite3.Row
                # Finn projekt-tabell
                proj_tbl = self._first_existing_table(con, ["project", "projects", "project_info"]) 
                if not proj_tbl:
                    return None
                pcols = self._columns(con, proj_tbl)
                # Direkt textkolumn för prislista?
                txt_pl_col = self._first_existing_column(pcols, ["price_list", "price_list_name", "pricelist", "prislista"]) 
                id_col = "id" if "id" in pcols else self._first_endswith(pcols, "_id")
                if id_col is None:
                    id_col = self._first_existing_column(pcols, ["project_id"]) or None
                if txt_pl_col and id_col:
                    cur = con.execute(f"SELECT {txt_pl_col} FROM {proj_tbl} WHERE {id_col}=?", (project_id,))
                    row = cur.fetchone()
                    if row and row[0]:
                        return str(row[0])
                # Via price_list_id -> hämta namn i price_list
                fk_pl_col = self._first_existing_column(pcols, ["price_list_id", "pricelist_id"]) 
                if fk_pl_col and id_col:
                    pl_tbl = self._first_existing_table(con, ["price_list", "price_lists", "pricelist"]) 
                    if pl_tbl:
                        pl_cols = self._columns(con, pl_tbl)
                        pl_pk = "id" if "id" in pl_cols else self._first_endswith(pl_cols, "_id")
                        pl_name = self._first_existing_column(pl_cols, ["name", "label", "title", "prislista", "price_list", "price_list_name"]) 
                        if pl_pk and pl_name:
                            cur = con.execute(
                                f"SELECT pl.{pl_name} FROM {proj_tbl} p JOIN {pl_tbl} pl ON p.{fk_pl_col}=pl.{pl_pk} WHERE p.{id_col}=?",
                                (project_id,),
                            )
                            row = cur.fetchone()
                            if row and row[0]:
                                return str(row[0])
        except Exception:
            return None
        return None

    def _load_articles(self, *, price_list: Optional[str]) -> List[Dict[str, Any]]:
        # 1) Via db-modul om den finns
        if dbm is not None:
            for fn_name in ("fetch_all_articles", "get_all_articles", "list_articles"):
                fn = getattr(dbm, fn_name, None)
                if callable(fn):
                    try:
                        rows = fn(self.db_path, price_list)  # type: ignore
                        return [self._normalize_row(r) for r in rows]
                    except TypeError:
                        try:
                            rows = fn(price_list)  # type: ignore
                            return [self._normalize_row(r) for r in rows]
                        except Exception:
                            pass
                    except Exception:
                        pass
        # 2) SQLite fallback – stöd för flera tabell-/kolumnnamn
        return self._load_articles_by_sqlite(price_list)

    def _load_articles_by_sqlite(self, price_list: Optional[str]) -> List[Dict[str, Any]]:
        result: List[Dict[str, Any]] = []
        try:
            with sqlite3.connect(self.db_path) as con:
                con.row_factory = sqlite3.Row
                a_tbl = self._first_existing_table(con, ["articles", "article", "catalog", "item"]) 
                if not a_tbl:
                    return []
                a_cols = self._columns(con, a_tbl)
                # Kolumnkandidater
                id_col   = "id" if "id" in a_cols else self._first_endswith(a_cols, "_id")
                code_col = self._first_existing_column(a_cols, ["code", "article_code", "article_no", "artnr", "sku", "number"])
                name_col = self._first_existing_column(a_cols, ["name", "title", "benamning", "benämning", "designation"]) 
                desc_col = self._first_existing_column(a_cols, ["description", "desc", "text", "info", "long_description"]) 
                unit_col = self._first_existing_column(a_cols, ["unit", "enhet"]) 
                price_col = self._first_existing_column(a_cols, ["price", "pris", "unit_price", "amount"]) 
                txt_pl_col = self._first_existing_column(a_cols, ["price_list", "price_list_name", "pricelist", "prislista"]) 
                fk_pl_col = self._first_existing_column(a_cols, ["price_list_id", "pricelist_id"]) 

                # Konstruera SELECT-lista
                select_parts = []
                alias_map = {}
                def add(col, alias):
                    if col:
                        select_parts.append(f"a.{col} AS {alias}")
                        alias_map[alias] = col
                add(id_col, "id")
                add(code_col, "code")
                add(name_col, "name")
                add(desc_col, "description")
                add(unit_col, "unit")
                add(price_col, "price")
                add(txt_pl_col, "price_list")

                join = ""
                where = []
                params: list = []

                # Join mot price_list om nödvändigt
                if not txt_pl_col and fk_pl_col:
                    pl_tbl = self._first_existing_table(con, ["price_list", "price_lists", "pricelist"]) 
                    if pl_tbl:
                        pl_cols = self._columns(con, pl_tbl)
                        pl_pk = "id" if "id" in pl_cols else self._first_endswith(pl_cols, "_id")
                        pl_name = self._first_existing_column(pl_cols, ["name", "label", "title", "prislista", "price_list", "price_list_name"]) 
                        if pl_pk and pl_name:
                            join = f" LEFT JOIN {pl_tbl} pl ON a.{fk_pl_col}=pl.{pl_pk} "
                            select_parts.append(f"pl.{pl_name} AS price_list")
                            if price_list:
                                where.append("pl.%s=?" % pl_name)
                                params.append(price_list)
                else:
                    if price_list and txt_pl_col:
                        where.append("a.%s=?" % txt_pl_col)
                        params.append(price_list)

                if not select_parts:
                    # Om ingenting kunde mappas, välj allt
                    select_parts = ["a.*"]

                sql = f"SELECT {', '.join(select_parts)} FROM {a_tbl} a{join}"
                if where:
                    sql += " WHERE " + " AND ".join(where)

                cur = con.execute(sql, tuple(params))
                for row in cur.fetchall():
                    d = {k: row[k] for k in row.keys()}
                    result.append(self._normalize_row(d))
        except Exception:
            return []
        return result

    # --- Utils ---
    @staticmethod
    def _first_existing_table(con: sqlite3.Connection, names: List[str]) -> Optional[str]:
        for n in names:
            try:
                cur = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (n,))
                if cur.fetchone() is not None:
                    return n
            except Exception:
                pass
        return None

    @staticmethod
    def _columns(con: sqlite3.Connection, table: str) -> set:
        try:
            cur = con.execute(f"PRAGMA table_info({table})")
            return {row[1] for row in cur.fetchall()}
        except Exception:
            return set()

    @staticmethod
    def _first_existing_column(columns: set, candidates: List[str]) -> Optional[str]:
        for c in candidates:
            if c in columns:
                return c
        return None

    @staticmethod
    def _first_endswith(columns: set, suffix: str) -> Optional[str]:
        for c in columns:
            if str(c).endswith(suffix):
                return c
        return None

    @staticmethod
    def _normalize_row(r: Any) -> Dict[str, Any]:
        if isinstance(r, dict):
            d = dict(r)
        elif hasattr(r, "keys") and hasattr(r, "__getitem__"):
            d = {k: r[k] for k in r.keys()}
        elif isinstance(r, (list, tuple)):
            d = {str(i): v for i, v in enumerate(r)}
        else:
            d = {"value": r}
        d.setdefault("id", None)
        d.setdefault("code", str(d.get("code", "")).strip())
        d.setdefault("name", str(d.get("name", "")).strip())
        d.setdefault("description", str(d.get("description", "")).strip())
        d.setdefault("unit", d.get("unit", ""))
        d.setdefault("price", d.get("price", 0))
        d.setdefault("price_list", d.get("price_list", None))
        return d
