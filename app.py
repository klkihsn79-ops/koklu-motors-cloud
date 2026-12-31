import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv("DATABASE_URL", "")
APP_SECRET = os.getenv("APP_SECRET", "")
BOOTSTRAP_ADMIN_PASSWORD = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
BOOTSTRAP_AKAY_PASSWORD = os.getenv("BOOTSTRAP_AKAY_PASSWORD", "")
BOOTSTRAP_ERKAN_PASSWORD = os.getenv("BOOTSTRAP_ERKAN_PASSWORD", "")
JWT_ALGORITHM = "HS256"
TOKEN_HOURS = 12

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL ortam değişkeni tanımlı değil.")
if not APP_SECRET or len(APP_SECRET) < 32:
    raise RuntimeError("APP_SECRET en az 32 karakter olmalı.")

app = FastAPI(title="Köklü Motors Cloud", version="0.1.0")
app.mount("/static", StaticFiles(directory="static"), name="static")
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)

def db():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)

def init_db():
    with db() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('manager','partner')),
            password_hash TEXT NOT NULL,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS audit_log (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL,
            action TEXT NOT NULL,
            detail JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS vehicles (
            id BIGSERIAL PRIMARY KEY,
            plate TEXT UNIQUE NOT NULL,
            brand TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            model_year INTEGER,
            trim TEXT NOT NULL DEFAULT '',
            transmission TEXT NOT NULL DEFAULT '',
            color TEXT NOT NULL DEFAULT '',
            fuel_type TEXT NOT NULL DEFAULT '',
            buyer_info TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            purchase_price NUMERIC(14,2) NOT NULL DEFAULT 0,
            sale_price NUMERIC(14,2) NOT NULL DEFAULT 0,
            listing_price NUMERIC(14,2) NOT NULL DEFAULT 0,
            purchase_date DATE,
            sale_date DATE,
            status TEXT NOT NULL DEFAULT 'Stokta',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id BIGSERIAL PRIMARY KEY,
            vehicle_id BIGINT REFERENCES vehicles(id),
            expense_type TEXT NOT NULL,
            amount NUMERIC(14,2) NOT NULL,
            payer TEXT NOT NULL DEFAULT 'ŞİRKET',
            payment_method TEXT NOT NULL DEFAULT 'NAKİT',
            expense_date DATE NOT NULL DEFAULT CURRENT_DATE,
            description TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS partner_transactions (
            id BIGSERIAL PRIMARY KEY,
            partner_username TEXT NOT NULL,
            amount NUMERIC(14,2) NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            transaction_date DATE NOT NULL DEFAULT CURRENT_DATE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        """)
        # Safe link from partner current-account entries to the expense that created them.
        conn.execute("ALTER TABLE partner_transactions ADD COLUMN IF NOT EXISTS source_expense_id BIGINT UNIQUE REFERENCES expenses(id)")
        # Add new vehicle fields safely to existing databases; existing rows are preserved.
        for column, definition in [
            ("trim", "TEXT NOT NULL DEFAULT ''"),
            ("transmission", "TEXT NOT NULL DEFAULT ''"),
            ("color", "TEXT NOT NULL DEFAULT ''"),
            ("fuel_type", "TEXT NOT NULL DEFAULT ''"),
            ("buyer_info", "TEXT NOT NULL DEFAULT ''"),
            ("notes", "TEXT NOT NULL DEFAULT ''"),
        ]:
            conn.execute(f"ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS {column} {definition}")
        users = [
            ("IHSAN", "İhsan Köklü", "manager", BOOTSTRAP_ADMIN_PASSWORD),
            ("AKAY", "İslam Akay Erdem", "partner", BOOTSTRAP_AKAY_PASSWORD),
            ("ERKAN", "Erkan Palabıyık", "partner", BOOTSTRAP_ERKAN_PASSWORD),
        ]
        for username, display_name, role, password in users:
            if password:
                conn.execute("""
                    INSERT INTO users(username,display_name,role,password_hash)
                    VALUES (%s,%s,%s,%s)
                    ON CONFLICT(username) DO NOTHING
                """, (username, display_name, role, pwd.hash(password)))

@app.on_event("startup")
def startup():
    init_db()

class LoginBody(BaseModel):
    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=1, max_length=200)

class VehicleCreateBody(BaseModel):
    plate: str = Field(min_length=3, max_length=20)
    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=100)
    trim: str = Field(default="", max_length=100)
    model_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    transmission: str = Field(default="", max_length=40)
    color: str = Field(default="", max_length=50)
    fuel_type: str = Field(default="", max_length=40)
    purchase_price: float = Field(ge=0, le=999999999)
    listing_price: float = Field(default=0, ge=0, le=999999999)
    purchase_date: str
    notes: str = Field(default="", max_length=3000)

class ListingPriceBody(BaseModel):
    listing_price: float = Field(ge=0, le=999999999)

class ExpenseBody(BaseModel):
    vehicle_id: Optional[int] = None
    expense_type: str = Field(min_length=2, max_length=100)
    amount: float = Field(gt=0, le=999999999)
    payer: str = "ŞİRKET"
    payment_method: str = "NAKİT"
    expense_date: str
    description: str = ""

def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if not credentials:
        raise HTTPException(401, "Oturum açmanız gerekiyor.")
    try:
        payload = jwt.decode(credentials.credentials, APP_SECRET, algorithms=[JWT_ALGORITHM])
        username = payload.get("sub")
    except JWTError:
        raise HTTPException(401, "Oturum süresi dolmuş. Tekrar giriş yapın.")
    with db() as conn:
        user = conn.execute("SELECT username,display_name,role,active FROM users WHERE username=%s", (username,)).fetchone()
    if not user or not user["active"]:
        raise HTTPException(401, "Kullanıcı hesabı etkin değil.")
    return user

def manager_only(user=Depends(current_user)):
    if user["role"] != "manager":
        raise HTTPException(403, "Bu işlem yalnızca yönetici tarafından yapılabilir.")
    return user

@app.get("/", response_class=HTMLResponse)
def home():
    with open("static/index.html", encoding="utf-8") as f:
        return f.read()

@app.get("/api/health")
def health():
    with db() as conn:
        conn.execute("SELECT 1")
    return {"ok": True, "app": "Köklü Motors Cloud"}

@app.post("/api/login")
def login(body: LoginBody):
    username = body.username.strip().upper()
    with db() as conn:
        user = conn.execute("SELECT * FROM users WHERE username=%s", (username,)).fetchone()
    if not user or not user["active"] or not pwd.verify(body.password, user["password_hash"]):
        raise HTTPException(401, "Kullanıcı adı veya şifre hatalı.")
    token = jwt.encode(
        {"sub": username, "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)},
        APP_SECRET, algorithm=JWT_ALGORITHM
    )
    with db() as conn:
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
                     (username, "Giriş yaptı", psycopg.types.json.Jsonb({})))
    return {"token": token, "user": {"username": username, "display_name": user["display_name"], "role": user["role"]}}

@app.get("/api/me")
def me(user=Depends(current_user)):
    return user

@app.get("/api/dashboard")
def dashboard(user=Depends(current_user)):
    with db() as conn:
        vehicles = conn.execute("SELECT COUNT(*) AS count, COALESCE(SUM(purchase_price),0) AS purchase_total FROM vehicles WHERE status='Stokta'").fetchone()
        expenses = conn.execute("SELECT COALESCE(SUM(amount),0) AS total FROM expenses").fetchone()
        recent = conn.execute("SELECT id,plate,brand,model,model_year, purchase_price,sale_price,listing_price,status FROM vehicles ORDER BY id DESC LIMIT 30").fetchall()
    return {"stock_count": vehicles["count"], "stock_purchase_total": float(vehicles["purchase_total"]), "expense_total": float(expenses["total"]), "vehicles": recent, "role": user["role"]}

@app.get("/api/vehicles")
def list_vehicles(user=Depends(current_user)):
    with db() as conn:
        return conn.execute("""SELECT id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
            purchase_price,sale_price,listing_price,purchase_date,sale_date,status,buyer_info,notes
            FROM vehicles ORDER BY id DESC""").fetchall()

@app.get("/api/vehicles/{vehicle_id}")
def get_vehicle_detail(vehicle_id: int, user=Depends(current_user)):
    with db() as conn:
        vehicle = conn.execute("""SELECT id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
            purchase_price,sale_price,listing_price,purchase_date,sale_date,status,buyer_info,notes
            FROM vehicles WHERE id=%s""", (vehicle_id,)).fetchone()
        if not vehicle:
            raise HTTPException(404, "Araç bulunamadı.")
        expenses = conn.execute("""SELECT id,expense_type,amount,payer,payment_method,expense_date,description,created_by
            FROM expenses WHERE vehicle_id=%s ORDER BY expense_date DESC,id DESC""", (vehicle_id,)).fetchall()
    total_expenses = sum(float(x["amount"]) for x in expenses)
    return {"vehicle": vehicle, "expenses": expenses, "expense_total": total_expenses,
            "stock_cost_total": float(vehicle["purchase_price"]) + total_expenses}

@app.post("/api/vehicles")
def create_vehicle(body: VehicleCreateBody, user=Depends(manager_only)):
    plate = body.plate.strip().upper().replace(" ", "")
    if not plate:
        raise HTTPException(400, "Plaka zorunludur.")
    with db() as conn:
        try:
            row = conn.execute("""INSERT INTO vehicles
                (plate,brand,model,trim,model_year,transmission,color,fuel_type,purchase_price,
                 listing_price,purchase_date,notes)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (plate, body.brand.strip(), body.model.strip(), body.trim.strip(), body.model_year,
                 body.transmission, body.color.strip(), body.fuel_type, body.purchase_price,
                 body.listing_price, body.purchase_date, body.notes.strip())).fetchone()
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Bu plaka ile kayıtlı bir araç zaten var.")
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Araç ekledi", psycopg.types.json.Jsonb(
                {"vehicle_id": row["id"], "plate": plate})))
    return {"ok": True, "id": row["id"], "plate": plate}

@app.patch("/api/vehicles/{vehicle_id}/listing-price")
def update_listing_price(vehicle_id: int, body: ListingPriceBody, user=Depends(current_user)):
    with db() as conn:
        row = conn.execute("SELECT listing_price FROM vehicles WHERE id=%s", (vehicle_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Araç bulunamadı.")
        old = float(row["listing_price"])
        conn.execute("UPDATE vehicles SET listing_price=%s WHERE id=%s", (body.listing_price, vehicle_id))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "İlan fiyatı değişti",
             psycopg.types.json.Jsonb({"vehicle_id": vehicle_id, "old": old, "new": body.listing_price})))
    return {"ok": True, "old": old, "new": body.listing_price}

@app.get("/api/expenses")
def list_expenses(user=Depends(current_user)):
    with db() as conn:
        return conn.execute("""SELECT e.id,e.expense_type,e.amount,e.payer,e.payment_method,e.expense_date,
            e.description,e.created_by,v.plate FROM expenses e LEFT JOIN vehicles v ON v.id=e.vehicle_id
            ORDER BY e.id DESC LIMIT 500""").fetchall()

@app.post("/api/expenses")
def add_expense(body: ExpenseBody, user=Depends(current_user)):
    payer = body.payer.strip().upper()
    if payer not in {"ŞİRKET", "IHSAN", "ERKAN", "AKAY"}:
        raise HTTPException(400, "Ödeme yapan bilgisi geçersiz.")
    with db() as conn:
        if body.vehicle_id and not conn.execute("SELECT id FROM vehicles WHERE id=%s", (body.vehicle_id,)).fetchone():
            raise HTTPException(404, "Araç bulunamadı.")
        row = conn.execute("""INSERT INTO expenses(vehicle_id,expense_type,amount,payer,payment_method,
            expense_date,description,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (body.vehicle_id, body.expense_type.strip(), body.amount, payer, body.payment_method,
             body.expense_date, body.description, user["username"])).fetchone()
        partner = payer if payer in {"IHSAN", "ERKAN", "AKAY"} else None
        if partner:
            conn.execute("""INSERT INTO partner_transactions
                (partner_username,amount,description,transaction_date,source_expense_id,direction)
                VALUES (%s,%s,%s,%s,%s,'Ortak masraf ödedi')""",
                (partner, body.amount, f"Araç masrafı: {body.expense_type} (Masraf #{row['id']})",
                 body.expense_date, row["id"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Masraf ekledi", psycopg.types.json.Jsonb(
                {"expense_id": row["id"], "vehicle_id": body.vehicle_id, "amount": body.amount, "payer": payer})))
    return {"ok": True, "id": row["id"], "partner_credit_created": payer != "ŞİRKET"}

@app.get("/api/audit")
def audit(user=Depends(manager_only)):
    with db() as conn:
        return conn.execute("SELECT username,action,detail,created_at FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()


class PartnerTransactionBody(BaseModel):
    partner_username: str
    direction: str
    amount: float = Field(gt=0, le=999999999)
    account: str = "Kasa"
    txn_date: str
    description: str = ""

class CompanyTransactionBody(BaseModel):
    direction: str
    account: str
    amount: float = Field(gt=0, le=999999999)
    txn_date: str
    description: str = ""

@app.get("/api/accounting/partners")
def partner_ledgers(user=Depends(manager_only)):
    with db() as conn:
        rows = conn.execute("""
            SELECT u.username,u.display_name,
              COALESCE(SUM(CASE
                WHEN pt.direction IN ('Şirkete para yatırdı','Ortak masraf ödedi','Şirket ortağa borçlandı') THEN pt.amount
                WHEN pt.direction IN ('Şirket ortağa ödeme yaptı','Ortak şirketten para çekti','Şirket ortağa ödeme yaptı') THEN -pt.amount
                ELSE 0 END),0) AS balance,
              COUNT(pt.id) AS transaction_count
            FROM users u LEFT JOIN partner_transactions pt ON pt.partner_username=u.username
            WHERE u.role='partner' OR u.username='IHSAN'
            GROUP BY u.username,u.display_name ORDER BY u.username
        """).fetchall()
    return rows

@app.get("/api/accounting/partners/{username}")
def partner_ledger_detail(username: str, user=Depends(current_user)):
    username = username.strip().upper()
    if user["role"] != "manager" and user["username"] != username:
        raise HTTPException(403, "Bu cari hesabı görüntüleme yetkiniz yok.")
    with db() as conn:
        rows = conn.execute("""
            SELECT id,partner_username,direction,amount,account,transaction_date,description,source_type,source_id
            FROM partner_transactions WHERE partner_username=%s ORDER BY transaction_date DESC,id DESC
        """, (username,)).fetchall()
    return rows

@app.post("/api/accounting/partners")
def add_partner_transaction(body: PartnerTransactionBody, user=Depends(manager_only)):
    partner = body.partner_username.strip().upper()
    if partner not in {"IHSAN","ERKAN","AKAY"}:
        raise HTTPException(400, "Ortak bilgisi geçersiz.")
    if body.direction not in {"Şirkete para yatırdı","Şirket ortağa ödeme yaptı"}:
        raise HTTPException(400, "Cari işlem yönü geçersiz.")
    if body.account not in {"Kasa","Banka"}:
        raise HTTPException(400, "Hesap türü geçersiz.")
    with db() as conn:
        row = conn.execute("""
            INSERT INTO partner_transactions(partner_username,partner,amount,direction,account,transaction_date,description,source_type)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'manual') RETURNING id
        """, (partner,partner,body.amount,body.direction,body.account,body.txn_date,body.description)).fetchone()
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Ortak cari hareketi ekledi", psycopg.types.json.Jsonb(
                {"transaction_id":row["id"],"partner":partner,"direction":body.direction,"amount":body.amount})))
    return {"ok":True,"id":row["id"]}

@app.get("/api/accounting/company")
def company_ledger(user=Depends(manager_only)):
    with db() as conn:
        rows = conn.execute("""
            SELECT id,direction,account,amount,txn_date,description,source_type,source_id
            FROM company_transactions ORDER BY txn_date DESC,id DESC LIMIT 500
        """).fetchall()
        totals = conn.execute("""
            SELECT account,
              COALESCE(SUM(CASE WHEN direction IN ('Giriş','Gelir','Tahsilat') THEN amount ELSE -amount END),0) AS balance
            FROM company_transactions GROUP BY account ORDER BY account
        """).fetchall()
    return {"transactions":rows,"balances":totals}

@app.post("/api/accounting/company")
def add_company_transaction(body: CompanyTransactionBody, user=Depends(manager_only)):
    if body.direction not in {"Giriş","Çıkış"}:
        raise HTTPException(400, "Hareket yönü geçersiz.")
    if body.account not in {"Kasa","Banka"}:
        raise HTTPException(400, "Hesap türü geçersiz.")
    with db() as conn:
        row = conn.execute("""
            INSERT INTO company_transactions(direction,account,amount,txn_date,description,created_by,source_type)
            VALUES (%s,%s,%s,%s,%s,%s,'manual') RETURNING id
        """, (body.direction,body.account,body.amount,body.txn_date,body.description,user["username"])).fetchone()
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Şirket kasa/banka hareketi ekledi", psycopg.types.json.Jsonb(
                {"transaction_id":row["id"],"direction":body.direction,"account":body.account,"amount":body.amount})))
    return {"ok":True,"id":row["id"]}
