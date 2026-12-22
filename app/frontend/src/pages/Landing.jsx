// Public home page. One message per section, in this order:
//   1 hero      AI built it; nobody checked the locks; we do, with proof and fixes
//   2 gap       working is not the same as locked (three sourced facts)
//   3 ledger    the five holes AI leaves open, and what you get back for each
//   4 team      eight specialists, one skeptic keeps them honest
//   5 steps     paste a link, watch, fix
//   6 proof     no black box: every move on the record, every finding quotes your code
//   7 privacy   your code is read, never kept
//   8 price     free while in beta
//   9 faq       the doubts a founder has before pasting a link
//  10 close + footer
// Every number has a public source next to it. No made-up figures. Marks and the background pattern
// are drawn in code (components/Texture.jsx); motion is in landing.css and stops for reduced motion.
import { useRef } from "react";
import AsciiField from "../components/AsciiField.jsx";
import { Icon, Logo } from "../components/ui.jsx";
import { InkFilter, Route, Scribble, Stamp, Thread, Tick, useReveal } from "../components/Texture.jsx";
import "../styles/landing.css";

const FACTS = [
  { num: "24,664", text: "Lovable apps handed database records to a visitor who was not logged in, out of 159,041 studied.",
    source: "Gennaro and Handelsblatt, Nov 2026", href: "https://lucagennaro.com/lovable-supabase-crissy-field-study",
    note: "Some tables may be public on purpose; it is not a confirmed leak count." },
  { num: "55.8%", text: "of 16,326 readable Supabase databases held personal data.",
    source: "UpGuard, reported by TechCrunch, Sep 2026", href: "https://techcrunch.com/2026/09/25/some-supabase-customers-are-publicly-exposing-reams-of-peoples-data-to-the-web/" },
  { num: "2.3%", text: "of owners had fixed the hole a month after being told about it.",
    source: "MrBruh, via SamurEye", href: "https://mysamureye.com/vibe-coded-breaches/" },
];

const GAPS = [
  ["Database rules switched off, or set to “true”.", "Every table checked, and the SQL fix written for you."],
  ["Secret keys shipped to every visitor’s browser.", "Every key found, masked, with steps to replace it."],
  ["AI endpoints anyone can call, on your bill.", "Every route traced: login, owner check, usage limit."],
  ["Packages with known security holes.", "Every version checked against the public OSV database."],
  ["Copy-pasted code nobody dares to touch.", "Duplication, complexity and tests, measured."],
];

const AGENTS = [
  { name: "Scout", role: "maps the app first", text: "Finds where requests come in and where data lives, then briefs the others." },
  { name: "Secrets", role: "keys and passwords", text: "Tells a live key from a placeholder, in code and in the built site." },
  { name: "Access control", role: "user A against user B", text: "Reads every database rule and query. Can one user reach another’s rows?" },
  { name: "App security", role: "follows each request", text: "Login, ownership, injection, webhooks and AI endpoints with no limit." },
  { name: "Dependencies", role: "known holes", text: "Your exact package versions, checked against OSV.dev." },
  { name: "Code quality", role: "health check", text: "Copy-paste, tangled functions, missing tests: the few fixes worth making." },
  { name: "Verifier", role: "the skeptic", text: "Tries to prove every finding wrong. No real quote from your code, no finding.", lit: true },
  { name: "Writer", role: "plain English", text: "Turns what survives into calm sentences and your top three actions." },
];

const STEPS = [
  { title: "Paste a link", text: "A public GitHub repo or a zip. You choose whether the AI may read it." },
  { title: "Watch them work", text: "Every file opened, every search, every verdict, live." },
  { title: "Fix and re-check", text: "Ranked findings, the database fix written for you, and a re-check that proves it." },
];

const TRACE = [
  ["scout", "list", "supabase/  3 files"],
  ["access", "read", "migrations/001_init.sql  lines 1 to 48"],
  ["app sec", "read", "functions/ai-chat/index.ts  lines 1 to 15"],
  ["secrets", "search", "sb_secret_  1 hit"],
  ["verifier", "drop", "quoted code not found in the file"],
  ["writer", "submit", "headline and 3 actions"],
];

const PRIVACY = [
  ["You decide", "AI reads code only when you tick the box. Untick it and only rule checks run."],
  ["Masked first", "Keys and passwords are hidden before any model sees a line."],
  ["Deleted after", "Your code lives in a temporary folder for the check, then it is gone."],
  ["Never run", "We read your code. We never install or run it, and never touch production."],
  ["Your AI, your terms", "Bring your own key. Providers that may train on data need a second yes."],
  ["Staging only", "Live tests run only on a staging project you prove you own."],
];

const FAQ = [
  ["Who is this for?", "Founders who built with Lovable, Bolt, v0, Replit or Cursor and are about to launch, raise money or sign a customer."],
  ["What happens to my code?", "It is unpacked in a temporary folder, read, and deleted when the check ends. We never run it."],
  ["Does the AI see my secrets?", "No. Keys, tokens and passwords are masked before any model reads a line, and the AI reads code only if you tick the box for that check."],
  ["Do I need an AI key?", "No. Our free AI runs the agents. Prefer your own? Add a Claude, OpenAI, Gemini, Groq or OpenRouter key in AI settings; it stays in your browser."],
  ["How is this different from a scanner?", "A scanner matches patterns and stops. Our agents read the code around each match, follow requests to the database, and a skeptic removes anything it cannot prove."],
  ["Does a clean report mean my app is safe?", "No. It means the checks we ran found nothing that day. The report lists exactly what was tested and what was not."],
  ["What does it cost?", "Nothing while we are in beta."],
];

function HeroTicket() {
  // Real result of a check on our own demo app (app/demo-broken-app), which is broken on purpose.
  const rows = [["Scout", "5 files mapped, Supabase backend"], ["Secrets", "secret key in browser code"],
                ["Access control", "6 database rule problems"], ["App security", "AI endpoint without login"],
                ["Dependencies", "checked on OSV.dev"], ["Verifier", "every finding quotes real code"]];
  return (
    <figure className="ticket" aria-label="A check on our own demo app">
      <div className="ticket-head">
        <span className="ticket-label">Inspection ticket</span>
        <span className="ticket-no">No. 0042, your-broken-app</span>
      </div>
      <ol className="ticket-rows">
        {rows.map(([agent, note]) => (
          <li key={agent}><Tick /><span className="ticket-agent">{agent}</span><span className="ticket-note">{note}</span></li>
        ))}
      </ol>
      <div className="ticket-foot">
        <span><b className="sev-critical">3 critical</b>, 5 high, 1 medium</span>
        <span className="ticket-fix">6 of 9 fixed on re-check</span>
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
          <button type="button" onClick={scrollTo("agents")}>Agents</button>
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
          <h1>AI built it. <Scribble>Who checked the locks?</Scribble></h1>
          <p className="lead">Seven agents read your code, prove every problem, and write the fixes.</p>
          <div className="hero-actions">
            <a className="key key--primary" href={cta}>Check my app free</a>
            <button type="button" className="key" onClick={scrollTo("proof")}>See the proof</button>
          </div>
        </div>
        <HeroTicket />
      </section>

      <section className="section container" data-reveal aria-labelledby="gap-title">
        <Thread from="left" mark={1} />
        <Intro id="gap-title" before="Working is not the same as" mark="locked." lead="AI builders make apps that run. Nobody is paid to check who else can get in." />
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
        <Intro id="miss-title" before="Five holes AI leaves open." mark="Five answers back." lead="Built for apps from Lovable, Bolt, v0, Replit and Cursor, on Supabase, Firebase or your own server." />
        <div className="ledger2">
          <div className="ledger2-head"><span>What AI often ships</span><span>What you get back</span></div>
          {GAPS.map(([miss, get]) => (
            <div className="ledger2-row" key={miss}>
              <p className="miss"><span className="x" aria-hidden="true">×</span>{miss}</p>
              <p className="get"><Tick />{get}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="section container" id="agents" data-reveal aria-labelledby="agents-title">
        <Thread from="left" mark={3} />
        <Intro id="agents-title" before="Eight specialists." mark="One skeptic" after=" keeps them honest."
          lead="Five check your code at the same time. The verifier throws out anything it cannot prove." />
        <div className="tags">
          {AGENTS.map((a, i) => (
            <article className={`tag-card ${a.lit ? "lit" : ""}`} key={a.name} style={{ "--tilt": `${(i % 3 - 1) * 0.6}deg`, "--i": i }}>
              <span className="tag-hole" aria-hidden="true" />
              <h3>{a.name}</h3>
              <p className="tag-role">{a.role}</p>
              <p>{a.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="section container" id="how" data-reveal aria-labelledby="how-title">
        <Thread from="right" mark={0} />
        <Intro id="how-title" before="Paste a link." mark="Watch. Fix." lead="Free while in beta. No card, no setup, a few minutes." />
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
        <Intro id="proof-title" before="No black box." mark="Every move on the record."
          lead="Watch each agent open files and decide. Every finding quotes your real code." />
        <div className="proof-grid">
          <figure className="terminal graphite" aria-label="Part of an agent trace from our demo app">
            <figcaption className="terminal-head">Agent trace from our demo app</figcaption>
            <ol>
              {TRACE.map(([agent, kind, text], i) => (
                <li key={text} style={{ "--i": i }}><span className="t-agent">{agent}</span><span className={`t-kind t-${kind}`}>{kind}</span><span className="t-text">{text}</span></li>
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

      <section className="section container" id="privacy" data-reveal aria-labelledby="privacy-title">
        <Thread from="right" mark={2} />
        <Intro id="privacy-title" before="Your code is read," mark="never kept." lead="Rules written into the product, not promises on a page." />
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
            <h2 id="price-title"><Scribble>Free</Scribble> while in beta.</h2>
            <p className="lead">Every agent, every fix, every re-check. Use our AI or bring your own key.</p>
          </div>
          <div className="stub">
            <span className="stub-top">Admit one app</span>
            <span className="stub-price">$0</span>
            <span className="stub-sub">per check, during beta</span>
            <a className="key key--primary" href={cta}>Check my app</a>
            <Stamp id="stub-stamp" className="stub-stamp" top="CHECK&SHIP" middle="FREE" bottom="BETA" />
          </div>
        </div>
      </section>

      <section className="section container" id="faq" data-reveal aria-labelledby="faq-title">
        <Thread end from="right" />
        <div className="faq-wrap">
          <div className="faq-side">
            <h2 id="faq-title">Before you <Scribble>paste a link</Scribble></h2>
            <p className="lead">The questions founders ask us first.</p>
            <a className="key" href={cta}>Try it on your app</a>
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
          <h2 id="closing-title">Ship it. Then sleep well.</h2>
          <p className="lead">Your first check takes a few minutes.</p>
          <a className="key key--primary" href={cta}>Check my app free</a>
        </div>
      </section>

      <footer className="site-foot">
        <div className="container foot-grid">
          <div className="foot-brand">
            <Logo />
            <p>Launch checks for apps built with AI. Agents read your code; you get proof and fixes.</p>
          </div>
          <nav className="foot-col" aria-label="Product">
            <h3>Product</h3>
            <a href={cta}>New check</a>
            <a href={user ? "#/app/scans" : "#/signup"}>Agent runs</a>
            <a href={user ? "#/app/live" : "#/signup"}>Two-user test</a>
          </nav>
          <nav className="foot-col" aria-label="Learn">
            <h3>Learn</h3>
            <button type="button" onClick={scrollTo("agents")}>The agents</button>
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
