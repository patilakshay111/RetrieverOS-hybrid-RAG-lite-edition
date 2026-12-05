# Launch kit — how to share RetrieverOS Lite

One niche sentence (use everywhere):

> RetrieverOS Lite — the single-user private RAG you can run without
> Keycloak / Postgres / Redis. FAISS + BM25 hybrid, grounded answers with
> citations, Docling PDFs + OCR.

Demo flow for video/GIF (30 sec): start script → sign in with passphrase →
upload PDF → ask question → show citations + Sources footer → ask
"list all characters" for roster (novels).

## Where to post (spread over 2 weeks)

1. Show HN (Tue–Thu morning IST) — be in comments 4h
2. Reddit: r/LocalLLaMA, r/RAG, r/selfhosted, r/FastAPI (1 tailored post each, a week apart)
3. Dev.to / Hashnode tutorial: "How I fused FAISS + BM25 with RRF"
4. X + LinkedIn: video + 5-line result post
5. Awesome lists: `awesome-rag`, `awesome-llm-apps` (PR after one-command start lands)

## Copy-paste drafts

### Show HN

Title: `Show HN: RetrieverOS Lite – private RAG with per-user keys, no auth server`

Body:

> I built a lite private RAG: single-user-per-key grounded Q&A over your own
> docs. FAISS dense + BM25 sparse → RRF fusion, per-claim [n] citations with a
> judge check, Fast mode (skip judges), character roster for novels,
> Docling PDFs with OCR fallback. FastAPI + React, SQLite file — no Keycloak,
> Postgres, Redis.
>
> Run: `scripts/start-lite.ps1` → http://localhost:5173
> Ask: I can share a 10-doc benchmark (hybrid vs dense-only) if useful.
> Feedback wanted: upload any PDF, ask 5 questions, post what broke:
> <issues link>. What would make you actually use this weekly?

### Reddit (r/LocalLLaMA style)

Title: `[Project] Private single-user RAG that runs without Keycloak/Postgres — looking for testers`

> Built RetrieverOS Lite because I wanted grounded Q&A without running infra.
> Hybrid FAISS+BM25, citations, abstains when unsure, roster builder for
> novels. 2 processes, SQLite file.
>
> 10-min test: start script → any PDF → 5 questions → tell me doc type + what
> broke. Repo: <link>. Happy to answer retrieval questions.

### X

> Private RAG without the infra headache 🔍
> FAISS+BM25 → RRF → cited answers, roster for novels, Docling+OCR PDFs.
> 1 script to run. Testers wanted — 10 min, any PDF.
> <link> <video>

### LinkedIn

> I open-sourced RetrieverOS Lite — private RAG for one user + one key.
>
> Problem: RAG demos need Keycloak/Postgres/Redis before you ask one question.
> This: 2 processes, SQLite file, per-user provider keys, grounded answers
> with citations.
>
> Looking for 20 testers: run 1 script, upload 1 PDF, ask 5 questions.
> Tester template in Issues. Link in comments.

### Dev.to outline

1. Problem: dense-only RAG hallucinates
2. Hybrid: FAISS top-4K + BM25 top-K, RRF, confidence gate
3. Grounding: per-claim citations + batch judge + completeness blend
4. Fast mode tradeoff (cost/latency numbers)
5. Roster: wide sweep → structured names → per-person profiles
6. Invite: reproduce with repo + benchmark

## Maintainer checklist per post

- [ ] Link repo + demo video/screenshots
- [ ] State 10-min tester ask + issue template link
- [ ] Reply to every comment in first 24h, file bugs as issues
- [ ] Thank testers in release notes by name

<!-- branch-protection test: safe to close unmerged -->
