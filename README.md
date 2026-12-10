# 🧬 Void Forge — Creature Generator

A full-stack web application that generates fantastical creatures using AI. Create unique creatures with AI-generated lore, stats, and images — each one different every time.

## ✨ Features

- **AI-Powered Lore** — Generates unique creature titles, backstories, abilities, weaknesses, and rarity via OpenRouter free LLMs
- **AI-Powered Images** — Generates pixel-art creature images with FLUX.1-schnell, falling back across Cloudflare Workers AI, Hugging Face and Pollinations.ai
- **Parallel Generation** — Image and lore are generated simultaneously for maximum speed
- **Persistent Storage** — Creatures are saved in MongoDB Atlas (free tier), so they survive restarts and redeploys
- **Creature Gallery** — Browse every creature ever summoned, newest first
- **Rarity System** — Creatures are classified as Common, Rare, Epic, or Legendary
- **Collectible Cards** — Download any creature as a shareable PNG card
- **Responsive Design** — Works seamlessly on desktop and mobile devices
- **Graceful Fallbacks** — If any API fails, the app continues working with intelligent prompt-aware fallback lore
- **Validated AI Output** — Lore from the LLM is cleaned up before saving (valid rarity, stats clamped to 0–100), so a malformed reply can't break the gallery
- **Keep-Alive Ping** — On Render, the backend pings itself every 14 minutes to prevent free tier cold starts
- **RESTful API** — Endpoints to create, list, fetch and (admin-only) delete creatures, plus cached image serving

## 🌐 Live Demo

| | URL |
|---|---|
| **Frontend** | [void-forge-zeta.vercel.app](https://void-forge-zeta.vercel.app) |
| **Backend API** | [void-forge.onrender.com](https://void-forge.onrender.com) |
| **API Docs** | [void-forge.onrender.com/docs](https://void-forge.onrender.com/docs) |

> ⚠️ Backend is hosted on Render free tier. If the site is slow on first load, open the [health check](https://void-forge.onrender.com/health) first to wake it up.

## 🛠️ Tech Stack

### Frontend
- **React 19** — UI framework
- **Vite** — Lightning-fast build tool and dev server
- **Tailwind CSS** — Utility-first CSS framework
- **PostCSS** — CSS processing
- **Framer Motion** — Gallery animations
- **Axios** — API requests
- **html2canvas** — Renders downloadable creature cards
- **react-hot-toast** — Notifications
- **ESLint** — Code quality

### Backend
- **Python 3.9+** — Core server language
- **FastAPI** — Modern async web framework
- **OpenRouter API** — LLM routing for creature lore generation (free tier)
- **Hugging Face Inference API** — Image generation via FLUX.1-schnell (free)
- **Pillow** — Image processing, resizing and WebP compression
- **Pydantic v2** — Data validation and models
- **MongoDB Atlas** (free M0 tier) + **PyMongo** (native async client) — Persistent storage for creatures and their images
- **pytest** + **mongomock** — API tests
- **Uvicorn** — ASGI server
- **httpx** — Async HTTP client for API calls and keep-alive pings

## 📁 Project Structure

```
Void-Forge/
├── frontend/                   # React + Vite frontend
│   ├── src/
│   │   ├── components/        # Reusable React components
│   │   ├── pages/             # Page components
│   │   ├── api.js             # API integration layer
│   │   └── App.jsx            # Main app component
│   ├── vite.config.js
│   └── tailwind.config.js
│
└── backend/                    # Python FastAPI backend
    ├── main.py                # FastAPI app + all endpoints + keep-alive
    ├── models.py              # Pydantic request/response models
    ├── generation.py          # Image + lore generation pipeline, lore validation
    ├── db.py                  # MongoDB connection + queries (PyMongo async)
    ├── image_utils.py         # Image validation + WebP processing
    ├── utils.py               # DB document → API response helper
    ├── tests/                 # pytest API tests
    ├── .env.example           # Template for .env (copy it and fill in your keys)
    ├── .env                   # Your API keys + MongoDB URI (never commit this)
    ├── requirements.txt       # Python dependencies
    ├── requirements-dev.txt   # + test dependencies
    └── run_backend.bat        # One-click backend startup (Windows)
```

## 🚀 Getting Started

### Prerequisites
- **Node.js** 20.19+ or 22.12+ — for frontend (required by Vite 8)
- **Python** 3.9+ — for backend
- **MongoDB** — a free [MongoDB Atlas](https://www.mongodb.com/cloud/atlas/register) M0 cluster (or a local MongoDB)
- **HuggingFace API Key** — free at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens). Use a *Read* token, or a fine-grained token with **Make calls to Inference Providers** enabled
- **OpenRouter API Key** — free at [openrouter.ai/keys](https://openrouter.ai/keys)

### Installation

#### Backend Setup
Create the virtual environment in the project root (`run_backend.bat` expects it at `.venv`):
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# or
source .venv/bin/activate        # Mac/Linux

cd backend
pip install -r requirements.txt
```

#### Frontend Setup
```bash
cd frontend
npm install
```

### Configuration

Copy `backend/.env.example` to `backend/.env` and fill in your values:
```env
HF_API_KEY=hf_xxxxxxxxxxxxxxxxxxxxxxxx
OPENROUTER_API_KEY=sk-or-xxxxxxxxxxxxxxxxxxxxxxxx
MONGODB_URI=mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority
MONGODB_DB=void_forge
```

See `backend/.env.example` for every option (CORS origins, admin key).

### Database: MongoDB Atlas free tier

1. Sign up at [mongodb.com/cloud/atlas](https://www.mongodb.com/cloud/atlas/register) and create a **free M0** cluster (512 MB storage).
2. **Database Access** → add a database user with a password (role: *Read and write to any database*).
3. **Network Access** → add your IP for local development. For Render, add `0.0.0.0/0`, because Render's free tier has no fixed outgoing IP.
4. **Connect** → *Drivers* → copy the `mongodb+srv://...` string into `MONGODB_URI`, replacing `<db_password>`. URL-encode special characters in the password (e.g. `@` → `%40`).

The `void_forge` database, the `creatures` collection and its index are created automatically when the backend starts.

Each creature is one document. Its images are stored inside it as compressed WebP (roughly 5× smaller than PNG, to make the 512 MB free tier last) and are only loaded by the `/images/...` endpoints.

For local development without Atlas, run MongoDB in Docker and use `MONGODB_URI=mongodb://localhost:27017`:

```bash
docker run -d --name void-forge-mongo -p 27017:27017 mongo:8
```

### Running the Application

#### Start Backend
```bash
cd backend
uvicorn main:app --reload
```
Backend runs on `http://localhost:8000`. On Windows you can also double-click `backend/run_backend.bat`.

If `MONGODB_URI` is missing or MongoDB can't be reached at startup, the backend still starts but uses **temporary in-memory storage** (creatures are lost on restart) and prints a warning in the logs. Check which one is in use at `/health`:

```json
{"status": "ok", "database": {"backend": "mongodb", "error": null}, "commit": "12e219d"}
```

`backend` is `"memory"` when MongoDB isn't connected, and `error` says why. On Render, `commit` shows which git commit is live.

#### Start Frontend
```bash
cd frontend
npm run dev
```
Frontend runs on `http://localhost:5173`

### Running the Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest                                                  # in-memory MongoDB (mongomock)
TEST_MONGODB_URI=mongodb://localhost:27017 pytest       # against a real MongoDB
```

Tests use the `void_forge_test` database and wipe it before every test, so never point `TEST_MONGODB_URI` at a cluster whose `void_forge_test` database you care about.

## 🔄 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/generate` | Generate a new creature from a prompt (5–200 characters) |
| `GET` | `/creatures` | List creatures, newest first (`limit`, `skip`) |
| `GET` | `/creatures/{id}` | Get a single creature by ID |
| `DELETE` | `/creatures/{id}` | Delete a creature (requires `X-Admin-Key` header matching `ADMIN_API_KEY`) |
| `GET` | `/images/{id}/full` | Serve full 1024×1024 creature image (WebP) |
| `GET` | `/images/{id}/thumb` | Serve 512×512 thumbnail (WebP) |
| `GET` | `/health` | Health check |
| `GET` | `/docs` | Interactive Swagger UI |

## 🤖 AI Models Used

| Task | Provider | Model |
|------|----------|-------|
| Lore generation | OpenRouter | `meta-llama/llama-3.3-70b-instruct:nitro`, with free fallbacks |
| Image generation | Cloudflare Workers AI → Hugging Face → Pollinations.ai | FLUX.1-schnell (Pollinations' free tier may use another model) |

### OpenRouter Fallback Chain
Each model gets 10 seconds. If one is slow, rate-limited or unavailable, the backend tries the next:
1. `meta-llama/llama-3.3-70b-instruct:nitro` — fastest provider routing (paid, very cheap)
2. `meta-llama/llama-3.3-70b-instruct:free`
3. `openrouter/free` — auto-selects any working free model
4. `stepfun-ai/step-3-5-flash:free`
5. `nvidia/llama-3.1-nemotron-nano-8b-instruct:free`
6. Prompt-aware local fallback (no API needed)

The models are listed in `OPENROUTER_MODELS` in `backend/generation.py`.

### Image Generation
Image providers are tried in order until one returns an image:

| Order | Provider | Cost | Setup |
|---|---|---|---|
| 1 | **Cloudflare Workers AI** (FLUX.1-schnell) | Free daily allowance | `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN` (skipped if not set) |
| 2 | **Hugging Face** Inference Providers (FLUX.1-schnell) | Small free monthly credits | `HF_API_KEY` |
| 3 | **Pollinations.ai** | Free, no account | None. Anonymous use is rate-limited and adds a small "pollinations.ai" logo |

Change the order or drop providers with `IMAGE_PROVIDERS` (e.g. `IMAGE_PROVIDERS=cloudflare,pollinations`). For Hugging Face you can also set `HF_IMAGE_MODEL` and `HF_PROVIDER`.

**Setting up Cloudflare (recommended, gives logo-free FLUX images):**
1. Create a free account at [dash.cloudflare.com](https://dash.cloudflare.com).
2. Copy your **Account ID** (shown in the dashboard URL and on the Workers AI page).
3. **My Profile → API Tokens → Create Token**, then use the **Workers AI** template.
4. Set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` on Render.

If every provider fails, the creature is still created with a placeholder image, and the app shows a warning listing each provider's error. Common Hugging Face errors:

| Message mentions | What to do |
|---|---|
| `401` / API key | `HF_API_KEY` is wrong or missing on the server |
| `403` / permission | Create a token with **Make calls to Inference Providers** enabled |
| `402` / credits | Free monthly credits are used up. Other providers take over; or wait for the reset / add billing |
| `404` / not available | The model isn't served by the chosen provider. Set `HF_PROVIDER=auto` or pick another model |
| `429` / `503` | Rate limit or model warming up. Try again shortly |

The backend logs (e.g. Render's **Logs** tab) show which provider produced each image.

## ☁️ Deployment

| Service | Platform | Free |
|---------|----------|------|
| Frontend | Vercel | ✅ |
| Backend | Render | ✅ |
| Database | MongoDB Atlas (M0) | ✅ |

### Environment Variables

**Render (Backend):**
```
HF_API_KEY         = hf_xxxxxxxxxxxxxxxx
OPENROUTER_API_KEY = sk-or-xxxxxxxxxxxxxxxx
MONGODB_URI        = mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/
MONGODB_DB         = void_forge
CORS_ORIGINS       = https://void-forge-zeta.vercel.app
ADMIN_API_KEY      = (optional, enables DELETE)
CLOUDFLARE_ACCOUNT_ID = (optional, see Image Generation)
CLOUDFLARE_API_TOKEN  = (optional)
```

Remember to allow `0.0.0.0/0` under **Network Access** in Atlas, or Render can't connect.

The keep-alive ping runs only on Render (it uses Render's `RENDER_EXTERNAL_URL`).

**Vercel (Frontend):**
```
VITE_API_URL = https://void-forge.onrender.com
```

## 🎮 Usage

1. Open [void-forge-zeta.vercel.app](https://void-forge-zeta.vercel.app) in your browser
2. Enter a creature description of 5–200 characters (e.g. *"shadow demon with glowing red eyes and wings"*), or click **Randomize** for one
3. Click **Forge Creature**. The image and lore are created in parallel
4. View the creature's stats, backstory, ability, and weakness
5. Click **Download Full Card** to save it as a shareable PNG card
6. Open the **Gallery** to browse every creature, newest first

## 📱 Responsive Design

- **Desktop** — Full interface with side panels and detailed creature views
- **Mobile** — Optimized carousel for easy browsing

## 📝 Recent Changes

- **MongoDB Atlas storage.** Creatures used to live in server memory and were lost on every restart; they are now stored in MongoDB (free M0 tier works). Configure with `MONGODB_URI` and `MONGODB_DB`.
- **Smaller images.** Images are stored as WebP instead of PNG, about 5× smaller, so the 512 MB free tier lasts much longer. Image responses are cached by browsers.
- **Gallery fixes.** Creatures are listed newest first (Recent Summons previously showed the oldest), and malformed AI lore is cleaned up before saving instead of breaking the creature list.
- **Prompt limit.** The form now allows 200 characters to match the backend (it allowed 500, and anything over 200 failed).
- **Notifications.** The loading message no longer gets stuck on errors, and the artificial 1.5 s delay before each request is gone.
- **Security.** Deleting a creature requires the `X-Admin-Key` header matching `ADMIN_API_KEY`, and deleting is disabled when it isn't set. Allowed CORS origins come from `CORS_ORIGINS`.
- **API.** `thumb_url` and `full_url` are now filled in.
- **Image generation fix.** Images now go through Hugging Face Inference Providers with automatic provider routing, instead of a fixed endpoint that stopped serving the model. When generation fails, a valid placeholder is shown (the old fallback was a corrupt PNG that showed as a broken image), and the reason appears as a warning in the app.
- **Image fallbacks.** When Hugging Face's free credits run out, images now come from Cloudflare Workers AI (if configured) or Pollinations.ai instead of a placeholder.
- **Deploy safety.** A missing or unreachable database no longer stops the backend from starting (which made Render silently keep the previous version). It falls back to in-memory storage, and `/health` shows the database status and live commit.
- **Tooling.** Added pytest API tests and fixed `run_backend.bat`, which didn't start the server. The keep-alive ping now runs only on Render.

## 📄 License

This project is provided as-is for educational and entertainment purposes.

## 🤝 Contributing

Feel free to submit issues and enhancement requests!