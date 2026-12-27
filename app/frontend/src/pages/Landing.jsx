// Public home page. Built to earn a cautious founder's trust without revealing internal architecture:
//   1 hero      your app works; can a stranger get in? + sample pre-launch inspection ticket
//   2 gap       working is not the same as locked (three sourced public facts)
//   3 ledger    five real risks before launch, and what you get back for each
//   4 checks    eight launch-review areas, no agent jargon or stack bragging
//   5 steps     share safely, watch it live, fix and verify
//   6 proof     no black box: unproven noise dropped + real before/after SQL fix
//   7 privacy   six accurate rules matching how the backend actually handles code and keys
//   8 price     why it is free right now (early beta with founders)
//   9 faq       the real objections founders have before uploading code
//  10 close + footer
// Every number has a public source next to it. No made-up figures. Layout and CSS stay unchanged.
import { useRef } from "react";
import AsciiField from "../components/AsciiField.jsx";
import { Icon, Logo } from "../components/ui.jsx";
import { InkFilter, Route, Scribble, Stamp, Thread, Tick, useReveal } from "../components/Texture.jsx";
import "../styles/landing.css";

const FACTS = [
  { num: "24,664", text: "Lovable apps handed database records to a visitor who was not logged in, out of 159,041 studied.",
    source: "Gennaro and Handelsblatt, Nov 2026", href: "https://lucagennaro.com/lovable-supabase-crissy-field-study",
    note: "Some tables may be public on purpose; it is not a confirmed leak count." },
  { num: "55.8%", text: "of 16,326 readable Supabase databases held personal user data.",
    source: "UpGuard, reported by TechCrunch, Sep 2026", href: "https://techcrunch.com/2026/09/25/some-supabase-customers-are-publicly-exposing-reams-of-peoples-data-to-the-web/" },
  { num: "2.3%", text: "of owners had fixed the hole a month after being told. A warning alone rarely gets it closed.",
    source: "MrBruh, via SamurEye", href: "https://mysamureye.com/vibe-coded-breaches/" },
];

const GAPS = [
  ["One user can read another user’s rows because a database rule is missing or left open.", "Every table reviewed, with a ready-to-run fix."],
  ["A private key ends up inside browser code where any visitor can copy it.", "Every secret found, masked, and listed with steps to replace it."],
  ["An AI feature or route runs without login or usage limits, straight on your bill.", "Unprotected routes flagged with what to lock down."],
  ["An outdated package carries a publicly known security flaw.", "Your exact versions checked so you know what to upgrade."],
  ["Rushed code makes the next small change quietly break something else.", "A short list of fragile spots worth cleaning up first."],
];

const CHECKS = [
  { name: "App map", role: "where data flows", text: "Finds login flows, public pages, routes, and tables before checking anything." },
  { name: "Secret keys", role: "code and browser", text: "Separates real exposed credentials from harmless placeholders in your files." },
  { name: "User isolation", role: "user A vs user B", text: "Reviews database rules and queries to see if accounts can cross into each other’s data." },
  { name: "Open routes", role: "login and limits", text: "Follows sensitive actions, webhooks, and AI routes for missing auth or rate limits." },
  { name: "Package risk", role: "known flaws", text: "Checks the library versions your app actually ships against public advisories." },
  { name: "Code fragility", role: "what breaks next", text: "Spots duplicated, tangled, or untested areas likely to cause launch regressions." },
  { name: "Evidence gate", role: "noise removed", text: "Challenges uncertain warnings and drops anything without matching code proof.", lit: true },
  { name: "Launch brief", role: "what to fix first", text: "Turns verified issues into plain English and your top three actions before shipping." },
];

const STEPS = [
  { title: "Share a copy safely", text: "Pick a public GitHub repo or upload a zip (leave out .env if you prefer). You control every option." },
  { title: "Watch every step live", text: "No black box. See what is checked, what gets dropped as noise, and what holds up." },
  { title: "Fix, then verify", text: "Apply the ranked fixes, then re-check so you know the hole is actually closed." },
];

const LOG_ROWS = [
  ["database", "finding", "migrations/001_init.sql  orders readable without login"],
  ["routes", "finding", "functions/ai-chat/index.ts  no login or usage limit"],
  ["secrets", "finding", "src/supabaseClient.js  private key sent to browser"],
  ["filter", "drop", "sample placeholder key  not a real credential"],
  ["filter", "drop", "unverified warning  quoted code not found in file"],
  ["report", "ready", "3 critical ranked first with exact fixes"],
];

const PRIVACY = [
  ["No write access to your GitHub", "Connecting GitHub only lets us list your public repos and verify your profile. We never ask for private repo access and cannot push, edit, or delete anything in your account."],
  ["Uploaded code is wiped right after", "Your zip is unpacked in a temporary folder solely to read it. The moment the check finishes — or even if it errors out halfway — both the folder and the zip are deleted."],
  ["We never run your project", "No packages are installed, no scripts are executed, and no servers are started. Nothing touches your live users, your database, or your billing."],
  ["Secrets and passwords stay covered", "Keys, tokens, and passwords are masked before deeper review or logs are saved. When you sign in, your password never even leaves your browser in plain text."],
  ["You control every single check", "Basic rule checks run without sending code out. Deeper reading is opt-in per check, any provider that may train on data asks for a second confirmation, and logs auto-delete after 14 days."],
  ["Start small, wipe everything anytime", "Not ready to share your main app? Start with a public repo or remove .env before zipping. Deleting your account removes all reports, checks, logs, uploads, saved keys, and sessions."],
];

const FAQ = [
  ["Why should I trust you with my source code?", "Don’t take a one-line answer for it — the full breakdown of what we can and cannot touch is in the trust section above. Before trying your main app, open your browser’s network tab and test with a public repo or a zip with .env removed."],
  ["Who is Check&Ship built for?", "Solo founders and small teams shipping fast with Lovable, Bolt, v0, Replit, or Cursor — especially right before launching, onboarding paying users, or sharing a link publicly."],
  ["Isn’t Lovable’s or Supabase’s built-in scan enough?", "Built-in scans catch surface warnings, like whether a rule exists. Check&Ship checks whether rules actually keep one user out of another’s data, works across tools beyond Lovable, drops false alarms, gives you the fix, and verifies it on re-check."],
  ["Do I need a key? What happens to it if I add one?", "No key is needed while we are in beta. If you prefer your own, it is sent once, stored encrypted on our server, never shown back in the browser, and you can delete it anytime. You can also turn off deeper code reading per check."],
  ["Can I wipe my account and reports later?", "Yes. Deleting your account removes your reports, check history, saved keys, and sessions."],
  ["Does a clean report mean my app can’t be hacked?", "No — and be careful with any tool that promises 100%. It means the checks we ran that day found nothing open. Every report states exactly what was tested and what was not."],
  ["Why is it free right now?", "We are in early beta working directly with founders. Honest feedback — including what felt confusing or fell short — helps make the checks sharper before paid plans begin."],
];

function HeroTicket() {
  // Real result of a check on our own demo app (app/demo-broken-app), which is broken on purpose.
  const rows = [["Exposed secrets", "private key in browser code"],
                ["Database access", "6 open or weak table rules"],
                ["Protected routes", "AI route callable without login"],
                ["Packages", "installed versions checked for flaws"],
                ["Code fragility", "risky areas flagged for cleanup"],
                ["Evidence gate", "every finding quotes real code"]];
  return (
    <figure className="ticket" aria-label="Sample pre-launch check on our own demo app">
      <div className="ticket-head">
        <span className="ticket-label">Sample pre-launch check</span>
        <span className="ticket-no">Demo app, broken on purpose</span>
      </div>
      <ol className="ticket-rows">
        {rows.map(([area, note]) => (
          <li key={area}><Tick /><span className="ticket-agent">{area}</span><span className="ticket-note">{note}</span></li>
        ))}
      </ol>
      <div className="ticket-foot">
        <span><b className="sev-critical">3 critical</b>, 5 high, 1 medium</span>
        <span className="ticket-fix">6 of 9 closed on re-check</span>
      </div>
      <Stamp id="hero-stamp" className="ticket-stamp" top="CHECK&SHIP" middle="CHECKED" bottom="BEFORE LAUNCH" />
    </figure>
  );
}

function Intro({ id, before, mark, after = "", lead }) {
  return (
    <div className="section-intro">
      <h2 id={id}>{before} <Scribble>{mark}</Scribble>{after}</h2>
      {lead && <p className="lead">{lead}</p>}
    </div>
  );
}

export default function Landing({ user }) {
  const root = useRef(null);
  useReveal(root);
  const cta = user ? "#/app/new" : "#/signup";
  const scrollTo = (id) => () => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
  return (
    <div className="landing" ref={root}>
      <InkFilter />
      <header className="site-nav container">
        <Logo />
        <nav className="site-links" aria-label="Sections">
          <button type="button" onClick={scrollTo("checks")}>What we check</button>
          <button type="button" onClick={scrollTo("how")}>How it works</button>
          <button type="button" onClick={scrollTo("privacy")}>Privacy</button>
          <button type="button" onClick={scrollTo("faq")}>Questions</button>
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

      <section className="hero container">
        <Thread start from="right" mark={0} />
        <div className="hero-copy">
          <h1>Your app works. <Scribble>Can a stranger get in?</Scribble></h1>
          <p className="lead">Before real users sign up, find exposed keys, open databases, and unprotected routes. Get exact fixes, then confirm they worked.</p>
          <div className="hero-actions">
            <a className="key key--primary" href={cta}>Check my app free</a>
            <button type="button" className="key" onClick={scrollTo("proof")}>See real proof</button>
          </div>
        </div>
        <HeroTicket />
      </section>

      <section className="section container" data-reveal aria-labelledby="gap-title">
        <Thread from="left" mark={1} />
        <Intro id="gap-title" before="Looking finished is not the same as" mark="being locked." lead="Apps built with Lovable, Bolt, v0, Replit, and Cursor ship fast. Most founders only learn what was open after someone else finds it." />
        <div className="facts">
          {FACTS.map((f) => (
            <figure className="fact" key={f.num}>
              <span className="fact-num">{f.num}</span>
              <p>{f.text}</p>
              <figcaption>
                <a href={f.href} target="_blank" rel="noreferrer">{f.source}</a>
                {f.note && <span className="fact-note">{f.note}</span>}
              </figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section className="section container" data-reveal aria-labelledby="miss-title">
        <Thread from="right" mark={2} />
        <Intro id="miss-title" before="Five quiet leaks." mark="Five clear answers." lead="Built for solo founders shipping on Supabase, Firebase, or a custom backend without a security engineer." />
        <div className="ledger2">
          <div className="ledger2-head"><span>What quietly ships open</span><span>What you get back</span></div>
          {GAPS.map(([miss, get]) => (
            <div className="ledger2-row" key={miss}>
              <p className="miss"><span className="x" aria-hidden="true">×</span>{miss}</p>
              <p className="get"><Tick />{get}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section container" id="checks" data-reveal aria-labelledby="checks-title">
        <Thread from="left" mark={3} />
        <Intro id="checks-title" before="Checked like a real launch review." mark="Zero guesswork."
          lead="Eight areas reviewed before you put your link in public. No vague scores, no walls of warnings." />
        <div className="tags">
          {CHECKS.map((c, i) => (
            <article className={`tag-card ${c.lit ? "lit" : ""}`} key={c.name} style={{ "--tilt": `${(i % 3 - 1) * 0.6}deg`, "--i": i }}>
              <span className="tag-hole" aria-hidden="true" />
              <h3>{c.name}</h3>
              <p className="tag-role">{c.role}</p>
              <p>{c.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="section container" id="how" data-reveal aria-labelledby="how-title">
        <Thread from="right" mark={0} />
        <Intro id="how-title" before="Share a copy." mark="Watch. Fix." lead="Free during beta. No card, no install, no production access needed." />
        <div className="route-wrap">
          <Route />
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li className="step" key={s.title} style={{ "--i": i }}>
                <span className="step-badge">{String(i + 1).padStart(2, "0")}</span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="section container" id="proof" data-reveal aria-labelledby="proof-title">
        <Thread from="left" mark={1} />
        <Intro id="proof-title" before="No black box." mark="Every line backed by proof."
          lead="Every warning quotes your real code, and anything unproven gets thrown out before you see it." />
        <div className="proof-grid">
          <figure className="terminal graphite" aria-label="Sample check log from our demo app showing verified findings and dropped noise">
            <figcaption className="terminal-head">Check log from our demo app</figcaption>
            <ol>
              {LOG_ROWS.map(([area, kind, text], i) => (
                <li key={text} style={{ "--i": i }}>
                  <span className="t-agent">{area}</span>
                  <span className={`t-kind ${kind === "drop" ? "t-drop" : ""}`}>{kind}</span>
                  <span className="t-text">{text}</span>
                </li>
              ))}
            </ol>
          </figure>
          <figure className="mapping graphite" aria-label="An open policy from our demo app and the fix Check&Ship suggested">
            <figcaption className="mapping-head"><span>public.orders</span><span className="mapping-source">suggested fix</span></figcaption>
            <div className="mapping-panes">
              <div className="mapping-pane">
                <span className="mapping-label">Before</span>
                <pre><code>{"create policy \"orders readable\"\n  on public.orders for select\n"}<span className="line-del">{"  using (true);"}</span></code></pre>
              </div>
              <div className="mapping-pane">
                <span className="mapping-label">After</span>
                <pre><code>{"create policy \"csh_orders_select_own\"\n  on public.orders for select\n  to authenticated\n"}<span className="line-add">{"  using ((select auth.uid()) = user_id);"}</span></code></pre>
              </div>
            </div>
            <div className="mapping-foot">
              <span className="sev sev-critical">Critical</span>
              <span>Anyone, even visitors who are not logged in, could read every order</span>
              <span className="status status-fixed"><Icon name="check" size={14} />Closed on re-check</span>
            </div>
          </figure>
        </div>
      </section>

      <section className="section container" id="privacy" data-reveal aria-labelledby="privacy-title">
        <Thread from="right" mark={2} />
        <Intro id="privacy-title" before="Why should you" mark="trust us" after=" with your code?"
          lead="If you have never heard of us, you should ask this first. Here is exactly what we can touch, what we cannot, and what happens to every file." />
        <ul className="privacy">
          {PRIVACY.map(([title, text], i) => (
            <li key={title} style={{ "--i": i }}><Icon name="lock" size={18} /><div><h3>{title}</h3><p>{text}</p></div></li>
          ))}
        </ul>
      </section>

      <section className="section container" data-reveal aria-labelledby="price-title">
        <Thread from="left" mark={3} />
        <div className="price">
          <div>
            <h2 id="price-title"><Scribble>Free</Scribble> for early founders.</h2>
            <p className="lead">No ads, no data selling, and no model training on your project. Run a check before you launch — honest feedback (including what missed or felt wrong) is the only price during beta.</p>
          </div>
          <div className="stub">
            <span className="stub-top">Early beta access</span>
            <span className="stub-price">$0</span>
            <span className="stub-sub">while in beta</span>
            <a className="key key--primary" href={cta}>Check my app</a>
            <Stamp id="stub-stamp" className="stub-stamp" top="CHECK&SHIP" middle="FREE" bottom="BETA" />
          </div>
        </div>
      </section>

      <section className="section container" id="faq" data-reveal aria-labelledby="faq-title">
        <Thread end from="right" />
        <div className="faq-wrap">
          <div className="faq-side">
            <h2 id="faq-title">Before you <Scribble>upload anything</Scribble></h2>
            <p className="lead">The honest answers cautious founders ask first.</p>
            <a className="key" href={cta}>Try on a test copy</a>
          </div>
          <div className="faq">
            {FAQ.map(([q, a], i) => (
              <details key={q} name="faq">
                <summary><span className="faq-num">{String(i + 1).padStart(2, "0")}</span><span className="faq-q">{q}</span><span className="faq-sign" aria-hidden="true" /></summary>
                <p>{a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="closing graphite" aria-labelledby="closing-title">
        <AsciiField tone="graphite" quietLeft={0.55} />
        <div className="container closing-inner">
          <h2 id="closing-title">Find it before launch day.</h2>
          <p className="lead">Start with a public repo or test copy. It takes a few minutes.</p>
          <a className="key key--primary" href={cta}>Check my app free</a>
        </div>
      </section>

      <footer className="site-foot">
        <div className="container foot-grid">
          <div className="foot-brand">
            <Logo />
            <p>Pre-launch safety checks for founders shipping fast. Clear findings, exact fixes, verified re-checks.</p>
          </div>
          <nav className="foot-col" aria-label="Product">
            <h3>Product</h3>
            <a href={cta}>New check</a>
            <a href={user ? "#/app/scans" : "#/signup"}>Your checks</a>
            <a href={user ? "#/app/live" : "#/signup"}>Two-user test</a>
          </nav>
          <nav className="foot-col" aria-label="Learn">
            <h3>Learn</h3>
            <button type="button" onClick={scrollTo("checks")}>What we check</button>
            <button type="button" onClick={scrollTo("how")}>How it works</button>
            <button type="button" onClick={scrollTo("privacy")}>Privacy</button>
            <button type="button" onClick={scrollTo("faq")}>Questions</button>
          </nav>
          <nav className="foot-col" aria-label="Account">
            <h3>Account</h3>
            {user ? <a href="#/app/new">Open app</a> : <><a href="#/login">Log in</a><a href="#/signup">Sign up free</a></>}
          </nav>
        </div>
        <div className="container foot-mast-wrap">
          <div className="foot-mast" role="img" aria-label="Check&Ship">
            {"Check&Ship".split("").map((ch, i) => (
              <span className={`mast-l ${ch === "&" ? "mast-amp" : ""}`} key={i} style={{ "--i": i }} aria-hidden="true">
                <span>{ch}</span>
              </span>
            ))}
          </div>
        </div>
        <div className="container foot-legal">
          <p>A check covers the tests listed in your report on the day they ran. It is not a guarantee that an app is
            secure. Only check apps you own or have written permission to test.</p>
          <p>© 2026 Check&amp;Ship</p>
        </div>
      </footer>
    </div>
  );
}
