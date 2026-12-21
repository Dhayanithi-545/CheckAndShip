// One report: headline, counts, 3 actions, findings, the fix SQL, and downloads.
import { useEffect, useState } from "react";
import { api, apiUrl, go } from "../api.js";
import { Alert, CopyButton, Icon, PageHeader, Severity, Status } from "../components/ui.jsx";

const LEVELS = ["critical", "high", "medium", "low"];

export default function ReportView({ id }) {
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("all");

  useEffect(() => {
    api(`/reports/${id}`).then(setDoc).catch((err) => setError(err.message));
  }, [id]);

  const remove = async () => {
    if (!window.confirm("Delete this report? This cannot be undone.")) return;
    try {
      await api(`/reports/${id}`, { method: "DELETE" });
      go("/app/reports");
    } catch (err) {
      setError(err.message);
    }
  };

  if (error) return <div className="page"><Alert>{error}</Alert></div>;
  if (!doc) return <div className="page"><div className="card skeleton" /></div>;

  const r = doc.result;
  const findings = r.findings.filter((f) => filter === "all" || f.severity === filter);
  const file = (name) => apiUrl(`/reports/${id}/${name}`);

  return (
    <div className="page">
      <PageHeader title={doc.name}
        subtitle={`Checked ${new Date(doc.created).toLocaleString()} from ${r.intake.app_folder}. Platform: ${r.intake.platform}. Backend: ${r.intake.backend}.`}>
        <a className="btn btn-secondary btn-sm" href={file("report.html")} target="_blank" rel="noreferrer">
          <Icon name="file" size={16} /><span>Open report</span>
        </a>
        <a className="btn btn-ghost btn-sm" href={file("report.md")}><Icon name="download" size={16} /><span>Markdown</span></a>
        <a className="btn btn-ghost btn-sm" href={file("video-script.md")}><Icon name="download" size={16} /><span>Video script</span></a>
        <button className="btn btn-ghost btn-sm btn-danger-text" onClick={remove}>
          <Icon name="trash" size={16} /><span>Delete</span>
        </button>
      </PageHeader>

      <section className="card headline-card">
        <p className="headline">{doc.headline}</p>
        <div className="stat-row">
          {LEVELS.map((l) => (
            <button key={l} className={`stat stat-${l} ${filter === l ? "active" : ""}`}
              onClick={() => setFilter(filter === l ? "all" : l)}>
              <span className="stat-num">{doc.counts[l] || 0}</span>
              <span className="stat-label">{l}</span>
            </button>
          ))}
        </div>
        {r.ai_note && <p className="ai-note"><Icon name="sparkle" size={14} /> {r.ai_note}</p>}
      </section>

      {r.actions?.length > 0 && (
        <section className="card">
          <h2 className="card-title">Your next steps</h2>
          <ol className="actions">
            {r.actions.map((a) => <li key={a}>{a}</li>)}
          </ol>
        </section>
      )}

      <section>
        <div className="section-head">
          <h2>Findings {filter !== "all" && <span className="muted">· {filter}</span>}</h2>
          {filter !== "all" && <button className="btn btn-ghost btn-sm" onClick={() => setFilter("all")}>Show all</button>}
        </div>
        {findings.length === 0 && <div className="card empty"><p className="muted">No findings here.</p></div>}
        {findings.map((f) => (
          <article className={`card finding sev-border-${f.severity}`} key={f.id}>
            <div className="finding-head">
              <Severity level={f.severity} />
              {r.retested && <Status status={f.status} />}
              <span className="finding-check">{f.check}</span>
            </div>
            <h3>{f.title}</h3>
            <p>{f.plain || f.why}</p>
            <dl className="finding-meta">
              {f.proof && <><dt>Proof</dt><dd>{f.proof}</dd></>}
              <dt>Fix</dt><dd>{f.fix}</dd>
              {f.where && <><dt>Where</dt><dd><code>{f.where}</code></dd></>}
            </dl>
          </article>
        ))}
      </section>

      {r.fix_sql && (
        <section className="card">
          <div className="part-head">
            <h2 className="card-title">Database fix</h2>
            <div className="row-actions">
              <CopyButton text={r.fix_sql} />
              <a className="btn btn-ghost btn-sm" href={file("fix.sql")}><Icon name="download" size={15} /><span>fix.sql</span></a>
            </div>
          </div>
          <p className="muted">Run this in your Supabase SQL editor on <b>staging</b> first. It only narrows access; it never opens anything up.</p>
          <pre className="code">{r.fix_sql}</pre>
        </section>
      )}

      {r.live?.requests?.length > 0 && (
        <section className="card">
          <h2 className="card-title">Every request we sent ({r.live.requests.length})</h2>
          <div className="table-wrap">
            <table className="log">
              <thead><tr><th>As</th><th>Method</th><th>Path</th><th>Status</th><th>Rows</th></tr></thead>
              <tbody>
                {r.live.requests.map((q, i) => (
                  <tr key={i}><td>{q.who}</td><td>{q.method}</td><td><code>{q.path}</code></td><td>{q.status}</td><td>{q.rows}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <p className="muted small limits">
        This check covers the tests listed in the report on {r.date}. It is not a guarantee that the app is secure.
      </p>
    </div>
  );
}
