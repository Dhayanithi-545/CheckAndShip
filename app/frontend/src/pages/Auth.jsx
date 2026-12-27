// Log in and sign up. The screen is an access check, the same kind Check&Ship runs on your app:
// a ledger of requests against a row-ownership rule, whose last row is you, live, as you sign in.
// The password never leaves this page: we send a one-way proof (lib/passwordProof.js).
import { useEffect, useState } from "react";
import { api, apiUrl } from "../lib/api.js";
import { passwordProof, passwordProblem } from "../lib/passwordProof.js";
import { Alert, Button, GitHubMark, GoogleMark, Icon, Logo } from "../components/ui.jsx";
import "../styles/auth.css";

const RULE = "auth.uid() = user_id";
const LEDGER = [
  { who: "user A", what: "reads A’s notes", rule: RULE, result: "allowed" },
  { who: "user A", what: "reads B’s notes", rule: RULE, result: "denied" },
  { who: "visitor", what: "reads all notes", rule: "no session", result: "denied" },
];
const LIVE = {
  idle: { result: "waiting", rule: "proof + session" },
  sealing: { result: "sealing", rule: "password → proof, on this device" },
  checking: { result: "checking", rule: "proof + session" },
  allowed: { result: "allowed", rule: "proof matched; session opened" },
  denied: { result: "denied", rule: "proof did not match" },
};
const reduceMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function PasswordInput({ show, onToggle, ...inputProps }) {
  return (
    <span className="password-wrap">
      <input type={show ? "text" : "password"} {...inputProps} />
      <button
        type="button"
        className={`password-toggle${show ? " is-visible" : ""}`}
        onClick={onToggle}
        aria-label={show ? "Hide password" : "Show password"}
        aria-pressed={show}
      >
        <svg className="eye-icon" width={18} height={18} viewBox="0 0 24 24" fill="none"
          stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path className="eye-outline" d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
          <circle className="eye-pupil" cx="12" cy="12" r="3" />
          <line className="eye-slash" x1="3" y1="3" x2="21" y2="21" />
        </svg>
      </button>
    </span>
  );
}

export default function Auth({ mode, onDone, query }) {
  const isSignup = mode === "signup";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [show, setShow] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [terms, setTerms] = useState(false);
  const [phase, setPhase] = useState("idle");
  const [error, setError] = useState(query?.get("oauth_error") || "");
  const [providers, setProviders] = useState({});

  useEffect(() => {
    api("/auth/providers").then(setProviders).catch(() => setProviders({}));
  }, []);
  useEffect(() => {
    setPhase("idle");
    setError(query?.get("oauth_error") || "");
    setPassword("");
    setConfirmPassword("");
    setShow(false);
    setShowConfirm(false);
  }, [mode]); // eslint-disable-line

  const oauth = (provider) => {
    setError("");
    if (isSignup && !terms) return setError("Tick the box below first: you may only check apps you own or may test.");
    window.location.href = apiUrl(`/auth/oauth/${provider}/start?mode=${mode}&terms=${terms ? 1 : 0}`);
  };

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (isSignup) {
      const problem = passwordProblem(password, email);
      if (problem) return setError(problem);
      if (password !== confirmPassword) return setError("Those two passwords do not match.");
    }
    try {
      setPhase("sealing");
      const password_proof = await passwordProof(email, password);
      setPhase("checking");
      const user = await api(isSignup ? "/auth/signup" : "/auth/login", {
        method: "POST", body: { email, password_proof, accept_terms: isSignup ? terms : undefined },
      });
      setPassword("");
      setConfirmPassword("");
      setPhase("allowed");
      setTimeout(() => onDone(user), reduceMotion() ? 0 : 500);
    } catch (err) {
      setPhase("denied");
      setError(err.message);
    }
  };

  const live = LIVE[phase];
  const anyProvider = providers.google || providers.github;

  return (
    <div className="gate">
      <header className="gate-top">
        <Logo />
        <a className="gate-switch" href={isSignup ? "#/login" : "#/signup"}>
          {isSignup ? "I have an account" : "Create an account"}
        </a>
      </header>

      <main className="gate-body">
        <section className="gate-story" aria-label="How access works here">
          <h1>{isSignup ? "Your checks stay yours." : "Only you get in."}</h1>
          <p className="lead">We hold you to the rule we test your app against: a row belongs to its owner, and
            nobody else reads it.</p>

          <div className="ledger-card" role="table" aria-label="Access decisions">
            <div className="ledger-line ledger-head" role="row">
              <span role="columnheader">Request</span>
              <span role="columnheader">Rule</span>
              <span role="columnheader">Result</span>
            </div>
            {LEDGER.map((row) => (
              <div className="ledger-line" role="row" key={row.what + row.who}>
                <span role="cell"><b>{row.who}</b> {row.what}</span>
                <code role="cell">{row.rule}</code>
                <span role="cell" className={`verdict verdict-${row.result}`}>{row.result}</span>
              </div>
            ))}
            <div className={`ledger-line ledger-live is-${phase}`} role="row" aria-live="polite">
              <span role="cell"><b>you</b> {email ? <span className="who-email">{email}</span> : "open your checks"}</span>
              <code role="cell">{live.rule}</code>
              <span role="cell" className={`verdict verdict-${live.result}`}>{live.result}</span>
            </div>
          </div>

          <ul className="gate-facts">
            <li><Icon name="lock" size={16} /> Your password never leaves this page. We receive a one-way proof.</li>
            <li><Icon name="shield" size={16} /> Sessions live in a cookie no script can read.</li>
            <li><Icon name="trash" size={16} /> Your code is deleted right after each check.</li>
          </ul>
        </section>

        <section className="gate-pass" aria-label={isSignup ? "Create your account" : "Log in"}>
          <div className="pass-head">
            <span>{isSignup ? "New access request" : "Access request"}</span>
            <span className="pass-tag">{isSignup ? "sign up" : "log in"}</span>
          </div>

          <div className="pass-body">
            {anyProvider && (
              <div className="pass-providers">
                {providers.google && (
                  <button type="button" className="key provider-key" onClick={() => oauth("google")}>
                    <GoogleMark /> <span>Continue with Google</span>
                  </button>
                )}
                {providers.github && (
                  <button type="button" className="key provider-key" onClick={() => oauth("github")}>
                    <GitHubMark /> <span>Continue with GitHub</span>
                  </button>
                )}
                <div className="pass-or"><span>or with email</span></div>
              </div>
            )}

            <form className="pass-form" onSubmit={submit} noValidate={false}>
              <label className="field">
                <span className="field-label">Email</span>
                <input type="email" autoComplete="email" required value={email} maxLength={254}
                  placeholder="stark@example.com"
                  onChange={(e) => { setEmail(e.target.value); if (phase === "denied") setPhase("idle"); }} />
              </label>
              <label className="field">
                <span className="field-label">Password</span>
                <PasswordInput
                  show={show}
                  onToggle={() => setShow((s) => !s)}
                  autoComplete={isSignup ? "new-password" : "current-password"}
                  required
                  minLength={isSignup ? 10 : undefined}
                  maxLength={128}
                  value={password}
                  placeholder={isSignup ? "Create a password (10+ chars)" : "Enter your password"}
                  onChange={(e) => { setPassword(e.target.value); if (phase === "denied") setPhase("idle"); }}
                />
                {isSignup && <span className="field-hint">10 characters or more. Not one you use elsewhere.</span>}
              </label>
              {isSignup && (
                <label className="field">
                  <span className="field-label">Confirm password</span>
                  <PasswordInput
                    show={showConfirm}
                    onToggle={() => setShowConfirm((s) => !s)}
                    autoComplete="new-password"
                    required
                    minLength={10}
                    maxLength={128}
                    value={confirmPassword}
                    placeholder="Re-enter your password"
                    onChange={(e) => { setConfirmPassword(e.target.value); if (phase === "denied") setPhase("idle"); }}
                  />
                </label>
              )}
              {isSignup && (
                <label className="check">
                  <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} required />
                  <span>I will only check apps I own or have written permission to test.</span>
                </label>
              )}
              <Alert>{error}</Alert>
              <Button type="submit" loading={phase === "sealing" || phase === "checking"}>
                {isSignup ? "Create account" : "Log in"}
              </Button>
            </form>
          </div>

          <p className="pass-foot">
            {isSignup ? <>Already have an account? <a href="#/login">Log in</a></>
              : <>New to Check&amp;Ship? <a href="#/signup">Create a free account</a></>}
          </p>
        </section>
      </main>
    </div>
  );
}
