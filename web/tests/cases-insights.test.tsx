import { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, expect, it, vi } from "vitest";
import { explanationQuery, highlightSegments, keyStatements, queryTerms, sharedAccounts } from "../src/cases/caseInsight";
import { CasesPage } from "../src/pages/Cases";
import type { Search } from "../src/investigation/contracts";
import { DETAIL_V2, LIST_V2 } from "./dataset-fixture";

const sha = (c: string) => c.repeat(64);
const document_ = {
  doc_id: "sim-missing", title: "Simulated missing and conflicting facts", origin_kind: "simulated",
  source_uri: "local:fraudlens/sim-missing", published_at: null, unknown_date_reason: "Authored simulation.",
  retrieved_at: "2026-11-15T10:00:00Z", jurisdiction: "Simulation", version: "1", reviewed_by: "Reviewer",
  reviewed_at: "2026-11-15T11:00:00Z", reuse_terms: "Authored.", content_sha256: sha("a"),
  included_sections: ["Missing facts"], applicability_notes: "Simulated procedure.",
};
const official = { ...document_, doc_id: "us-records", title: "US supporting records", origin_kind: "official",
  source_uri: "https://www.fincen.gov/example" };
const passage = (id: string, doc: typeof document_, text: string) => ({
  passage_id: sha(id), corpus_version: `corpus_${sha("c")}`, document: doc, section: "Missing facts",
  ordinal: 0, text, content_sha256: sha("e"),
});
const search = (hits: ReturnType<typeof passage>[]) => ({
  contract_version: 1 as const, corpus_version: `corpus_${sha("c")}`, retrieval_version: sha("d"), query: "q",
  status: hits.length ? "matched" as const : "no_match" as const,
  hits: hits.map((passage, index) => ({ rank: index + 1, score: 1, passage })),
}) as unknown as Search;

const fixtureList = { items: [
  { case_id: "CASE-001", transaction_id: "TX-001", score: 0.75, score_source: "fixture" as const },
  { case_id: "CASE-002", transaction_id: "TX-002", score: 0.4, score_source: "fixture" as const },
  { case_id: "CASE-003", transaction_id: "TX-003", score: 0.2, score_source: "fixture" as const },
] };
const detailFor = (id: string, sender: string, receiver: string) => ({
  case_id: id,
  transaction: { transaction_id: id.replace("CASE", "TX"), occurred_at: "2026-01-01T10:00:00Z", sender_account: sender,
    receiver_account: receiver, amount: "1250.00", currency: "EUR" },
  risk_assessment: { transaction_id: id.replace("CASE", "TX"), score: 0.75, source: "fixture" as const,
    scorer_version: "fixture-v1", scored_at: "2026-01-01T10:00:00Z", explanation: "Illustrative synthetic score; no ML inference performed." },
});
const details: Record<string, ReturnType<typeof detailFor>> = {
  "CASE-001": detailFor("CASE-001", "DEMO-A:001", "DEMO-B:002"),
  "CASE-002": detailFor("CASE-002", "DEMO-C:003", "DEMO-A:001"),
  "CASE-003": detailFor("CASE-003", "DEMO-D:004", "DEMO-E:005"),
};

let container: HTMLDivElement; let root: Root;
async function render(node: ReactNode) {
  container = document.createElement("div"); document.body.append(container); root = createRoot(container);
  await act(async () => { root.render(node); });
}
async function openFirstCase() {
  await act(async () => { container.querySelector<HTMLButtonElement>(".case-choice")!.click(); });
}
async function toggle(label: string) {
  const summary = [...container.querySelectorAll("summary")].find(s => s.textContent?.includes(label))!;
  const details = summary.parentElement as HTMLDetailsElement;
  await act(async () => { details.open = true; details.dispatchEvent(new Event("toggle")); });
}
const client = { getCases: async () => fixtureList, getCase: async (id: string) => details[id] };

afterEach(async () => { await act(async () => { root.unmount(); }); container.remove(); });

it("labels model findings separately and shows flagging reasons and scope", async () => {
  await render(<CasesPage client={client} dataset={false} knowledge={{ documents: vi.fn(), search: vi.fn() }} />);
  await openFirstCase();
  const model = container.querySelector(".finding-model")!;
  expect(model.textContent).toContain("MODEL-GENERATED");
  expect(model.textContent).toContain("Individual transaction TX-001");
  expect(model.textContent).toContain("Illustrative synthetic score");
  expect(model.textContent).not.toContain("RAG-SUPPORTED");
  expect(container.querySelector(".finding-rag")!.textContent).toContain("RAG-SUPPORTED");
});

it("does not search the knowledge base until RAG Explanation is opened, then shows highlighted sourced evidence", async () => {
  const documents = vi.fn(async () => ({ corpus_version: `corpus_${sha("c")}` }));
  const lookup = vi.fn(async () => search([
    passage("1", document_, "Unknown facts must stay unknown. Do not invent a missing synthetic score explanation."),
    passage("2", official, "Retain supporting records for the stated period."),
  ]));
  await render(<CasesPage client={client} dataset={false} knowledge={{ documents, search: lookup }} />);
  await openFirstCase();
  expect(documents).not.toHaveBeenCalled();
  await toggle("RAG Explanation");
  expect(documents).toHaveBeenCalledTimes(1);
  expect(lookup).toHaveBeenCalledTimes(1);
  const rag = container.querySelector(".finding-rag")!;
  expect(rag.textContent).toContain("not model output");
  expect(rag.textContent).toContain("Simulated missing and conflicting facts");
  expect(rag.querySelectorAll("mark").length).toBeGreaterThan(0);
  const links = [...rag.querySelectorAll("a")];
  expect(links.map(a => a.getAttribute("href"))).toEqual(["https://www.fincen.gov/example"]);
  expect(links[0].getAttribute("rel")).toContain("noopener");
  expect(rag.textContent).toContain("Local reviewed source (local:fraudlens/sim-missing)");
  const used = (lookup.mock.calls[0] as unknown[])[0] as string;
  expect(used).toContain("synthetic");
});

it("says so when nothing matches or the source is unavailable instead of inventing an explanation", async () => {
  const documents = async () => ({ corpus_version: `corpus_${sha("c")}` });
  await render(<CasesPage client={client} dataset={false} knowledge={{ documents, search: async () => search([]) }} />);
  await openFirstCase(); await toggle("RAG Explanation");
  expect(container.querySelector(".finding-rag")!.textContent).toContain("No reviewed passage matched");
  expect(container.querySelector(".finding-rag blockquote")).toBeNull();
  await act(async () => { root.unmount(); }); container.remove();
  await render(<CasesPage client={client} dataset={false} knowledge={{ documents: async () => { throw new Error("503"); }, search: vi.fn() }} />);
  await openFirstCase(); await toggle("RAG Explanation");
  expect(container.querySelector(".finding-rag [role=alert]")!.textContent).toContain("not available");
  expect(container.querySelector(".finding-model")).not.toBeNull();
});

it("finds related alerts only on request and groups them by shared account", async () => {
  const getCase = vi.fn(async (id: string) => details[id]);
  await render(<CasesPage client={{ getCases: async () => fixtureList, getCase }} dataset={false} knowledge={{ documents: vi.fn(), search: vi.fn() }} />);
  await openFirstCase();
  expect(getCase).toHaveBeenCalledTimes(1);
  await toggle("Related alerts");
  await act(async () => { await Promise.resolve(); });
  expect(getCase.mock.calls.map(call => call[0])).toEqual(["CASE-001", "CASE-002", "CASE-003"]);
  const text = container.querySelector(".case-disclosure")!.textContent!;
  expect(text).toContain("Case group: this transaction plus 1 related alert");
  expect(text).toContain("CASE-002");
  expect(text).toContain("reversed sender/receiver account DEMO-A:001");
  expect(text).not.toContain("CASE-003 ·");
  expect(text).toContain("not a full account history");
});

it("uses dataset explanation items as flagging reasons and a query built only from case fields", async () => {
  const detail = structuredClone(DETAIL_V2) as unknown as { risk_assessment: { explanation: unknown } };
  detail.risk_assessment.explanation = { status: "available", method: "rules", explained_scale: "risk_score",
    feature_snapshot_digest: "b".repeat(64), partial: false, base_value: 0.1, remainder: 0,
    items: [{ feature_key: "sender_out_count_24h", observed_value: "9", unit: "transactions", direction: "increases", contribution: 0.4, rule_condition: ">= 5" },
      { feature_key: "amount_ratio", observed_value: "3.2", unit: "ratio", direction: "decreases", contribution: -0.05, rule_condition: null }] };
  await render(<CasesPage client={{ getCases: async () => LIST_V2 as never, getCase: async () => detail as never }} dataset
    knowledge={{ documents: vi.fn(), search: vi.fn() }} />);
  await openFirstCase();
  const text = container.querySelector(".finding-model")!.textContent!;
  expect(text).toContain("sender out count 24h");
  expect(text).toContain("9 transactions — increases the score (>= 5)");
  expect(text.indexOf("sender out count")).toBeLessThan(text.indexOf("amount ratio"));
  const query = explanationQuery(detail as never);
  expect(query).toContain("sender"); expect(query).toContain("ach");
  expect(query).not.toContain("fraud");
});

it("reports unavailable model explanations without inventing reasons", async () => {
  const detail = structuredClone(DETAIL_V2) as unknown as { risk_assessment: { explanation: unknown } };
  detail.risk_assessment.explanation = { status: "unavailable", reason_code: "missing_artifact", feature_snapshot_digest: "b".repeat(64) };
  await render(<CasesPage client={{ getCases: async () => LIST_V2 as never, getCase: async () => detail as never }} dataset
    knowledge={{ documents: vi.fn(), search: vi.fn() }} />);
  await openFirstCase();
  expect(container.querySelector(".finding-model")!.textContent).toContain("No model explanation is available");
  expect(container.querySelector(".finding-model li")).toBeNull();
});

it("highlights whole-word matches only and selects the most relevant exact sentences", () => {
  const terms = queryTerms("score explanation missing");
  expect(highlightSegments("Missing scores and the explanation", terms).filter(s => s.hit).map(s => s.text)).toEqual(["Missing", "explanation"]);
  expect(highlightSegments("<img onerror=x>", terms)).toEqual([{ text: "<img onerror=x>", hit: false }]);
  const text = "Intro sentence here. The explanation is missing for this score. Another note.";
  expect(keyStatements(text, terms)).toEqual(["The explanation is missing for this score."]);
  expect(sharedAccounts(details["CASE-001"], details["CASE-003"])).toEqual([]);
});
