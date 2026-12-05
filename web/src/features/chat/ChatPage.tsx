import { motion } from "framer-motion";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import type { AnswerResponse, Conversation, ConversationMessage } from "../../api/types";
import type { WorkspaceRequest } from "../../api/types";

function messageFor(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed. Retry when ready.";
}

const SUGGESTED = [
  { q: "Summarize this document", icon: "📄" },
  { q: "What are the key points?", icon: "💡" },
  { q: "List important names, dates and numbers", icon: "📊" },
  { q: "What experience is described here?", icon: "🧰" },
];

const fadeUp = {
  hidden: { opacity: 0, y: 24 },
  show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: "easeOut" as const } },
};

interface Turn {
  id: string;
  role: "user" | "assistant";
  text: string;
}

function stableKey(value: string): string {
  let hash = 5381;
  for (let index = 0; index < value.length; index += 1) {
    hash = ((hash << 5) + hash + value.charCodeAt(index)) | 0;
  }
  return `k${(hash >>> 0).toString(36)}`;
}

export default function ChatPage({
  request,
  canQuery,
}: {
  request: WorkspaceRequest;
  canQuery: boolean;
}) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState("");
  const [question, setQuestion] = useState("");
  const [retrievalMode, setRetrievalMode] = useState<"hybrid" | "dense" | "sparse">("hybrid");
  const [fast, setFast] = useState(true);
  const [answer, setAnswer] = useState<AnswerResponse | null>(null);
  const [comparison, setComparison] = useState<Record<string, AnswerResponse> | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const turnSeq = useRef(0);
  const nextTurnId = useCallback(() => {
    turnSeq.current += 1;
    return `t${turnSeq.current}`;
  }, []);

  const loadConversations = useCallback(async () => {
    const items = await request<Conversation[]>("/v1/conversations");
    setConversations(items);
    setConversationId((current) => {
      if (current && items.some((item) => item.conversation_id === current)) return current;
      return items[0]?.conversation_id ?? "";
    });
  }, [request]);

  const loadTurns = useCallback(
    async (id: string) => {
      if (!id) {
        setTurns([]);
        return;
      }
      try {
        const messages = await request<ConversationMessage[]>(
          `/v1/conversations/${encodeURIComponent(id)}/messages`,
        );
        setTurns(
          messages.map((message, position) => ({
            id: `h${position}`,
            role: message.role,
            text: message.text,
          })),
        );
      } catch {
        // History is an enhancement; the ask flow still works without it.
        setTurns([]);
      }
    },
    [request],
  );

  useEffect(() => {
    if (!canQuery) {
      setConversations([]);
      setConversationId("");
      setTurns([]);
      return;
    }
    let active = true;
    void loadConversations().catch((loadError: unknown) => {
      if (active) setError(messageFor(loadError));
    });
    return () => {
      active = false;
    };
  }, [canQuery, loadConversations]);

  // Reload saved turns whenever the active conversation changes.
  useEffect(() => {
    if (!canQuery || !conversationId) {
      if (!conversationId) setTurns([]);
      return;
    }
    let active = true;
    void loadTurns(conversationId).then(() => {
      if (!active) return;
    });
    return () => {
      active = false;
    };
  }, [canQuery, conversationId, loadTurns]);

  async function createConversation() {
    if (!canQuery) return;
    setError(null);
    try {
      const created = await request<Conversation>("/v1/conversations", {
        method: "POST",
        body: JSON.stringify({ title: "New conversation" }),
      });
      setConversations((items) => [created, ...items]);
      setConversationId(created.conversation_id);
      setAnswer(null);
      setComparison(null);
    } catch (createError) {
      setError(messageFor(createError));
    }
  }

  async function askText(raw: string) {
    if (!canQuery) return;
    const trimmedQuestion = raw.trim();
    if (!trimmedQuestion || !conversationId) return;
    setLoading(true);
    setError(null);
    setAnswer(null);
    setComparison(null);
    setTurns((previous) => [...previous, { id: nextTurnId(), role: "user", text: trimmedQuestion }]);
    try {
      const result = await request<AnswerResponse>("/v1/ask", {
        method: "POST",
        body: JSON.stringify({
          question: trimmedQuestion,
          retrieval_mode: retrievalMode,
          conversation_id: conversationId,
          fast,
        }),
      });
      setAnswer(result);
      setTurns((previous) => [...previous, { id: nextTurnId(), role: "assistant", text: result.answer }]);
      // Pick up the auto-generated title from the first question.
      await loadConversations().catch(() => undefined);
    } catch (askError) {
      // Drop the optimistic user turn so a failed ask leaves no phantom message.
      setTurns((previous) =>
        previous.length > 0 && previous[previous.length - 1].role === "user"
          ? previous.slice(0, -1)
          : previous,
      );
      setError(messageFor(askError));
    } finally {
      setLoading(false);
    }
  }

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const current = question;
    setQuestion("");
    await askText(current);
  }

  async function compareRetrieval() {
    if (!canQuery) return;
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || !conversationId) return;
    setLoading(true);
    setError(null);
    setAnswer(null);
    try {
      const result = await request<Record<string, AnswerResponse>>("/v1/compare", {
        method: "POST",
        body: JSON.stringify({
          question: trimmedQuestion,
          retrieval_mode: retrievalMode,
          conversation_id: conversationId,
          fast,
        }),
      });
      setComparison(result);
    } catch (compareError) {
      setError(messageFor(compareError));
    } finally {
      setLoading(false);
    }
  }

  if (!canQuery) {
    return (
      <section className="page-section" aria-labelledby="chat-title">
        <div className="page-heading">
          <div>
            <p className="eyebrow">Knowledge assistant</p>
            <h1 id="chat-title">Chat access unavailable</h1>
          </div>
        </div>
        <p className="notice notice-warning">
          Your workspace role does not include permission to query documents or conversation history.
        </p>
      </section>
    );
  }

  return (
    <motion.section
      className="page-section"
      aria-labelledby="chat-title"
      initial="hidden"
      animate="show"
      variants={{ show: { transition: { staggerChildren: 0.08 } } }}
    >
      <motion.div className="page-heading" variants={fadeUp}>
        <div>
          <p className="eyebrow">Knowledge assistant</p>
          <h1 id="chat-title">
            Ask your <span className="grad-text-rainbow">documents</span>
          </h1>
          <p className="muted-copy">
            Answers use only the documents your workspace allows you to access.
          </p>
        </div>
        <button type="button" className="button button-secondary" onClick={() => void createConversation()}>
          New conversation
        </button>
      </motion.div>

      <motion.div className="chat-panel glass" variants={fadeUp}>
        <div className="chat-toolbar">
          <label>
            Conversation
            <select
              aria-label="Conversation"
              value={conversationId}
              onChange={(event) => {
                setConversationId(event.target.value);
                setAnswer(null);
                setComparison(null);
                setTurns([]);
              }}
            >
              {conversations.length === 0 && <option value="">No conversations yet</option>}
              {conversations.map((conversation) => (
                <option key={conversation.conversation_id} value={conversation.conversation_id}>
                  {conversation.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            Retrieval mode
            <select
              value={retrievalMode}
              onChange={(event) =>
                setRetrievalMode(event.target.value as "hybrid" | "dense" | "sparse")
              }
            >
              <option value="hybrid">Hybrid search</option>
              <option value="dense">Dense search</option>
              <option value="sparse">Keyword search</option>
            </select>
          </label>
        </div>

        {error && <p className="notice notice-error" role="alert">{error}</p>}

        {turns.length > 0 && (
          <div className="turn-list" role="log" aria-label="Conversation history">
            {turns.map((turn) => (
              <motion.div
                key={turn.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25 }}
                className={`turn turn-${turn.role}`}
              >
                {turn.role === "user" ? (
                  <div className="answer-bubble-user turn-bubble">{turn.text}</div>
                ) : (
                  <div className="answer-bubble-assistant turn-bubble">
                    <div className="chat-md">
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm, remarkMath]}
                        rehypePlugins={[rehypeKatex]}
                      >
                        {turn.text}
                      </ReactMarkdown>
                    </div>
                  </div>
                )}
              </motion.div>
            ))}
          </div>
        )}

        {!answer && !comparison && !loading && turns.length === 0 && (
          <fieldset className="chip-row">
            <legend className="visually-hidden">Suggested questions</legend>
            {SUGGESTED.map((s) => (
              <button
                key={s.q}
                type="button"
                className="chip"
                disabled={!conversationId}
                onClick={() => void askText(s.q)}
              >
                <span aria-hidden="true">{s.icon}</span> {s.q}
              </button>
            ))}
          </fieldset>
        )}

        <form className="question-form" onSubmit={(event) => void submitQuestion(event)}>
          <label htmlFor="question">Question</label>
          <textarea
            id="question"
            aria-label="Ask your documents"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            maxLength={4000}
            rows={3}
            placeholder="Ask a question about your workspace documents"
          />
          <div className="form-actions">
            <button
              className="button button-primary"
              type="submit"
              disabled={loading || !conversationId || !question.trim()}
            >
              {loading ? "Searching…" : "Send question"}
            </button>
            <label
              className="fast-toggle-inline"
              title="Skip citation verification and completeness judging for a faster answer. Sources are still shown, but not independently checked."
            >
              <input
                type="checkbox"
                checked={fast}
                onChange={(event) => setFast(event.target.checked)}
              />
              <span aria-hidden="true">⚡</span> Fast
            </label>
            <button
              className="button button-secondary"
              type="button"
              disabled={loading || !conversationId || !question.trim()}
              onClick={() => void compareRetrieval()}
              title="Run hybrid and dense-only side by side"
            >
              Compare retrieval
            </button>
          </div>
          <p className="muted-copy">
            Tip: ask “list all people mentioned” and the full table builds automatically —
            no button needed. See <strong>Help</strong> for when full-list vs normal answer runs.
          </p>
        </form>

        {loading && (
          <output className="typing-row" aria-label="Searching">
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="typing-dot" />
            <span className="muted-copy">Searching authorized workspace documents…</span>
          </output>
        )}
        {!answer && !comparison && !loading && conversations.length === 0 && (
          <div className="empty-state">
            <h2>Start a conversation</h2>
            <p>Create a conversation to ask questions and keep its history in this workspace.</p>
          </div>
        )}
        {answer && showEvidence(answer) && (
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
            <AnswerPanel answer={answer} />
          </motion.div>
        )}
        {comparison && (
          <section className="comparison-grid" aria-label="Retrieval comparison">
            {(["hybrid", "dense"] as const).map((mode) => (
              <motion.div
                className="answer-card"
                key={mode}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3 }}
              >
                <h2>{mode === "hybrid" ? "Hybrid search" : "Dense search"}</h2>
                <div className="chat-md">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm, remarkMath]}
                    rehypePlugins={[rehypeKatex]}
                  >
                    {comparison[mode]?.answer ?? "No result returned."}
                  </ReactMarkdown>
                </div>
                <p className="muted-copy">
                  Confidence: {Math.round((comparison[mode]?.confidence ?? 0) * 100)}%
                </p>
                {comparison[mode]?.retrieved_chunks.map((item) => (
                  <details key={item.chunk.chunk_id}>
                    <summary>
                      {item.chunk.source} · rank {item.rank}
                    </summary>
                    <p>{item.chunk.text}</p>
                  </details>
                ))}
              </motion.div>
            ))}
          </section>
        )}
      </motion.div>
    </motion.section>
  );
}

function showEvidence(answer: AnswerResponse): boolean {
  return (
    answer.citations.length > 0 ||
    answer.retrieved_chunks.length > 0 ||
    answer.insufficient_context
  );
}

function AnswerPanel({ answer }: { answer: AnswerResponse }) {
  const sources: { number: number; source: string; count: number }[] = [];
  for (const check of answer.citations) {
    if (check.citation_number == null || !check.source) continue;
    const existing = sources.find((item) => item.number === check.citation_number);
    if (existing) {
      existing.count += 1;
    } else {
      sources.push({ number: check.citation_number, source: check.source, count: 1 });
    }
  }
  const verified = answer.citations.filter((check) => check.verified).length;

  return (
    <article className="answer-card answer-bubble-assistant" aria-label="Answer">
      <div className="answer-heading">
        <h2>Answer</h2>
        <span className="confidence-chip">{Math.round(answer.confidence * 100)}% confidence</span>
      </div>
      {answer.insufficient_context && (
        <p className="notice notice-warning">
          The available evidence may not fully answer this question.
        </p>
      )}
      {answer.verified === false && (
        <p className="notice notice-fast" role="note">
          ⚡ Fast answer — sources shown below, but claims were not independently verified. Uncheck Fast for a checked answer.
        </p>
      )}
      {sources.length > 0 && (
        <section aria-label="Sources">
          <h3>Sources</h3>
          <ul className="source-list">
            {sources.map((item) => (
              <li key={item.number}>
                <span className="source-num">[{item.number}]</span>
                <span>
                  {item.source} · {item.count} passage{item.count === 1 ? "" : "s"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {answer.citations.length > 0 && (
        <details className="verify-details">
          <summary>
            How this was checked · {verified}/{answer.citations.length} verified
          </summary>
          <ul className="citation-list">
            {answer.citations.map((citation) => (
              <li
                key={stableKey(
                  `${citation.citation_number ?? "unreferenced"}|${citation.source ?? "unknown"}|${citation.verified}|${citation.claim}`,
                )}
              >
                <span>{citation.verified ? "Verified" : "Needs review"}</span>
                <span>{citation.claim}</span>
                {citation.source && <strong>{citation.source}</strong>}
              </li>
            ))}
          </ul>
        </details>
      )}
      <section aria-label="Retrieved evidence">
        <h3>Retrieved evidence</h3>
        {answer.retrieved_chunks.length === 0 ? (
          <p className="muted-copy">No supporting passages were returned.</p>
        ) : (
          answer.retrieved_chunks.map((item) => (
            <details key={item.chunk.chunk_id}>
              <summary>
                {item.chunk.source} · result {item.rank}
              </summary>
              <p>{item.chunk.text}</p>
              <p className="muted-copy">
                Hybrid score: {item.rrf_score.toFixed(3)}
                {item.chunk.page_number ? ` · page ${item.chunk.page_number}` : ""}
              </p>
            </details>
          ))
        )}
      </section>
    </article>
  );
}
