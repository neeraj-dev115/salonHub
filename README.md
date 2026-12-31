# SalonHub

Modern salon & spa booking platform covering **24 locations across Nalanda & Bihar** (with 5+ salons and services pre-seeded per city).

## Demo Accounts
| Role | Email | Password |
| :--- | :--- | :--- |
| Customer | `maya@salonhub.com` | `Customer@123` |
| Salon Owner | `priya@salonhub.com` | `Owner@123` |
| Admin | `admin@salonhub.com` | `Admin@123` |

## Run Locally
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open `http://127.0.0.1:5000`.

## Deploy Live on Render
1. Push this repository to GitHub.
2. Open [render.com](https://render.com) → **New +** → **Web Service** (or **Blueprint** to auto-read `render.yaml`).
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
5. Health check path: `/health`
6. Add environment variable `SECRET_KEY` (auto-generated if using `render.yaml`).

> Note: On free hosting plans, SQLite resets when the container redeploys. For persistent production data, mount a persistent disk (setting `DATABASE_PATH`) or migrate to PostgreSQL.
