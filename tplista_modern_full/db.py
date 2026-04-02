# tplista_modern_full/db.py 
import os 
import re 
import sqlite3 
from contextlib import contextmanager 
DB_DEFAULT_PATH = os.path.join('data', 'tplista.db') 
SCHEMA_STEPS = [ 
 """ 
 PRAGMA foreign_keys = ON; 
 CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY); 
 INSERT OR IGNORE INTO schema_version(version) VALUES (0); 
 CREATE TABLE IF NOT EXISTS price_list ( 
 id INTEGER PRIMARY KEY, 
 name TEXT UNIQUE NOT NULL, 
 created_at TEXT DEFAULT CURRENT_TIMESTAMP 
 ); 
 CREATE TABLE IF NOT EXISTS article ( 
 id INTEGER PRIMARY KEY, 
 artnr TEXT NOT NULL, 
 name TEXT NOT NULL, 
 unit TEXT, 
 discipline TEXT, 
 listpris REAL DEFAULT 0, 
 avtalspris REAL DEFAULT 0, 
 kostpris REAL DEFAULT 0, 
 uppstartspris REAL DEFAULT 0, 
 palagg_procent REAL DEFAULT 0, 
 price_list_id INTEGER NOT NULL REFERENCES price_list(id) ON DELETE CASCADE, 
 is_billable INTEGER NOT NULL DEFAULT 0, 
 UNIQUE (artnr, price_list_id) 
 ); 
 CREATE TABLE IF NOT EXISTS customer ( 
 id INTEGER PRIMARY KEY, 
 name TEXT NOT NULL, 
 orgnr TEXT, 
 email TEXT, 
 phone TEXT, 
 price_list_id INTEGER REFERENCES price_list(id), 
 street TEXT, 
 postal_code TEXT, 
 city TEXT 
 ); 
 CREATE TABLE IF NOT EXISTS "order" ( 
 id INTEGER PRIMARY KEY, 
 customer_id INTEGER NOT NULL REFERENCES customer(id) ON DELETE CASCADE, 
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 discount_percent REAL DEFAULT 0, 
 avtalskund INTEGER DEFAULT 0 
 ); 
 CREATE TABLE IF NOT EXISTS order_line ( 
 id INTEGER PRIMARY KEY, 
 order_id INTEGER NOT NULL REFERENCES "order"(id) ON DELETE CASCADE, 
 artnr TEXT, 
 name TEXT NOT NULL, 
 unit TEXT, 
 listpris REAL, avtalspris REAL, kostpris REAL, 
 qty REAL DEFAULT 1, 
 setup_price REAL DEFAULT 0, 
 markup_percent REAL DEFAULT 0, 
 base_amount REAL DEFAULT 0, 
 is_billable INTEGER DEFAULT 0, 
 is_free_hours INTEGER DEFAULT 0 
 ); 
 CREATE TABLE IF NOT EXISTS app_setting ( 
 key TEXT PRIMARY KEY, 
 value TEXT 
 ); 
 CREATE TABLE IF NOT EXISTS project ( 
 id INTEGER PRIMARY KEY, 
 name TEXT NOT NULL, 
 price_list_id INTEGER REFERENCES price_list(id), 
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 status INTEGER NOT NULL DEFAULT 1 
 ); 
 CREATE TABLE IF NOT EXISTS project_line ( 
 id INTEGER PRIMARY KEY, 
 project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE, 
 is_billable INTEGER DEFAULT 0, 
 is_free_hours INTEGER DEFAULT 0, 
 artnr TEXT, 
 name TEXT NOT NULL, 
 unit TEXT, 
 listpris REAL, avtalspris REAL, kostpris REAL, 
 qty REAL, 
 setup_price REAL, 
 markup_percent REAL, 
 base_amount REAL, 
 row_key TEXT 
 ); 
 CREATE INDEX IF NOT EXISTS idx_article_artnr_pl ON article(artnr, price_list_id); 
 CREATE INDEX IF NOT EXISTS idx_article_pl_billable ON article(price_list_id, is_billable); 
 CREATE INDEX IF NOT EXISTS idx_customer_name ON customer(name); 
 CREATE INDEX IF NOT EXISTS idx_order_customer_date ON "order"(customer_id, created_at); 
 CREATE INDEX IF NOT EXISTS idx_project_name ON project(name); 
 CREATE INDEX IF NOT EXISTS idx_project_line_proj ON project_line(project_id); 
 CREATE UNIQUE INDEX IF NOT EXISTS idx_project_line_rowkey ON project_line(project_id, row_key); 
 """, 
 """ 
 /* USERS (PII) */ 
 CREATE TABLE IF NOT EXISTS app_user ( 
 id INTEGER PRIMARY KEY, 
 full_name TEXT NOT NULL, 
 email TEXT, 
 phone TEXT, 
 role TEXT DEFAULT 'user', 
 org_unit TEXT, 
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP 
 ); 
 CREATE INDEX IF NOT EXISTS idx_app_user_email ON app_user(email); 
 /* CONTACT PERSONS */ 
 CREATE TABLE IF NOT EXISTS contact_person ( 
 id INTEGER PRIMARY KEY, 
 customer_id INTEGER NOT NULL REFERENCES customer(id) ON DELETE CASCADE, 
 name TEXT NOT NULL, 
 email TEXT, 
 phone TEXT, 
 title TEXT 
 ); 
 CREATE INDEX IF NOT EXISTS idx_contact_customer ON contact_person(customer_id); 
 /* OFFERS */ 
 CREATE TABLE IF NOT EXISTS offer ( 
 id INTEGER PRIMARY KEY, 
 customer_id INTEGER NOT NULL REFERENCES customer(id), 
 owner_user_id INTEGER REFERENCES app_user(id), 
 title TEXT NOT NULL, 
 status TEXT NOT NULL DEFAULT 'Draft', 
 valid_until TEXT, 
 discount_percent REAL DEFAULT 0, 
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP 
 ); 
 CREATE INDEX IF NOT EXISTS idx_offer_customer ON offer(customer_id); 
 CREATE INDEX IF NOT EXISTS idx_offer_owner ON offer(owner_user_id); 
 CREATE INDEX IF NOT EXISTS idx_offer_status ON offer(status); 
 CREATE TABLE IF NOT EXISTS offer_line ( 
 id INTEGER PRIMARY KEY, 
 offer_id INTEGER NOT NULL REFERENCES offer(id) ON DELETE CASCADE, 
 line_no INTEGER NOT NULL, 
 artnr TEXT, 
 name TEXT NOT NULL, 
 unit TEXT, 
 listpris REAL, 
 avtalspris REAL, 
 kostpris REAL, 
 qty REAL DEFAULT 1, 
 setup_price REAL DEFAULT 0, 
 markup_percent REAL DEFAULT 0, 
 base_amount REAL DEFAULT 0, 
 sort_key REAL DEFAULT 0 
 ); 
 CREATE INDEX IF NOT EXISTS idx_offer_line_offer ON offer_line(offer_id); 
 CREATE TABLE IF NOT EXISTS offer_status_history ( 
 id INTEGER PRIMARY KEY, 
 offer_id INTEGER NOT NULL REFERENCES offer(id) ON DELETE CASCADE, 
 from_status TEXT, 
 to_status TEXT NOT NULL, 
 changed_by INTEGER REFERENCES app_user(id), 
 changed_at TEXT DEFAULT CURRENT_TIMESTAMP, 
 note TEXT 
 ); 
 CREATE INDEX IF NOT EXISTS idx_offer_status_hist_offer ON offer_status_history(offer_id); 
 """, 
 """ 
 /* Tokenisering av billables med '$' sker i Python ensure_unique_billable_artnr */ 
 """,
 """
 ALTER TABLE project ADD COLUMN status INTEGER NOT NULL DEFAULT 1;
 """
] 

SCHEMA_STEPS.append(
 """
 ALTER TABLE article ADD COLUMN artikelnummer TEXT;
 ALTER TABLE article ADD COLUMN staffling_4 REAL DEFAULT 0;
 ALTER TABLE article ADD COLUMN staffling_10 REAL DEFAULT 0;
 """
)
@contextmanager 
def open_conn(db_path: str = DB_DEFAULT_PATH): 
 dir_ = os.path.dirname(db_path) 
 if dir_: 
  os.makedirs(dir_, exist_ok=True) 
 conn = sqlite3.connect(db_path) 
 try: 
  conn.execute('PRAGMA journal_mode=WAL;') 
  conn.execute('PRAGMA synchronous=NORMAL;') 
  conn.execute('PRAGMA foreign_keys=ON;') 
  yield conn 
 finally: 
  conn.close() 
def current_version(conn) -> int: 
 try: 
  row = conn.execute('SELECT version FROM schema_version ORDER BY version DESC LIMIT 1').fetchone() 
  return row[0] if row else 0 
 except Exception: 
  return 0 
def migrate(conn): 
 with conn: 
  conn.execute('CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)') 
  row = conn.execute('SELECT COUNT(1) FROM schema_version').fetchone() 
  if not row or int(row[0]) == 0: 
   conn.execute('INSERT OR IGNORE INTO schema_version(version) VALUES (0)') 
  ver = current_version(conn) 
  target = len(SCHEMA_STEPS) 
  while ver < target: 
   step_sql = SCHEMA_STEPS[ver] 
   with conn: 
    for stmt in step_sql.split(';'): 
     s = stmt.strip() 
     if s: 
      conn.execute(s) 
    conn.execute('UPDATE schema_version SET version=?', (ver + 1,)) 
   ver += 1 
# --- Billable '$' normalisering --- 
import re as _re 
def _slugify(name: str) -> str: 
 s = (name or '').lower() 
 s = _re.sub(r"[^a-z0-9åäö]+", '-', s) 
 s = s.strip('-') 
 return (s[:40] or 'post') 
def ensure_unique_billable_artnr(conn): 
 cur = conn.cursor() 
 pl_rows = cur.execute('SELECT id FROM price_list').fetchall() 
 for (pl_id,) in pl_rows: 
  rows = cur.execute( 
   "SELECT id, name, artnr FROM article WHERE price_list_id=? AND is_billable=1 AND (artnr='' OR artnr='$')", 
   (pl_id,) 
  ).fetchall() 
  if not rows: 
   continue 
  existing = set(r[0] for r in cur.execute("SELECT artnr FROM article WHERE price_list_id=?", (pl_id,)).fetchall()) 
  for (aid, name, artnr) in rows: 
   base = f"${_slugify(name)}" 
   cand = base; i = 2 
   while cand in existing: 
    cand = f"{base}-{i}"; i += 1 
   cur.execute("UPDATE article SET artnr=? WHERE id=?", (cand, aid)) 
   existing.add(cand) 
 conn.commit() 
def ensure_db(db_path: str = DB_DEFAULT_PATH): 
 with open_conn(db_path) as conn: 
  migrate(conn) 
  ensure_unique_billable_artnr(conn) 

def get_setting(conn, key: str) -> str:
 row = conn.execute('SELECT value FROM app_setting WHERE key=?', (key,)).fetchone()
 return (row[0] if row and row[0] is not None else '') 

def set_setting(conn, key: str, value: str):
 conn.execute(
  "INSERT INTO app_setting(key, value) VALUES(?, ?) "
  "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
  (key, value or ""),
 )

def get_active_price_list(conn) -> str:
 name = (get_setting(conn, 'active_price_list') or '').strip()
 if not name:
  return 'Standard'
 row = conn.execute('SELECT 1 FROM price_list WHERE name=? LIMIT 1', (name,)).fetchone()
 return name if row else 'Standard'
# -------- Article upsert -------- 
def upsert_articles(conn, price_list_id: int, rows): 
 sql = """ 
 INSERT INTO article(artnr, artikelnummer, name, unit, discipline, listpris, avtalspris, kostpris, uppstartspris, palagg_procent, staffling_4, staffling_10, is_billable, price_list_id) 
 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) 
 ON CONFLICT(artnr, price_list_id) DO UPDATE SET 
 artikelnummer=excluded.artikelnummer,
 name=excluded.name, 
 unit=excluded.unit, 
 discipline=excluded.discipline, 
 listpris=excluded.listpris, 
 avtalspris=excluded.avtalspris, 
 kostpris=excluded.kostpris, 
 uppstartspris=excluded.uppstartspris, 
 palagg_procent=excluded.palagg_procent, 
 staffling_4=excluded.staffling_4,
 staffling_10=excluded.staffling_10,
 is_billable=excluded.is_billable; 
 """ 
 with conn: 
  conn.executemany(sql, rows) 
# -------- Project helpers & realtid -------- 
def ensure_price_list(conn, name: str) -> int: 
 cur = conn.cursor() 
 row = cur.execute('SELECT id FROM price_list WHERE name=?', (name,)).fetchone() 
 if row: 
  return row[0] 
 cur.execute('INSERT INTO price_list(name) VALUES (?)', (name,)) 
 return cur.lastrowid 
def create_project(conn, name: str, price_list_name: str) -> int: 
 pl_id = ensure_price_list(conn, price_list_name) 
 with conn: 
  cur = conn.execute('INSERT INTO project(name, price_list_id) VALUES (?,?)', (name, pl_id)) 
 return cur.lastrowid 
def list_projects(conn): 
 rows = conn.execute( 
  'SELECT p.id, p.name, p.updated_at, pl.name as pl_name, COALESCE(p.status, 1) as status FROM project p LEFT JOIN price_list pl ON pl.id=p.price_list_id ORDER BY p.updated_at DESC, p.id DESC' 
 ).fetchall() 
 return rows 
def get_project_status(conn, project_id: int) -> int:
 row = conn.execute('SELECT COALESCE(status, 1) FROM project WHERE id=?', (project_id,)).fetchone()
 return int(row[0]) if row and row[0] is not None else 1
def set_project_status(conn, project_id: int, status: int):
 with conn:
  conn.execute('UPDATE project SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (int(status), project_id))

def delete_project(conn, project_id: int): 
 with conn: 
  conn.execute('DELETE FROM project WHERE id=?', (project_id,)) 
def save_project_state(conn, project_id: int, order_rows: dict): 
 with conn: 
  conn.execute('DELETE FROM project_line WHERE project_id=?', (project_id,)) 
  for rid, r in order_rows.items(): 
   name = r.get('Benämning') or r.get('BenÃ¤mning', '') 
   conn.execute( 
    'INSERT INTO project_line(project_id, row_key, is_billable, is_free_hours, artnr, name, unit, listpris, avtalspris, kostpris, qty, setup_price, markup_percent, base_amount) ' 
    'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', 
    ( 
     project_id, 
     rid, 
     1 if r.get('IsBillableRow', False) else 0, 
     1 if r.get('IsFreeHoursRow', False) else 0, 
     r.get('Artikelnummer') or None, 
     name, 
     (r.get('Unit') or '').lower() if r.get('IsBillableRow', False) else None, 
     float(r.get('Listpris', 0.0) or 0.0), 
     float(r.get('Avtalspris', 0.0) or 0.0), 
     float(r.get('Kostpris', 0.0) or 0.0), 
     float(r.get('Antal', 0.0) or 0.0), 
     float(r.get('SetupPrice', 0.0) or 0.0), 
     float(r.get('MarkupPercent', 0.0) or 0.0), 
     float(r.get('BaseAmount', 0.0) or 0.0) 
    ) 
   ) 
  conn.execute('UPDATE project SET updated_at=CURRENT_TIMESTAMP WHERE id=?', (project_id,)) 
def load_project_state(conn, project_id: int): 
 rows = conn.execute( 
  'SELECT row_key, is_billable, is_free_hours, artnr, name, unit, listpris, avtalspris, kostpris, qty, setup_price, markup_percent, base_amount ' 
  'FROM project_line WHERE project_id=? ORDER BY id', 
  (project_id,) 
 ).fetchall() 
 out = [] 
 for (row_key, is_bill, is_free, artnr, name, unit, lp, ap, kp, qty, setup, markup, base_amount) in rows: 
  d = { 
   'RadID': row_key or None, 
   'Artikelnummer': artnr or '', 
   'Benämning': name or '', 
   'Listpris': float(lp or 0.0), 
   'Avtalspris': float(ap or 0.0), 
   'Kostpris': float(kp or 0.0), 
   'Antal': float(qty or 0.0), 
   'IsBillableRow': bool(is_bill), 
   'IsFreeHoursRow': bool(is_free), 
  } 
  if bool(is_bill): 
   d['Unit'] = (unit or '').lower(); d['SetupPrice'] = float(setup or 0.0); d['MarkupPercent'] = float(markup or 0.0); d['BaseAmount'] = float(base_amount or 0.0) 
   if (d['Unit'] not in ('h','st')): 
    d['SellUnitCache'] = float(base_amount or 0.0) if (base_amount and base_amount > 0) else 0.0 
  out.append(d) 
 return out 
def get_project_price_list(conn, project_id: int) -> str: 
 row = conn.execute('SELECT pl.name FROM project p LEFT JOIN price_list pl ON pl.id=p.price_list_id WHERE p.id=?', (project_id,)).fetchone() 
 return row[0] if row and row[0] else 'Standard' 
# Realtids upsert/radera 
def upsert_project_line(conn, project_id: int, row_key: str, 
 is_billable: int, is_free_hours: int, 
 artnr: str, name: str, unit: str, 
 listpris: float, avtalspris: float, kostpris: float, 
 qty: float, setup_price: float, markup_percent: float, base_amount: float): 
 sql = """ 
 INSERT INTO project_line(project_id, row_key, is_billable, is_free_hours, artnr, name, unit, 
 listpris, avtalspris, kostpris, qty, setup_price, markup_percent, base_amount) 
 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) 
 ON CONFLICT(project_id, row_key) DO UPDATE SET 
 is_billable=excluded.is_billable, 
 is_free_hours=excluded.is_free_hours, 
 artnr=excluded.artnr, 
 name=excluded.name, 
 unit=excluded.unit, 
 listpris=excluded.listpris, 
 avtalspris=excluded.avtalspris, 
 kostpris=excluded.kostpris, 
 qty=excluded.qty, 
 setup_price=excluded.setup_price, 
 markup_percent=excluded.markup_percent, 
 base_amount=excluded.base_amount; 
 """ 
 with conn: 
  conn.execute(sql, (project_id, row_key, int(is_billable), int(is_free_hours), artnr, name, unit, 
  float(listpris or 0.0), float(avtalspris or 0.0), float(kostpris or 0.0), 
  float(qty or 0.0), float(setup_price or 0.0), float(markup_percent or 0.0), float(base_amount or 0.0))) 
  conn.execute('UPDATE project SET updated_at=CURRENT_TIMESTAMP WHERE id=?', (project_id,)) 
 # -------------------------------------------- 
 # Hämta senaste projektnummer (0 om inget finns) 
 # -------------------------------------------- 
 def get_last_project_number(conn): 
  try: 
   row = conn.execute( 
    "SELECT value FROM app_setting WHERE key='last_project_number'" 
   ).fetchone() 
   return int(row[0]) if row and row[0] else 0 
  except Exception: 
   return 0 
 
 # ----------------------------------------------------- 
 # Sätt senaste projektnummer (sparas i app_setting-tabell) 
 # ----------------------------------------------------- 
 def set_last_project_number(conn, number: int): 
  try: 
   conn.execute( 
    "INSERT INTO app_setting(key, value) VALUES('last_project_number', ?) " 
    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", 
    (str(number),) 
   ) 
   conn.commit() 
  except Exception: 
   pass 
# -------- User helpers -------- 
def get_current_user(conn): 
 row = conn.execute("SELECT value FROM app_setting WHERE key='current_user_id'").fetchone() 
 if not row or not row[0]: 
  return None 
 try: 
  uid = int(row[0]) 
 except Exception: 
  return None 
 row2 = conn.execute( 
  'SELECT id, full_name, email, phone, role, org_unit FROM app_user WHERE id=?', (uid,) 
 ).fetchone() 
 return row2 
def set_current_user(conn, user_id: int): 
 with conn: 
  conn.execute("INSERT INTO app_setting(key, value) VALUES('current_user_id', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(int(user_id)),)) 
def upsert_user(conn, full_name: str, email: str = None, phone: str = None, role: str = 'user', org_unit: str = None) -> int: 
 cur = conn.cursor() 
 if email: 
  row = cur.execute('SELECT id FROM app_user WHERE email=?', (email,)).fetchone() 
  if row: 
   uid = row[0] 
   with conn: 
    cur.execute('UPDATE app_user SET full_name=?, phone=?, role=?, org_unit=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (full_name, phone, role, org_unit, uid)) 
   return uid 
 row = cur.execute('SELECT id FROM app_user WHERE full_name=? AND (phone IS ? OR phone=?)', (full_name, phone, phone)).fetchone() 
 if row: 
  uid = row[0] 
  with conn: 
   cur.execute('UPDATE app_user SET email=?, role=?, org_unit=?, updated_at=CURRENT_TIMESTAMP WHERE id=?', (email, role, org_unit, uid)) 
  return uid 
 with conn: 
  cur.execute('INSERT INTO app_user(full_name, email, phone, role, org_unit) VALUES (?,?,?,?,?)', (full_name, email, phone, role, org_unit)) 
 return cur.lastrowid
