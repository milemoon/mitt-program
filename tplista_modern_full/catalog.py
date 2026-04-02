# tplista_modern_full/catalog.py
import os
import re
import pandas as pd
from .utils import parse_discipline_cell
from . import db

class ArticleCatalog:
    REQUIRED_COLS_V1 = ["Artikelnummer", "Benämning", "Listpris", "Kostpris"]
    REQUIRED_COLS_V2 = ["Typbeteckning", "Benämning", "Listpris", "Kostpris"]

    BILLABLE_NAME_KEYWORDS = (
        "tim", "arbete", "resa", "risk", "uppstart", "start", "bil", "påslag",
    )

    def __init__(self):
        self.df = pd.DataFrame()
        self.items = {}
        self.billable = []
        self._billable_by_name = {}
        self.has_is_billable_flag = False

    @staticmethod
    def _slugify_name(name: str) -> str:
        s = (name or '').lower()
        s = re.sub(r"[^a-z0-9åäö]+", "-", s)
        s = s.strip('-')
        if len(s) > 40:
            s = s[:40]
        return s or "post"

    @classmethod
    def _normalize_artnr(cls, artnr: str, name: str) -> str:
        a = (artnr or '').strip()
        if a == '' or a == '$' or a.startswith('$'):
            slug = cls._slugify_name(name)
            return f"${slug}"
        return a

    def load_from_excel(self, path: str):
        if not os.path.exists(path):
            raise FileNotFoundError(f"Hittar inte filen: {path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == '.xlsx':
            df = pd.read_excel(path, engine='openpyxl')
        elif ext == '.xls':
            df = pd.read_excel(path, engine='xlrd')
        else:
            raise ValueError('Endast Excel-filer (.xlsx eller .xls) stöds.')

        is_v2 = "Typbeteckning" in df.columns
        required = self.REQUIRED_COLS_V2 if is_v2 else self.REQUIRED_COLS_V1
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"Saknade kolumner i Excel: {', '.join(missing)}")

        for col in ["Avtalspris", "Enhet", "Uppstartspris", "Pålägg i procent", "Diciplin", "Disciplin"]:
            if col not in df.columns:
                df[col] = 0.0 if col not in ("Enhet", "Diciplin", "Disciplin") else None

        for col in ["Staffling 4st", "Staffling 10st"]:
            if col not in df.columns:
                df[col] = 0.0

        if 'Diciplin' not in df.columns and 'Disciplin' in df.columns:
            df['Diciplin'] = df['Disciplin']

        if is_v2:
            # Intern representation: vi använder fortsatt kolumnnamnet 'Artikelnummer' som nyckel i appen,
            # men den fylls med Typbeteckning. Det nya 'Artikelnummer' från Excel sparas separat.
            if "Artikelnummer" not in df.columns:
                df["Artikelnummer"] = ""
            df["Artikelnummer_Orig"] = df["Artikelnummer"].fillna("").astype(str).str.strip()
            df["Artikelnummer"] = df["Typbeteckning"].fillna("").astype(str).str.strip()
        else:
            df["Artikelnummer_Orig"] = ""
            df['Artikelnummer'] = df['Artikelnummer'].fillna('').astype(str).str.strip()
        df['Benämning'] = df['Benämning'].fillna('').astype(str).str.strip()

        for col in ["Listpris", "Kostpris", "Avtalspris", "Uppstartspris", "Pålägg i procent", "Staffling 4st", "Staffling 10st"]:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0.0)

        df['Enhet'] = df['Enhet'].fillna('').astype(str).str.strip().str.lower()
        df['_DiciplinSet'] = df['Diciplin'].apply(parse_discipline_cell)

        self.has_is_billable_flag = False
        self._ingest_dataframe(df)

    def _is_billable_record(self, rec: dict) -> bool:
        artnr = (rec.get('Artikelnummer') or '').strip()
        unit = (rec.get('Enhet') or '').strip().lower()
        name = (rec.get('Benämning') or '').strip().lower()
        if artnr == '$' or artnr.startswith('$'):
            return True
        if artnr == '' and unit in ('h','kr'):
            return True
        if unit in ('h','kr'):
            for kw in self.BILLABLE_NAME_KEYWORDS:
                if kw in name:
                    return True
        return False

    def _ingest_dataframe(self, df: pd.DataFrame):
        self.df = df
        self.items = {}
        self.billable = []
        self._billable_by_name = {}

        has_flag = ('is_billable' in df.columns)
        self.has_is_billable_flag = bool(has_flag)

        for _, row in df.iterrows():
            rec = {
                "Artikelnummer": str(row.get('Artikelnummer', '')),
                "Artikelnummer_Orig": str(row.get('Artikelnummer_Orig', '')),
                "Benämning": ('' if pd.isna(row.get('Benämning')) else str(row.get('Benämning'))),
                "Listpris": float(row.get('Listpris', 0.0) or 0.0),
                "Avtalspris": float(row.get('Avtalspris', 0.0) or 0.0),
                "Kostpris": float(row.get('Kostpris', 0.0) or 0.0),
                "Enhet": (row.get('Enhet', '') or '').lower(),
                "Uppstartspris": float(row.get('Uppstartspris', 0.0) or 0.0),
                "Pålägg i procent": float(row.get('Pålägg i procent', 0.0) or 0.0),
                "Staffling 4st": float(row.get('Staffling 4st', 0.0) or 0.0),
                "Staffling 10st": float(row.get('Staffling 10st', 0.0) or 0.0),
                "_DiciplinSet": row.get('_DiciplinSet', set()) or set(),
            }
            is_billable = bool(int(row.get('is_billable', 0))) if has_flag else self._is_billable_record(rec)
            if is_billable:
                self.billable.append(rec)
                self._billable_by_name[rec['Benämning']] = rec
            else:
                if (rec['Listpris'] > 0.0) or (rec['Avtalspris'] > 0.0):
                    self.items[rec['Artikelnummer']] = rec

    def load_from_db(self, db_path: str, price_list_name: str):
        if not os.path.exists(db_path):
            raise FileNotFoundError(f"Hittar inte DB: {db_path}")

        with db.open_conn(db_path) as conn:
            row = conn.execute("SELECT id FROM price_list WHERE name=?", (price_list_name,)).fetchone()
            if not row:
                raise ValueError(f"Prislistan '{price_list_name}' finns inte i DB.")
            pl_id = row[0]

            try:
                rows = conn.execute(
                    """
                    SELECT artnr, artikelnummer, name, unit, discipline, listpris, avtalspris, kostpris, uppstartspris, palagg_procent, staffling_4, staffling_10, is_billable
                    FROM article WHERE price_list_id=?
                    """, (pl_id,)
                ).fetchall()
                df = pd.DataFrame(rows, columns=[
                    'Artikelnummer','Artikelnummer_Orig','Benämning','Enhet','Diciplin','Listpris','Avtalspris','Kostpris','Uppstartspris','Pålägg i procent','Staffling 4st','Staffling 10st','is_billable'
                ])
            except Exception:
                rows = conn.execute(
                    """
                    SELECT artnr, name, unit, discipline, listpris, avtalspris, kostpris, uppstartspris, palagg_procent
                    FROM article WHERE price_list_id=?
                    """, (pl_id,)
                ).fetchall()
                df = pd.DataFrame(rows, columns=[
                    'Artikelnummer','Benämning','Enhet','Diciplin','Listpris','Avtalspris','Kostpris','Uppstartspris','Pålägg i procent'
                ])
                df["Artikelnummer_Orig"] = ""
                df["Staffling 4st"] = 0.0
                df["Staffling 10st"] = 0.0

        df['Artikelnummer'] = df['Artikelnummer'].fillna('').astype(str).str.strip()
        df['Artikelnummer_Orig'] = df['Artikelnummer_Orig'].fillna('').astype(str).str.strip()
        df['Benämning'] = df['Benämning'].fillna('').astype(str).str.strip()
        df['Enhet'] = df['Enhet'].fillna('').astype(str).str.strip().str.lower()
        df['_DiciplinSet'] = df['Diciplin'].apply(parse_discipline_cell)
        self._ingest_dataframe(df)

    def import_excel_to_db(self, excel_path: str, db_path: str, price_list_name: str):
        self.load_from_excel(excel_path)
        with db.open_conn(db_path) as conn:
            db.migrate(conn)
            pl_id = db.ensure_price_list(conn, price_list_name)

            rows = []
            def s(v):
                try:
                    return '' if pd.isna(v) else str(v).strip()
                except Exception:
                    return '' if v is None else str(v).strip()

            for _, row in self.df.iterrows():
                name = s(row.get('Benämning'))
                artnr_raw = s(row.get('Artikelnummer'))
                artikelnummer_raw = s(row.get('Artikelnummer_Orig'))
                artnr_norm = self._normalize_artnr(artnr_raw, name)
                rec = {
                    'artnr': artnr_norm,
                    'artikelnummer': artikelnummer_raw or None,
                    'name': name,
                    'unit': s(row.get('Enhet')).lower() or None,
                    'discipline': row.get('Diciplin', None),
                    'listpris': float(row.get('Listpris', 0.0) or 0.0),
                    'avtalspris': float(row.get('Avtalspris', 0.0) or 0.0),
                    'kostpris': float(row.get('Kostpris', 0.0) or 0.0),
                    'uppstartspris': float(row.get('Uppstartspris', 0.0) or 0.0),
                    'palagg_procent': float(row.get('Pålägg i procent', 0.0) or 0.0),
                    'staffling_4': float(row.get('Staffling 4st', 0.0) or 0.0),
                    'staffling_10': float(row.get('Staffling 10st', 0.0) or 0.0),
                }
                rec_for_check = {
                    "Artikelnummer": artnr_raw,
                    "Benämning": name,
                    "Enhet": rec['unit'] or '',
                }
                rec['is_billable'] = 1 if self._is_billable_record(rec_for_check) else 0
                rows.append(rec)

            rows = [(
                r.get('artnr') or '',
                r.get('artikelnummer') or '',
                r.get('name') or '',
                r.get('unit'),
                r.get('discipline'),
                float(r.get('listpris') or 0.0),
                float(r.get('avtalspris') or 0.0),
                float(r.get('kostpris') or 0.0),
                float(r.get('uppstartspris') or 0.0),
                float(r.get('palagg_procent') or 0.0),
                float(r.get('staffling_4') or 0.0),
                float(r.get('staffling_10') or 0.0),
                int(r.get('is_billable') or 0),
                pl_id
            ) for r in rows if (r['artnr'] != '' or r['name'] != '')]

            db.upsert_articles(conn, pl_id, rows)
            db.ensure_unique_billable_artnr(conn)
