export default function HelpPage() {
  return (
    <section className="page-section" aria-labelledby="help-title">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Guide</p>
          <h1 id="help-title">
            How to use <span className="grad-text-rainbow">RetrieverOS Lite</span>
          </h1>
          <p className="muted-copy">
            Upload once, ask in plain words. Everything below runs on the documents
            in your current workspace.
          </p>
        </div>
      </div>

      <div className="help-list">
        <details className="form-card" open>
          <summary><strong>Quick start (60 seconds)</strong></summary>
          <ol className="help-steps">
            <li>Open <strong>Documents</strong> and upload a PDF, markdown, text, or HTML file.</li>
            <li>Open <strong>Chat</strong>, create a conversation, and ask — e.g. “Summarize this document”.</li>
            <li>Read the answer, then expand <strong>Sources</strong> and <strong>How this was checked</strong> to verify it.</li>
          </ol>
        </details>

        <details className="form-card">
          <summary><strong>What each button does</strong></summary>
          <ul className="help-steps">
            <li><strong>Send question</strong> — runs retrieval + grounded answer. This is the only button you need.</li>
            <li><strong>⚡ Fast (on by default)</strong> — quick answer: embed + answer only. Sources are shown but claims are not independently re-checked. Uncheck it for the fully verified path (citation check + completeness judging).</li>
            <li><strong>Compare retrieval</strong> — runs the same question through hybrid and dense-only search side by side so you can see which evidence set is better. Diagnostic tool, not needed for normal use.</li>
            <li><strong>Retrieval mode dropdown</strong> — <em>Hybrid</em> (default, best), <em>Dense</em> (meaning-based), <em>Keyword</em> (exact words). Leave it on Hybrid.</li>
            <li><strong>New conversation</strong> — starts a fresh thread. History is saved per conversation and survives restarts.</li>
          </ul>
        </details>

        <details className="form-card">
          <summary><strong>Normal questions vs full-list mode — when is each used?</strong></summary>
          <p className="muted-copy">
            There is <strong>no separate list button</strong> — normal chat detects what you want automatically:
          </p>
          <ul className="help-steps">
            <li><strong>Normal Q&amp;A</strong> (one retrieval, fast): “Summarize this document”, “What experience is described here?”, “Who is mentioned as the project lead?”, “What are the key dates and amounts?”</li>
            <li><strong>Full-list mode</strong> (wide sweep + one profile per item, ~2 model calls per item): triggers on whole-set phrasing such as “List all people mentioned”, “Who are the main people in these files?”, “Give me every name with a short summary”, “Build a roster”.</li>
          </ul>
          <p className="muted-copy">
            Rule of thumb: asking about <em>one person or fact</em> → normal answer.
            Asking for <em>all / every / list of items</em> → full table with a Sources footer.
          </p>
        </details>

        <details className="form-card">
          <summary><strong>What it does for different documents</strong></summary>
          <ul className="help-steps">
            <li><strong>Resume / CV:</strong> “Summarize this resume”, “What experience is listed?”, “Which skills and tools are mentioned?”, “Draft a 3-line profile from these details”. Answers cite the exact lines so you can copy them into applications.</li>
            <li><strong>Math / equations:</strong> formulas render as proper math (KaTeX), not raw symbols. Ask “Explain this derivation step by step” or “What does each variable mean?” — the explanation stays next to the rendered equation.</li>
            <li><strong>Novels / long books:</strong> single questions stay quick (“Summarize chapter 2”), while whole-set questions (“List all people mentioned with a 1-line role each”) switch to full-list mode with one row per person and citations.</li>
            <li><strong>Manuals / reports / notes:</strong> “What are the key points?”, “List important names, dates and numbers”, “What does it say about X?” — every claim carries [n] citations back to the passage.</li>
          </ul>
        </details>

        <details className="form-card">
          <summary><strong>Keys, workspaces, and privacy</strong></summary>
          <ul className="help-steps">
            <li><strong>Sign-in text = your identity.</strong> Its hash opens a private space (workspaces, docs, conversations, settings). Anyone holding it can open your space — treat it like a password. It is never stored.</li>
            <li><strong>Provider keys</strong> saved under <strong>API Key</strong> are encrypted before storage and never shown again.</li>
            <li>A random passphrase gives you a private space but <strong>cannot pay for answers</strong> — save a real provider key (OpenCode Go <span className="font-mono">oc_sk-…</span>, OpenAI <span className="font-mono">sk-…</span>) before asking.</li>
            <li>The workspace dropdown shows doc counts — e.g. “My Documents (3)”. Ask in the workspace that actually holds the files; an empty workspace gives “couldn&apos;t find”. </li>
          </ul>
        </details>

        <details className="form-card">
          <summary><strong>“It says not found / couldn&apos;t find” — fix it</strong></summary>
          <ul className="help-steps">
            <li><strong>“Add your chat and embeddings API keys first” (428):</strong> open <strong>API Key</strong> and save a real provider key — you signed in with a passphrase.</li>
            <li><strong>“I couldn&apos;t find … in the indexed documents”:</strong> wrong workspace selected, file still embedding, or nothing relevant uploaded. Check the Documents tab and the workspace name at the top.</li>
            <li><strong>Upload stuck on “layout model downloads once”:</strong> first PDF parses Docling&apos;s layout model (~100MB, one time). Leave the tab open; later PDFs are fast.</li>
            <li><strong>Scanned / photo PDFs</strong> (no selectable text, e.g. a photographed receipt): read automatically with OCR on a slower second pass — its small models download once, then it&apos;s cached. If even OCR finds nothing, the upload says so plainly instead of failing silently.</li>
            <li><strong>Repeated identical question (no conversation):</strong> answered from a small in-memory cache (up to 128 entries) — zero model cost. This cache lives only in the running API process, so <strong>it is cleared on API restart</strong>. Your documents, index, conversations, history, and saved keys are on disk (SQLite + FAISS files) and <strong>survive restarts</strong>.</li>
          </ul>
        </details>
      </div>
    </section>
  );
}
