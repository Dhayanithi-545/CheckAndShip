// List of the user's past reports.
import { useEffect, useState } from "react";
import { api } from "../api.js";
import { Alert, Icon, PageHeader } from "../components/ui.jsx";

const LEVELS = ["critical", "high", "medium", "low"];

export default function Reports() {
  const [reports, setReports] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/reports").then(setReports).catch((err) => setError(err.message));
  }, []);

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
          <p className="muted">Run your first check. It takes under two minutes.</p>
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
                  <span key={l} className={`badge sev-${l}`}>{r.counts[l]} {l}</span>
                ))}
                {!LEVELS.some((l) => r.counts?.[l]) && <span className="badge status-fixed">No issues</span>}
              </div>
              <time className="muted small">{new Date(r.created).toLocaleString()}</time>
            </div>
          </a>
        ))}
      </div>
    </div>
  );
}
