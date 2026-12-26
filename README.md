# ChalanAI — Bengali & English Invoice Extraction & Validation Tool

ChalanAI reads **receipts, invoices, chalans and cash memos** (Bengali, English or mixed), pulls out the data
with a vision AI model using **structured JSON outputs**, **checks the math** (does `qty × unit price` match each row,
and do the rows + VAT − discount match the printed total?), lets you **fix any cell** in an editable table, and exports
clean **Excel / CSV** reports. Every processed invoice is saved in a local **SQLite** history with search and date filters.

![stack](https://img.shields.io/badge/FastAPI-Python-009688) ![stack](https://img.shields.io/badge/Next.js_16-TypeScript-black) ![stack](https://img.shields.io/badge/Gemini_Flash-Structured_Output-4285F4)

**Try it without an API key:** start the app and click one of the sample receipts.

---

## Features

| | |
|---|---|
| **Drag-and-drop uploader** | Multiple JPG / PNG / WEBP / PDF files at once, client + server size/type checks |
| **Side-by-side view** | Original image/PDF (with zoom) next to the extracted data |
| **AI extraction** | Vendor, date, invoice no., line items (Bangla/English names), qty, unit price, subtotal, discount, VAT, grand total |
| **Discrepancy detector** | Red rows = math mismatch, yellow = blurry/unreadable/unverifiable, badge: **Verified** / **Needs Review** |
| **Editable table** | Click any cell to fix it (Bengali digits ০-৯ accepted) — autosave runs in order and is flushed on tab switch or page close, so edits are not lost |
| **Poor-photo guard** | Dark, blurry or small photos are cleaned up, read twice by the AI and never marked Verified until a person confirms them |
| **Double check** | Every receipt is read twice by the AI; cells that differ are highlighted. This protects dates and memo numbers, which no arithmetic can check. `DOUBLE_CHECK=auto` halves the AI calls |
| **Human check for Bengali** | Bengali receipts are Verified only after a person confirms them, because free models misread Bengali digits (see the benchmark) |
| **Duplicate warning** | Same file, or same vendor + number + total, is flagged |
| **Export** | Formatted `ChalanAI_Export_YYYY-MM-DD.xlsx` (Summary + Line Items sheets, flagged rows coloured) or UTF-8 CSV |
| **History** | SQLite storage, search by vendor / invoice no. / file name, date range + status filters, bulk export, delete |
| **Demo / Mock Mode** | Try the whole app without an API key, using three bundled sample receipts |
| **Private workspaces** | Every browser only sees its own invoices, with no sign-up |
| **Quota protection** | Access code for real AI, daily AI cap, per-IP upload limit |
| **Accuracy benchmark** | `python -m eval.run` scores the AI field by field on labelled receipts |
| **Error handling** | Wrong file types, oversized files, corrupted images/PDFs, AI timeouts, rate limits, malformed JSON (one retry), busy AI service (up to three retries) |

---

## Project structure

```
chalanai/
├── backend/                     # FastAPI (Python)
│   ├── app/
│   │   ├── main.py              # App, CORS, health check
│   │   ├── security.py          # Workspaces, access code, rate limit
│   │   ├── config.py            # Settings from .env
│   │   ├── schemas.py           # Pydantic models (also the AI JSON schema)
│   │   ├── database.py          # SQLite history
│   │   ├── routers/
│   │   │   ├── extract.py       # POST /api/extract
│   │   │   ├── invoices.py      # history CRUD + re-validate
│   │   │   └── export.py        # POST /api/export (xlsx / csv)
│   │   └── services/
│   │       ├── ai_engine.py     # Gemini / OpenAI structured extraction
│   │       ├── pipeline.py      # Photo check, second read, cross-check
│   │       ├── photo_quality.py # Dark / blur detection and clean-up
│   │       ├── mock_engine.py   # Demo data
│   │       ├── validator.py     # Math & business-rule validator
│   │       ├── exporter.py      # pandas + openpyxl export
│   │       ├── file_utils.py    # type sniffing, resize, PDF rendering
│   │       └── errors.py
│   ├── eval/                    # Accuracy benchmark (metrics and runner)
│   ├── tests/                   # Validator, API, AI-engine and benchmark tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Next.js 16 App Router + TypeScript + Tailwind
│   ├── app/                     # pages: / (extract), /history, /invoices/[id]
│   ├── components/              # Uploader, InvoiceEditor, EditableCell, FilePreview, ...
│   ├── lib/                     # API client, types, formatting
│   └── .env.local.example
├── render.yaml                  # One-click Render blueprint for the backend
└── README.md
```

---

## 1. Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.10 – 3.13 | `python --version` (Windows) / `python3 --version` (Mac/Linux) |
| Node.js | 22.6+ | `node --version` |
| Git | any | `git --version` (needed for deployment) |

Download: [python.org](https://www.python.org/downloads/) (Windows: tick **"Add Python to PATH"**) · [nodejs.org](https://nodejs.org/)

---

## 2. Backend setup (Python virtual environment & dependencies)

Open a terminal in the project folder.

**Windows (PowerShell)**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```
> If PowerShell blocks the activate script, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
> (Command Prompt users: `.venv\Scripts\activate.bat`)

**Mac / Linux**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Optional — run the tests: `pip install -r requirements-dev.txt`, then `pytest -q`. Frontend: `npm test`.

---

## 3. Get a free Gemini API key and configure `.env`

1. Go to **https://aistudio.google.com/apikey** and sign in with a Google account.
2. Click **Create API key** → copy it.
3. Open `backend/.env` and paste it:
   ```env
   AI_PROVIDER=gemini
   GEMINI_API_KEY=paste-your-key-here
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```
4. Never commit `.env` (it is already in `.gitignore`).

> **No key yet?** Leave it empty — the UI turns on **Demo Mode** automatically and uses sample receipts
> (one Bengali grocery memo, one English invoice with deliberate math errors, one mixed tailor memo).
>
> **Privacy:** on the free Gemini tier, Google may use what you send to improve its products. Do not upload
> confidential receipts on a free-tier key.
>
> **Model names change over time.** If Google retires `gemini-3.5-flash-lite`, put the current Flash model name from
> [ai.google.dev/gemini-api/docs/models](https://ai.google.dev/gemini-api/docs/models) in `GEMINI_MODEL`.
>
> **Using OpenAI instead:** set `AI_PROVIDER=openai`, `OPENAI_API_KEY=...`, `OPENAI_MODEL=gpt-4o-mini`
> (PDFs are rendered to images automatically for OpenAI).

---

## 4. Run backend and frontend at the same time

You need **two terminals**.

**Terminal 1 — backend** (from `backend/`, with the venv activated)
```bash
uvicorn app.main:app --reload --port 8000
```
Check: open http://localhost:8000/api/health — API docs at http://localhost:8000/docs

**Terminal 2 — frontend**

Windows:
```powershell
cd frontend
copy .env.local.example .env.local
npm install
npm run dev
```
Mac / Linux:
```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```

Open **http://localhost:3000** → drop some receipts → **Extract** → fix any red/yellow cells → **Export Excel**.

### Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the backend at http://localhost:8000" | Terminal 1 isn't running, or `NEXT_PUBLIC_API_URL` in `frontend/.env.local` is wrong (restart `npm run dev` after editing it) |
| CORS error in browser console | Add the frontend URL to `ALLOWED_ORIGINS` in `backend/.env`, restart the backend |
| "AI provider rejected the API key" | Re-copy the key into `backend/.env`, no quotes/spaces, restart backend |
| "AI model … is not available for this API key" | Put a current model name in `GEMINI_MODEL` and restart the backend |
| "rate limit / free quota reached" | Free Gemini tier has per-minute limits — wait a minute, or lower `MAX_PARALLEL_EXTRACTIONS` to 1 |
| `uvicorn: command not found` | Activate the venv first (step 2) |
| `pip install` fails on pymupdf/pandas | Upgrade pip: `python -m pip install --upgrade pip`, use Python 3.10–3.13 |

---

## 5. Deploy for free (Render + Vercel)

First push the project to a GitHub repository:
```bash
git init
git add .
git commit -m "ChalanAI"
git branch -M main
git remote add origin https://github.com/<your-username>/chalanai.git
git push -u origin main
```

### 5a. Backend on Render (free)

**Option A — Blueprint (easiest):** Render dashboard → **New → Blueprint** → pick your repo. It reads `render.yaml`.
When asked, enter `GEMINI_API_KEY` and `ALLOWED_ORIGINS` (put `*` for now, change it after step 5b).
Render generates an `ACCESS_CODE`; copy it from the Environment tab. You need it in the UI for real AI extraction.

**Option B — manual:** **New → Web Service** → your repo, then:
- Root Directory: `backend`
- Runtime: Python 3
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*'`
- Instance type: Free
- Environment variables: `GEMINI_API_KEY`, `ACCESS_CODE` (choose a long random one), `GEMINI_MODEL=gemini-3.5-flash-lite`, `ALLOWED_ORIGINS`, `PYTHON_VERSION=3.12.7`

When it is live, copy the URL (e.g. `https://chalanai-api.onrender.com`) and open `/api/health` to check.

> ⚠️ **Render free plan caveats:** the service sleeps after ~15 min idle (first request takes ~30–60 s to wake up),
> and the disk is **ephemeral** — the SQLite history and uploaded images are wiped on each redeploy/restart.
> For permanent history attach a paid persistent disk and set `DATABASE_PATH` / `UPLOAD_DIR` to it,
> or swap SQLite for a hosted Postgres.

### 5b. Frontend on Vercel (free)

1. https://vercel.com → **Add New → Project** → import the repo.
2. **Root Directory:** `frontend` (Framework preset: Next.js is auto-detected).
3. Environment variable: `NEXT_PUBLIC_API_URL` = your Render URL (no trailing slash).
4. **Deploy** → you get `https://your-app.vercel.app`.
5. Back on Render, set `ALLOWED_ORIGINS=https://your-app.vercel.app` and redeploy the backend.

---

## Measuring accuracy

The repository contains no test receipts. Use your own:

```bash
cd backend
# 1. Put 30-50 receipt photos in eval/private/ (git-ignored)
python -m eval.run --draft eval/private --delay 5   # 2. the AI writes draft labels
# 3. Open each .json and correct every value against the paper. Skipping this makes the score meaningless.
python -m eval.run eval/private --delay 5           # 4. prints a table and writes RESULTS.md
```

Besides per-field accuracy it reports **silent errors**: receipts where any field is wrong but the app still says
*Verified*. `RESULTS.md` lists file names, so check it before you commit it.

### Benchmark results

`gemini-3.5-flash-lite`, 26 December 2026, on two sets of 30 **synthetic** receipts with deliberate photo defects
(crumples, blur, glare, low light, rotation). The two sets are not included in this repository. One run each, so expect a
few receipts of variation.

| | Set 1 | Set 2 |
|---|---|---|
| Every number right | 20/30 | 17/30 |
| - English receipts | 8/8 | 8/8 |
| - Bengali receipts | 12/22 | 9/22 |
| Wrong but shown as Verified | 4/30 | 2/30 |

Set 1 was read once per receipt. Its silent errors led to the double read used for set 2. The two errors left there were
read the same wrong way twice, which is why Bengali receipts now need a human confirmation. On the 14 receipts of set 2
that `gemini-3.6-flash` finished before its free quota ran out, it got 11 right and `gemini-3.5-flash-lite` 10.

What this shows: the arithmetic and cross-checks work, English extraction is strong, and reading Bengali digits from
poor photos is the open problem.

## Access model

- There are no accounts. Each browser creates a random 256-bit key, sent as `X-Workspace-Key`; the server stores only its
  SHA-256 and scopes every query to it. Clearing browser data means losing access to that history.
- `ACCESS_CODE` is one shared code. For a real multi-user product, replace both with proper accounts.
- The upload limit is in memory and trusts the proxy's forwarded IP, so it slows abuse rather than stopping it.
  The daily AI cap is stored in SQLite and protects the quota.
- History created before v1.1 has no workspace. It stays in the database but is not shown.

---

## API reference

All `/api/invoices`, `/api/extract` and `/api/export` calls need an `X-Workspace-Key` header (32-128 characters of `A-Z a-z 0-9 _ -`).
Real extraction also needs `X-Access-Code` when the server sets `ACCESS_CODE`.


| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Provider, model, whether a key is configured |
| POST | `/api/extract` | multipart: `files` (many), `demo` (true/false) → per-file results (one bad file never fails the batch) |
| POST | `/api/validate` | Validate invoice JSON without saving |
| GET | `/api/invoices?q=&date_from=&date_to=&status=` | History list |
| GET / PUT / DELETE | `/api/invoices/{id}` | Read / save edits (re-validates) / delete |
| GET | `/api/invoices/{id}/file` | Original uploaded file |
| POST | `/api/export` | `{"ids": [...], "format": "xlsx" \| "csv"}` → file download |

## How validation works

- **Row check:** `quantity × unit_price` must equal the printed subtotal. `TOTAL_TOLERANCE` (default ৳1) only applies when the
  calculated amount has a fraction, so 2.5 × 73 = 183 passes as cash rounding but 3 × 1 = 2 is an error.
- **Total check:** `Σ line amounts − discount + VAT` must equal the printed grand total.
- If the printed total equals items − discount *without* VAT, it is flagged as "prices may already include VAT" instead of an error.
- Fields the AI marks as unreadable (`unreadable_fields`) highlight that exact cell in yellow.
- Future dates and dates before 2000 are flagged.
- **Verified** = no errors or warnings. Missing invoice number / vendor / date are shown as info only (cash memos often lack them).
- The AI is explicitly told **never to fix the receipt's math** — it copies printed numbers so the validator can catch real mistakes.

## License

MIT — use it freely in your portfolio.
