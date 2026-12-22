// One scan, live: the pipeline of agents with their status, and the agent trace —
// every AI call and tool call, what the agent sent and what came back. Polls the backend every 2 s
// while the scan runs (GET /api/scans/<id> and /api/scans/<id>/trace?after=<last event>).
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { POLL_MS } from "../lib/config.js";
import { Alert, Icon, PageHeader } from "../components/ui.jsx";

const ORDER = ["intake", "scout", "secrets", "access_control", "app_security", "dependencies", "quality", "verifier", "report"];
const PARALLEL = new Set(["secrets", "access_control", "app_security", "dependencies", "quality"]);
const AGENT_LABEL = { scan: "Scan", intake: "Get the code", scout: "Scout", secrets: "Secrets", access_control: "Access control",
  app_security: "App security", dependencies: "Dependencies", quality: "Code quality", verifier: "Verifier", writer: "Writer",
  report: "Fix and report" };

function seconds(ms) {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

function Stage({ name, step, selected, onSelect }) {
  return (
    <button type="button" className={`stage ${selected ? "selected" : ""}`} onClick={() => onSelect(name)}>
      <span className="stage-top">
        <span className="stage-name">{step.label}</span>
        <span className={`dot dot-${step.status}`} title={step.status} />
      </span>
      <span className="stage-note">{step.note || (step.status === "waiting" ? "Waiting" : step.status === "running" ? "Working…" : "")}</span>
      {step.ms > 0 && <span className="stage-ms">{seconds(step.ms)}</span>}
    </button>
  );
}

function Event({ e }) {
  const meta = [e.ms ? seconds(e.ms) : "", e.tokens_in ? `${e.tokens_in}→${e.tokens_out} tok` : "", e.model || ""]
    .filter(Boolean).join(" · ");
  return (
    <details className="event">
      <summary>
        <span className={`dot dot-${e.status === "running" ? "running" : e.status === "failed" ? "failed" : "done"}`} />
        <span className={`event-kind ${e.kind}`}>{e.kind === "llm" ? "AI call" : e.kind}</span>
        <span className="event-name"><span className="event-agent">{AGENT_LABEL[e.agent] || e.agent}</span>{e.name}</span>
        <span className="event-meta">{meta}</span>
      </summary>
      {(e.input || e.output) && (
        <div className="event-body">
          {e.input && <div><h4>{e.kind === "llm" ? "Sent to the model (last messages)" : "Input"}</h4><pre>{pretty(e.input)}</pre></div>}
          {e.output && <div><h4>{e.kind === "llm" ? "Model answer" : e.kind === "tool" ? "What the agent saw" : "Detail"}</h4><pre>{pretty(e.output)}</pre></div>}
        </div>
      )}
    </details>
  );
}

function pretty(text) {
  try {
    const value = JSON.parse(text);
    if (Array.isArray(value) && value.every((m) => m.role && "text" in m)) {
      return value.map((m) => `── ${m.role} ──\n${m.text}`).join("\n\n");
    }
    return JSON.stringify(value, null, 2);
  } catch {
    return text;
  }
}

export default function Scan({ id }) {
  const [scan, setScan] = useState(null);
  const [events, setEvents] = useState([]);
  const [agent, setAgent] = useState("all");
  const [error, setError] = useState("");
  const after = useRef(0);

  useEffect(() => {
    let stop = false, timer;
    after.current = 0;
    setEvents([]);
    const tick = async () => {
      try {
        const [s, t] = await Promise.all([api(`/scans/${id}`), api(`/scans/${id}/trace?after=${after.current}`)]);
        if (stop) return;
        setScan(s);
        if (t.events.length) {
          after.current = Math.max(after.current, ...t.events.map((e) => e.seq));
          setEvents((old) => {
            const byId = new Map(old.map((e) => [e.id, e]));
            t.events.forEach((e) => byId.set(e.id, { ...byId.get(e.id), ...e }));
            return [...byId.values()].sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true }));
          });
        }
        if (s.status === "queued" || s.status === "running") timer = setTimeout(tick, POLL_MS);
      } catch (err) {
        if (!stop) setError(err.message);
      }
    };
    tick();
    return () => { stop = true; clearTimeout(timer); };
  }, [id]);

  const counts = useMemo(() => {
    const c = {};
    events.forEach((e) => { c[e.agent] = (c[e.agent] || 0) + 1; });
    return c;
  }, [events]);
  const totals = useMemo(() => ({
    calls: events.filter((e) => e.kind === "llm").length,
    tools: events.filter((e) => e.kind === "tool").length,
    tokens: events.reduce((n, e) => n + (e.tokens_in || 0) + (e.tokens_out || 0), 0),
    notes: events.filter((e) => e.kind === "note").length,
  }), [events]);

  if (error) return <div className="page"><Alert>{error}</Alert></div>;
  if (!scan) return <div className="page"><div className="card skeleton" /></div>;

  const running = scan.status === "queued" || scan.status === "running";
  const shown = events.filter((e) => agent === "all" || e.agent === agent || (agent === "report" && e.agent === "writer"));
  const agents = Object.keys(counts).sort((a, b) => ORDER.indexOf(a) - ORDER.indexOf(b));

  return (
    <div className="page">
      <PageHeader title={running ? "Agents at work" : scan.status === "done" ? "Check finished" : "Check stopped"}
        subtitle={`${scan.source} · started ${new Date(scan.created).toLocaleTimeString()}`}>
        {scan.report_id && <a className="btn btn-primary" href={`#/app/reports/${scan.report_id}`}><Icon name="file" /><span>Open report</span></a>}
      </PageHeader>

      {running && <Alert kind="info"><span className="spinner" /> The agents are reading your code. This page updates by itself.</Alert>}
      {scan.status === "failed" && <Alert>{scan.error}</Alert>}

      <section className="card">
        <h2 className="card-title">Pipeline</h2>
        <div className="pipeline">
          {ORDER.filter((n) => !PARALLEL.has(n)).slice(0, 2).map((n) => (
            <Stage key={n} name={n} step={scan.steps[n]} selected={agent === n} onSelect={(x) => setAgent(agent === x ? "all" : x)} />
          ))}
          <span className="parallel-label">These five run at the same time</span>
          {ORDER.filter((n) => PARALLEL.has(n)).map((n) => (
            <Stage key={n} name={n} step={scan.steps[n]} selected={agent === n} onSelect={(x) => setAgent(agent === x ? "all" : x)} />
          ))}
          <span className="parallel-label">Then</span>
          {["verifier", "report"].map((n) => (
            <Stage key={n} name={n} step={scan.steps[n]} selected={agent === n} onSelect={(x) => setAgent(agent === x ? "all" : x)} />
          ))}
        </div>
      </section>

      <section className="card">
        <div className="part-head">
          <h2 className="card-title">Agent trace</h2>
          <div className="trace-totals">
            <span><b>{totals.calls}</b> AI calls</span>
            <span><b>{totals.tools}</b> tool calls</span>
            <span><b>{totals.tokens.toLocaleString()}</b> tokens</span>
            <span><b>{totals.notes}</b> decisions</span>
          </div>
        </div>
        <p className="muted small">Click any line to see exactly what the agent sent and what it got back. Secrets are masked.</p>
        <div className="trace">
          <div className="trace-agents" role="tablist">
            <button type="button" className={`trace-agent ${agent === "all" ? "active" : ""}`} onClick={() => setAgent("all")}>
              All agents <span className="trace-count">{events.length}</span>
            </button>
            {agents.map((a) => (
              <button type="button" key={a} className={`trace-agent ${agent === a ? "active" : ""}`} onClick={() => setAgent(a)}>
                {AGENT_LABEL[a] || a} <span className="trace-count">{counts[a]}</span>
              </button>
            ))}
          </div>
          <div className="events">
            {shown.length === 0 && <p className="muted small trace-empty">No events yet.</p>}
            {shown.map((e) => <Event key={e.id} e={e} />)}
          </div>
        </div>
      </section>
    </div>
  );
}
