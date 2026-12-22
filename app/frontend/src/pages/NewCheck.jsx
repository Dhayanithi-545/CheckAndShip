// Start a check: upload a zip or give a public GitHub link, choose "check" or "check + fix",
// and say whether the AI agents may read the code. The scan then runs in the background (see Scan.jsx).
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";
import { aiSettings } from "../lib/aiSettings.js";
import { go } from "../lib/router.js";
import { Alert, Button, Field, Icon, PageHeader } from "../components/ui.jsx";

const MAX_MB = 30;

export default function NewCheck() {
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
  const ai = aiSettings.load();
  const [freeAi, setFreeAi] = useState(null);

  useEffect(() => {
    if (!ai?.key) api("/ai/status").then(setFreeAi).catch(() => setFreeAi({ available: false }));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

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
        if (!github.trim()) return setError("Paste a GitHub link first.");
        body = { source: { github_url: github.trim() } };
      }
      setStatus("Starting the agents…");
      const scan = await api("/scans", {
        method: "POST",
        body: { ...body, mode, name: name || github.split("/").pop() || "My app", ai: ai?.key ? ai : null,
                consent, consent_training: consentTraining },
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
            <Icon name="github" size={16} /> Public GitHub repo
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
          <Field label="GitHub repository" hint="Public repos only. For a private repo, download it as a zip and upload it.">
            <input type="url" placeholder="https://github.com/you/your-app" value={github}
              onChange={(e) => setGithub(e.target.value)} />
          </Field>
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
          {ai?.key ? (
            <span>AI agents run on <b>{ai.providerName}</b>, using {ai.model}.</span>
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
          {consent && ai?.mayTrain && (
            <label className="check">
              <input type="checkbox" checked={consentTraining} onChange={(e) => setConsentTraining(e.target.checked)} />
              <span>{ai.providerName} may use what it receives to train its models. I accept that for this check.</span>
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
