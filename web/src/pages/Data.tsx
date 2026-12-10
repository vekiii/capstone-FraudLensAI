import { SectionTitle, Eyebrow, SplitRule, NotMeasured } from "../components/Atoms";
import { useShowcaseData } from "../site-data";
import { QualityPanel } from "../csv-pipeline/QualityPanel";
import { PredictionPanel } from "../csv-pipeline/PredictionPanel";
import { LineagePanel } from "../csv-pipeline/LineagePanel";
import { CalibrationPanel } from "../csv-pipeline/CalibrationPanel";
import { MonitoringPanel } from "../csv-pipeline/MonitoringPanel";
import { useState } from "react";

const datasetFacts = [
  ["Source", "Synthetic IBM-derived transaction data"],
  ["Use", "Educational investigation and triage prototype"],
  ["Calibration", "Synthetic data; no real-world calibration claim"],
  ["Labels", "Evaluation-only; excluded from feature and retrieval inputs"],
];

export function DataPage() {
  const data = useShowcaseData();
  const [dataset, setDataset] = useState<{ id: string; rejectedCount: number } | null>(null);
  const [predictionRunId, setPredictionRunId] = useState<string | null>(null);
  const [preparationRunId, setPreparationRunId] = useState<string | null>(null);
  return <>
    <section className="page-hero data-page-hero"><Eyebrow>DATA WORKSPACE / SYNTHETIC TRANSACTIONS</Eyebrow><h1>Understand the data before the score.</h1><p>Load a dataset, review row quality, explore prepared records over time and inspect the limits of the available model evidence.</p><nav className="data-workspace-nav" aria-label="Data workspace sections"><a href="#csv-quality-title">Dataset quality</a><a href="#csv-prediction-title">Time and preparation</a><a href="#csv-lineage-title">Lineage</a><a href="#csv-monitoring-title">Monitoring</a></nav></section>
    <QualityPanel onDatasetReady={(id, rejectedCount) => setDataset({ id, rejectedCount })} />
    <PredictionPanel datasetId={dataset?.id ?? null} qualityRejectedCount={dataset?.rejectedCount ?? 0} onPredictionRunIdChange={setPredictionRunId} onPreparationRunIdChange={setPreparationRunId} />
    <LineagePanel predictionRunId={predictionRunId} />
    <CalibrationPanel />
    <MonitoringPanel runId={preparationRunId} predictionRunId={predictionRunId} />
    <section className="section-block"><SectionTitle index="01">Dataset notes</SectionTitle><div className="facts-table">{datasetFacts.map(([k, v]) => <div className="fact-row" key={k}><span>{k}</span><p>{v}</p></div>)}</div><p className="caption">Dataset size, date range, licences and measured class balance will appear when generated evidence is available.</p></section>
    <section className="section-block dark-section"><Eyebrow>02 / EXPLORATORY ANALYSIS</Eyebrow><h2>Describe before you decide.</h2><div className="metric-grid compact">{["Class balance", "Amount distribution", "Hourly pattern", "Currency mix"].map((label) => <div className="metric" key={label}><span>{label}</span><strong><NotMeasured>{data?.eda.label ?? "Loading EDA source…"}</NotMeasured></strong><small>Source: {data?.eda.source_version ?? "—"}</small></div>)}</div><p className="disclaimer">Accuracy alone is not an appropriate summary for rare events.</p></section>
    <section className="section-block feature-history"><SectionTitle index="03">History-v1 features</SectionTitle><p className="lead-copy">Each snapshot uses only prior events in the half-open window [event time − 24 hours, event time). Equal-time peers do not enter the snapshot.</p><div className="feature-table"><div className="feature-header"><span>FIELD</span><span>DEFINITION</span></div>{(data?.features.features ?? []).map((feature, index) => <div className="feature-row" key={feature.name}><span>{String(index + 1).padStart(2, "0")} · {feature.name}</span><p>{feature.definition}</p></div>)}</div></section>
    <section className="section-block dark-section"><SectionTitle index="04">Evaluation status</SectionTitle><div className="evaluation-grid"><div><Eyebrow>PINNED MODEL</Eyebrow><p>Scikit-learn artifact; identity and digest must be verified before serving.</p></div><div><Eyebrow>MEASURED METRICS</Eyebrow><p><NotMeasured>{data?.metrics.label ?? "Loading metrics source…"}</NotMeasured></p></div><div><Eyebrow>GLOBAL EXPLANATION</Eyebrow><p><NotMeasured>{data?.explanationsGlobal.label ?? "Loading explanation source…"}</NotMeasured></p></div></div><SplitRule /><p className="disclaimer">The displayed status does not claim model performance. No evaluation result has been generated for this showcase.</p></section>
  </>;
}
