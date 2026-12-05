# Contributing to RetrieverOS Lite

Thanks for testing or contributing! Small, focused PRs are welcome — testers
who file one clear issue help as much as coders.

## Ways to help (pick one)

1. **Test (10 min):** run `scripts/start-lite.ps1` (or `.sh`), upload any PDF,
   ask 5 questions, file a **Tester feedback** issue with what worked/broke.
2. **Docs:** fix a confusing step, add a provider example, improve mobile UX copy.
3. **Code:** grab a `good first issue` — no RAG background needed.
4. **Spread the word:** star the repo, post your test result, suggest an
   awesome-list for `docs/LAUNCH_KIT.md`.

## Development setup

Requires **Python 3.11+** and **Node 24+**.

```powershell
# 1. Clone + env
git clone https://github.com/patilakshay111/RetrieverOS-hybrid-RAG-lite-edition.git
cd RetrieverOS-hybrid-RAG-lite-edition
copy .env.lite.example .env   # or .env.example; add your provider key

# 2. Backend
python -m pip install -e ".[dev]"
$env:PYTHONPATH='src'; python -m uvicorn rag_pipeline.api:app --host 127.0.0.1 --port 8000 --reload

# 3. Frontend (second terminal)
npm --prefix web install
$env:VITE_AUTH_MODE='none'; $env:VITE_API_BASE_URL=''; npm --prefix web run dev
```

Or one command: `scripts/start-lite.ps1` / `bash scripts/start-lite.sh`.
Stop with `scripts/stop-lite.ps1` / `bash scripts/stop-lite.sh`.

Open http://localhost:5173 — enter with any 8+ character passphrase, then add
a real provider key under **API Key** for model answers.

## Tests (offline, no API key needed)

```powershell
python -m pytest
npm --prefix web test
npm --prefix web run lint
npm --prefix web run build
```

Keep tests deterministic. Never commit credentials, `data/runtime/`,
or evaluation outputs (all git-ignored).

## Adding / verifying a provider

1. Chat and embeddings are picked independently under **API Key**.
2. Anthropic has no embeddings API — pair it with an OpenAI-compatible
   embedding endpoint + key.
3. Only verified embedding models can be saved (e.g. Go's
   `qwen3-embedding-8b` is rejected — its request shape is incompatible).
4. `OPENAI_*` env vars in `.env` are the fallback when nothing is saved in UI.

If you add a provider, update the provider table in `README.md` and add a
test that mocks the HTTP call (no live key in CI).

## Pull requests

- Keep changes focused; explain user-visible impact in the PR body.
- For larger changes, open an issue first to agree on approach.
- Add/update tests + docs when behavior changes.
- Run the offline suite above before opening the PR.
- Include retrieval/answer evaluation results when changing quality.
- Fill in `.github/PULL_REQUEST_TEMPLATE.md` — reviewers check it first.

## Reporting bugs / feedback

- **Bug:** use the Bug report template (steps, expected vs actual, logs).
- **Tester:** use the Tester feedback template (doc type, 5 questions tried,
  screenshot). One issue per test run keeps triage fast.
- **Idea:** use Feature request (problem, proposal, alternatives).

## Code of conduct

Be kind and direct. No harassment, no spam, no credential sharing. Maintainers
may close issues/PRs that leak keys or include abusive content.
