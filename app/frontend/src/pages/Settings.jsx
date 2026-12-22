// AI settings: the user pastes their own key; we detect whose key it is and list its models.
import { useEffect, useState } from "react";
import { api } from "../lib/api.js";
import { aiSettings } from "../lib/aiSettings.js";
import { go } from "../lib/router.js";
import { Alert, Button, Field, Icon, PageHeader } from "../components/ui.jsx";

export default function Settings() {
  const saved = aiSettings.load();
  const [key, setKey] = useState(saved?.key || "");
  const [show, setShow] = useState(false);
  const [info, setInfo] = useState(saved ? { provider: saved.provider, name: saved.providerName, models: [saved.model], may_train: saved.mayTrain } : null);
  const [providers, setProviders] = useState(null);   // shown only when we cannot tell whose key it is
  const [model, setModel] = useState(saved?.model || "");
  const [custom, setCustom] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [freeAi, setFreeAi] = useState(null);
  const [deletePw, setDeletePw] = useState("");
  const [deleteError, setDeleteError] = useState("");

  useEffect(() => {
    api("/ai/status").then(setFreeAi).catch(() => setFreeAi({ available: false }));
  }, []);

  const deleteAccount = async (e) => {
    e.preventDefault();
    setDeleteError("");
    if (!window.confirm("Delete your account and every report? This cannot be undone.")) return;
    try {
      await api("/account", { method: "DELETE", body: { password: deletePw } });
      aiSettings.clear();
      window.dispatchEvent(new Event("csh:logout"));
      go("/");
    } catch (err) {
      setDeleteError(err.message);
    }
  };

  const checkKey = async (provider) => {
    setError("");
    setMessage("");
    setLoading(true);
    try {
      const res = await api("/ai/models", { method: "POST", body: { key, provider } });
      if (!res.provider) {
        setInfo(null);
        setProviders(res.providers);
        return;
      }
      setProviders(null);
      setInfo(res);
      setModel(res.models[0] || "");
      if (!res.models.length) setError("The key works, but no models were listed. Type a model id below.");
    } catch (err) {
      setInfo(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const save = () => {
    const chosen = custom.trim() || model;
    if (!info || !chosen) return setError("Check your key and choose a model first.");
    aiSettings.save({ key, provider: info.provider, providerName: info.name, model: chosen, mayTrain: info.may_train });
    setMessage(`Saved. New checks will be explained by ${info.name} (${chosen}).`);
  };

  const remove = () => {
    aiSettings.clear();
    setKey("");
    setInfo(null);
    setModel("");
    setCustom("");
    setMessage("Your key was removed from this browser.");
  };

  return (
    <div className="page">
      <PageHeader title="AI settings" subtitle="Use your own AI key to get plain-English explanations in every report." />

      <div className="card form-card">
        <div className="note">
          <Icon name="lock" size={16} />
          <span>Your key stays in this browser. It is sent only when you run a check and is never saved on our
            server. We send the AI only the finding titles, never your code.</span>
        </div>

        <Field label="API key" hint="Anthropic (sk-ant-…), OpenAI (sk-…), Gemini (AIza…), Groq (gsk_…) or OpenRouter (sk-or-…).">
          <div className="input-row">
            <input type={show ? "text" : "password"} value={key} autoComplete="off" spellCheck="false"
              placeholder="Paste your key" onChange={(e) => { setKey(e.target.value); setInfo(null); setProviders(null); }} />
            <button type="button" className="btn btn-ghost btn-icon" onClick={() => setShow(!show)}
              aria-label={show ? "Hide key" : "Show key"}><Icon name="eye" /></button>
          </div>
        </Field>
        <Button type="button" variant="secondary" loading={loading} disabled={!key.trim()} onClick={() => checkKey()}>
          Check key
        </Button>

        {providers && (
          <div className="part">
            <p><b>We couldn’t tell whose key this is.</b> Which provider is it from?</p>
            <div className="provider-list">
              {Object.entries(providers).map(([id, label]) => (
                <button key={id} type="button" className="provider-pill clickable" onClick={() => checkKey(id)}>{label}</button>
              ))}
            </div>
          </div>
        )}

        {info && (
          <div className="part">
            <p className="ok-line"><Icon name="check" size={16} /> Key works for <b>{info.name}</b></p>
            {info.may_train && (
              <Alert kind="warn">Free tiers from this provider may use requests to train their models. We only send
                finding titles (with keys and emails removed), never your code.</Alert>
            )}
            <Field label="Model" hint="The suggested model is listed first.">
              <select value={model} onChange={(e) => setModel(e.target.value)}>
                {info.models.map((m) => <option key={m} value={m}>{m}</option>)}
              </select>
            </Field>
            <Field label="Or type a model id" hint="Optional. Use this if your model is not in the list.">
              <input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder="e.g. claude-opus-5-5" />
            </Field>
            <div className="row-actions">
              <Button type="button" icon="check" onClick={save}>Save</Button>
              {saved && <Button type="button" variant="ghost" icon="trash" onClick={remove}>Remove key</Button>}
            </div>
          </div>
        )}

        <Alert>{error}</Alert>
        <Alert kind="success">{message}</Alert>
      </div>

      <div className="card form-card">
        <h2 className="card-title">No key?</h2>
        {freeAi === null ? (
          <p className="muted">Checking…</p>
        ) : freeAi.available ? (
          <p className="muted">That's fine. Without your own key, reports are explained by our free AI
            ({freeAi.provider}, {freeAi.model}). It is shared by everyone, so it can be busy at times.</p>
        ) : (
          <Alert kind="warn">The free AI is not set up on this server right now, so reports will have no AI
            explanations unless you add your own key. The checks and fixes still work fully without AI.</Alert>
        )}
      </div>

      <form className="card form-card danger-zone" onSubmit={deleteAccount}>
        <h2 className="card-title">Delete account</h2>
        <p className="muted">Removes your account, every report and every login session. This cannot be undone.</p>
        <Field label="Confirm with your password">
          <input type="password" autoComplete="current-password" value={deletePw} required
            onChange={(e) => setDeletePw(e.target.value)} />
        </Field>
        <Alert>{deleteError}</Alert>
        <Button type="submit" variant="danger" icon="trash" disabled={!deletePw}>Delete my account</Button>
      </form>
    </div>
  );
}
