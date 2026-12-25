# Deploying HaggleGuard (Beginner Guide — Windows)

This guide deploys **HaggleGuard** for free using **Render** (Blueprint in `render.yaml`).
> Note: On free hosting, the backend sleeps when idle (first load can take up to ~60 seconds) and the SQLite database file (`/tmp/haggleguard_sessions.db`) is wiped on restart. The app automatically creates a fresh database on startup.

## Step-by-Step Deployment

1. **Push the repo to GitHub**
   - Create a new public (or private) repository on GitHub.
   - Make sure `.env`, `frontend/.env`, `*.db`, `node_modules/`, `dist/`, and `docs/learning/` are **not** committed.
   - Commit and push your branch to `main`.

2. **Create the Backend Web Service on Render**
   - Sign in to [Render](https://render.com) → **New +** → **Blueprint** (or **Web Service**).
   - Connect your GitHub repository.
   - If using **Web Service** manually:
     - Runtime: `Python 3` (set `PYTHON_VERSION=3.12.7`)
     - Build Command: `pip install -r backend/requirements-prod.txt`
     - Start Command: `python -m uvicorn backend.app.api.main:app --host 0.0.0.0 --port $PORT`
     - Health Check Path: `/api/health`
     - Environment variables:
       - `LLM_PROVIDER=mock`
       - `WORDING_MODE=template`
       - `LLM_ENABLED=false`
       - `ADMIN_MODE=false`
       - `TRUST_PROXY=true`
       - `SESSIONS_DB_PATH=/tmp/haggleguard_sessions.db`
   - Deploy and **copy the backend URL** (for example `https://haggleguard-api.onrender.com`).

3. **Create the Frontend Static Site**
   - In Render → **New +** → **Static Site** (or included automatically via `render.yaml`).
   - Build Command: `cd frontend && npm ci && npm run build`
   - Publish Directory: `frontend/dist`
   - Add Rewrite rule so deep links (`/demo`, `/invoice/HG-...`) work on refresh:
     - Source: `/*`, Destination: `/index.html`, Action: `Rewrite`
   - Set environment variables:
     - `VITE_API_URL` = your backend URL from Step 2 (no trailing slash)
     - `VITE_GITHUB_URL` = your GitHub repo URL
     - `VITE_SITE_URL` = your frontend URL (once created)
   - Deploy and **copy the frontend URL** (for example `https://haggleguard-web.onrender.com`).

4. **Set `CORS_ORIGINS` on the Backend and Redeploy**
   - Go back to `haggleguard-api` → **Environment**.
   - Add `CORS_ORIGINS` = your exact frontend URL (comma-separated if multiple, no trailing slash).
   - Trigger a manual redeploy of `haggleguard-api`.

5. **Open the Site & Run the Smoke Test**
   - Visit your frontend URL in the browser.
   - From Windows PowerShell in the repo root, run:
     ```powershell
     .\.venv\Scripts\python.exe scripts/smoke_test.py https://haggleguard-api.onrender.com
     ```

## Alternative Frontend Hosts (SPA Fallback)
- **Netlify**: `frontend/public/_redirects` already contains `/* /index.html 200`.
- **Vercel**: `frontend/vercel.json` already contains the `rewrites` rule to `/index.html`.
- **Cloudflare Pages**: automatically serves `index.html` for SPA routes when no top-level `404.html` exists (and also respects `frontend/public/_redirects`).

## Smoke Test Checklist
- [ ] `GET /api/health` returns `{"status":"ok",...}`
- [ ] `GET /api/products` returns products with no sensitive fields
- [ ] One human negotiation closes a deal in `/demo`
- [ ] Invoice page `/invoice/HG-...` loads and **Verify** returns valid
- [ ] Refreshing `/demo` and `/invoice/HG-...` does not 404
- [ ] `GET /api/admin/products` returns `404`

## Troubleshooting
- **CORS error in browser console**: confirm `CORS_ORIGINS` on the backend matches the exact `https://...` frontend origin with no trailing slash, then redeploy the backend.
- **404 on refresh for `/demo` or `/invoice/...`**: verify the SPA rewrite rule (`/* -> /index.html`) is active on your static host.
- **Slow first load (30–60s)**: free-tier backend services sleep when idle. The splash screen detects this and displays a friendly wake-up status.
- **429 Too Many Requests**: the per-IP rate limiter is active (30 req/min default). Confirm `TRUST_PROXY=true` on hosted environments so visitors do not share the proxy's IP bucket.
