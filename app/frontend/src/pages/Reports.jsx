// Past reports, or (with `runs`) recent agent runs with their status. Only the owner sees these.
import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { Alert, Icon, PageHeader } from "../components/ui.jsx";

const LEVELS = ["critical", "high", "medium", "low"];
const RUN_STATUS = { queued: "Waiting", running: "Running", done: "Finished", failed: "Stopped" };

function Runs() {
  const [runs, setRuns] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api("/scans").then(setRuns).catch((err) => setError(err.message));
  }, []);
  return (
    <div className="page">
      <PageHeader title="Agent runs" subtitle="Every check the agents ran for you. Open one to replay what each agent saw and did.">
        <a className="btn btn-primary" href="#/app/new"><Icon name="plus" /><span>New check</span></a>
      </PageHeader>
      <Alert>{error}</Alert>
      {runs === null && !error && <div className="card skeleton" />}
      {runs?.length === 0 && <div className="card empty"><p className="muted">No runs yet.</p></div>}
      {runs?.length > 0 && (
        <div className="card run-list">
          {runs.map((r) => (
            <a className="run-item" key={r.id} href={`#/app/scans/${r.id}`}>
              <span className={`dot dot-${r.status === "done" ? "done" : r.status === "failed" ? "failed" : "running"}`} />
              <strong>{r.source}</strong>
              <span className="muted">{RUN_STATUS[r.status]}{r.status === "failed" && r.error ? `: ${r.error.slice(0, 80)}` : ""}</span>
              <time>{new Date(r.created).toLocaleString()}</time>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Reports({ runs }) {
  const [reports, setReports] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!runs) api("/reports").then(setReports).catch((err) => setError(err.message));
  }, [runs]);

  if (runs) return <Runs />;

  return (
    <div className="page">
      <PageHeader title="Reports" subtitle="Every check you have run. Only you can see these.">
        <a className="btn btn-primary" href="#/app/new"><Icon name="plus" /><span>New check</span></a>
      </PageHeader>
      <Alert>{error}</Alert>
      {reports === null && !error && <div className="card skeleton" />}
      {reports?.length === 0 && (
        <div className="card empty">
          <span className="empty-icon"><Icon name="file" size={26} /></span>
          <h2>No reports yet</h2>
          <p className="muted">Run your first check. It takes a few minutes.</p>
          <a className="btn btn-primary" href="#/app/new"><span>Start a check</span></a>
        </div>
      )}
      <div className="report-list">
        {reports?.map((r) => (
          <a className="card report-item" key={r.id} href={`#/app/reports/${r.id}`}>
            <div className="report-item-main">
              <h3>{r.name}</h3>
              <p className="muted">{r.headline}</p>
            </div>
            <div className="report-item-side">
              <div className="count-row">
                {LEVELS.filter((l) => r.counts?.[l]).map((l) => (
                  <span key={l} className={`sev sev-${l}`}>{r.counts[l]} {l}</span>
                ))}
                {!LEVELS.some((l) => r.counts?.[l]) && <span className="status status-fixed">No issues</span>}
              </div>
              <time className="muted small">{new Date(r.created).toLocaleString()}</time>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
