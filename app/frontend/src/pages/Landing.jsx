// Public home page: what Check&Ship does, and the way in.
// Signature: the real "before -> after" from our own demo app — its open policy and the fix our tool wrote.
import AsciiField from "../components/AsciiField.jsx";
import { Icon, Logo } from "../components/ui.jsx";

const CHECKS = [
  { name: "Two-user test", catches: "Test user A reading or changing test user B’s rows, on your staging copy.",
    demo: "Proves the rules block access, not only that they exist." },
  { name: "Database rules", catches: "Supabase RLS policies and Firebase rules that are missing or too open.",
    demo: "The ‘notes’ table has no security rules (RLS is off).", lit: true },
  { name: "Secret keys", catches: "Full-power keys hiding in the code that ships to every visitor’s browser.",
    demo: "Supabase secret key is in code that ships to the browser." },
  { name: "AI and payments", catches: "AI endpoints anyone can call with no spending cap; Stripe webhooks that skip the signature check.",
    demo: "The payment webhook does not check Stripe’s signature." },
];

const STEPS = [
  { title: "Upload or link your code", text: "A zip or a public GitHub repo. We delete your code right after the check." },
  { title: "Get a plain-English report", text: "What is wrong, why it matters, and the exact fix, ranked by severity." },
  { title: "Apply the fix and re-check", text: "We write the database fix for you, then prove it closed the hole." },
];

const PROVIDERS = ["Claude", "Gemini", "OpenAI", "Groq", "OpenRouter"];

function FixMapping() {
  return (
    <figure className="mapping graphite cut" aria-label="An open policy from our demo app and the fix Check&Ship wrote">
      <figcaption className="mapping-head">
        <span>public.orders</span>
        <span className="mapping-source">from our demo app</span>
      </figcaption>
      <div className="mapping-panes">
        <div className="mapping-pane">
          <span className="mapping-label">Your policy</span>
          <pre><code>{"create policy \"orders readable\"\n  on public.orders\n  for select\n"}<span className="line-del">{"  using (true);"}</span></code></pre>
        </div>
        <svg className="mapping-elbow" viewBox="0 0 40 120" preserveAspectRatio="none" aria-hidden="true">
          <path d="M0 76 H18 V100 H40" />
        </svg>
        <div className="mapping-pane">
          <span className="mapping-label">Our fix</span>
          <pre><code>{"create policy \"csh_orders_select_own\"\n  on public.orders\n  for select to authenticated\n"}<span className="line-add">{"  using ((select auth.uid()) = user_id);"}</span></code></pre>
        </div>
      </div>
      <div className="mapping-foot">
        <span className="sev sev-critical">Critical</span>
        <span>Anyone, even visitors who are not logged in, can read every row</span>
        <span className="status status-fixed"><Icon name="check" size={14} />Fixed</span>
      </div>
    </figure>
  );
}

export default function Landing({ user }) {
  const cta = user ? "#/app/new" : "#/signup";
  return (
    <div className="landing">
      <header className="site-nav container">
        <Logo />
        <nav className="site-nav-actions" aria-label="Account">
          {user ? (
            <a className="key key--primary key--sm" href="#/app/new">Open app</a>
          ) : (
            <>
              <a className="key key--sm" href="#/login">Log in</a>
              <a className="key key--primary key--sm" href="#/signup">Get started free</a>
            </>
          )}
        </nav>
      </header>

      <section className="hero">
        <AsciiField />
        <div className="container hero-grid">
          <div className="hero-copy">
            <h1>Can user A read user B’s data?</h1>
            <p className="lead">We test your app’s rules, write the fix, and prove it.</p>
            <div className="hero-actions">
              <a className="key key--primary" href={cta}>Check my app</a>
              <button type="button" className="key"
                onClick={() => document.getElementById("how").scrollIntoView({ behavior: "smooth" })}>
                How it works
              </button>
            </div>
          </div>
          <FixMapping />
        </div>
      </section>

      <section className="section container" aria-labelledby="checks-title">
        <div className="section-intro">
          <h2 id="checks-title">What we check</h2>
          <p className="lead">The problems AI builders and simple scanners most often miss, on Supabase and Firebase.</p>
        </div>
        <div className="ledger" role="table" aria-label="Checks">
          <div className="ledger-row ledger-head" role="row">
            <span role="columnheader">Check</span>
            <span role="columnheader">What it catches</span>
            <span role="columnheader">Found in our demo app</span>
          </div>
          {CHECKS.map((c) => (
            <div className={c.lit ? "ledger-row lit" : "ledger-row"} role="row" key={c.name}>
              <h3 role="cell">{c.name}</h3>
              <p role="cell">{c.catches}</p>
              <p role="cell" className="ledger-demo">{c.demo}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section container" id="how" aria-labelledby="how-title">
        <div className="section-intro">
          <h2 id="how-title">How it works</h2>
          <p className="lead">Free. No card needed.</p>
        </div>
        <ol className="ruler">
          {STEPS.map((s, i) => (
            <li className="ruler-step" key={s.title}>
              <span className="ruler-num">{i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="section container byok" aria-labelledby="ai-title">
        <div className="section-intro">
          <h2 id="ai-title">Bring your own AI</h2>
          <p className="lead">
            Paste a key from any of these providers and your report is explained in plain English by your own model.
            Free keys work too. Your key stays in your browser.
          </p>
        </div>
        <div className="key-tray" aria-label="Supported AI providers">
          {PROVIDERS.map((p) => <span className="key key--static" key={p}>{p}</span>)}
        </div>
      </section>

      <section className="closing graphite" aria-labelledby="closing-title">
        <AsciiField tone="graphite" quietLeft={0.55} />
        <div className="container closing-inner">
          <h2 id="closing-title">Ship with confidence.</h2>
          <p className="lead">Run your first check in under two minutes.</p>
          <a className="key key--primary" href={cta}>Get started free</a>
        </div>
      </section>

      <footer className="site-foot container">
        <Logo />
        <p>
          A check covers the tests listed in your report on the day they ran. It is not a guarantee that an app is
          secure. Only check apps you own or have written permission to test.
        </p>
      </footer>
    </div>
  );
}
