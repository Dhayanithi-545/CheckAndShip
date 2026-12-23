// Settings: AI key (kept on our server, encrypted), connected accounts, password, sessions, delete account.
// No secret is kept in this browser: the AI key is sent once to be saved and never comes back.
import { useEffect, useState } from "react";
import { api, apiUrl } from "../lib/api.js";
import { passwordProof, passwordProblem } from "../lib/passwordProof.js";
import { go } from "../lib/router.js";
import { Alert, Button, Field, GitHubMark, GoogleMark, Icon, PageHeader } from "../components/ui.jsx";

const PROVIDER_NAMES = { google: "Google", github: "GitHub" };

function AiKey({ user, onUser }) {
  const saved = user.ai_key;
  const [key, setKey] = useState("");
  const [show, setShow] = useState(false);
  const [providers, setProviders] = useState(null);   // shown only when we cannot tell whose key it is
  const [models, setModels] = useState([]);
  const [mayTrain, setMayTrain] = useState(false);
  const [model, setModel] = useState(saved?.model || "");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [freeAi, setFreeAi] = useState(null);

  useEffect(() => {
    api("/ai/status").then(setFreeAi).catch(() => setFreeAi({ available: false }));
  }, []);

  const saveKey = async (provider) => {
    setError(""); setMessage(""); setLoading(true);
    try {
      const res = await api("/ai/key", { method: "POST", body: { key, provider } });
      if (!res.provider) return setProviders(res.providers);
      setProviders(null);
      setKey("");                         // the key leaves this page's memory as soon as it is saved
      setModels(res.models);
      setMayTrain(res.may_train);
      setModel(res.user.ai_key?.model || "");
      onUser(res.user);
      setMessage(`Saved for ${res.name}. Your key is stored encrypted and is never shown again.`);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const saveModel = async (value) => {
    setError(""); setMessage("");
    try {
      onUser(await api("/ai/model", { method: "POST", body: { model: value } }));
      setModel(value);
      setMessage(`New checks will use ${value}.`);
    } catch (err) {
      setError(err.message);
    }
  };

  const remove = async () => {
    setError("");
    try {
      onUser(await api("/ai/key", { method: "DELETE" }));
      setModels([]);
      setMessage("Your key was deleted from our server.");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section className="card form-card">
      <h2 className="card-title">AI key</h2>
      <div className="note">
        <Icon name="lock" size={16} />
        <span>Your key is sent once, checked with the provider, then stored encrypted on our server. It is never
          sent back to any browser, and it is not kept in this one. The AI reads masked code only when you tick the box
          on a check.</span>
      </div>

      {saved ? (
        <div className="saved-key">
          <div>
            <span className="field-label">Saved key</span>
            <p><b>{saved.name}</b> <code>{saved.hint}</code></p>
          </div>
          <Button type="button" variant="ghost" icon="trash" onClick={remove}>Delete key</Button>
        </div>
      ) : null}

      {saved && (
        <Field label="Model" hint={models.length ? "Models your key can use; the suggested one is first." : "Type a model id to change it."}>
          {models.length ? (
            <select value={model} onChange={(e) => saveModel(e.target.value)}>
              {models.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          ) : (
            <div className="input-row">
              <input value={model} onChange={(e) => setModel(e.target.value)} placeholder="e.g. claude-opus-5-5" />
              <Button type="button" variant="secondary" onClick={() => saveModel(model)} disabled={!model.trim()}>Use</Button>
            </div>
          )}
        </Field>
      )}

      {mayTrain && (
        <Alert kind="warn">Free tiers from this provider may use requests to train their models. Keys and passwords
          are masked first, but only tick the AI box on checks you are comfortable with.</Alert>
      )}

      <Field label={saved ? "Replace with a new key" : "API key"}
        hint="Anthropic (sk-ant-…), OpenAI (sk-…), Gemini (AIza…), Groq (gsk_…) or OpenRouter (sk-or-…).">
        <div className="input-row">
          <input type={show ? "text" : "password"} value={key} autoComplete="off" spellCheck="false"
            placeholder="Paste your key" onChange={(e) => { setKey(e.target.value); setProviders(null); }} />
          <button type="button" className="btn btn-ghost btn-icon" onClick={() => setShow(!show)}
            aria-label={show ? "Hide key" : "Show key"}><Icon name="eye" /></button>
        </div>
      </Field>
      <Button type="button" variant="secondary" loading={loading} disabled={!key.trim()} onClick={() => saveKey()}>
        Check and save
      </Button>

      {providers && (
        <div className="part">
          <p><b>We couldn’t tell whose key this is.</b> Which provider is it from?</p>
          <div className="provider-list">
            {Object.entries(providers).map(([id, label]) => (
              <button key={id} type="button" className="provider-pill clickable" onClick={() => saveKey(id)}>{label}</button>
            ))}
          </div>
        </div>
      )}

      <Alert>{error}</Alert>
      <Alert kind="success">{message}</Alert>

      <div className="part">
        <span className="field-label">No key?</span>
        {freeAi === null ? <p className="muted">Checking…</p> : freeAi.available ? (
          <p className="muted">Reports are explained by our free AI ({freeAi.provider}, {freeAi.model}). It is shared,
            so it can be busy at times.</p>
        ) : (
          <p className="muted">The free AI is not set up on this server, so reports have no AI explanations unless you add
            a key. The checks and fixes still work fully without AI.</p>
        )}
      </div>
    </section>
  );
}

function Accounts({ user, onUser, providers }) {
  const [error, setError] = useState("");
  const connect = (p) => { window.location.href = apiUrl(`/auth/oauth/${p}/start?mode=link`); };
  const disconnect = async (p) => {
    setError("");
    try {
      onUser(await api("/account/disconnect", { method: "POST", body: { provider: p } }));
    } catch (err) {
      setError(err.message);
    }
  };
  return (
    <section className="card form-card">
      <h2 className="card-title">Connected accounts</h2>
      <ul className="account-rows">
        {Object.keys(PROVIDER_NAMES).map((p) => {
          const on = user.providers.includes(p);
          return (
            <li key={p}>
              <span className="account-name">{p === "github" ? <GitHubMark /> : <GoogleMark />}{PROVIDER_NAMES[p]}</span>
              <span className="muted">{on ? (p === "github" && user.github_login ? `Connected as ${user.github_login}` : "Connected")
                : providers[p] ? "Not connected" : "Not set up on this server"}</span>
              {on ? <Button type="button" variant="ghost" onClick={() => disconnect(p)}>Disconnect</Button>
                : <Button type="button" variant="secondary" onClick={() => connect(p)} disabled={!providers[p]}>Connect</Button>}
            </li>
          );
        })}
      </ul>
      <p className="field-hint">GitHub is used to list your public repositories on New check. We ask only for read
        access to your profile and email; we never see private repos.</p>
      <Alert>{error}</Alert>
    </section>
  );
}

function Password({ user, onUser }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setError(""); setMessage("");
    const problem = passwordProblem(next, user.email);
    if (problem) return setError(problem);
    setLoading(true);
    try {
      const body = { new_proof: await passwordProof(user.email, next) };
      if (user.has_password) body.current_proof = await passwordProof(user.email, current);
      onUser(await api("/account/password", { method: "POST", body }));
      setCurrent(""); setNext("");
      setMessage("Password saved. Other devices were logged out.");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };
  return (
    <form className="card form-card" onSubmit={submit}>
      <h2 className="card-title">{user.has_password ? "Change password" : "Add a password"}</h2>
      {!user.has_password && <p className="muted">You sign in with {user.providers.map((p) => PROVIDER_NAMES[p]).join(" or ") || "a provider"}.
        A password lets you log in with your email too.</p>}
      {user.has_password && (
        <Field label="Current password">
          <input type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
        </Field>
      )}
      <Field label="New password" hint="10 characters or more. It never leaves this page; we receive a one-way proof.">
        <input type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} required />
      </Field>
      <Alert>{error}</Alert>
      <Alert kind="success">{message}</Alert>
      <Button type="submit" loading={loading} disabled={!next}>Save password</Button>
    </form>
  );
}

function Danger({ user }) {
  const [secret, setSecret] = useState("");
  const [error, setError] = useState("");
  const logoutAll = async () => {
    await api("/auth/logout-all", { method: "POST" }).catch(() => {});
    window.dispatchEvent(new Event("csh:logout"));
    go("/login");
  };
  const remove = async (e) => {
    e.preventDefault();
    setError("");
    if (!window.confirm("Delete your account, every report and every scan? This cannot be undone.")) return;
    try {
      const body = user.has_password ? { password_proof: await passwordProof(user.email, secret) } : { confirm_email: secret };
      await api("/account", { method: "DELETE", body });
      window.dispatchEvent(new Event("csh:logout"));
      go("/");
    } catch (err) {
      setError(err.message);
    }
  };
  return (
    <form className="card form-card danger-zone" onSubmit={remove}>
      <h2 className="card-title">Sessions and account</h2>
      <div className="row-actions">
        <Button type="button" variant="secondary" icon="logout" onClick={logoutAll}>Log out on every device</Button>
      </div>
      <p className="muted">Deleting your account removes it with every report, scan, agent trace, saved key and session.</p>
      <Field label={user.has_password ? "Confirm with your password" : `Type ${user.email} to confirm`}>
        <input type={user.has_password ? "password" : "email"} autoComplete={user.has_password ? "current-password" : "off"}
          value={secret} onChange={(e) => setSecret(e.target.value)} required />
      </Field>
      <Alert>{error}</Alert>
      <Button type="submit" variant="danger" icon="trash" disabled={!secret}>Delete my account</Button>
    </form>
  );
}

export default function Settings({ user, onUser, query }) {
  const [providers, setProviders] = useState({});
  useEffect(() => {
    api("/auth/providers").then(setProviders).catch(() => setProviders({}));
  }, []);
  return (
    <div className="page">
      <PageHeader title="Settings" subtitle="Your AI key, sign-in methods and account." />
      <Alert>{query.get("oauth_error")}</Alert>
      {query.get("connected") === "github" && <Alert kind="success">GitHub is connected. Pick a repo on New check.</Alert>}
      <AiKey user={user} onUser={onUser} />
      <Accounts user={user} onUser={onUser} providers={providers} />
      <Password user={user} onUser={onUser} />
      <Danger user={user} />
    </div>
  );
}
