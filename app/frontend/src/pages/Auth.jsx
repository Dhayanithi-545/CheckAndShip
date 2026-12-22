// Log in and sign up (one page, two modes).
import { useState } from "react";
import { api } from "../lib/api.js";
import AsciiField from "../components/AsciiField.jsx";
import { Alert, Button, Field, Icon, Logo } from "../components/ui.jsx";

export default function Auth({ mode, onDone }) {
  const isSignup = mode === "signup";
  const [form, setForm] = useState({ email: "", password: "", accept_terms: false });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      onDone(await api(isSignup ? "/auth/signup" : "/auth/login", { method: "POST", body: form }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth">
      <aside className="auth-side graphite">
        <AsciiField tone="graphite" quietLeft={0.8} />
        <Logo />
        <div className="auth-side-body">
          <h2>Launch without the leaks.</h2>
          <ul className="auth-points">
            <li><Icon name="check" size={16} /> Finds open database rules and leaked keys</li>
            <li><Icon name="check" size={16} /> Writes the fix and re-checks it</li>
            <li><Icon name="check" size={16} /> Plain-English report and video script</li>
            <li><Icon name="check" size={16} /> Works with your own AI key, free ones too</li>
          </ul>
        </div>
        <p className="auth-side-foot">Your code is deleted right after each check.</p>
      </aside>

      <section className="auth-main">
        <form className="auth-card" onSubmit={submit}>
          <h1>{isSignup ? "Create your account" : "Welcome back"}</h1>
          <p className="muted">{isSignup ? "Free. No card needed." : "Log in to see your checks."}</p>
          <Alert>{error}</Alert>
          <Field label="Email">
            <input type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
          </Field>
          <Field label="Password" hint={isSignup ? "At least 8 characters." : null}>
            <input type="password" autoComplete={isSignup ? "new-password" : "current-password"} required
              minLength={isSignup ? 8 : undefined} value={form.password} onChange={set("password")} />
          </Field>
          {isSignup && (
            <label className="check">
              <input type="checkbox" checked={form.accept_terms} onChange={set("accept_terms")} required />
              <span>I will only check apps I own or have written permission to test.</span>
            </label>
          )}
          <Button type="submit" loading={loading}>{isSignup ? "Create account" : "Log in"}</Button>
          <p className="auth-switch">
            {isSignup ? <>Already have an account? <a href="#/login">Log in</a></>
              : <>New here? <a href="#/signup">Create a free account</a></>}
          </p>
        </form>
      </section>
    </div>
  );
}
