// Public home page: what Check&Ship does, and the way in.
import { Icon, Logo } from "../components/ui.jsx";

const CHECKS = [
  { icon: "users", title: "Two-user test", text: "Logged in as test user A, can we read or change test user B's rows? We prove the rules really block access." },
  { icon: "database", title: "Database rules", text: "Supabase RLS policies and Firebase rules, including rules that exist but are too open." },
  { icon: "lock", title: "Secret keys", text: "Full-power keys hiding in the code that ships to every visitor's browser." },
  { icon: "bolt", title: "AI and payments", text: "AI endpoints anyone can call with no spending cap, and Stripe webhooks that skip the signature check." },
];

const STEPS = [
  { title: "Upload or link your code", text: "A zip or a public GitHub repo. We delete your code right after the check." },
  { title: "Get a plain-English report", text: "What is wrong, why it matters, and the exact fix, ranked by severity." },
  { title: "Apply the fix and re-check", text: "We write the database fix for you, then prove it closed the hole." },
];

const PROVIDERS = ["Claude", "Gemini", "OpenAI", "Groq", "OpenRouter"];

export default function Landing({ user }) {
  const cta = user ? "#/app/new" : "#/signup";
  return (
    <div className="landing">
      <nav className="landing-nav">
        <Logo />
        <div className="landing-nav-links">
          {user ? (
            <a className="btn btn-primary btn-sm" href="#/app/new">Open app</a>
          ) : (
            <>
              <a className="btn btn-ghost btn-sm" href="#/login">Log in</a>
              <a className="btn btn-primary btn-sm" href="#/signup">Get started free</a>
            </>
          )}
        </div>
      </nav>

      <section className="hero">
        <span className="eyebrow"><Icon name="sparkle" size={14} /> Free launch safety check</span>
        <h1>Can one user of your app <span className="accent">see another user's data?</span></h1>
        <p className="hero-sub">
          Apps built with Lovable, Bolt, v0, Replit or Cursor often launch with database rules that are missing or
          too open. Check&amp;Ship finds the holes, writes the fix, and proves it works.
        </p>
        <div className="hero-actions">
          <a className="btn btn-primary btn-lg" href={cta}>
            <span>Check my app</span><Icon name="arrow" />
          </a>
          <button className="btn btn-ghost btn-lg"
            onClick={() => document.getElementById("how").scrollIntoView({ behavior: "smooth" })}>
            How it works
          </button>
        </div>
        <ul className="hero-points">
          <li><Icon name="check" size={16} /> No card needed</li>
          <li><Icon name="check" size={16} /> Supabase and Firebase</li>
          <li><Icon name="check" size={16} /> Your code is deleted after the check</li>
        </ul>

        <div className="hero-preview" aria-hidden="true">
          <div className="preview-head">
            <span className="dot" /><span className="dot" /><span className="dot" />
            <span className="preview-title">Launch Safety Check · my-lovable-app</span>
          </div>
          <div className="preview-body">
            <p className="preview-headline">We found 3 critical, 5 high, 1 medium issues. After the fixes, 6 of 9 passed the re-check.</p>
            {[
              ["critical", "The 'notes' table has no security rules (RLS is off)", "fixed"],
              ["critical", "Supabase secret key is in code that ships to the browser", "open"],
              ["high", "In the 'profiles' table, any logged-in user can read every row", "fixed"],
            ].map(([level, title, status]) => (
              <div className="preview-row" key={title}>
                <span className={`badge sev-${level}`}>{level}</span>
                <span className="preview-text">{title}</span>
                <span className={`badge status-${status}`}>{status === "fixed" ? "Fixed" : "Open"}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <h2>What we check</h2>
        <p className="section-sub">The problems that AI builders and simple scanners most often miss.</p>
        <div className="grid-4">
          {CHECKS.map((c) => (
            <article className="feature" key={c.title}>
              <span className="feature-icon"><Icon name={c.icon} size={20} /></span>
              <h3>{c.title}</h3>
              <p>{c.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="section" id="how">
        <h2>How it works</h2>
        <div className="steps">
          {STEPS.map((s, i) => (
            <article className="step" key={s.title}>
              <span className="step-num">{i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="section byok">
        <div>
          <h2>Bring your own AI</h2>
          <p className="section-sub">
            Paste a key from any of these providers and the report is explained in plain English by your own model.
            Free keys work too. Your key stays in your browser.
          </p>
        </div>
        <div className="provider-list">
          {PROVIDERS.map((p) => <span className="provider-pill" key={p}>{p}</span>)}
        </div>
      </section>

      <section className="cta-band">
        <h2>Ship with confidence.</h2>
        <p>Run your first check in under two minutes.</p>
        <a className="btn btn-light btn-lg" href={cta}><span>Get started free</span><Icon name="arrow" /></a>
      </section>

      <footer className="landing-foot">
        <Logo />
        <p>
          A check covers the tests listed in your report on the day they ran. It is not a guarantee that an app is
          secure. Only check apps you own or have written permission to test.
        </p>
      </footer>
    </div>
  );
}
