// Start a check: upload a zip, pick one of your public GitHub repos, or paste a public GitHub link;
// choose "check" or "check + fix", and say whether the AI agents may read the code.
// The scan then runs in the background (see Scan.jsx). No AI key is sent from here: the server uses
// the key you saved in Settings (or the free AI).
import { useEffect, useMemo, useRef, useState } from "react";
import { api, apiUrl } from "../lib/api.js";
import { go } from "../lib/router.js";
import { Alert, Button, Field, Icon, PageHeader } from "../components/ui.jsx";

const MAX_MB = 30;

function RepoPicker({ user, selected, onPick }) {
  const connected = user.providers.includes("github");
  const [state, setState] = useState({ loading: connected, repos: [], login: "", error: "" });
  const [filter, setFilter] = useState("");
  const [githubReady, setGithubReady] = useState(null);

  const load = () => {
    setState((s) => ({ ...s, loading: true, error: "" }));
    api("/github/repos")
      .then((r) => setState({ loading: false, repos: r.repos, login: r.login, error: r.connected ? "" : "not-connected" }))
      .catch((err) => setState({ loading: false, repos: [], login: "", error: err.message }));
  };
  useEffect(() => {
    if (connected) load();
    else api("/auth/providers").then((p) => setGithubReady(Boolean(p.github))).catch(() => setGithubReady(false));
  }, [connected]); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return state.repos.filter((r) => !r.archived && (!q || r.full_name.toLowerCase().includes(q) ||
      (r.description || "").toLowerCase().includes(q)));
  }, [state.repos, filter]);

  if (!connected || state.error === "not-connected") {
    return (
      <div className="repo-connect">
        <span><b>Pick from your repos.</b> Connect GitHub once and your public repositories show up here.</span>
        <Button type="button" variant="secondary" icon="github" disabled={githubReady === false}
          onClick={() => { window.location.href = apiUrl("/auth/oauth/github/start?mode=link"); }}>
          {githubReady === false ? "GitHub sign-in is not set up on this server" : "Connect GitHub"}
        </Button>
      </div>
    );
  }
  return (
    <div className="repo-picker">
      <div className="repo-tools">
        <input type="search" placeholder={`Search ${state.login ? state.login + "’s" : "your"} public repos`}
          value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Search repositories" />
        <button type="button" className="btn btn-ghost btn-icon" onClick={load} aria-label="Reload repositories">
          <Icon name="refresh" />
        </button>
      </div>
      <Alert>{state.error}</Alert>
      {state.loading ? <p className="muted"><span className="spinner" /> Loading your repositories…</p> : (
        <ul className="repo-list" aria-label="Your public repositories">
          {shown.length === 0 && <li className="muted repo-option">No public repositories match.</li>}
          {shown.map((r) => (
            <li key={r.full_name}>
              <button type="button" className="repo-option" aria-pressed={selected === r.url} onClick={() => onPick(r)}>
                <span className="repo-name">{r.full_name}{r.fork ? " (fork)" : ""}</span>
                <span className="repo-meta">{r.language || ""}{r.updated ? ` updated ${new Date(r.updated).toLocaleDateString()}` : ""}</span>
                {r.description && <span className="repo-desc">{r.description}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function NewCheck({ user }) {
  const [source, setSource] = useState("zip");
  const [file, setFile] = useState(null);
  const [github, setGithub] = useState("");
  const [name, setName] = useState("");
  const [mode, setMode] = useState("fix");
  const [consent, setConsent] = useState(true);
  const [consentTraining, setConsentTraining] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const input = useRef(null);
  const ai = user.ai_key;
  const [freeAi, setFreeAi] = useState(null);

  useEffect(() => {
    if (!ai) api("/ai/status").then(setFreeAi).catch(() => setFreeAi({ available: false }));
  }, [ai]);

  const pick = (f) => {
    setError("");
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".zip")) return setError("Please choose a .zip file.");
    if (f.size > MAX_MB * 1024 * 1024) return setError(`The zip is over ${MAX_MB} MB. Leave out node_modules and build folders.`);
    setFile(f);
    if (!name) setName(f.name.replace(/\.zip$/i, ""));
  };

  const run = async (e) => {
    e.preventDefault();
    setError("");
    try {
      let body;
      if (source === "zip") {
        if (!file) return setError("Choose a zip file first.");
        setStatus("Uploading your code…");
        const upload = await api("/uploads", { method: "POST", zip: file });
        body = { source: { upload_id: upload.upload_id } };
      } else {
        if (!github.trim()) return setError("Pick a repository or paste a GitHub link first.");
        body = { source: { github_url: github.trim() } };
      }
      setStatus("Starting the agents…");
      const scan = await api("/scans", {
        method: "POST",
        body: { ...body, mode, name: name || github.split("/").pop() || "My app", consent, consent_training: consentTraining },
      });
      go(`/app/scans/${scan.id}`);
    } catch (err) {
      setError(err.message);
      setStatus("");
    }
  };

  return (
    <div className="page">
      <PageHeader title="New check"
        subtitle="Seven agents check your code: secrets, access rules, server security, packages and code health. Then a skeptic agent re-checks every finding." />

      <form className="card form-card" onSubmit={run}>
        <div className="segmented" role="tablist">
          <button type="button" role="tab" aria-selected={source === "zip"}
            className={source === "zip" ? "seg active" : "seg"} onClick={() => setSource("zip")}>
            <Icon name="upload" size={16} /> Upload zip
          </button>
          <button type="button" role="tab" aria-selected={source === "github"}
            className={source === "github" ? "seg active" : "seg"} onClick={() => setSource("github")}>
            <Icon name="github" size={16} /> GitHub repo
          </button>
        </div>

        {source === "zip" ? (
          <div
            className={`dropzone ${dragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
            onClick={() => input.current.click()}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => { e.preventDefault(); setDragging(false); pick(e.dataTransfer.files[0]); }}
            role="button" tabIndex={0}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current.click()}
          >
            <input ref={input} type="file" accept=".zip" hidden onChange={(e) => pick(e.target.files[0])} />
            <span className="dropzone-icon"><Icon name={file ? "check" : "upload"} size={24} /></span>
            {file ? (
              <>
                <strong>{file.name}</strong>
                <span className="muted">{(file.size / 1024 / 1024).toFixed(1)} MB · click to choose another</span>
              </>
            ) : (
              <>
                <strong>Drop your project zip here, or click to choose</strong>
                <span className="muted">Up to {MAX_MB} MB. Leave out node_modules. Lovable: GitHub → Code → Download ZIP.</span>
              </>
            )}
          </div>
        ) : (
          <>
            <RepoPicker user={user} selected={github}
              onPick={(r) => { setGithub(r.url); setName(r.name); setError(""); }} />
            <Field label="Or paste a public GitHub link" hint="For a private repo, download it as a zip and upload it.">
              <input type="url" placeholder="https://github.com/you/your-app" value={github}
                onChange={(e) => setGithub(e.target.value)} />
            </Field>
          </>
        )}

        <Field label="Report name">
          <input placeholder="My app" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
        </Field>

        <div className="field">
          <span className="field-label">What should we do?</span>
          <div className="choice-grid">
            <label className={mode === "fix" ? "choice active" : "choice"}>
              <input type="radio" name="mode" checked={mode === "fix"} onChange={() => setMode("fix")} />
              <strong>Check + write fixes</strong>
              <span className="muted">Find problems, write the database fix, and re-check it. Recommended.</span>
            </label>
            <label className={mode === "check" ? "choice active" : "choice"}>
              <input type="radio" name="mode" checked={mode === "check"} onChange={() => setMode("check")} />
              <strong>Check only</strong>
              <span className="muted">Just find and explain the problems.</span>
            </label>
          </div>
        </div>

        <div className="ai-strip">
          <Icon name="sparkle" size={16} />
          {ai ? (
            <span>AI agents run on <b>{ai.name}</b>, using {ai.model || "its first model"}, with your saved key.</span>
          ) : freeAi?.available ? (
            <span>AI agents run on our free AI (<b>{freeAi.provider}</b>, {freeAi.model}).{" "}
              <a href="#/app/settings">Use your own key</a></span>
          ) : freeAi ? (
            <span>AI agents are off: no key in your settings and the free AI isn’t set up on this server. The rule
              checks still run. <a href="#/app/settings">Add your key</a> (free keys work).</span>
          ) : (
            <span>Checking AI…</span>
          )}
        </div>

        <div className="consent">
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span><b>Let the AI agents read my code.</b> They read files to find problems rules cannot see, and every
              finding must quote real lines.</span>
          </label>
          <span className="muted">
            Keys and passwords are masked before any AI sees them. Your code is deleted after the check.
            Untick to run the rule checks only.
          </span>
          {consent && ai?.may_train && (
            <label className="check">
              <input type="checkbox" checked={consentTraining} onChange={(e) => setConsentTraining(e.target.checked)} />
              <span>{ai.name} may use what it receives to train its models. I accept that for this check.</span>
            </label>
          )}
        </div>

        <Alert>{error}</Alert>
        {status && <Alert kind="info"><span className="spinner" /> {status}</Alert>}
        <Button type="submit" loading={!!status} icon="shield">Run check</Button>
      </form>
    </div>
  );
}
