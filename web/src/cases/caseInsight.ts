import type { CaseDetailResponse } from "../contracts";

// Pure helpers for the Cases page. Everything here is derived from fields the
// API actually returned; nothing is inferred beyond those fields.

export type DatasetDetail = Extract<CaseDetailResponse, { contract_version: 2 }>;
export type FixtureCaseDetail = Exclude<CaseDetailResponse, { contract_version: 2 }>;

export const isDatasetDetail = (detail: CaseDetailResponse): detail is DatasetDetail => "contract_version" in detail;

export interface FlaggingReason { label: string; value: string; direction: "increases" | "decreases" | "neutral" | null; note: string | null }

/** Reasons come straight from the model/rule explanation; none are invented. */
export function flaggingReasons(detail: CaseDetailResponse): { reasons: FlaggingReason[]; unavailable: string | null } {
  if (!isDatasetDetail(detail)) {
    return { reasons: [{ label: "Score explanation", value: detail.risk_assessment.explanation, direction: null, note: null }], unavailable: null };
  }
  const explanation = detail.risk_assessment.explanation;
  if (explanation.status === "unavailable") return { reasons: [], unavailable: explanation.reason_code };
  const ranked = [...explanation.items].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution));
  return {
    reasons: ranked.slice(0, 5).map(item => ({
      label: item.feature_key.replaceAll("_", " "),
      value: `${item.observed_value}${item.unit ? ` ${item.unit}` : ""}`,
      direction: item.direction,
      note: item.rule_condition,
    })),
    unavailable: null,
  };
}

export interface AccountRef { role: "sender" | "receiver"; key: string }

export function accountsOf(detail: CaseDetailResponse): AccountRef[] {
  if (!isDatasetDetail(detail)) {
    return [{ role: "sender", key: detail.transaction.sender_account }, { role: "receiver", key: detail.transaction.receiver_account }];
  }
  const { sender, receiver } = detail.transaction;
  return [{ role: "sender", key: `${sender.bank}:${sender.account}` }, { role: "receiver", key: `${receiver.bank}:${receiver.account}` }];
}

/** Describe which accounts two cases share; empty when they share none. */
export function sharedAccounts(base: CaseDetailResponse, other: CaseDetailResponse): string[] {
  const a = accountsOf(base), b = accountsOf(other);
  const result: string[] = [];
  for (const left of a) for (const right of b) {
    if (left.key === right.key) result.push(`${left.role === right.role ? "same" : "reversed"} ${left.role}${left.role === right.role ? "" : `/${right.role}`} account ${left.key}`);
  }
  return result;
}

export function amountOf(detail: CaseDetailResponse): string {
  return isDatasetDetail(detail) ? `${detail.transaction.paid.amount} ${detail.transaction.paid.currency}`
    : `${detail.transaction.amount} ${detail.transaction.currency}`;
}

export function transactionIdOf(detail: CaseDetailResponse): string { return detail.transaction.transaction_id; }

const STOP = new Set(["the", "and", "for", "with", "not", "from", "this", "that", "are", "was", "has", "have", "its"]);

/** Search text derived only from this case's own recorded fields. */
export function explanationQuery(detail: CaseDetailResponse): string {
  const words: string[] = ["score", "explanation"];
  if (!isDatasetDetail(detail)) {
    words.push("synthetic", "simulated", "fixture");
  } else {
    const risk = detail.risk_assessment;
    words.push(...risk.score_kind.split("_"));
    if (risk.explanation.status === "unavailable") words.push("unavailable", "missing");
    else words.push(...[...risk.explanation.items].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
      .slice(0, 3).flatMap(item => item.feature_key.split("_")));
    if (risk.history_coverage.state !== "full") words.push("history", "missing");
    if (detail.transaction.payment_format) words.push(...detail.transaction.payment_format.split(/[^A-Za-z0-9]+/));
  }
  const unique: string[] = [];
  for (const word of words.map(w => w.toLowerCase()).filter(Boolean)) if (!unique.includes(word)) unique.push(word);
  return unique.join(" ").slice(0, 200).trim();
}

export function queryTerms(query: string): string[] {
  return [...new Set(query.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(term => term.length >= 3 && !STOP.has(term)))];
}

function termPattern(terms: string[]): RegExp | null {
  if (!terms.length) return null;
  const escaped = terms.map(term => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).sort((a, b) => b.length - a.length);
  return new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join("|")})(?![\\p{L}\\p{N}])`, "giu");
}

export type Segment = { text: string; hit: boolean };

/** Split text into plain and keyword-matched segments for <mark> rendering. */
export function highlightSegments(text: string, terms: string[]): Segment[] {
  const pattern = termPattern(terms);
  if (!pattern) return [{ text, hit: false }];
  const segments: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > last) segments.push({ text: text.slice(last, start), hit: false });
    segments.push({ text: match[0], hit: true });
    last = start + match[0].length;
  }
  if (last < text.length) segments.push({ text: text.slice(last), hit: false });
  return segments.length ? segments : [{ text, hit: false }];
}

/** Up to `limit` sentences with the most distinct matched terms (exact passage text). */
export function keyStatements(text: string, terms: string[], limit = 2): string[] {
  const sentences = text.split(/(?<=[.!?])\s+|\n+/).map(s => s.trim()).filter(Boolean);
  const scored = sentences.map((sentence, index) => {
    const matched = new Set(highlightSegments(sentence, terms).filter(s => s.hit).map(s => s.text.toLowerCase()));
    return { sentence, index, count: matched.size };
  }).filter(item => item.count > 0);
  return scored.sort((a, b) => b.count - a.count || a.index - b.index).slice(0, limit).map(item => item.sentence);
}
