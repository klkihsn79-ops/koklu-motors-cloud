import os
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.request import Request as UrlRequest, urlopen
import urllib.parse
from urllib.error import HTTPError, URLError
from fastapi.responses import Response

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Depends, Request, Body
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

class VehicleUpdateBody(BaseModel):
    plate: str = Field(min_length=3, max_length=20)
    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=100)
    trim: str = Field(default="", max_length=100)
    model_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    transmission: str = Field(default="", max_length=40)
    color: str = Field(default="", max_length=50)
    fuel_type: str = Field(default="", max_length=40)
    purchase_date: str
    notes: str = Field(default="", max_length=3000)

class ListingPriceBody(BaseModel):
    listing_price: float = Field(ge=0, le=999999999)

class SaleBody(BaseModel):
    sale_price: float = Field(gt=0, le=999999999)
    sale_date: str
    buyer_info: str = Field(default="", max_length=1000)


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
def home(request: Request):
    host = (request.headers.get("host") or "").split(":")[0].lower()
    page = "customer.html" if host in {"www.koklumotors.com", "koklumotors.com"} else "index.html"
    with open(f"static/{page}", encoding="utf-8") as f:
        return f.read()

@app.get("/robots.txt")
def robots_txt(request: Request):
    host = (request.headers.get("host") or "www.koklumotors.com").split(":")[0].lower()
    base = "https://www.koklumotors.com" if host in {"www.koklumotors.com", "koklumotors.com"} else "https://www.koklumotors.com"
    return Response(
        content=f"User-agent: *\\nAllow: /\\nDisallow: /api/\\nDisallow: /panel\\nSitemap: {base}/sitemap.xml\\n",
        media_type="text/plain; charset=utf-8"
    )

@app.get("/sitemap.xml")
def sitemap_xml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://www.koklumotors.com/</loc>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>"""
    return Response(content=xml, media_type="application/xml")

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
        if user["role"] == "manager":
            recent = conn.execute("SELECT id,plate,brand,model,model_year,purchase_price,sale_price,listing_price,status FROM vehicles ORDER BY id DESC LIMIT 30").fetchall()
        else:
            recent = conn.execute("SELECT id,plate,brand,model,model_year,listing_price,status FROM vehicles ORDER BY id DESC LIMIT 30").fetchall()
    manager = user["role"] == "manager"
    return {"stock_count": vehicles["count"], "stock_purchase_total": float(vehicles["purchase_total"]) if manager else None,
            "expense_total": float(expenses["total"]) if manager else None, "vehicles": recent, "role": user["role"]}

@app.get("/api/vehicles")
def list_vehicles(user=Depends(current_user)):
    with db() as conn:
        if user["role"] == "manager":
            return conn.execute("""SELECT id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
                purchase_price,sale_price,listing_price,purchase_date,sale_date,status,buyer_info,notes,is_published
                FROM vehicles ORDER BY id DESC""").fetchall()
        return conn.execute("""SELECT id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
            listing_price,purchase_date,sale_date,status,is_published FROM vehicles ORDER BY id DESC""").fetchall()

@app.patch("/api/vehicles/{vehicle_id}/publish")
def set_vehicle_publication(vehicle_id: int, body: dict = Body(...), user=Depends(manager_only)):
    publish = bool(body.get("is_published", False))
    with db() as conn:
        row = conn.execute("SELECT id,plate,status FROM vehicles WHERE id=%s", (vehicle_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Araç bulunamadı.")
        if publish and row["status"] != "Stokta":
            raise HTTPException(400, "Yalnızca stokta olan araçlar yayınlanabilir.")
        conn.execute("UPDATE vehicles SET is_published=%s WHERE id=%s", (publish, vehicle_id))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Araç internet sitesi yayın durumu değişti",
             psycopg.types.json.Jsonb({"vehicle_id": vehicle_id, "plate": row["plate"], "is_published": publish})))
    return {"ok": True, "is_published": publish}

@app.get("/api/public/vehicles")
def public_vehicle_list():
    with db() as conn:
        rows = conn.execute("""
            SELECT v.id,v.brand,v.model,v.trim,v.model_year,v.transmission,v.color,v.fuel_type,v.listing_price,
                   COALESCE(vp.mileage,0) AS mileage
            FROM vehicles v
            LEFT JOIN vehicle_profiles vp ON vp.vehicle_id=v.id
            WHERE v.is_published=TRUE AND v.status='Stokta'
            ORDER BY created_at DESC,id DESC
        """).fetchall()
        for row in rows:
            row["photos"] = conn.execute("""
                SELECT slot,storage_path,mime_type FROM vehicle_photos WHERE vehicle_id=%s
                ORDER BY CASE slot WHEN 'portrait' THEN 0 ELSE 1 END,slot
            """, (row["id"],)).fetchall()
    return rows

@app.get("/api/public/vehicles/{vehicle_id}/photos/{slot}")
def public_vehicle_photo(vehicle_id: int, slot: str):
    with db() as conn:
        row = conn.execute("""
            SELECT p.storage_path,p.mime_type
            FROM vehicle_photos p JOIN vehicles v ON v.id=p.vehicle_id
            WHERE p.vehicle_id=%s AND p.slot=%s AND p.storage_path IS NOT NULL
              AND v.is_published=TRUE AND v.status='Stokta'
        """, (vehicle_id, slot)).fetchone()
    if not row:
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    content = _storage_request("GET", row["storage_path"])
    return Response(content=content, media_type=row["mime_type"] or "application/octet-stream",
                    headers={"Cache-Control":"public, max-age=300"})

@app.get("/api/vehicles/{vehicle_id}")
def get_vehicle_detail(vehicle_id: int, user=Depends(current_user)):
    with db() as conn:
        vehicle = conn.execute("""SELECT id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
            purchase_price,sale_price,listing_price,purchase_date,sale_date,status,buyer_info,notes,is_published
            FROM vehicles WHERE id=%s""", (vehicle_id,)).fetchone()
        if not vehicle:
            raise HTTPException(404, "Araç bulunamadı.")
        expenses = conn.execute("""SELECT id,expense_type,amount,payer,payment_method,expense_date,description,created_by
            FROM expenses WHERE vehicle_id=%s ORDER BY expense_date DESC,id DESC""", (vehicle_id,)).fetchall()
    if user["role"] != "manager":
        vehicle = {k:v for k,v in vehicle.items() if k not in {"purchase_price","sale_price","buyer_info","notes"}}
        expenses = [{k:v for k,v in x.items() if k not in {"amount","payer","payment_method"}} for x in expenses]
        return {"vehicle": vehicle, "expenses": expenses}
    total_expenses = sum(float(x["amount"]) for x in expenses)
    return {"vehicle": vehicle, "expenses": expenses, "expense_total": total_expenses,
            "stock_cost_total": float(vehicle["purchase_price"]) + total_expenses}

@app.post("/api/vehicles")
def create_vehicle(body: VehicleCreateBody, user=Depends(current_user)):
    plate = body.plate.strip().upper().replace(" ", "")
    if not plate:
        raise HTTPException(400, "Plaka zorunludur.")
    with db() as conn:
        try:
            sync_id = str(uuid4())
            row = conn.execute("""INSERT INTO vehicles
                (sync_id,plate,brand,model,trim,model_year,transmission,color,fuel_type,purchase_price,
                 listing_price,purchase_date,notes)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (sync_id,plate, body.brand.strip(), body.model.strip(), body.trim.strip(), body.model_year,
                 body.transmission, body.color.strip(), body.fuel_type, body.purchase_price,
                 body.listing_price, body.purchase_date, body.notes.strip())).fetchone()
            sync_payload = {"plate":plate,"brand":body.brand.strip(),"model":body.model.strip(),"trim":body.trim.strip(),
                "model_year":body.model_year,"transmission":body.transmission,"color":body.color.strip(),"fuel_type":body.fuel_type,
                "purchase_price":body.purchase_price,"sale_price":0,"listing_price":body.listing_price,
                "purchase_date":body.purchase_date,"sale_date":None,"status":"Stokta","buyer_info":"","notes":body.notes.strip()}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'vehicles','upsert',%s,%s,%s)",
                (str(uuid4()),sync_id,psycopg.types.json.Jsonb(sync_payload),user["username"]))
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Bu plaka ile kayıtlı bir araç zaten var.")
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Araç ekledi", psycopg.types.json.Jsonb(
                {"vehicle_id": row["id"], "plate": plate})))
    return {"ok": True, "id": row["id"], "plate": plate}

@app.put("/api/vehicles/{vehicle_id}")
def update_vehicle(vehicle_id: int, body: VehicleUpdateBody, user=Depends(current_user)):
    plate = body.plate.strip().upper().replace(" ", "")
    if not plate:
        raise HTTPException(400, "Plaka zorunludur.")
    with db() as conn:
        vehicle = conn.execute("SELECT * FROM vehicles WHERE id=%s FOR UPDATE", (vehicle_id,)).fetchone()
        if not vehicle:
            raise HTTPException(404, "Araç bulunamadı.")
        try:
            conn.execute("""UPDATE vehicles SET plate=%s,brand=%s,model=%s,trim=%s,model_year=%s,
                transmission=%s,color=%s,fuel_type=%s,purchase_date=%s,notes=%s WHERE id=%s""",
                (plate,body.brand.strip(),body.model.strip(),body.trim.strip(),body.model_year,
                 body.transmission,body.color.strip(),body.fuel_type,body.purchase_date,body.notes.strip(),vehicle_id))
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "Bu plaka başka bir araca ait.")
        sync_id = vehicle["sync_id"] or str(uuid4())
        conn.execute("UPDATE vehicles SET sync_id=%s WHERE id=%s", (sync_id,vehicle_id))
        payload = {"plate":plate,"brand":body.brand.strip(),"model":body.model.strip(),"trim":body.trim.strip(),
            "model_year":body.model_year,"transmission":body.transmission,"color":body.color.strip(),
            "fuel_type":body.fuel_type,"purchase_price":float(vehicle["purchase_price"]),
            "sale_price":float(vehicle["sale_price"]),"listing_price":float(vehicle["listing_price"]),
            "purchase_date":body.purchase_date,"sale_date":vehicle["sale_date"].isoformat() if vehicle["sale_date"] else None,
            "status":vehicle["status"],"buyer_info":vehicle["buyer_info"],"notes":body.notes.strip()}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'vehicles','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"],"Araç bilgilerini güncelledi",psycopg.types.json.Jsonb({"vehicle_id":vehicle_id,"plate":plate})))
    return {"ok":True,"id":vehicle_id,"plate":plate}

@app.patch("/api/vehicles/{vehicle_id}/sale")
def sell_vehicle(vehicle_id: int, body: SaleBody, user=Depends(current_user)):
    with db() as conn:
        vehicle = conn.execute("SELECT * FROM vehicles WHERE id=%s FOR UPDATE", (vehicle_id,)).fetchone()
        if not vehicle:
            raise HTTPException(404, "Araç bulunamadı.")
        if vehicle["status"] != "Stokta":
            raise HTTPException(400, "Bu araç stokta değil.")
        sync_id = vehicle["sync_id"] or str(uuid4())
        conn.execute("""UPDATE vehicles SET sync_id=%s,sale_price=%s,sale_date=%s,buyer_info=%s,
            status='Satıldı',is_published=FALSE WHERE id=%s""",
            (sync_id,body.sale_price,body.sale_date,body.buyer_info.strip(),vehicle_id))
        payload = {"plate":vehicle["plate"],"brand":vehicle["brand"],"model":vehicle["model"],
            "trim":vehicle["trim"],"model_year":vehicle["model_year"],"transmission":vehicle["transmission"],
            "color":vehicle["color"],"fuel_type":vehicle["fuel_type"],
            "purchase_price":float(vehicle["purchase_price"]),"sale_price":body.sale_price,
            "listing_price":float(vehicle["listing_price"]),
            "purchase_date":vehicle["purchase_date"].isoformat() if vehicle["purchase_date"] else None,
            "sale_date":body.sale_date,"status":"Satıldı","buyer_info":body.buyer_info.strip(),
            "notes":vehicle["notes"]}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'vehicles','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"],"Araç satışı kaydetti",psycopg.types.json.Jsonb(
                {"vehicle_id":vehicle_id,"plate":vehicle["plate"],"sale_price":body.sale_price})))
    return {"ok":True,"id":vehicle_id,"status":"Satıldı"}

@app.patch("/api/vehicles/{vehicle_id}/listing-price")
def update_listing_price(vehicle_id: int, body: ListingPriceBody, user=Depends(current_user)):
    with db() as conn:
        row = conn.execute("SELECT listing_price FROM vehicles WHERE id=%s", (vehicle_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Araç bulunamadı.")
        old = float(row["listing_price"])
        sync_row = conn.execute("SELECT * FROM vehicles WHERE id=%s FOR UPDATE",(vehicle_id,)).fetchone()
        sync_id = sync_row["sync_id"] or str(uuid4())
        conn.execute("UPDATE vehicles SET listing_price=%s,sync_id=%s WHERE id=%s", (body.listing_price,sync_id,vehicle_id))
        sync_payload={"plate":sync_row["plate"],"brand":sync_row["brand"],"model":sync_row["model"],"trim":sync_row["trim"],
            "model_year":sync_row["model_year"],"transmission":sync_row["transmission"],"color":sync_row["color"],
            "fuel_type":sync_row["fuel_type"],"purchase_price":float(sync_row["purchase_price"]),"sale_price":float(sync_row["sale_price"]),
            "listing_price":body.listing_price,"purchase_date":sync_row["purchase_date"].isoformat() if sync_row["purchase_date"] else None,
            "sale_date":sync_row["sale_date"].isoformat() if sync_row["sale_date"] else None,"status":sync_row["status"],
            "buyer_info":sync_row["buyer_info"],"notes":sync_row["notes"]}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'vehicles','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(sync_payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "İlan fiyatı değişti",
             psycopg.types.json.Jsonb({"vehicle_id": vehicle_id, "old": old, "new": body.listing_price})))
    return {"ok": True, "old": old, "new": body.listing_price}

@app.get("/api/expenses")
def list_expenses(user=Depends(current_user)):
    with db() as conn:
        if user["role"] == "manager":
            return conn.execute("""SELECT e.id,e.vehicle_id,e.expense_type,e.amount,e.payer,e.payment_method,e.expense_date,
                e.description,e.created_by,v.plate FROM expenses e LEFT JOIN vehicles v ON v.id=e.vehicle_id
                ORDER BY e.id DESC LIMIT 500""").fetchall()
        # Partners can view operational labels and dates, not financial details.
        return conn.execute("""SELECT e.id,e.expense_type,e.expense_date,e.description,v.plate
            FROM expenses e LEFT JOIN vehicles v ON v.id=e.vehicle_id
            ORDER BY e.id DESC LIMIT 500""").fetchall()

@app.post("/api/expenses")
def add_expense(body: ExpenseBody, user=Depends(current_user)):
    payer = body.payer.strip().upper()
    if payer not in {"ŞİRKET", "IHSAN", "ERKAN", "AKAY"}:
        raise HTTPException(400, "Ödeme yapan bilgisi geçersiz.")
    with db() as conn:
        if body.vehicle_id and not conn.execute("SELECT id FROM vehicles WHERE id=%s", (body.vehicle_id,)).fetchone():
            raise HTTPException(404, "Araç bulunamadı.")
        sync_id = str(uuid4())
        vehicle = conn.execute("SELECT plate FROM vehicles WHERE id=%s",(body.vehicle_id,)).fetchone() if body.vehicle_id else None
        row = conn.execute("""INSERT INTO expenses(sync_id,vehicle_id,expense_type,amount,payer,payment_method,
            expense_date,description,created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (sync_id,body.vehicle_id, body.expense_type.strip(), body.amount, payer, body.payment_method,
             body.expense_date, body.description, user["username"])).fetchone()
        sync_payload={"vehicle_plate":vehicle["plate"] if vehicle else None,"expense_type":body.expense_type.strip(),
            "amount":body.amount,"payer":payer,"payment_method":body.payment_method,
            "expense_date":body.expense_date,"description":body.description}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'expenses','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(sync_payload),user["username"]))
        partner = payer if payer in {"IHSAN", "ERKAN", "AKAY"} else None
        if partner:
            partner_sync_id=str(uuid4())
            partner_description=f"Araç masrafı: {body.expense_type} (Masraf #{row['id']})"
            conn.execute("""INSERT INTO partner_transactions
                (sync_id,partner_username,partner,amount,description,transaction_date,source_expense_id,direction,account,source_type)
                VALUES (%s,%s,%s,%s,%s,%s,%s,'Ortak masraf ödedi','Kasa','expense')""",
                (partner_sync_id,partner,partner,body.amount,partner_description,body.expense_date,row["id"]))
            partner_payload={"partner_username":partner,"partner":partner,"direction":"Ortak masraf ödedi",
                "amount":body.amount,"account":"Kasa","txn_date":body.expense_date,"description":partner_description}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'partner_transactions','upsert',%s,%s,%s)",
                (str(uuid4()),partner_sync_id,psycopg.types.json.Jsonb(partner_payload),user["username"]))
        else:
            company_sync_id=str(uuid4())
            company_account={"NAKİT":"Kasa","NAKIT":"Kasa","HESAPTAN":"Banka","KREDİ KARTINDAN":"Kredi Kartı"}.get(body.payment_method.upper(),"Kasa")
            company_description=f"Masraf: {body.expense_type.strip()} - {body.description}"
            conn.execute("""INSERT INTO company_transactions(sync_id,direction,account,amount,txn_date,description,created_by,source_type,source_id)
                VALUES (%s,'Çıkış',%s,%s,%s,%s,%s,'expense',%s)""",
                (company_sync_id,company_account,body.amount,body.expense_date,company_description,user["username"],row["id"]))
            company_payload={"direction":"Çıkış","account":company_account,"amount":body.amount,
                "txn_date":body.expense_date,"description":company_description}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_transactions','upsert',%s,%s,%s)",
                (str(uuid4()),company_sync_id,psycopg.types.json.Jsonb(company_payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Masraf ekledi", psycopg.types.json.Jsonb(
                {"expense_id": row["id"], "vehicle_id": body.vehicle_id, "amount": body.amount, "payer": payer})))
    return {"ok": True, "id": row["id"], "partner_credit_created": payer != "ŞİRKET"}

@app.put("/api/expenses/{expense_id}")
def update_expense(expense_id: int, body: ExpenseBody, user=Depends(manager_only)):
    payer = body.payer.strip().upper()
    if payer not in {"ŞİRKET", "IHSAN", "ERKAN", "AKAY"}:
        raise HTTPException(400, "Ödeme yapan bilgisi geçersiz.")
    with db() as conn:
        old = conn.execute("SELECT * FROM expenses WHERE id=%s FOR UPDATE", (expense_id,)).fetchone()
        if not old:
            raise HTTPException(404, "Masraf kaydı bulunamadı.")
        if body.vehicle_id and not conn.execute("SELECT id FROM vehicles WHERE id=%s", (body.vehicle_id,)).fetchone():
            raise HTTPException(404, "Araç bulunamadı.")
        conn.execute("""UPDATE expenses SET vehicle_id=%s,expense_type=%s,amount=%s,payer=%s,
            payment_method=%s,expense_date=%s,description=%s WHERE id=%s""",
            (body.vehicle_id,body.expense_type.strip(),body.amount,payer,body.payment_method,
             body.expense_date,body.description,expense_id))
        # Rebuild every generated ledger entry from the edited source expense.
        old_partner = conn.execute("SELECT sync_id FROM partner_transactions WHERE source_expense_id=%s",
                                   (expense_id,)).fetchall()
        old_company = conn.execute("SELECT sync_id FROM company_transactions WHERE source_type='expense' AND source_id=%s",
                                   (expense_id,)).fetchall()
        conn.execute("DELETE FROM partner_transactions WHERE source_expense_id=%s", (expense_id,))
        conn.execute("DELETE FROM company_transactions WHERE source_type='expense' AND source_id=%s", (expense_id,))
        for linked in old_partner:
            if linked["sync_id"]:
                conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'partner_transactions','delete',%s,%s,%s)",
                    (str(uuid4()),linked["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
        for linked in old_company:
            if linked["sync_id"]:
                conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_transactions','delete',%s,%s,%s)",
                    (str(uuid4()),linked["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
        if payer in {"IHSAN","ERKAN","AKAY"}:
            sid = str(uuid4())
            description = f"Araç/galeri masrafı: {body.expense_type.strip()} (Masraf #{expense_id})"
            conn.execute("""INSERT INTO partner_transactions
                (sync_id,partner_username,partner,amount,description,transaction_date,source_expense_id,direction,account,source_type)
                VALUES (%s,%s,%s,%s,%s,%s,%s,'Ortak masraf ödedi','Kasa','expense')""",
                (sid,payer,payer,body.amount,description,body.expense_date,expense_id))
            payload={"partner_username":payer,"partner":payer,"direction":"Ortak masraf ödedi",
                "amount":body.amount,"account":"Kasa","txn_date":body.expense_date,"description":description}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'partner_transactions','upsert',%s,%s,%s)",
                (str(uuid4()),sid,psycopg.types.json.Jsonb(payload),user["username"]))
        else:
            sid = str(uuid4())
            account={"NAKİT":"Kasa","NAKIT":"Kasa","HESAPTAN":"Banka","KREDİ KARTINDAN":"Kredi Kartı"}.get(body.payment_method.upper(),"Kasa")
            description=f"Masraf: {body.expense_type.strip()} - {body.description}"
            conn.execute("""INSERT INTO company_transactions(sync_id,direction,account,amount,txn_date,description,created_by,source_type,source_id)
                VALUES (%s,'Çıkış',%s,%s,%s,%s,%s,'expense',%s)""",
                (sid,account,body.amount,body.expense_date,description,user["username"],expense_id))
            payload={"direction":"Çıkış","account":account,"amount":body.amount,"txn_date":body.expense_date,"description":description}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_transactions','upsert',%s,%s,%s)",
                (str(uuid4()),sid,psycopg.types.json.Jsonb(payload),user["username"]))
        if old.get("sync_id"):
            vehicle = conn.execute("SELECT plate FROM vehicles WHERE id=%s",(body.vehicle_id,)).fetchone() if body.vehicle_id else None
            payload={"vehicle_plate":vehicle["plate"] if vehicle else None,"expense_type":body.expense_type.strip(),
                "amount":body.amount,"payer":payer,"payment_method":body.payment_method,
                "expense_date":body.expense_date,"description":body.description}
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'expenses','upsert',%s,%s,%s)",
                (str(uuid4()),old["sync_id"],psycopg.types.json.Jsonb(payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"],"Masraf düzenledi",psycopg.types.json.Jsonb({"expense_id":expense_id})))
    return {"ok":True,"id":expense_id}


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int, user=Depends(manager_only)):
    with db() as conn:
        expense = conn.execute(
            "SELECT id, sync_id, expense_type, amount, payer, vehicle_id FROM expenses WHERE id=%s FOR UPDATE",
            (expense_id,)
        ).fetchone()
        if not expense:
            raise HTTPException(404, "Masraf kaydı bulunamadı.")

        # Remove the linked partner current-account credit in the same transaction.
        # This prevents a deleted expense from remaining as a partner receivable.
        linked_partner = conn.execute("SELECT sync_id FROM partner_transactions WHERE source_expense_id=%s",(expense_id,)).fetchall()
        linked_company = conn.execute("SELECT sync_id FROM company_transactions WHERE source_type='expense' AND source_id=%s",(expense_id,)).fetchall()
        conn.execute("DELETE FROM partner_transactions WHERE source_expense_id=%s",(expense_id,))
        conn.execute("DELETE FROM company_transactions WHERE source_type='expense' AND source_id=%s",(expense_id,))
        for linked in linked_partner:
            if linked["sync_id"]:
                conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'partner_transactions','delete',%s,%s,%s)",
                    (str(uuid4()),linked["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
        for linked in linked_company:
            if linked["sync_id"]:
                conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_transactions','delete',%s,%s,%s)",
                    (str(uuid4()),linked["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
        conn.execute("DELETE FROM expenses WHERE id=%s", (expense_id,))
        if expense["sync_id"]:
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'expenses','delete',%s,%s,%s)",
                (str(uuid4()),expense["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
        conn.execute(
            "INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Masraf sildi", psycopg.types.json.Jsonb({
                "expense_id": expense_id,
                "expense_type": expense["expense_type"],
                "amount": float(expense["amount"]),
                "payer": expense["payer"],
                "vehicle_id": expense["vehicle_id"]
            }))
        )
    return {"ok": True, "id": expense_id}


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
        sync_id=str(uuid4())
        row = conn.execute("""
            INSERT INTO partner_transactions(sync_id,partner_username,partner,amount,direction,account,transaction_date,description,source_type)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'manual') RETURNING id
        """, (sync_id,partner,partner,body.amount,body.direction,body.account,body.txn_date,body.description)).fetchone()
        sync_payload={"partner_username":partner,"partner":partner,"direction":body.direction,"amount":body.amount,
            "account":body.account,"txn_date":body.txn_date,"description":body.description}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'partner_transactions','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(sync_payload),user["username"]))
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
        sync_id=str(uuid4())
        row = conn.execute("""
            INSERT INTO company_transactions(sync_id,direction,account,amount,txn_date,description,created_by,source_type)
            VALUES (%s,%s,%s,%s,%s,%s,%s,'manual') RETURNING id
        """, (sync_id,body.direction,body.account,body.amount,body.txn_date,body.description,user["username"])).fetchone()
        sync_payload={"direction":body.direction,"account":body.account,"amount":body.amount,"txn_date":body.txn_date,"description":body.description}
        conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_transactions','upsert',%s,%s,%s)",
            (str(uuid4()),sync_id,psycopg.types.json.Jsonb(sync_payload),user["username"]))
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
            (user["username"], "Şirket kasa/banka hareketi ekledi", psycopg.types.json.Jsonb(
                {"transaction_id":row["id"],"direction":body.direction,"account":body.account,"amount":body.amount})))
    return {"ok":True,"id":row["id"]}


# Yerel v1.4.0 modülleri için bulut API uçları.
from fastapi import Body

def _audit(user, action, detail):
    with db() as conn:
        conn.execute("INSERT INTO audit_log(username,action,detail) VALUES (%s,%s,%s)",
                     (user["username"], action, psycopg.types.json.Jsonb(detail or {})))

def _emit_sync(conn, entity, sync_id, payload, user):
    conn.execute(
        "INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,%s,'upsert',%s,%s,%s)",
        (str(uuid4()), entity, sync_id, psycopg.types.json.Jsonb(payload), user["username"])
    )

@app.get("/api/vehicles/{vehicle_id}/profile")
def cloud_vehicle_profile(vehicle_id: int, user=Depends(current_user)):
    with db() as conn:
        row=conn.execute("SELECT * FROM vehicle_profiles WHERE vehicle_id=%s",(vehicle_id,)).fetchone()
    return row or {"vehicle_id":vehicle_id,"damage_status":"Satışa Hazır","tramer_status":"Hasar kaydı yok","tramer_amount":0,"mileage":0,"bodywork_json":{},"notes":""}

@app.put("/api/vehicles/{vehicle_id}/profile")
def save_cloud_vehicle_profile(vehicle_id:int, body:dict=Body(...), user=Depends(current_user)):
    with db() as conn:
        if not conn.execute("SELECT id FROM vehicles WHERE id=%s",(vehicle_id,)).fetchone(): raise HTTPException(404,"Araç bulunamadı.")
        vehicle_sync = conn.execute("SELECT sync_id FROM vehicles WHERE id=%s",(vehicle_id,)).fetchone()
        sync_id = conn.execute("SELECT sync_id FROM vehicle_profiles WHERE vehicle_id=%s",(vehicle_id,)).fetchone()
        profile_sid = sync_id["sync_id"] if sync_id and sync_id["sync_id"] else str(uuid4())
        conn.execute("""INSERT INTO vehicle_profiles(vehicle_id,sync_id,damage_status,tramer_status,tramer_amount,mileage,inspection_date,insurance_date,bodywork_json,notes)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(vehicle_id) DO UPDATE SET sync_id=EXCLUDED.sync_id,damage_status=EXCLUDED.damage_status,tramer_status=EXCLUDED.tramer_status,
        tramer_amount=EXCLUDED.tramer_amount,mileage=EXCLUDED.mileage,inspection_date=EXCLUDED.inspection_date,
        insurance_date=EXCLUDED.insurance_date,bodywork_json=EXCLUDED.bodywork_json,notes=EXCLUDED.notes""",
        (vehicle_id,profile_sid,body.get("damage_status","Satışa Hazır"),body.get("tramer_status","Hasar kaydı yok"),body.get("tramer_amount",0),
         body.get("mileage",0),body.get("inspection_date") or None,body.get("insurance_date") or None,
         psycopg.types.json.Jsonb(body.get("bodywork_json") or {}),body.get("notes","")))
        _emit_sync(conn,"vehicle_profiles",profile_sid,{"vehicle_sync_id":vehicle_sync["sync_id"],**body},user)
    _audit(user,"Araç ekspertiz bilgisi güncelledi",{"vehicle_id":vehicle_id})
    return {"ok":True}

@app.get("/api/insurance")
def list_cloud_insurance(user=Depends(current_user)):
    with db() as conn:
        return conn.execute("SELECT i.*,v.plate FROM vehicle_insurance i JOIN vehicles v ON v.id=i.vehicle_id ORDER BY i.end_date").fetchall()

@app.post("/api/insurance")
def create_cloud_insurance(body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        vehicle=conn.execute("SELECT sync_id FROM vehicles WHERE id=%s",(body["vehicle_id"],)).fetchone()
        sid=str(uuid4())
        row=conn.execute("INSERT INTO vehicle_insurance(sync_id,vehicle_id,start_date,end_date,amount,payer) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
         (sid,body["vehicle_id"],body["start_date"],body["end_date"],body.get("amount",0),body.get("payer","ŞİRKET"))).fetchone()
        _emit_sync(conn,"vehicle_insurance",sid,{"vehicle_sync_id":vehicle["sync_id"],"start_date":body["start_date"],"end_date":body["end_date"],"amount":body.get("amount",0),"payer":body.get("payer","ŞİRKET")},user)
    _audit(user,"Sigorta kaydı ekledi",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}

@app.get("/api/inspections")
def list_cloud_inspections(user=Depends(current_user)):
    with db() as conn:
        return conn.execute("SELECT i.*,v.plate FROM vehicle_inspections i JOIN vehicles v ON v.id=i.vehicle_id ORDER BY i.next_due_date").fetchall()

@app.post("/api/inspections")
def create_cloud_inspection(body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        vehicle=conn.execute("SELECT sync_id FROM vehicles WHERE id=%s",(body["vehicle_id"],)).fetchone()
        sid=str(uuid4())
        row=conn.execute("INSERT INTO vehicle_inspections(sync_id,vehicle_id,inspection_date,next_due_date,amount,payer,notes) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
         (sid,body["vehicle_id"],body["inspection_date"],body["next_due_date"],body.get("amount",0),body.get("payer","ŞİRKET"),body.get("notes",""))).fetchone()
        _emit_sync(conn,"vehicle_inspections",sid,{"vehicle_sync_id":vehicle["sync_id"],"inspection_date":body["inspection_date"],"next_due_date":body["next_due_date"],"amount":body.get("amount",0),"payer":body.get("payer","ŞİRKET"),"notes":body.get("notes","")},user)
    _audit(user,"Muayene kaydı ekledi",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}

@app.get("/api/loans")
def list_cloud_loans(user=Depends(manager_only)):
    with db() as conn:
        rows = conn.execute("SELECT * FROM company_loans ORDER BY id DESC").fetchall()
    # interest_rate is the total flat interest percentage for the entire loan term.
    for row in rows:
        principal = float(row.get("principal") or 0)
        rate = float(row.get("interest_rate") or 0)
        row["total_interest"] = round(principal * rate / 100, 2)
        row["total_repayment"] = round(principal + row["total_interest"], 2)
        row["installment_amount"] = round(row["total_repayment"] / max(int(row.get("term_months") or 1), 1), 2)
    return rows

@app.post("/api/loans")
def create_cloud_loan(body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        sid=str(uuid4())
        row=conn.execute("""INSERT INTO company_loans(sync_id,borrower_type,borrower,lender,principal,interest_rate,term_months,payment_frequency,first_payment_date,fees,purpose)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (sid,body["borrower_type"],body["borrower"],body["lender"],body["principal"],body.get("interest_rate",0),
         body.get("term_months",0),body.get("payment_frequency","Aylık"),body.get("first_payment_date") or None,
         body.get("fees",0),body.get("purpose",""))).fetchone()
        _emit_sync(conn,"company_loans",sid,{k:body.get(k) for k in ("borrower_type","borrower","lender","principal","interest_rate","term_months","payment_frequency","first_payment_date","fees","purpose")},user)
    _audit(user,"Kredi kaydı ekledi",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}

@app.put("/api/loans/{loan_id}")
def update_cloud_loan(loan_id:int,body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        old=conn.execute("SELECT * FROM company_loans WHERE id=%s FOR UPDATE",(loan_id,)).fetchone()
        if not old: raise HTTPException(404,"Kredi kaydı bulunamadı.")
        fields=("borrower_type","borrower","lender","principal","interest_rate","term_months","payment_frequency","first_payment_date","fees","purpose")
        values={k:body.get(k,old.get(k)) for k in fields}
        conn.execute("""UPDATE company_loans SET borrower_type=%s,borrower=%s,lender=%s,principal=%s,interest_rate=%s,
            term_months=%s,payment_frequency=%s,first_payment_date=%s,fees=%s,purpose=%s WHERE id=%s""",
            (values["borrower_type"],values["borrower"],values["lender"],values["principal"],values["interest_rate"],
             values["term_months"],values["payment_frequency"],values["first_payment_date"] or None,values["fees"],values["purpose"],loan_id))
        sid=old.get("sync_id")
        if sid:
            _emit_sync(conn,"company_loans",sid,values,user)
    _audit(user,"Kredi kaydını düzenledi",{"id":loan_id})
    return {"ok":True,"id":loan_id}

@app.delete("/api/loans/{loan_id}")
def delete_cloud_loan(loan_id:int,user=Depends(manager_only)):
    with db() as conn:
        old=conn.execute("SELECT id,sync_id,lender,principal FROM company_loans WHERE id=%s FOR UPDATE",(loan_id,)).fetchone()
        if not old: raise HTTPException(404,"Kredi kaydı bulunamadı.")
        conn.execute("DELETE FROM company_loans WHERE id=%s",(loan_id,))
        if old.get("sync_id"):
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,'company_loans','delete',%s,%s,%s)",
                (str(uuid4()),old["sync_id"],psycopg.types.json.Jsonb({}),user["username"]))
    _audit(user,"Kredi kaydını sildi",{"id":loan_id,"lender":old["lender"],"principal":float(old["principal"])})
    return {"ok":True,"id":loan_id}

@app.get("/api/cards")
def list_cloud_cards(user=Depends(manager_only)):
    with db() as conn:
        return conn.execute("""SELECT c.*,
        COALESCE((SELECT SUM(e.amount) FROM card_expenses e WHERE e.card_id=c.id),0) AS spent,
        COALESCE((SELECT SUM(p.amount) FROM card_payments p WHERE p.card_id=c.id),0) AS paid
        FROM credit_cards c ORDER BY c.id DESC""").fetchall()

@app.post("/api/cards")
def create_cloud_card(body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        sid=str(uuid4())
        row=conn.execute("""INSERT INTO credit_cards(sync_id,card_type,owner,bank,card_name,credit_limit,statement_day,due_day,active)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,TRUE) RETURNING id""",
        (sid,body["card_type"],body["owner"],body["bank"],body["card_name"],body.get("credit_limit",0),
         body.get("statement_day",1),body.get("due_day",10))).fetchone()
        _emit_sync(conn,"credit_cards",sid,{k:body.get(k) for k in ("card_type","owner","bank","card_name","credit_limit","statement_day","due_day")}|{"active":True},user)
    _audit(user,"Kredi kartı tanımladı",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}

@app.get("/api/cards/{card_id}/activity")
def card_activity(card_id:int,user=Depends(manager_only)):
    with db() as conn:
        expenses=conn.execute("SELECT * FROM card_expenses WHERE card_id=%s ORDER BY expense_date DESC",(card_id,)).fetchall()
        payments=conn.execute("SELECT * FROM card_payments WHERE card_id=%s ORDER BY payment_date DESC",(card_id,)).fetchall()
    return {"expenses":expenses,"payments":payments}

@app.post("/api/cards/{card_id}/expenses")
def add_cloud_card_expense(card_id:int,body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        card=conn.execute("SELECT * FROM credit_cards WHERE id=%s AND active=TRUE",(card_id,)).fetchone()
        if not card: raise HTTPException(404,"Kart bulunamadı.")
        scope=body["expense_scope"]
        if card["card_type"]=="Şirket kartı" and scope!="Şirket harcaması": raise HTTPException(400,"Şirket kartı harcaması şirket gideri olmalı.")
        sid=str(uuid4())
        row=conn.execute("INSERT INTO card_expenses(sync_id,card_id,expense_type,expense_scope,amount,expense_date,description) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
         (sid,card_id,body["expense_type"],scope,body["amount"],body["expense_date"],body.get("description",""))).fetchone()
        _emit_sync(conn,"card_expenses",sid,{"card_sync_id":card["sync_id"],"expense_type":body["expense_type"],"expense_scope":scope,"amount":body["amount"],"expense_date":body["expense_date"],"description":body.get("description","")},user)
        if scope=="Şirket harcaması" and card["card_type"]=="Ortak kişisel kartı":
            partner={"İhsan Köklü":"IHSAN","Erkan Palabıyık":"ERKAN","İslam Akay Erdem":"AKAY"}.get(card["owner"],card["owner"].upper())
            partner_sid=str(uuid4())
            partner_row=conn.execute("INSERT INTO partner_transactions(sync_id,partner_username,partner,amount,direction,account,transaction_date,description,source_type,source_id) VALUES (%s,%s,%s,%s,'Ortak masraf ödedi','Kasa',%s,%s,'card_expense',%s) RETURNING id",
             (partner_sid,partner,partner,body["amount"],body["expense_date"],"Ortak kişisel kartıyla şirket harcaması",row["id"])).fetchone()
            _emit_sync(conn,"partner_transactions",partner_sid,{"partner_username":partner,"partner":partner,"direction":"Ortak masraf ödedi","amount":body["amount"],"account":"Kasa","txn_date":body["expense_date"],"description":"Ortak kişisel kartıyla şirket harcaması"},user)
    _audit(user,"Kart harcaması ekledi",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}

@app.post("/api/cards/{card_id}/payments")
def add_cloud_card_payment(card_id:int,body:dict=Body(...),user=Depends(manager_only)):
    with db() as conn:
        card=conn.execute("SELECT * FROM credit_cards WHERE id=%s AND active=TRUE",(card_id,)).fetchone()
        if not card: raise HTTPException(404,"Kart bulunamadı.")
        sid=str(uuid4())
        row=conn.execute("INSERT INTO card_payments(sync_id,card_id,amount,payment_date,account,description) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
         (sid,card_id,body["amount"],body["payment_date"],body["account"],body.get("description",""))).fetchone()
        _emit_sync(conn,"card_payments",sid,{"card_sync_id":card["sync_id"],"amount":body["amount"],"payment_date":body["payment_date"],"account":body["account"],"description":body.get("description","")},user)
        if card["card_type"]=="Şirket kartı":
            company_sid=str(uuid4())
            company_description="Kredi kartı ödemesi: "+card["bank"]+" "+card["card_name"]
            conn.execute("INSERT INTO company_transactions(sync_id,direction,account,amount,txn_date,description,created_by,source_type,source_id) VALUES (%s,'Çıkış',%s,%s,%s,%s,%s,'card_payment',%s)",
             (company_sid,body["account"],body["amount"],body["payment_date"],company_description,user["username"],row["id"]))
            _emit_sync(conn,"company_transactions",company_sid,{"direction":"Çıkış","account":body["account"],"amount":body["amount"],"txn_date":body["payment_date"],"description":company_description},user)
    _audit(user,"Kart ödemesi ekledi",{"id":row["id"]})
    return {"ok":True,"id":row["id"]}




# Private Supabase Storage helpers. The service-role key stays server-side.
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
PHOTO_BUCKET = "koklu-vehicle-photos"

def _storage_request(method: str, object_path: str, data: bytes = None, mime_type: str = "application/octet-stream"):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(503, "Fotoğraf deposu yapılandırılmamış.")
    safe_path = "/".join(urllib.parse.quote(part, safe="") for part in object_path.split("/") if part)
    url = f"{SUPABASE_URL}/storage/v1/object/{PHOTO_BUCKET}/{safe_path}"
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": "Bearer " + SUPABASE_SERVICE_ROLE_KEY}
    if data is not None:
        headers["Content-Type"] = mime_type
        headers["x-upsert"] = "true"
    req = UrlRequest(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=45) as response:
            return response.read()
    except HTTPError as exc:
        detail = exc.read(500).decode("utf-8", "replace")
        if exc.code == 404 and method == "DELETE": return b""
        raise HTTPException(502, f"Fotoğraf deposu hatası ({exc.code}): {detail[:250]}")
    except URLError:
        raise HTTPException(502, "Fotoğraf deposuna bağlanılamadı.")

@app.put("/api/sync/photos/{photo_sync_id}")
async def upload_sync_photo(photo_sync_id: str, request: Request, user=Depends(current_user)):
    try: UUID(photo_sync_id)
    except ValueError: raise HTTPException(400, "Fotoğraf kimliği geçersiz.")
    body = await request.body()
    if not body or len(body) > 20 * 1024 * 1024:
        raise HTTPException(413, "Fotoğraf boş veya 20 MB sınırını aşıyor.")
    mime_type = request.headers.get("content-type", "application/octet-stream").split(";")[0].lower()
    allowed = {"image/jpeg":"jpg","image/png":"png","image/webp":"webp","image/heic":"heic"}
    if mime_type not in allowed: raise HTTPException(415, "Desteklenmeyen fotoğraf biçimi.")
    with db() as conn:
        row = conn.execute("SELECT sync_id FROM vehicle_photos WHERE sync_id=%s",(photo_sync_id,)).fetchone()
        # Metadata is supplied by the following idempotent sync event; use a stable key now.
    object_path = f"{photo_sync_id}.{allowed[mime_type]}"
    _storage_request("POST", object_path, body, mime_type)
    return {"ok":True,"storage_path":object_path,"mime_type":mime_type,"size":len(body)}

@app.get("/api/sync/photos/{photo_sync_id}")
def download_sync_photo(photo_sync_id: str, user=Depends(current_user)):
    try: UUID(photo_sync_id)
    except ValueError: raise HTTPException(400, "Fotoğraf kimliği geçersiz.")
    with db() as conn:
        row = conn.execute("SELECT storage_path,mime_type FROM vehicle_photos WHERE sync_id=%s",(photo_sync_id,)).fetchone()
    if not row or not row["storage_path"]: raise HTTPException(404, "Fotoğraf bulunamadı.")
    content = _storage_request("GET", row["storage_path"])
    return Response(content=content, media_type=row["mime_type"] or "application/octet-stream", headers={"Cache-Control":"private, no-store"})

# --- Yerel/bulut çift yönlü senkronizasyon API'si ---
# Her yerel kayıt kalıcı bir sync_id taşır; event_id tekrar gönderimlerde
# idempotency sağlar. Var olan kayıtlar silinmez veya yeniden numaralandırılmaz.
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

@app.on_event("startup")
def init_sync_schema():
    with db() as conn:
        for table in ("vehicles", "expenses", "partner_transactions", "company_transactions"):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS sync_id TEXT")
            conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{table}_sync_id ON {table}(sync_id)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sync_events (
                id BIGSERIAL PRIMARY KEY,
                event_id TEXT UNIQUE NOT NULL,
                entity TEXT NOT NULL,
                operation TEXT NOT NULL,
                sync_id TEXT NOT NULL,
                payload JSONB NOT NULL DEFAULT '{}'::jsonb,
                username TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

class SyncEvent(BaseModel):
    event_id: str = Field(min_length=8, max_length=80)
    entity: str
    operation: str
    sync_id: str
    payload: dict = Field(default_factory=dict)

class SyncPushBody(BaseModel):
    events: list[SyncEvent] = Field(default_factory=list, max_length=250)

@app.post("/api/sync/push")
def sync_push(body: SyncPushBody, user=Depends(current_user)):
    allowed = {"vehicles", "expenses", "partner_transactions", "company_transactions", "vehicle_profiles", "vehicle_insurance", "vehicle_inspections", "company_loans", "credit_cards", "card_expenses", "card_payments", "vehicle_photos"}
    results = []
    with db() as conn:
        for event in body.events:
            if event.entity not in allowed or event.operation not in {"upsert", "delete"}:
                raise HTTPException(400, "Senkronizasyon kaydı türü veya işlemi geçersiz.")
            try:
                UUID(event.sync_id)
            except ValueError:
                raise HTTPException(400, "sync_id UUID biçiminde olmalı.")
            # Enforce permissions here too; client-side hiding is not a security boundary.
            if event.operation == "delete" and user["role"] != "manager":
                raise HTTPException(403, "Kayıt silme yetkisi yalnızca yöneticidedir.")
            if user["role"] != "manager" and event.entity in {
                "partner_transactions", "company_transactions", "company_loans",
                "credit_cards", "card_expenses", "card_payments",
                "vehicle_insurance", "vehicle_inspections"
            }:
                raise HTTPException(403, "Bu finansal veya yönetici işlemine erişim yetkiniz yok.")
            old = conn.execute("SELECT id FROM sync_events WHERE event_id=%s", (event.event_id,)).fetchone()
            if old:
                results.append({"event_id": event.event_id, "status": "duplicate"})
                continue
            p = event.payload
            rid = None
            if event.operation == "delete":
                if event.entity == "vehicle_photos":
                    old_photo = conn.execute("SELECT storage_path FROM vehicle_photos WHERE sync_id=%s",(event.sync_id,)).fetchone()
                    if old_photo and old_photo["storage_path"]:
                        _storage_request("DELETE", old_photo["storage_path"])
                conn.execute(f"DELETE FROM {event.entity} WHERE sync_id=%s", (event.sync_id,))
            elif event.entity == "vehicles":
                plate = str(p.get("plate", "")).strip().upper().replace(" ", "")
                if not plate:
                    raise HTTPException(400, "Araç senkronizasyonunda plaka zorunludur.")
                row = conn.execute("""
                    INSERT INTO vehicles(sync_id,plate,brand,model,trim,model_year,transmission,color,fuel_type,
                      purchase_price,sale_price,listing_price,purchase_date,sale_date,status,buyer_info,notes)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET plate=EXCLUDED.plate,brand=EXCLUDED.brand,model=EXCLUDED.model,
                      trim=EXCLUDED.trim,model_year=EXCLUDED.model_year,transmission=EXCLUDED.transmission,
                      color=EXCLUDED.color,fuel_type=EXCLUDED.fuel_type,
                      purchase_price=CASE WHEN %s='manager' THEN EXCLUDED.purchase_price ELSE vehicles.purchase_price END,
                      sale_price=CASE WHEN %s='manager' THEN EXCLUDED.sale_price ELSE vehicles.sale_price END,
                      listing_price=EXCLUDED.listing_price,purchase_date=EXCLUDED.purchase_date,
                      sale_date=EXCLUDED.sale_date,status=EXCLUDED.status,
                      buyer_info=CASE WHEN %s='manager' THEN EXCLUDED.buyer_info ELSE vehicles.buyer_info END,
                      notes=EXCLUDED.notes
                    RETURNING id
                """, (event.sync_id,plate,p.get("brand",""),p.get("model",""),p.get("trim",""),p.get("model_year"),
                      p.get("transmission",""),p.get("color",""),p.get("fuel_type",""),
                      p.get("purchase_price",0) if user["role"]=="manager" else 0,
                      p.get("sale_price",0) if user["role"]=="manager" else 0,
                      p.get("listing_price",0),p.get("purchase_date") or None,p.get("sale_date") or None,
                      p.get("status","Stokta"),p.get("buyer_info","") if user["role"]=="manager" else "",
                      p.get("notes",""),user["role"],user["role"],user["role"])).fetchone()
                rid = row["id"]
            elif event.entity == "expenses":
                vehicle_id = None
                if p.get("vehicle_plate"):
                    vr = conn.execute("SELECT id FROM vehicles WHERE plate=%s", (str(p["vehicle_plate"]).upper().replace(" ",""),)).fetchone()
                    if not vr:
                        raise HTTPException(409, "Masrafın bağlı olduğu araç bulutta bulunamadı; önce araç senkronize edilmeli.")
                    vehicle_id = vr["id"]
                row = conn.execute("""
                    INSERT INTO expenses(sync_id,vehicle_id,expense_type,amount,payer,payment_method,expense_date,description,created_by)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET vehicle_id=EXCLUDED.vehicle_id,expense_type=EXCLUDED.expense_type,
                      amount=EXCLUDED.amount,payer=EXCLUDED.payer,payment_method=EXCLUDED.payment_method,
                      expense_date=EXCLUDED.expense_date,description=EXCLUDED.description
                    RETURNING id
                """, (event.sync_id,vehicle_id,p["expense_type"],p["amount"],p.get("payer","ŞİRKET"),
                      p.get("payment_method","NAKİT"),p["expense_date"],p.get("description",""),user["username"])).fetchone()
                rid = row["id"]
            elif event.entity == "partner_transactions":
                row = conn.execute("""
                    INSERT INTO partner_transactions(sync_id,partner_username,partner,direction,amount,account,transaction_date,description,source_type)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'local_sync')
                    ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET partner_username=EXCLUDED.partner_username,partner=EXCLUDED.partner,
                      direction=EXCLUDED.direction,amount=EXCLUDED.amount,account=EXCLUDED.account,
                      transaction_date=EXCLUDED.transaction_date,description=EXCLUDED.description
                    RETURNING id
                """, (event.sync_id,p["partner_username"],p.get("partner",p["partner_username"]),p["direction"],
                      p["amount"],p.get("account","Kasa"),p["txn_date"],p.get("description",""))).fetchone()
                rid = row["id"]
            elif event.entity == "vehicle_profiles":
                vr = conn.execute("SELECT id FROM vehicles WHERE sync_id=%s", (p.get("vehicle_sync_id"),)).fetchone()
                if not vr: raise HTTPException(409, "Profilin bağlı olduğu araç bulunamadı.")
                conn.execute("""INSERT INTO vehicle_profiles(vehicle_id,sync_id,damage_status,tramer_status,tramer_amount,mileage,inspection_date,insurance_date,bodywork_json,notes)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(vehicle_id) DO UPDATE SET sync_id=EXCLUDED.sync_id,damage_status=EXCLUDED.damage_status,tramer_status=EXCLUDED.tramer_status,
                    tramer_amount=EXCLUDED.tramer_amount,mileage=EXCLUDED.mileage,inspection_date=EXCLUDED.inspection_date,insurance_date=EXCLUDED.insurance_date,
                    bodywork_json=EXCLUDED.bodywork_json,notes=EXCLUDED.notes""",
                    (vr["id"],event.sync_id,p.get("damage_status","Satışa Hazır"),p.get("tramer_status","Hasar kaydı yok"),p.get("tramer_amount",0),
                     p.get("mileage",0),p.get("inspection_date") or None,p.get("insurance_date") or None,
                     psycopg.types.json.Jsonb(p.get("bodywork_json") or {}),p.get("notes","")))
                rid = vr["id"]
            elif event.entity in {"vehicle_insurance","vehicle_inspections"}:
                vr = conn.execute("SELECT id FROM vehicles WHERE sync_id=%s", (p.get("vehicle_sync_id"),)).fetchone()
                if not vr: raise HTTPException(409, "Araç bağımlılığı bulunamadı.")
                if event.entity == "vehicle_insurance":
                    row=conn.execute("""INSERT INTO vehicle_insurance(sync_id,vehicle_id,start_date,end_date,amount,payer)
                        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET vehicle_id=EXCLUDED.vehicle_id,
                        start_date=EXCLUDED.start_date,end_date=EXCLUDED.end_date,amount=EXCLUDED.amount,payer=EXCLUDED.payer RETURNING id""",
                        (event.sync_id,vr["id"],p["start_date"],p["end_date"],p.get("amount",0),p.get("payer","ŞİRKET"))).fetchone()
                else:
                    row=conn.execute("""INSERT INTO vehicle_inspections(sync_id,vehicle_id,inspection_date,next_due_date,amount,payer,notes)
                        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET vehicle_id=EXCLUDED.vehicle_id,
                        inspection_date=EXCLUDED.inspection_date,next_due_date=EXCLUDED.next_due_date,amount=EXCLUDED.amount,
                        payer=EXCLUDED.payer,notes=EXCLUDED.notes RETURNING id""",
                        (event.sync_id,vr["id"],p["inspection_date"],p["next_due_date"],p.get("amount",0),p.get("payer","ŞİRKET"),p.get("notes",""))).fetchone()
                rid=row["id"]
            elif event.entity == "company_loans":
                row=conn.execute("""INSERT INTO company_loans(sync_id,borrower_type,borrower,lender,principal,interest_rate,term_months,payment_frequency,first_payment_date,fees,purpose)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET borrower_type=EXCLUDED.borrower_type,
                    borrower=EXCLUDED.borrower,lender=EXCLUDED.lender,principal=EXCLUDED.principal,interest_rate=EXCLUDED.interest_rate,
                    term_months=EXCLUDED.term_months,payment_frequency=EXCLUDED.payment_frequency,first_payment_date=EXCLUDED.first_payment_date,
                    fees=EXCLUDED.fees,purpose=EXCLUDED.purpose RETURNING id""",
                    (event.sync_id,p["borrower_type"],p["borrower"],p["lender"],p["principal"],p.get("interest_rate",0),p.get("term_months",0),
                     p.get("payment_frequency","Aylık"),p.get("first_payment_date") or None,p.get("fees",0),p.get("purpose",""))).fetchone()
                rid=row["id"]
            elif event.entity == "credit_cards":
                row=conn.execute("""INSERT INTO credit_cards(sync_id,card_type,owner,bank,card_name,credit_limit,statement_day,due_day,active)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET card_type=EXCLUDED.card_type,owner=EXCLUDED.owner,
                    bank=EXCLUDED.bank,card_name=EXCLUDED.card_name,credit_limit=EXCLUDED.credit_limit,statement_day=EXCLUDED.statement_day,
                    due_day=EXCLUDED.due_day,active=EXCLUDED.active RETURNING id""",
                    (event.sync_id,p["card_type"],p["owner"],p["bank"],p["card_name"],p.get("credit_limit",0),p.get("statement_day",1),
                     p.get("due_day",10),p.get("active",True))).fetchone()
                rid=row["id"]
            elif event.entity in {"card_expenses","card_payments"}:
                cr=conn.execute("SELECT id FROM credit_cards WHERE sync_id=%s",(p.get("card_sync_id"),)).fetchone()
                if not cr: raise HTTPException(409,"Kart bağımlılığı bulunamadı; önce kart senkronize edilmeli.")
                if event.entity=="card_expenses":
                    row=conn.execute("""INSERT INTO card_expenses(sync_id,card_id,expense_type,expense_scope,amount,expense_date,description)
                        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET card_id=EXCLUDED.card_id,
                        expense_type=EXCLUDED.expense_type,expense_scope=EXCLUDED.expense_scope,amount=EXCLUDED.amount,
                        expense_date=EXCLUDED.expense_date,description=EXCLUDED.description RETURNING id""",
                        (event.sync_id,cr["id"],p["expense_type"],p["expense_scope"],p["amount"],p["expense_date"],p.get("description",""))).fetchone()
                else:
                    row=conn.execute("""INSERT INTO card_payments(sync_id,card_id,amount,payment_date,account,description)
                        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET card_id=EXCLUDED.card_id,
                        amount=EXCLUDED.amount,payment_date=EXCLUDED.payment_date,account=EXCLUDED.account,
                        description=EXCLUDED.description RETURNING id""",
                        (event.sync_id,cr["id"],p["amount"],p["payment_date"],p["account"],p.get("description",""))).fetchone()
                rid=row["id"]
            elif event.entity == "vehicle_photos":
                vehicle_sync_id = p.get("vehicle_sync_id")
                slot = str(p.get("slot") or "")
                storage_path = str(p.get("storage_path") or "")
                mime_type = str(p.get("mime_type") or "application/octet-stream")
                if not vehicle_sync_id or slot not in {"portrait","photo1","photo2","photo3","photo4","photo5","photo6"}:
                    raise HTTPException(400, "Fotoğraf araç/yuva bilgisi geçersiz.")
                if event.operation == "upsert" and not storage_path:
                    raise HTTPException(400, "Fotoğraf dosyası önce güvenli depoya yüklenmeli.")
                vr = conn.execute("SELECT id FROM vehicles WHERE sync_id=%s",(vehicle_sync_id,)).fetchone()
                if not vr:
                    raise HTTPException(409,"Fotoğrafın bağlı olduğu araç bulutta bulunamadı.")
                if event.operation == "delete":
                    old_photo = conn.execute("SELECT storage_path FROM vehicle_photos WHERE sync_id=%s",(event.sync_id,)).fetchone()
                    if old_photo and old_photo["storage_path"]:
                        _storage_request("DELETE", old_photo["storage_path"])
                    conn.execute("DELETE FROM vehicle_photos WHERE sync_id=%s",(event.sync_id,))
                else:
                    conn.execute("""INSERT INTO vehicle_photos(sync_id,vehicle_id,slot,file_path,storage_path,mime_type)
                        VALUES (%s,%s,%s,'',%s,%s)
                        ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET vehicle_id=EXCLUDED.vehicle_id,slot=EXCLUDED.slot,
                        storage_path=EXCLUDED.storage_path,mime_type=EXCLUDED.mime_type,updated_at=NOW()""",
                        (event.sync_id,vr["id"],slot,storage_path,mime_type))
                rid = event.sync_id
            else:
                row = conn.execute("""
                    INSERT INTO company_transactions(sync_id,direction,account,amount,txn_date,description,created_by,source_type)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,'local_sync')
                    ON CONFLICT(sync_id) WHERE sync_id IS NOT NULL DO UPDATE SET direction=EXCLUDED.direction,account=EXCLUDED.account,
                      amount=EXCLUDED.amount,txn_date=EXCLUDED.txn_date,description=EXCLUDED.description
                    RETURNING id
                """, (event.sync_id,p["direction"],p["account"],p["amount"],p["txn_date"],p.get("description",""),user["username"])).fetchone()
                rid = row["id"]
            conn.execute("INSERT INTO sync_events(event_id,entity,operation,sync_id,payload,username) VALUES (%s,%s,%s,%s,%s,%s)",
                         (event.event_id,event.entity,event.operation,event.sync_id,psycopg.types.json.Jsonb(p),user["username"]))
            results.append({"event_id":event.event_id,"status":"applied","remote_id":rid})
    return {"ok":True,"results":results}

@app.get("/api/sync/pull")
def sync_pull(after_id: int = 0, limit: int = 250, user=Depends(current_user)):
    limit = max(1, min(limit, 500))
    with db() as conn:
        rows = conn.execute("""
            SELECT id,event_id,entity,operation,sync_id,payload,username,created_at
            FROM sync_events WHERE id>%s ORDER BY id LIMIT %s
        """, (after_id,limit)).fetchall()
    return {"events":rows,"next_cursor":rows[-1]["id"] if rows else after_id}

# Extend stable sync identities to every remaining business table.
@app.on_event("startup")
def init_extended_sync_schema():
    with db() as conn:
        conn.execute("ALTER TABLE vehicles ADD COLUMN IF NOT EXISTS is_published BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute("""CREATE TABLE IF NOT EXISTS vehicle_photos(
            id BIGSERIAL PRIMARY KEY, sync_id TEXT UNIQUE, vehicle_id BIGINT NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
            slot TEXT NOT NULL, storage_path TEXT, mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), UNIQUE(vehicle_id,slot))""")
        conn.execute("ALTER TABLE vehicle_photos ADD COLUMN IF NOT EXISTS storage_path TEXT")
        conn.execute("ALTER TABLE vehicle_photos ADD COLUMN IF NOT EXISTS mime_type TEXT NOT NULL DEFAULT 'application/octet-stream'")
        conn.execute("ALTER TABLE vehicle_photos ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()")
        for table in ["vehicle_profiles","vehicle_photos","vehicle_insurance","vehicle_inspections","company_loans","credit_cards","card_expenses","card_payments"]:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS sync_id TEXT")
            conn.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{table}_sync_id ON {table}(sync_id)")
