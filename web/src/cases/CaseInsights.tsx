import { useEffect, useRef, useState, type ReactNode } from "react";
import type { CaseDetailResponse, CaseListResponse } from "../contracts";
import type { Passage, Search } from "../investigation/contracts";
import {
  amountOf, explanationQuery, flaggingReasons, highlightSegments, keyStatements,
  queryTerms, sharedAccounts, transactionIdOf,
} from "./caseInsight";

export interface InsightKnowledgeClient {
  documents(signal?: AbortSignal): Promise<{ corpus_version: string }>;
  search(query: string, corpus: string, retrieval?: string, signal?: AbortSignal): Promise<Search>;
}
export interface InsightCaseClient {
  getCase(caseId: string, options: { signal: AbortSignal; snapshot?: string }): Promise<CaseDetailResponse>;
}

function Marked({ text, terms }: { text: string; terms: string[] }): ReactNode {
  return <>{highlightSegments(text, terms).map((segment, index) =>
    segment.hit ? <mark key={index}>{segment.text}</mark> : <span key={index}>{segment.text}</span>)}</>;
}

/** Model-generated findings: score, scope and the model/rule explanation, with provenance labels. */
export function ModelFindings({ detail }: { detail: CaseDetailResponse }) {
  const { reasons, unavailable } = flaggingReasons(detail);
  const risk = detail.risk_assessment;
  const source = "score_source" in risk ? risk.score_source : risk.source;
  return <section className="detail-section finding-block finding-model" aria-labelledby="model-findings-title">
    <h3 id="model-findings-title">Model findings <span className="finding-badge finding-badge-model">MODEL-GENERATED</span></h3>
    <p className="muted">Produced by the {source} scorer for this transaction. A score is not a probability of fraud or proof of wrongdoing; a human analyst decides.</p>
    <dl className="fields">
      <div><dt>Case scope</dt><dd>Individual transaction {transactionIdOf(detail)} · {amountOf(detail)}</dd></div>
      <div><dt>Risk score</dt><dd>{risk.score} / 1 · {source}</dd></div>
    </dl>
    <h4>Flagging reasons</h4>
    {unavailable && <p className="explanation">No model explanation is available for this alert ({unavailable}). No reasons are inferred.</p>}
    {!unavailable && reasons.length === 0 && <p className="explanation">The scorer recorded no contributing features.</p>}
    {reasons.length > 0 && <ul className="explanation-items">{reasons.map(reason => <li key={`${reason.label}-${reason.value}`}>
      <strong>{reason.label}</strong>: {reason.value}{reason.direction ? ` — ${reason.direction} the score` : ""}{reason.note ? ` (${reason.note})` : ""}
    </li>)}</ul>}
  </section>;
}

/** Other listed alerts sharing an account with this case, fetched only on request and bounded. */
export function RelatedAlerts({ detail, listing, client }: {
  detail: CaseDetailResponse; listing: CaseListResponse | undefined; client: InsightCaseClient;
}) {
  const [state, setState] = useState<{ kind: "idle" } | { kind: "loading" } | { kind: "error" }
    | { kind: "done"; checked: number; total: number; related: { id: string; transaction: string; amount: string; via: string[] }[] }>({ kind: "idle" });
  const started = useRef(false);
  const controller = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => controller.current?.abort(), []);
  const LIMIT = 25;

  async function load() {
    if (started.current) return;
    started.current = true;
    const others = (listing?.items ?? []).filter(item => item.case_id !== detail.case_id);
    const snapshot = listing && "contract_version" in listing ? listing.snapshot_ref : undefined;
    const abort = new AbortController();
    controller.current = abort;
    setState({ kind: "loading" });
    const related: { id: string; transaction: string; amount: string; via: string[] }[] = [];
    let checked = 0;
    try {
      for (const item of others.slice(0, LIMIT)) {
        const other = await client.getCase(item.case_id, snapshot === undefined ? { signal: abort.signal } : { signal: abort.signal, snapshot });
        if (abort.signal.aborted) return;
        checked += 1;
        const via = sharedAccounts(detail, other);
        if (via.length) related.push({ id: other.case_id, transaction: transactionIdOf(other), amount: amountOf(other), via });
      }
      setState({ kind: "done", checked, total: others.length, related });
    } catch {
      if (!abort.signal.aborted) setState({ kind: "error" });
    }
  }

  return <details className="detail-section case-disclosure" onToggle={event => { if (event.currentTarget.open) void load(); }}>
    <summary>Related alerts <span className="muted">(shared accounts)</span></summary>
    {state.kind === "idle" && <p className="muted">Open to check the other listed alerts for a shared sender or receiver account.</p>}
    {state.kind === "loading" && <p role="status">Checking other listed alerts…</p>}
    {state.kind === "error" && <p role="alert">Related alerts could not be loaded. Close and reopen to retry after refreshing the list.</p>}
    {state.kind === "done" && <>
      <p role="status">{state.related.length
        ? `Case group: this transaction plus ${state.related.length} related alert${state.related.length === 1 ? "" : "s"}.`
        : "No other listed alert shares an account with this transaction; the case remains a single transaction."}</p>
      {state.related.length > 0 && <ul className="explanation-items">{state.related.map(item => <li key={item.id}>
        <strong>{item.id}</strong> · {item.transaction} · {item.amount} — {item.via.join("; ")}</li>)}</ul>}
      <p className="muted">Scope: {state.checked} of {state.total} other listed alerts{state.total > state.checked ? ` (first ${state.checked} only)` : ""}. This is not a full account history.</p>
    </>}
  </details>;
}

function Source({ passage }: { passage: Passage }) {
  const doc = passage.document;
  const link = /^https:\/\//.test(doc.source_uri);
  return <p className="rag-source">
    <strong>Source:</strong> {doc.title} · {doc.version} · {doc.origin_kind} · {doc.jurisdiction}<br />
    Section “{passage.section}” · reviewed by {doc.reviewed_by} · passage {passage.passage_id.slice(0, 12)}…{" "}
    {link ? <a href={doc.source_uri} target="_blank" rel="noopener noreferrer">Open original source</a>
      : <span className="muted">Local reviewed source ({doc.source_uri})</span>}
  </p>;
}

/** Expandable RAG explanation: reviewed-corpus passages retrieved for this case, kept apart from model output. */
export function RagExplanation({ detail, knowledge }: { detail: CaseDetailResponse; knowledge: InsightKnowledgeClient }) {
  const [state, setState] = useState<{ kind: "idle" } | { kind: "loading" } | { kind: "unavailable" }
    | { kind: "ready"; result: Search; query: string }>({ kind: "idle" });
  const started = useRef(false);
  const controller = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => controller.current?.abort(), []);

  async function load() {
    if (started.current) return;
    started.current = true;
    const abort = new AbortController();
    controller.current = abort;
    setState({ kind: "loading" });
    const query = explanationQuery(detail);
    try {
      const { corpus_version } = await knowledge.documents(abort.signal);
      const result = await knowledge.search(query, corpus_version, undefined, abort.signal);
      if (!abort.signal.aborted) setState({ kind: "ready", result, query });
    } catch {
      if (!abort.signal.aborted) setState({ kind: "unavailable" });
    }
  }

  const terms = state.kind === "ready" ? queryTerms(state.query) : [];
  return <details className="detail-section finding-block finding-rag case-disclosure" onToggle={event => { if (event.currentTarget.open) void load(); }}>
    <summary>RAG Explanation <span className="finding-badge finding-badge-rag">RAG-SUPPORTED</span></summary>
    <p className="muted">Reviewed reference passages retrieved by keyword for this case’s own fields. They explain what the flagged features mean in general; they are not model output and do not establish facts about this transaction.</p>
    {state.kind === "idle" && <p className="muted">Opening this section runs a read-only search of the reviewed corpus. No AI provider is called.</p>}
    {state.kind === "loading" && <p role="status">Searching reviewed sources…</p>}
    {state.kind === "unavailable" && <p role="alert">The reviewed knowledge source is not available, so no RAG explanation can be shown. The model findings above are unaffected.</p>}
    {state.kind === "ready" && <>
      <p className="muted">Search terms from this case: <code>{state.query}</code></p>
      {state.result.status === "no_match" && <p role="status">No reviewed passage matched these terms well enough. No explanation is shown rather than guessing.</p>}
      {state.result.hits.map(hit => {
        const statements = keyStatements(hit.passage.text, terms);
        return <article className="rag-hit" key={hit.passage.passage_id}>
          <h4>{hit.rank}. {hit.passage.document.title} — {hit.passage.section}</h4>
          {statements.length > 0 && <>
            <p className="muted">Key statements (keyword matches highlighted):</p>
            {statements.map(statement => <blockquote key={statement}><Marked text={statement} terms={terms} /></blockquote>)}
          </>}
          <details><summary>Full passage</summary><p className="explanation"><Marked text={hit.passage.text} terms={terms} /></p></details>
          <Source passage={hit.passage} />
        </article>;
      })}
      <p className="muted">Retrieval is keyword-based over a small reviewed corpus; relevance is not validated and ranks are not probabilities. A longer AI investigation report is a separate, explicit action below.</p>
    </>}
  </details>;
}
