# 🧬 Void Forge — Creature Generator

A full-stack web application that generates fantastical creatures using AI. Create unique creatures with AI-generated lore, stats, and images — each one different every time.

## ✨ Features

- **AI-Powered Lore** — Generates unique creature titles, backstories, abilities, weaknesses, and rarity via OpenRouter free LLMs
- **AI-Powered Images** — Generates pixel-art creature images via Hugging Face FLUX.1-schnell
- **Parallel Generation** — Image and lore are generated simultaneously for maximum speed
- **Creature Gallery** — Browse and explore all previously generated creatures
- **Rarity System** — Creatures are classified as Common, Rare, Epic, or Legendary
- **Responsive Design** — Works seamlessly on desktop and mobile devices
- **Graceful Fallbacks** — If any API fails, the app continues working with intelligent prompt-aware fallback lore
- **Keep-Alive Ping** — Backend pings itself every 14 minutes to prevent Render free tier cold starts
- **RESTful API** — Full CRUD endpoints for creatures and image serving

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
- **ESLint** — Code quality

### Backend
- **Python 3.8+** — Core server language
- **FastAPI** — Modern async web framework
- **OpenRouter API** — LLM routing for creature lore generation (free tier)
- **Hugging Face Inference API** — Image generation via FLUX.1-schnell (free)
- **Pillow** — Image processing and resizing
- **Pydantic v2** — Data validation and models
- **MySQL** + **SQLAlchemy 2.0 (async)** + **asyncmy** — Persistent storage for creatures and their images
- **Uvicorn** — ASGI server
- **httpx** — Async HTTP client for API calls and keep-alive pings

## 📁 Project Structure

```
creature-generator/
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
    ├── generation.py          # Image + lore generation pipeline
    ├── db.py                  # MySQL schema + queries (SQLAlchemy async)
    ├── image_utils.py         # Image validation + processing
    ├── utils.py               # DB row → response helpers
    ├── tests/                 # pytest API tests
    ├── .env                   # API keys (never commit this)
    ├── requirements.txt       # Python dependencies
    └── run_backend.bat        # One-click backend startup (Windows)
```

## 🚀 Getting Started

### Prerequisites
- **Node.js** v14+ — for frontend
- **Python** 3.9+ — for backend
- **MySQL** 8+ (or MariaDB 10.5+) — local install, Docker, or a hosted provider
- **HuggingFace API Key** — free at [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)
- **OpenRouter API Key** — free at [openrouter.ai/keys](https://openrouter.ai/keys)

### Installation

#### Backend Setup
```bash
cd backend
python -m venv python_env
source python_env/Scripts/activate   # Windows
# or
source python_env/bin/activate       # Mac/Linux

pip install -r requirements.txt
```

#### Frontend Setup
```bash
cd frontend
npm install
```

### Configuration

Create a `.env` file inside the `backend/` folder:
```env
HF_API_KEY=hf_xxxxxxxxxxxxxxxxxxxxxxxx
OPENROUTER_API_KEY=sk-or-xxxxxxxxxxxxxxxxxxxxxxxx
DATABASE_URL=mysql+asyncmy://void_forge:password@localhost:3306/void_forge
```

See `backend/.env.example` for every option (TLS for hosted MySQL, CORS origins, admin key).

### Database

Create the database and a user once; the `creatures` table is created automatically when the backend starts.

```sql
CREATE DATABASE void_forge CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'void_forge'@'%' IDENTIFIED BY 'password';
GRANT ALL ON void_forge.* TO 'void_forge'@'%';
```

Or run MySQL in Docker:

```bash
docker run -d --name void-forge-mysql -p 3306:3306 -e MYSQL_ROOT_PASSWORD=root -e MYSQL_DATABASE=void_forge -e MYSQL_USER=void_forge -e MYSQL_PASSWORD=password mysql:8
```

If `DATABASE_URL` is not set, the backend falls back to a local SQLite file (`void_forge.db`), which is handy for quick experiments.

Images are stored as `MEDIUMBLOB`s in the same table and are only loaded by the `/images/...` endpoints.

### Running the Application

#### Start Backend
```bash
cd backend
uvicorn main:app --reload
```
Backend runs on `http://localhost:8000`

#### Start Frontend
```bash
cd frontend
npm run dev
```
Frontend runs on `http://localhost:5173`

### Running the Tests

```bash
cd backend
pip install pytest
pytest                                   # uses a throwaway SQLite file
TEST_DATABASE_URL=mysql+asyncmy://void_forge:password@localhost:3306/void_forge_test pytest   # against MySQL
```

The test database's tables are dropped and recreated, so never point `TEST_DATABASE_URL` at your real database.

## 🔄 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/generate` | Generate a new creature from a prompt |
| `GET` | `/creatures` | List creatures, newest first (`limit`, `skip`) |
| `GET` | `/creatures/{id}` | Get a single creature by ID |
| `DELETE` | `/creatures/{id}` | Delete a creature (requires `X-Admin-Key` header matching `ADMIN_API_KEY`) |
| `GET` | `/images/{id}/full` | Serve full 1024×1024 creature image |
| `GET` | `/images/{id}/thumb` | Serve 512×512 thumbnail |
| `GET` | `/health` | Health check |
| `GET` | `/docs` | Interactive Swagger UI |

## 🤖 AI Models Used

| Task | Provider | Model |
|------|----------|-------|
| Lore generation | OpenRouter | `openrouter/free` → auto-selects fastest available free model |
| Image generation | Hugging Face | `black-forest-labs/FLUX.1-schnell` |

### OpenRouter Fallback Chain
If the primary model is rate-limited or unavailable, the backend automatically tries:
1. `openrouter/free` — auto-selects any working free model
2. `meta-llama/llama-3.3-70b-instruct:free`
3. `nvidia/llama-3.1-nemotron-nano-8b-instruct:free`
4. `stepfun-ai/step-3-5-flash:free`
5. `arcee-ai/arcee-blitz:free`
6. Prompt-aware local fallback (no API needed)

## ☁️ Deployment

| Service | Platform | Free |
|---------|----------|------|
| Frontend | Vercel | ✅ |
| Backend | Render | ✅ |

### Environment Variables

**Render (Backend):**
```
HF_API_KEY         = hf_xxxxxxxxxxxxxxxx
OPENROUTER_API_KEY = sk-or-xxxxxxxxxxxxxxxx
DATABASE_URL       = mysql+asyncmy://USER:PASSWORD@HOST:PORT/DATABASE
DB_SSL             = true
ADMIN_API_KEY      = (optional, enables DELETE)
```

Render has no managed MySQL, so use a hosted one, for example Aiven for MySQL or TiDB Cloud (MySQL-compatible), both of which have free tiers. Most hosted providers require TLS, which `DB_SSL=true` turns on; set `DB_SSL_CA` if your provider gives you a CA certificate file.

The keep-alive ping runs only on Render (it uses Render's `RENDER_EXTERNAL_URL`).

**Vercel (Frontend):**
```
VITE_API_URL = https://void-forge.onrender.com
```

## 🎮 Usage

1. Open [void-forge-zeta.vercel.app](https://void-forge-zeta.vercel.app) in your browser
2. Enter a creature description (e.g. *"shadow demon with glowing red eyes and wings"*)
3. Click **Generate** — image and lore are created in parallel
4. View the creature's stats, backstory, ability, and weakness
5. Browse your gallery to see all created creatures

## 📱 Responsive Design

- **Desktop** — Full interface with side panels and detailed creature views
- **Mobile** — Optimized carousel for easy browsing

## 📝 License

This project is provided as-is for educational and entertainment purposes.

## 🤝 Contributing

Feel free to submit issues and enhancement requests!