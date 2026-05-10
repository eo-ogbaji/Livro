# Deploying Livro Frontend to Vercel

The frontend is a standard Next.js 15 app. Vercel deploys it automatically.
The backend (FastAPI) must be hosted separately — see options below.

---

## Step 1 — Deploy the Backend

The FastAPI backend, PostgreSQL, and Redis are **not** hosted on Vercel.
Choose one of:

| Option | Cost | Easiest for |
|---|---|---|
| **Railway** | Free tier available | Quickest setup |
| **Render** | Free tier available | Simple hobby projects |
| **DigitalOcean App Platform** | $5/mo+ | Production use |
| **Fly.io** | Free tier available | Edge-close deployment |
| **VPS (any)** | Varies | Full control |

### Railway (recommended for quick start)

1. Go to https://railway.app → New Project → Deploy from GitHub
2. Select the `eo-ogbaji/Livro` repo
3. Railway will detect `backend/Dockerfile` — point it there:
   - Root directory: `backend`
   - Dockerfile: `Dockerfile`
4. Add a PostgreSQL plugin and a Redis plugin from the Railway dashboard
5. Set environment variables (Railway dashboard → Variables):

```
DATABASE_URL=postgresql+asyncpg://...  (Railway provides this automatically)
REDIS_URL=redis://...                  (Railway provides this automatically)
OPENAI_API_KEY=sk-...
API_FOOTBALL_KEY=your_key
ODDS_API_KEY=your_key
JWT_SECRET_KEY=a_long_random_string
CORS_ORIGINS=https://your-app.vercel.app
ENVIRONMENT=production
```

6. Also deploy the worker as a second Railway service:
   - Same repo, root directory: `backend`, Dockerfile: `Dockerfile.worker`
   - Same environment variables

7. Note your backend's public URL, e.g. `https://livro-backend.up.railway.app`

---

## Step 2 — Deploy Frontend to Vercel

### Option A — Vercel Dashboard (easiest)

1. Go to https://vercel.com/new
2. Import `eo-ogbaji/Livro` from GitHub
3. Vercel detects the `vercel.json` at the repo root and sets:
   - **Root Directory:** `frontend`
   - **Framework:** Next.js
4. Click **Environment Variables** and add:

| Name | Value | Environment |
|---|---|---|
| `API_URL` | `https://livro-backend.up.railway.app` | Production |
| `NEXT_PUBLIC_WS_URL` | `wss://livro-backend.up.railway.app` | Production |

5. Click **Deploy**

### Option B — Vercel CLI

```bash
npm i -g vercel
cd /path/to/Livro
vercel --yes   # Vercel reads vercel.json at root

# Set env vars:
vercel env add API_URL production
vercel env add NEXT_PUBLIC_WS_URL production

# Redeploy with env vars:
vercel --prod
```

---

## Step 3 — Update CORS on the Backend

Once you have your Vercel URL (e.g. `https://livro-xyz.vercel.app`), update
the backend env var:

```
CORS_ORIGINS=https://livro-xyz.vercel.app
```

Redeploy the backend for the change to take effect.

---

## How the Proxy Works on Vercel

```
Browser → https://livro.vercel.app/api/matches/live
              ↓  (Next.js rewrite — server-side, using API_URL)
Backend → https://livro-backend.railway.app/v1/matches/live
```

All `/api/*` requests are proxied server-side, so the backend URL is never
exposed to the browser. CORS only needs to allow the Vercel origin.

WebSockets connect directly from the browser using `NEXT_PUBLIC_WS_URL`
(since Vercel's edge cannot proxy WebSocket connections).

---

## Environment Variables Summary

| Variable | Where | Required | Description |
|---|---|---|---|
| `API_URL` | Vercel (private) | Yes | Backend base URL for server-side proxy |
| `NEXT_PUBLIC_WS_URL` | Vercel (public) | Yes | WebSocket backend URL (wss://) |

The backend needs:

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `REDIS_URL` | Yes | Redis connection string |
| `OPENAI_API_KEY` | Yes (for AI explanations) | OpenAI key |
| `API_FOOTBALL_KEY` | Yes | API-Football key |
| `ODDS_API_KEY` | Yes | The Odds API key |
| `JWT_SECRET_KEY` | Yes | Long random secret |
| `CORS_ORIGINS` | Yes | Your Vercel app URL |
| `ENVIRONMENT` | Yes | `production` |

---

## Vercel Project Structure

The `vercel.json` at the repo root tells Vercel to build from `frontend/`:

```json
{
  "rootDirectory": "frontend",
  "framework": "nextjs"
}
```

Vercel ignores the `backend/` directory entirely — it's deployed separately.
