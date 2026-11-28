import os, secrets, hashlib, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field

BASE = Path(__file__).resolve().parent
DB_PATH = os.getenv('DATABASE_PATH', str(BASE / 'data' / 'recovery.db'))
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', '')
SESSION_SECRET = os.getenv('SESSION_SECRET', '')
PUBLIC_BASE_URL = os.getenv('PUBLIC_BASE_URL', '').rstrip('/')

app = FastAPI(title='Camera Recovery')
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET or 'dev-only-change-me', https_only=os.getenv('COOKIE_SECURE', 'true').lower() == 'true', same_site='lax')
app.mount('/static', StaticFiles(directory=BASE / 'static'), name='static')


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db():
    with db() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_hash TEXT UNIQUE NOT NULL,
            label TEXT NOT NULL DEFAULT 'Camera recovery',
            created_at TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1
        )''')
        c.execute('''CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            link_id INTEGER NOT NULL REFERENCES links(id),
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            accuracy REAL,
            consent_text TEXT NOT NULL,
            submitted_at TEXT NOT NULL
        )''')

init_db()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require_admin(request: Request):
    if not request.session.get('admin'):
        raise HTTPException(status_code=401, detail='Sign in required')


@app.get('/', response_class=HTMLResponse)
def home():
    return RedirectResponse('/admin')


@app.get('/r/{token}', response_class=HTMLResponse)
def recovery_page(token: str):
    with db() as c:
        row = c.execute('SELECT id, label, active FROM links WHERE token_hash=?', (hash_token(token),)).fetchone()
    if not row or not row['active']:
        raise HTTPException(status_code=404, detail='This recovery link is unavailable.')
    html = (BASE / 'static' / 'share.html').read_text()
    return HTMLResponse(html.replace('{{TOKEN}}', token).replace('{{LABEL}}', row['label'].replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')))


class LocationSubmission(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0, le=100000)
    consent: bool


@app.post('/api/share/{token}')
def share_location(token: str, payload: LocationSubmission):
    if not payload.consent:
        raise HTTPException(status_code=400, detail='Consent is required.')
    with db() as c:
        link = c.execute('SELECT id, active FROM links WHERE token_hash=?', (hash_token(token),)).fetchone()
        if not link or not link['active']:
            raise HTTPException(status_code=404, detail='Invalid or inactive link.')
        c.execute('''INSERT INTO submissions(link_id, latitude, longitude, accuracy, consent_text, submitted_at)
                     VALUES (?, ?, ?, ?, ?, ?)''', (link['id'], payload.latitude, payload.longitude, payload.accuracy,
                     'Visitor explicitly chose to share their current location.', datetime.now(timezone.utc).isoformat()))
    return {'ok': True, 'message': 'Thank you. Your location has been shared with the camera owner.'}


@app.get('/admin', response_class=HTMLResponse)
def admin_page(request: Request):
    return HTMLResponse((BASE / 'static' / 'admin.html').read_text())


@app.post('/api/admin/login')
def admin_login(request: Request, password: str = Form(...)):
    if not ADMIN_PASSWORD or not SESSION_SECRET:
        raise HTTPException(status_code=503, detail='Set ADMIN_PASSWORD and SESSION_SECRET before using the admin dashboard.')
    if not secrets.compare_digest(password, ADMIN_PASSWORD):
        raise HTTPException(status_code=401, detail='Incorrect password')
    request.session['admin'] = True
    return {'ok': True}


@app.post('/api/admin/logout')
def admin_logout(request: Request):
    request.session.clear()
    return {'ok': True}


@app.get('/api/admin/links')
def list_links(request: Request):
    require_admin(request)
    with db() as c:
        rows = c.execute('''SELECT l.id,l.label,l.created_at,l.active,COUNT(s.id) AS submissions
                            FROM links l LEFT JOIN submissions s ON s.link_id=l.id
                            GROUP BY l.id ORDER BY l.id DESC''').fetchall()
    return [dict(r) for r in rows]


class LinkCreate(BaseModel):
    label: str = Field(default='Camera recovery', min_length=1, max_length=100)


@app.post('/api/admin/links')
def create_link(request: Request, payload: LinkCreate):
    require_admin(request)
    token = secrets.token_urlsafe(32)
    with db() as c:
        cur = c.execute('INSERT INTO links(token_hash,label,created_at) VALUES(?,?,?)',
                        (hash_token(token), payload.label.strip(), datetime.now(timezone.utc).isoformat()))
        link_id = cur.lastrowid
    base = PUBLIC_BASE_URL or str(request.base_url).rstrip('/')
    return {'id': link_id, 'label': payload.label.strip(), 'url': f'{base}/r/{token}'}


@app.get('/api/admin/submissions')
def list_submissions(request: Request):
    require_admin(request)
    with db() as c:
        rows = c.execute('''SELECT s.id,l.label,s.latitude,s.longitude,s.accuracy,s.submitted_at
                            FROM submissions s JOIN links l ON l.id=s.link_id ORDER BY s.id DESC''').fetchall()
    return [dict(r) for r in rows]


@app.post('/api/admin/links/{link_id}/toggle')
def toggle_link(link_id: int, request: Request):
    require_admin(request)
    with db() as c:
        row = c.execute('SELECT active FROM links WHERE id=?', (link_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail='Link not found')
        c.execute('UPDATE links SET active=? WHERE id=?', (0 if row['active'] else 1, link_id))
    return {'ok': True}


@app.get('/health')
def health():
    return {'status': 'ok'}
