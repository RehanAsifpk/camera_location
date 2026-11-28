# Camera Recovery (consent-based location sharing)

A small FastAPI app with a public recovery page, explicit browser location permission, and a password-protected admin dashboard. It does **not** track visitors in the background, identify WhatsApp users, or collect GPS without the visitor's action and browser permission.

## Deploy to Render

1. Create a private GitHub repository and upload these project files.
2. In Render, choose **New → Blueprint**, connect the repository, and let Render read `render.yaml`.
3. Render generates `ADMIN_PASSWORD` and `SESSION_SECRET`. Save the generated admin password securely.
4. After the service is created, open its Environment settings and set `PUBLIC_BASE_URL` to the exact HTTPS service URL, e.g. `https://camera-recovery-xxxx.onrender.com`.
5. Deploy/redeploy. Open `https://YOUR-SERVICE.onrender.com/admin` and sign in with `ADMIN_PASSWORD`.
6. Create a link and send it with an honest message explaining that location sharing is optional.

The Render blueprint provisions a persistent disk for SQLite. The disk is important: without persistent storage, SQLite data can be lost on redeploy/restart. Render persistent disks may require a paid plan; check current Render pricing before deploying.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set environment variables (PowerShell example):

```powershell
$env:ADMIN_PASSWORD="use-a-long-unique-password"
$env:SESSION_SECRET="use-a-long-random-secret-at-least-32-characters"
$env:COOKIE_SECURE="false"
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/admin`. Browser geolocation requires HTTPS in production (localhost is treated as secure by browsers).

## Data and privacy

- A location is saved only after the visitor presses **Share my current location**, grants browser permission, and the browser returns coordinates.
- Stored fields: latitude, longitude, reported accuracy, link label, and submission timestamp.
- No continuous/background tracking, IP-based geolocation, contact scraping, or WhatsApp account lookup.
- Protect the admin password and service URL. Disable links from the dashboard when no longer needed.
- Use the location information responsibly and give it to police rather than confronting anyone yourself.

## Notes

This starter uses SQLite for a low-volume recovery workflow. For multi-instance/high-volume use, switch to managed PostgreSQL. Do not use a free ephemeral filesystem for the database.
