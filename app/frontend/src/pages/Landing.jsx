// Public home page. Story: your AI built it -> what it usually leaves open -> what you get ->
// meet the agents -> watch them work -> proof -> privacy -> price -> questions -> start.
// Textures are ours and drawn in code (see components/Texture.jsx): paper grain, ink stamps,
// shipping tags, ticket stubs, a hand-drawn underline and the dotted inspection route.
// Every number on this page has a public source linked next to it. No made-up figures.
import AsciiField from "../components/AsciiField.jsx";
import { Icon, Logo } from "../components/ui.jsx";
import { InkFilter, Route, Scribble, Stamp, Tick } from "../components/Texture.jsx";
import "../styles/landing.css";

const FACTS = [
  { num: "24,664", text: "Lovable apps answered with database records to a visitor who was not logged in, out of 159,041 projects studied.",
    source: "Gennaro / Handelsblatt, Nov 2026", href: "https://lucagennaro.com/lovable-supabase-crissy-field-study",
    note: "Some tables may be public on purpose. It is not a confirmed leak count." },
  { num: "55.8%", text: "of 16,326 Supabase databases with readable tables held personal data.",
    source: "UpGuard via TechCrunch, Sep 2026", href: "https://techcrunch.com/2026/09/25/some-supabase-customers-are-publicly-exposing-reams-of-peoples-data-to-the-web/" },
  { num: "2.3%", text: "of app owners had fixed the hole a month after a researcher told them about it.",
    source: "MrBruh via SamurEye", href: "https://mysamureye.com/vibe-coded-breaches/" },
];

const GAPS = [
  ["Database rules switched off or set to “true”, so any visitor can read every row.",
   "Every table checked: who can read, add, change and delete, with the exact SQL fix written for you."],
  ["Secret keys pasted into code that ships to every visitor’s browser.",
   "Keys found in code, settings files and the built site, masked, with how to rotate them."],
  ["AI and email endpoints anyone can call in a loop, on your bill.",
   "Each server route traced from request to database: login check, owner check, usage limit."],
  ["Packages with known security holes, quietly installed by the generator.",
   "Every package version checked against the public OSV database, ranked by whether your app really uses it."],
  ["Copy-pasted blocks and 250-line components nobody can safely change.",
   "Duplication, complexity, tests and coverage, measured like a code-quality scanner."],
];

const AGENTS = [
  { name: "Scout", role: "Maps the app", text: "Reads the repo first: what the app does, where requests come in, where data lives, which files each specialist should open.", tag: "MAP" },
  { name: "Secrets", role: "Keys & passwords", text: "Pattern search for 15 kinds of keys, then reads around each hit to tell a live key from a placeholder.", tag: "KEYS" },
  { name: "Access control", role: "User A vs user B", text: "Supabase RLS, Firebase rules, ORM models and the code that queries them. Can one user reach another’s rows?", tag: "RLS" },
  { name: "App security", role: "Server code paths", text: "Follows each route: login, ownership, injection, webhooks, file uploads, AI endpoints without limits.", tag: "API" },
  { name: "Dependencies", role: "Known holes", text: "Exact versions from your lockfiles, checked against OSV.dev. Dev-only tools ranked lower.", tag: "PKG" },
  { name: "Code quality", role: "Sonar-style health", text: "Copy-paste, function complexity, tests and coverage, with the few changes worth making first.", tag: "QA" },
  { name: "Verifier", role: "The skeptic", text: "Tries to prove every finding wrong. If the quoted code is not really in your repo, the finding is thrown out.", tag: "PROOF", lit: true },
  { name: "Writer", role: "Plain English", text: "Turns what is left into calm sentences a non-coder understands, and your top three actions.", tag: "REPORT" },
];

const STEPS = [
  { title: "Paste a GitHub link or drop a zip", text: "Public repos or a zip of your project. Tick whether the AI agents may read the code." },
  { title: "Watch the agents work, live", text: "Every file they open, every search, every verdict, as it happens. Nothing hidden behind a spinner." },
  { title: "Get the fixes, then re-check", text: "A report ranked by severity, the database fix written for you, and a re-check that proves it closed the hole." },
];

const TRACE = [
  ["scout", "list", "supabase/  → 3 files"],
  ["access_control", "read", "supabase/migrations/001_init.sql  1–48"],
  ["app_security", "read", "supabase/functions/ai-chat/index.ts  1–15"],
  ["secrets", "search", "sb_secret_|service_role  → 1 hit"],
  ["verifier", "note", "dropped 1 finding: the quoted code is not in the file"],
  ["writer", "AI call", "→ submit · headline + 3 actions"],
];

const PRIVACY = [
  ["You decide", "The AI agents read code only when you tick the box for that check. Untick it and only the rule checks run."],
  ["Masked first", "Keys, tokens and passwords are masked before any AI model sees a single line."],
  ["Deleted after", "Your code lives in a temporary folder for the length of the check, then it is deleted."],
  ["Never run", "We read your code. We never install or run it, and we never touch production."],
  ["Your AI, your terms", "Bring your own key. Providers that may train on data need a second, explicit yes."],
  ["Live tests on staging only", "The two-user test runs only on a staging project you prove you own."],
];

const FAQ = [
  ["Who is this for?", "Founders who built an app with Lovable, Bolt, v0, Replit or Cursor and want to launch, raise or sign a customer without a hidden hole in the database rules."],
  ["Is my code safe with you?", "Your code is unpacked into a temporary folder, read, and deleted when the check ends. Secrets are masked before the AI sees anything, and the agents only read: they never run your code."],
  ["Do I need an AI key?", "No. Our free AI runs the agents when it is available. You can add your own key (Claude, OpenAI, Gemini, Groq or OpenRouter) in AI settings; it stays in your browser."],
  ["How is this different from a scanner?", "A scanner matches patterns. Our agents also read the code around each match, follow requests from route to database, and a skeptic agent removes findings it cannot prove."],
  ["Does a clean report mean my app is secure?", "No. It means the checks we ran found nothing on that day. The report lists exactly what was and was not tested."],
  ["What does it cost?", "The check is free while we are in beta. A human-reviewed launch review with a video walkthrough is coming later; the free check stays."],
];

function HeroTicket() {
  // Real result of a check on our own demo app (app/demo-broken-app), which is broken on purpose.
  const rows = [["Scout", "mapped 5 files, Supabase backend"], ["Secrets", "secret key in browser code"],
                ["Access control", "6 database rule problems"], ["App security", "AI endpoint without login"],
                ["Dependencies", "packages checked on OSV.dev"], ["Verifier", "every finding quotes real code"]];
  return (
    <figure className="ticket" aria-label="A check on our own demo app">
      <div className="ticket-head">
        <span className="ticket-label">INSPECTION TICKET</span>
        <span className="ticket-no">No. 0042 · demo-broken-app</span>
      </div>
      <ol className="ticket-rows">
        {rows.map(([agent, note]) => (
          <li key={agent}><Tick /><span className="ticket-agent">{agent}</span><span className="ticket-note">{note}</span></li>
        ))}
      </ol>
      <div className="ticket-foot">
        <span><b className="sev-critical">3 critical</b> · 5 high · 1 medium</span>
        <span className="ticket-fix">6 of 9 fixed on re-check</span>
      </div>
      <Stamp className="ticket-stamp" top="CHECK&SHIP" middle="CHECKED" bottom="BEFORE LAUNCH" />
    </figure>
  );
}

export default function Landing({ user }) {
  const cta = user ? "#/app/new" : "#/signup";
  const scrollTo = (id) => () => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  return (
    <div className="landing grain">
      <InkFilter />
      <header className="site-nav container">
        <Logo />
        <nav className="site-links" aria-label="Sections">
          <button type="button" onClick={scrollTo("agents")}>Agents</button>
          <button type="button" onClick={scrollTo("how")}>How it works</button>
          <button type="button" onClick={scrollTo("privacy")}>Privacy</button>
          <button type="button" onClick={scrollTo("faq")}>FAQ</button>
        </nav>
        <nav className="site-nav-actions" aria-label="Account">
          {user ? (
            <a className="key key--primary key--sm" href="#/app/new">Open app</a>
          ) : (
            <>
              <a className="key key--sm" href="#/login">Log in</a>
              <a className="key key--primary key--sm" href="#/signup">Check my app</a>
            </>
          )}
        </nav>
      </header>

      {/* 1. Hero */}
      <section className="hero container">
        <div className="hero-copy">
          <p className="eyebrow"><span className="eyebrow-dot" />Launch safety check for AI-built apps</p>
          <h1>Your AI built the app. <Scribble>Who checked the locks?</Scribble></h1>
          <p className="lead">
            Seven AI agents read your code like a careful security reviewer: open database rules, leaked keys,
            unguarded endpoints, risky packages. You get proof, the fixes, and a re-check, in plain English,
            before your users find the holes.
          </p>
          <div className="hero-actions">
            <a className="key key--primary" href={cta}>Check my app free</a>
            <button type="button" className="key" onClick={scrollTo("proof")}>See what you get</button>
          </div>
          <p className="hero-small">Lovable · Bolt · v0 · Replit · Cursor · Supabase · Firebase · Express · Next.js · Python</p>
        </div>
        <HeroTicket />
      </section>

      {/* 2. The gap */}
      <section className="section container" aria-labelledby="gap-title">
        <div className="section-intro">
          <h2 id="gap-title">It works on your screen. That is not the same as safe.</h2>
          <p className="lead">AI builders are brilliant at making things work. They are not paid to check who else can get in.</p>
        </div>
        <div className="facts">
          {FACTS.map((f) => (
            <figure className="fact" key={f.num}>
              <span className="fact-num">{f.num}</span>
              <p>{f.text}</p>
              <figcaption>
                <a href={f.href} target="_blank" rel="noreferrer">{f.source}</a>
                {f.note && <span className="muted"> · {f.note}</span>}
              </figcaption>
            </figure>
          ))}
        </div>
      </section>

      {/* 3. Missing vs getting */}
      <section className="section container" aria-labelledby="miss-title">
        <div className="section-intro">
          <h2 id="miss-title">What your app is probably missing, and what you get back</h2>
          <p className="lead">The same five gaps show up again and again in AI-generated apps. Each one has an answer in your report.</p>
        </div>
        <div className="ledger2">
          <div className="ledger2-head"><span>What AI builders often ship</span><span>What Check&amp;Ship gives you</span></div>
          {GAPS.map(([miss, get]) => (
            <div className="ledger2-row" key={miss}>
              <p className="miss"><span className="x" aria-hidden="true">×</span>{miss}</p>
              <p className="get"><Tick />{get}</p>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Agents */}
      <section className="section container" id="agents" aria-labelledby="agents-title">
        <div className="section-intro">
          <h2 id="agents-title">Meet the team that reads your code</h2>
          <p className="lead">Narrow specialists beat one giant prompt. Five work in parallel, a skeptic checks their work, a writer explains it.</p>
        </div>
        <div className="tags">
          {AGENTS.map((a, i) => (
            <article className={`tag-card ${a.lit ? "lit" : ""}`} key={a.name} style={{ "--tilt": `${(i % 3 - 1) * 0.6}deg` }}>
              <span className="tag-hole" aria-hidden="true" />
              <span className="tag-code">{a.tag}</span>
              <h3>{a.name}</h3>
              <p className="tag-role">{a.role}</p>
              <p>{a.text}</p>
            </article>
          ))}
        </div>
      </section>

      {/* 5. How it works */}
      <section className="section container" id="how" aria-labelledby="how-title">
        <div className="section-intro">
          <h2 id="how-title">Three steps. A few minutes. No setup.</h2>
          <p className="lead">Free while in beta. No card needed.</p>
        </div>
        <div className="route-wrap">
          <Route />
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li className="step" key={s.title}>
                <span className="step-badge">{String(i + 1).padStart(2, "0")}</span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 6. Watch them work + proof */}
      <section className="section container" id="proof" aria-labelledby="proof-title">
        <div className="section-intro">
          <h2 id="proof-title">See every move. Get proof, not opinions.</h2>
          <p className="lead">Each agent’s files, searches and verdicts are recorded and shown to you live. Every finding quotes the real lines of code.</p>
        </div>
        <div className="proof-grid">
          <figure className="terminal graphite" aria-label="Part of an agent trace from our demo app">
            <figcaption className="terminal-head"><span className="dots" aria-hidden="true"><i /><i /><i /></span>agent trace · demo-broken-app</figcaption>
            <ol>
              {TRACE.map(([agent, kind, text]) => (
                <li key={text}><span className="t-agent">{agent}</span><span className={`t-kind t-${kind.replace(" ", "")}`}>{kind}</span><span className="t-text">{text}</span></li>
              ))}
            </ol>
          </figure>
          <figure className="mapping graphite" aria-label="An open policy from our demo app and the fix Check&Ship wrote">
            <figcaption className="mapping-head"><span>public.orders</span><span className="mapping-source">fix written by the agents</span></figcaption>
            <div className="mapping-panes">
              <div className="mapping-pane">
                <span className="mapping-label">Your policy</span>
                <pre><code>{"create policy \"orders readable\"\n  on public.orders for select\n"}<span className="line-del">{"  using (true);"}</span></code></pre>
              </div>
              <div className="mapping-pane">
                <span className="mapping-label">Our fix</span>
                <pre><code>{"create policy \"csh_orders_select_own\"\n  on public.orders for select\n  to authenticated\n"}<span className="line-add">{"  using ((select auth.uid()) = user_id);"}</span></code></pre>
              </div>
            </div>
            <div className="mapping-foot">
              <span className="sev sev-critical">Critical</span>
              <span>Anyone, even visitors who are not logged in, could read every order</span>
              <span className="status status-fixed"><Icon name="check" size={14} />Fixed on re-check</span>
            </div>
          </figure>
        </div>
      </section>

      {/* 7. Privacy */}
      <section className="section container" id="privacy" aria-labelledby="privacy-title">
        <div className="section-intro">
          <h2 id="privacy-title">Built to be trusted with your code</h2>
          <p className="lead">Security checks should not create new security problems. These are rules in the code, not promises on a page.</p>
        </div>
        <ul className="privacy">
          {PRIVACY.map(([title, text]) => (
            <li key={title}><Icon name="lock" size={18} /><div><h3>{title}</h3><p>{text}</p></div></li>
          ))}
        </ul>
      </section>

      {/* 8. Price */}
      <section className="section container" aria-labelledby="price-title">
        <div className="price">
          <div>
            <h2 id="price-title">Free while in beta</h2>
            <p className="lead">Every agent, every report, the fixes and the re-check. Use our free AI or bring your own key.</p>
          </div>
          <div className="stub">
            <span className="stub-top">ADMIT ONE APP</span>
            <span className="stub-price">$0</span>
            <span className="stub-sub">per check, during beta</span>
            <a className="key key--primary" href={cta}>Check my app</a>
          </div>
        </div>
      </section>

      {/* 9. FAQ */}
      <section className="section container" id="faq" aria-labelledby="faq-title">
        <div className="section-intro"><h2 id="faq-title">Questions founders ask</h2></div>
        <div className="faq">
          {FAQ.map(([q, a]) => (
            <details key={q}><summary>{q}</summary><p>{a}</p></details>
          ))}
        </div>
      </section>

      {/* 10. Close */}
      <section className="closing graphite" aria-labelledby="closing-title">
        <AsciiField tone="graphite" quietLeft={0.55} />
        <div className="container closing-inner">
          <h2 id="closing-title">Ship it. Then sleep well.</h2>
          <p className="lead">Run your first check in a few minutes. Watch the agents work while you wait.</p>
          <a className="key key--primary" href={cta}>Check my app free</a>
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
