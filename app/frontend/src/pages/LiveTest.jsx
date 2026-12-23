// The two-user test on a staging Supabase project the user owns.
// Step 1 proves ownership (a one-line SQL function), step 2 runs the test.
import { useState } from "react";
import { api } from "../lib/api.js";
import { go } from "../lib/router.js";
import { Alert, Button, CopyButton, Field, Icon, PageHeader } from "../components/ui.jsx";

const emptyUser = { email: "", password: "" };

export default function LiveTest() {
  const [projectUrl, setProjectUrl] = useState("");
  const [sql, setSql] = useState("");
  const [anonKey, setAnonKey] = useState("");
  const [userA, setUserA] = useState(emptyUser);
  const [userB, setUserB] = useState(emptyUser);
  const [tables, setTables] = useState([{ name: "", owner_column: "user_id" }]);
  const [confirm, setConfirm] = useState({ staging: false, owner: false });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState("");

  const getSql = async () => {
    setError("");
    setLoading("sql");
    try {
      setSql((await api("/live/verify-sql", { method: "POST", body: { project_url: projectUrl } })).sql);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading("");
    }
  };

  const setTable = (i, key, value) => setTables(tables.map((t, j) => (j === i ? { ...t, [key]: value } : t)));

  const run = async (e) => {
    e.preventDefault();
    setError("");
    setLoading("run");
    try {
      // Supabase needs the real test passwords, so they go once in this request (over https).
      // The server uses them in memory only; this page forgets them as soon as the run ends.
      const doc = await api("/live", {
        method: "POST",
        body: {
          project_url: projectUrl, anon_key: anonKey, user_a: userA, user_b: userB,
          tables: tables.filter((t) => t.name.trim()),
          confirm_staging: confirm.staging, confirm_owner: confirm.owner,
        },
      });
      go(`/app/reports/${doc.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading("");
      setUserA((u) => ({ ...u, password: "" }));
      setUserB((u) => ({ ...u, password: "" }));
    }
  };

  const userFields = (label, value, setter) => (
    <fieldset className="user-box">
      <legend>{label}</legend>
      <input type="email" placeholder="Email" value={value.email} autoComplete="off"
        onChange={(e) => setter({ ...value, email: e.target.value })} />
      <input type="password" placeholder="Password" value={value.password} autoComplete="new-password"
        onChange={(e) => setter({ ...value, password: e.target.value })} />
    </fieldset>
  );

  return (
    <div className="page">
      <PageHeader title="Two-user test"
        subtitle="Log in as two test users on your staging project and prove whether user A can reach user B's data." />

      <form className="card form-card" onSubmit={run}>
        <div className="note">
          <Icon name="shield" size={16} />
          <span>Only test a <b>staging</b> project that you own. We read rows and send one harmless update (it sets
            a value to what it already is). We never insert or delete. Passwords and keys are used once and never saved.</span>
        </div>

        <h2 className="step-title"><span className="step-num sm">1</span> Prove you own the project</h2>
        <Field label="Supabase project URL" hint="Settings → API → Project URL.">
          <div className="input-row">
            <input type="url" placeholder="https://abcdefghijklmnopqrst.supabase.co" value={projectUrl}
              onChange={(e) => { setProjectUrl(e.target.value); setSql(""); }} />
            <Button type="button" variant="secondary" loading={loading === "sql"} onClick={getSql}
              disabled={!projectUrl.trim()}>Get SQL</Button>
          </div>
        </Field>
        {sql && (
          <div className="part">
            <div className="part-head">
              <span>Run this once in your project’s <b>SQL editor</b>:</span>
              <CopyButton text={sql} />
            </div>
            <pre className="code">{sql}</pre>
          </div>
        )}

        <h2 className="step-title"><span className="step-num sm">2</span> Test users and tables</h2>
        <Field label="Public key (anon or publishable)" hint="Settings → API. Never paste the secret / service_role key.">
          <input value={anonKey} onChange={(e) => setAnonKey(e.target.value)} autoComplete="off" spellCheck="false" />
        </Field>
        <div className="two-col">
          {userFields("Test user A", userA, setUserA)}
          {userFields("Test user B", userB, setUserB)}
        </div>
        <p className="field-hint">Create both users in Authentication. User B needs at least one row in each table below.</p>

        <div className="field">
          <span className="field-label">Tables to test</span>
          {tables.map((t, i) => (
            <div className="table-row" key={i}>
              <input placeholder="Table, e.g. notes" value={t.name} onChange={(e) => setTable(i, "name", e.target.value)} />
              <input placeholder="Owner column, e.g. user_id" value={t.owner_column}
                onChange={(e) => setTable(i, "owner_column", e.target.value)} />
              <button type="button" className="btn btn-ghost btn-icon" aria-label="Remove table"
                onClick={() => setTables(tables.filter((_, j) => j !== i))} disabled={tables.length === 1}>
                <Icon name="trash" size={16} />
              </button>
            </div>
          ))}
          <button type="button" className="btn btn-ghost btn-sm add-row"
            onClick={() => setTables([...tables, { name: "", owner_column: "user_id" }])} disabled={tables.length >= 20}>
            <Icon name="plus" size={15} /> <span>Add table</span>
          </button>
        </div>

        <label className="check">
          <input type="checkbox" checked={confirm.staging} onChange={(e) => setConfirm({ ...confirm, staging: e.target.checked })} />
          <span>This is a staging (test) project with test data, not my live app.</span>
        </label>
        <label className="check">
          <input type="checkbox" checked={confirm.owner} onChange={(e) => setConfirm({ ...confirm, owner: e.target.checked })} />
          <span>I own this project or have written permission to test it.</span>
        </label>

        <Alert>{error}</Alert>
        {loading === "run" && <Alert kind="info"><span className="spinner" /> Running the two-user test…</Alert>}
        <Button type="submit" icon="users" loading={loading === "run"} disabled={!sql || !confirm.staging || !confirm.owner}>
          Run two-user test
        </Button>
      </form>
    </div>
  );
}
