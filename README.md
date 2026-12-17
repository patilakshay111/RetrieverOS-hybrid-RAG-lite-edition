# RetrieverOS Lite — private RAG with per-user keys

[![tests](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/actions/workflows/tests.yml/badge.svg)](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/actions/workflows/tests.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![node: 24](https://img.shields.io/badge/node-24-brightgreen.svg)](web/package.json)

Single-user-per-key grounded Q&A over your own documents. No accounts, no
invites, no roles UI. Same hybrid engine as the full project (FAISS dense +
BM25 sparse → RRF fusion → grounded answers with citation checks), plus a
full-list builder for people/names across documents and Docling PDF parsing
with automatic OCR fallback for scanned pages.

Dashboard: http://localhost:5173 (Chat · Documents · API Key) — API: http://localhost:8000/docs

## Demo — real session, real documents

![Demo: ask your documents, get cited answers](docs/demo.webp)

| Sign in | API key |
| :---: | :---: |
| <img alt="Sign in with your provider key" src="docs/screenshots/signin.webp" /> | <img alt="Add provider keys under API Key" src="docs/screenshots/apikey.webp" /> |
| Documents | Resume answer |
| :---: | :---: |
| <img alt="Documents indexed" src="docs/screenshots/documents.webp" /> | <img alt="Resume summary with citations" src="docs/screenshots/resume.webp" /> |
| Physics math | Character roster |
| :---: | :---: |
| <img alt="Physics formulas with rendered math" src="docs/screenshots/physics.webp" /> | <img alt="Character roster with Sources" src="docs/screenshots/roster.webp" /> |

> **Call for testers — 10 minutes can shape v0.2.** Start below, upload any
> PDF, ask 5 questions, then post what worked / what broke in
> [**Issues → Tester feedback**](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/issues).
> No signup needed — enter with any 8+ character passphrase, add a real
> provider key only when you want model answers.

## Start here (2 minutes)

**One command (recommended):**

```powershell
# Windows — starts API (:8000) + Web (:5173) in two windows
powershell -ExecutionPolicy Bypass -File scripts/start-lite.ps1
```

```bash
# macOS / Linux
bash scripts/start-lite.sh
```

**Manual (two terminals):**

```powershell
# API (auto-reloads on save)
$env:PYTHONPATH='src'; python -m uvicorn rag_pipeline.api:app --host 127.0.0.1 --port 8000 --reload

# Web (hot-reloads on save)
$env:VITE_AUTH_MODE='none'; $env:VITE_API_BASE_URL=''; npm --prefix web run dev
```

1. Open http://localhost:5173 — you'll see the key gate.
2. **Sign in with your provider key** (`oc_sk-…` or `sk-…`), *or* any memorable
   passphrase (8+ characters). A private workspace is created automatically.
3. Upload a document under **Documents**.
4. Ask in **Chat**. First question names the conversation automatically.

> If you signed in with a passphrase instead of a provider key, open the
> **API Key** tab afterwards and save a real provider key — the passphrase
> only identifies your space, it can't pay for model calls.

### Stop (when you're done)

```powershell
# One command:
powershell -ExecutionPolicy Bypass -File scripts/stop-lite.ps1

# Or manually: press Ctrl+C in each terminal. If the terminal was closed:
netstat -ano | findstr :5173
taskkill /PID <PID> /F   # Web dashboard (http://localhost:5173)

netstat -ano | findstr :8000
taskkill /PID <PID> /F   # API (http://localhost:8000)
```

```bash
# macOS / Linux one command:
bash scripts/stop-lite.sh
```

## Access model — read this once

There are no usernames or passwords. **Your sign-in text IS your identity:**
its SHA-256 hash becomes your user ID, and your workspaces, documents,
conversations, saved keys, and provider settings are all scoped to it.
Nobody can see or touch another key's space.

- **What you type in is never stored.** Only the irreversible hash is used as
  your identity. Anyone holding your sign-in text can open your space — treat
  it like a password.
- **Real provider keys saved under API Key are encrypted** (Fernet, key from
  `USER_KEY_ENCRYPTION_KEY`) in SQLite (`data/runtime/app.db`). The API never
  returns them, never logs them, and a rejected key yields a generic error.
- **Passphrases can't call models.** A random phrase gives you a private space
  to organize in, but answers need a real provider key saved under API Key.
- Never commit `.env` or `data/runtime/` (both git-ignored).

## Model providers

Pick chat and embedding providers independently under **API Key**. Everything
except Anthropic chat runs over OpenAI-compatible endpoints:

| Provider | Chat default | Embeddings default | Key looks like | Get a key |
|---|---|---|---|---|
| OpenCode Go *(recommended)* | `deepseek-v4.1-flash` | `text-embedding-3-small` | `oc_sk-…` | Console → Account → Personal API keys |
| OpenAI | `gpt-4o-mini` | `text-embedding-3-small` | `sk-…` | platform.openai.com → API keys |
| Google Gemini *(free tier)* | `gemini-2.0-flash` | `text-embedding-004` | `AIza…` | aistudio.google.com/apikey |
| Anthropic Claude | `claude-haiku-4-5` | *(uses your OpenAI-style key)* | `sk-ant-…` | console.anthropic.com → API keys |

Notes:

- The dashboard sends `x-opencode-session: retrieveros-lite` (override with
  `OPENCODE_SESSION_ID`) as required by Go chat endpoints; embeddings don't
  need it.
- Anthropic has no embeddings API, so its chat pairs with an OpenAI-compatible
  embedding endpoint and key.
- Only verified embedding models can be saved (e.g. Go's `qwen3-embedding-8b`
  is rejected with a clear error — its request shape is incompatible).
- `OPENAI_*` env vars in `.env` are the fallback when nothing is saved in the UI.

## Features

- **Hybrid retrieval** — FAISS dense + in-process BM25 fused with weighted
  reciprocal rank; `hybrid`, `dense-only`, and `sparse` modes plus a
  `/v1/compare` view that runs hybrid vs dense side by side.
- **Grounded answers with audit trail** — every factual claim carries `[n]`
  citations; an LLM judge verifies each claim against its chunk and a
  completeness judge scores the answer. Low retrieval confidence abstains
  instead of hallucinating.
- **⚡ Fast mode (default ON)** — skips verification + completeness judging:
  embed + answer only (~half the time/cost). Uncheck per question for the
  fully verified path. Fast answers are labeled, never silently unverified.
- **Character roster builder** — ask "list all characters" (or any whole-cast
  phrasing) in normal chat and the roster pipeline runs automatically: wide
  sweep → one structured call extracts every named person → one grounded
  1–2 line profile per person with role → cited Sources table. ~2 model calls
  per character, capped at 12. Single-person questions ("who is Radhika?")
  stay on the fast single-answer path. `POST /v1/roster` remains as a direct
  endpoint. Best for novels/biographies.
- **Conversation memory** — per-conversation Q&A history persisted in SQLite,
  survives restarts and workspace switches; titles auto-generated from the
  first question; delete documents or whole conversations any time.
- **Human touch** — greetings, thanks, farewells, and acks ("ok", "cool",
  "got it") answer instantly with no model call.
- **Built-in Help tab** — in-app guide with dropdowns: quick start, what each
  button does, roster-vs-normal rules, keys & privacy, and "not found" fixes.
- **QueryMe-style UI** — Inter typeface, pastel glass theme, animated
  gradient headings, suggestion chips, typing dots, per-turn chat bubbles,
  markdown + KaTeX math rendering, Sources footers with expandable
  "How this was checked" verification details.
- **Docling PDFs** — layout-aware parsing with per-page sections (models warm up
  in the background at startup, so the first upload stays fast; set
  `DOCLING_PRELOAD=false` to keep startup minimal). Semantic, recursive, and fixed
  chunking strategies. Semantic chunking keeps a minimum passage size so
  novels don't shatter into sentence confetti.

## How it works

### Ingest: upload → searchable index

```mermaid
flowchart LR
    upload["Upload PDF / md / txt / html"] --> parse["Docling (PDF) or text loaders"]
    parse --> chunk["Chunk: semantic / recursive / fixed"]
    chunk --> embed["Embed chunks<br/>(embeddings provider)"]
    embed --> dedupe["Drop near-duplicates"]
    dedupe --> faiss["FAISS IndexFlatIP + chunks.json<br/>one atomic generation"]
    faiss --> current["Atomically publish CURRENT"]
    current --> ready["Ready to query"]

    classDef input fill:#dbeafe,stroke:#0284c7,color:#0c1b2a,stroke-width:2px;
    classDef process fill:#e0f2fe,stroke:#0891b2,color:#0c1b2a,stroke-width:2px;
    classDef storage fill:#fef3c7,stroke:#d97706,color:#0c1b2a,stroke-width:2px;
    classDef provider fill:#d1fae5,stroke:#059669,color:#0c1b2a,stroke-width:2px;

    class upload input;
    class parse,chunk,dedupe process;
    class faiss,current,ready storage;
    class embed provider;
```

The index is a set of immutable generations under `data/runtime/index/`;
only the generation named by `CURRENT` is live, old ones are pruned
automatically. Uploads are content-addressed into `data/runtime/raw/`.

### Ask: question → verified answer

```mermaid
flowchart LR
    q["Question + recent history"] --> smalltalk{"Greeting / thanks / bye?"}
    smalltalk -- Yes --> direct["Instant reply, no model call"]
    smalltalk -- No --> emb["Embed question"]
    emb --> hybrid["FAISS dense (top 4K) + BM25 sparse (top K)<br/>RRF fusion"]
    hybrid --> gate{"Confidence >= threshold?"}
    gate -- No --> abstain["Honest abstention + closest docs"]
    gate -- Yes --> gen["Generate grounded answer<br/>(markdown + [n] citations)"]
    gen --> fast{"Fast mode?"}
    fast -- Yes --> done["Answer + sources, flagged fast"]
    fast -- No --> verify["Batch citation check<br/>(1 judge call for all claims)"]
    verify --> complete["Completeness judge"]
    complete --> score["Blend: 0.4 retrieval + 0.35 citation + 0.25 completeness"]
    score --> done
    done --> save["Save Q&A turn + auto-title conversation"]

    classDef client fill:#dbeafe,stroke:#0284c7,color:#0c1b2a,stroke-width:2px;
    classDef service fill:#e0f2fe,stroke:#0891b2,color:#0c1b2a,stroke-width:2px;
    classDef decision fill:#fef3c7,stroke:#d97706,color:#0c1b2a,stroke-width:2px;
    classDef provider fill:#d1fae5,stroke:#059669,color:#0c1b2a,stroke-width:2px;

    class q,direct client;
    class emb,hybrid,abstain,done,save service;
    class smalltalk,gate,fast decision;
    class gen,verify,complete,score provider;
```

Small talk, greetings, and help requests never touch a model. Repeated
identical questions are served from a bounded in-memory cache (per user,
per index generation).

### Roster: book → full cast table

```mermaid
flowchart LR
    sweep["Wide sweep: top-15 hybrid retrieval"] --> names["Extract distinct names<br/>(1 structured call)"]
    names --> loop{"For each person (max 12)"}
    loop --> search["Targeted search on the name"]
    search --> profile["1-2 line grounded profile + role"]
    profile --> loop
    loop --> table["Markdown cast table with [n] citations"]
    table --> checked["One batch citation check over the table"]
    checked --> done2["Answer + Sources footer + confidence"]

    classDef client fill:#dbeafe,stroke:#0284c7,color:#0c1b2a,stroke-width:2px;
    classDef service fill:#e0f2fe,stroke:#0891b2,color:#0c1b2a,stroke-width:2px;
    classDef decision fill:#fef3c7,stroke:#d97706,color:#0c1b2a,stroke-width:2px;
    classDef provider fill:#d1fae5,stroke:#059669,color:#0c1b2a,stroke-width:2px;

    class sweep,search client;
    class table,checked,done2 service;
    class loop decision;
    class names,profile provider;
```

### Per-user isolation

```mermaid
flowchart LR
    key["Sign-in text<br/>(provider key or passphrase)"] --> hash["SHA-256 hash = user ID"]
    hash --> space["Private space:<br/>workspaces, documents,<br/>conversations, keys, settings"]
    space --> models["Provider keys decrypt<br/>per request, never logged"]

    classDef input fill:#dbeafe,stroke:#0284c7,color:#0c1b2a,stroke-width:2px;
    classDef process fill:#e0f2fe,stroke:#0891b2,color:#0c1b2a,stroke-width:2px;
    classDef storage fill:#fef3c7,stroke:#d97706,color:#0c1b2a,stroke-width:2px;
    classDef provider fill:#d1fae5,stroke:#059669,color:#0c1b2a,stroke-width:2px;

    class key input;
    class hash process;
    class space storage;
    class models provider;
```
```

## Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | empty | Fallback shared key (per-user keys take precedence) |
| `OPENAI_BASE_URL` | Go endpoint | OpenAI-compatible base URL; empty = api.openai.com |
| `OPENAI_CHAT_MODEL` / `OPENAI_EMBEDDING_MODEL` | deepseek-v4.1-flash / text-embedding-3-small | Env-level defaults (UI selection wins) |
| `OPENCODE_SESSION_ID` | `retrieveros-lite` | `x-opencode-session` header for Go routing |
| `DATABASE_URL` | sqlite file | Workspaces, conversations, history, encrypted keys |
| `USER_KEY_ENCRYPTION_KEY` | *(generate one)* | Fernet key for stored API keys — back it up, losing it orphans saved keys |
| `DATA_DIR` | `./data/runtime` | Index generations, raw uploads, provider choices |
| `RERANKER_ENABLED` | `false` | Cross-encoder rerank (heavy; keep off on lite) |
| `MIN_RETRIEVAL_CONFIDENCE` | `0.15` | Abstention gate (enterprise default: `0.4`) |
| `RETRIEVAL_DENSE_FLOOR` / `RETRIEVAL_DENSE_RANGE` | `0.20` / `0.55` | Dense-score calibration band (enterprise: `0.35`/`0.45`) |
| `MAX_UPLOAD_BYTES` | 10MB | Per-file upload cap |
| `LITE_MODE` / `LITE_REQUIRE_KEY` | `true` | Lite validation + mandatory per-user key |

## API (all under `/v1`, bearer = your key via `X-API-Key`)

| Endpoint | Purpose |
|---|---|
| `GET /healthz`, `GET /readyz` | Liveness / readiness (no auth) |
| `POST /v1/ingest` (multipart) | Upload + chunk + embed; `strategy` = recursive/semantic/fixed |
| `GET /v1/documents`, `DELETE /v1/documents/{source}` | Inventory / full removal (chunks, vectors, raw file) |
| `POST /v1/ask` | Grounded answer; `fast: true` (default) skips judges |
| `POST /v1/compare` | Hybrid vs dense-only side by side |
| `POST /v1/roster` | Character roster table for the workspace corpus |
| `GET/POST /v1/conversations`, `GET/DELETE /v1/conversations/{id}` | Conversation list / history |
| `GET /v1/conversations/{id}/messages` | Saved Q&A turns (survives restarts) |
| `GET/PUT /v1/settings/llm` | Provider + model selection and per-purpose keys |
| `GET/PUT/DELETE /v1/account/openai-key` | Legacy single-key storage (kept for compatibility) |
| `GET/POST /v1/workspaces`, member/role/invitation routes | Multi-workspace primitives (single-user UI hides most) |

## Production notes (know the limits)

This is a **single-user, single-instance** build:

- SQLite + local FAISS files, in-memory checkpoints and answer cache — one
  process, no horizontal scaling, no shared state between instances.
- No rate limiting, no audit log, no backups — back up `data/runtime/` yourself
  (it holds the SQLite DB with encrypted keys, the FAISS index, and raw uploads).
- Keep `APP_ENV=development` and never expose it to the public internet
  without adding authentication, HTTPS, and rate limiting in front of it.
- Heavy deps are deliberately out: reranker, Qdrant, Postgres, Redis, Keycloak,
  SMTP. Re-add them via `pip install .[postgres|vectors|cache|rerank]` if you
  outgrow lite.

## What was removed vs the full RetrieverOS repo

Keycloak + custom broker JAR (direct Google OIDC or no-auth instead),
Qdrant (local FAISS snapshots), Postgres container (SQLite file), Redis
(no-op in-memory), Mailpit/SMTP (invite links logged), torch +
sentence-transformers (reranker off, `RERANKER_ENABLED=false`).

## Why lite? (vs typical RAG starters)

| | RetrieverOS Lite | Typical LangChain template |
|---|---|---|
| Retrieval | FAISS dense + BM25 sparse, RRF fusion, confidence gate | Dense-only, no gate |
| Grounding | Per-claim `[n]` citations + judge verification + completeness score | Raw answer, no audit |
| Multi-doc people search | Roster pipeline (full-cast table) | Not included |
| Auth/ops | No-auth local mode, per-user provider keys, SQLite file | Needs Keycloak / Postgres / Redis |
| Run | `scripts/start-lite.ps1` → 2 processes | Docker cluster |

## Roadmap (help wanted)

- [ ] One-click deploy (single Docker image + hosted demo link)
- [ ] Benchmark page: hybrid vs dense-only on 10 public docs
- [ ] More embedding providers verified + model picker UX
- [ ] Mobile layout pass for Documents + Chat
- [ ] Import/export workspace (zip) for backup/sharing

Pick one from [Issues](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)
or open a tester-feedback issue — small PRs welcome.

## Contributing

Testers and contributors wanted — pick one from [good first issues](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) — we respond within 24h.

See [CONTRIBUTING.md](CONTRIBUTING.md) for
setup (Python 3.11+ + Node 24), offline tests (`python -m pytest`,
`npm --prefix web test`), and PR checklist. Please star the repo if you try
it — it helps others find it. See [docs/LAUNCH_KIT.md](docs/LAUNCH_KIT.md)
for where we're sharing this and how you can help spread the word.

## Contributors

Thanks to everyone testing and contributing 🙏

[![Contributors](https://img.shields.io/github/contributors/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition)](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/graphs/contributors)
<a href="https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=patilakshay111/RetrieverOS-hybrid-RAG-lite-edition" alt="Contributors" />
</a>

## ⭐ Star History

Give it a ⭐ — it helps others find it.

[![Stars](https://img.shields.io/github/stars/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition?style=social)](https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition/stargazers)
[![Star History Chart](https://api.star-history.com/svg?repos=patilakshay111/RetrieverOS-hybrid-RAG-lite-edition&type=Date)](https://star-history.com/#patilakshay111/RetrieverOS-hybrid-RAG-lite-edition&Date)
