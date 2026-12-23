// The app shell: who is logged in, which page to show, and the sidebar layout.
import { useEffect, useState } from "react";
import { api } from "./lib/api.js";
import { go, useRoute } from "./lib/router.js";
import { Icon, Logo } from "./components/ui.jsx";
import Landing from "./pages/Landing.jsx";
import Auth from "./pages/Auth.jsx";
import NewCheck from "./pages/NewCheck.jsx";
import Scan from "./pages/Scan.jsx";
import LiveTest from "./pages/LiveTest.jsx";
import Reports from "./pages/Reports.jsx";
import ReportView from "./pages/ReportView.jsx";
import Settings from "./pages/Settings.jsx";

const NAV = [
  { path: "/app/new", label: "New check", icon: "plus" },
  { path: "/app/scans", label: "Agent runs", icon: "bolt" },
  { path: "/app/reports", label: "Reports", icon: "file" },
  { path: "/app/live", label: "Two-user test", icon: "users" },
  { path: "/app/settings", label: "Settings", icon: "key" },
];

// "#/login?oauth_error=..." -> ["/login", URLSearchParams]. Only short, non-secret messages travel this way.
function splitRoute(route) {
  const [path, search = ""] = route.split("?");
  return [path, new URLSearchParams(search)];
}

function Redirect({ to }) {
  useEffect(() => go(to), [to]);
  return null;
}

function pageFor(route, props) {
  const scanId = route.match(/^\/app\/scans\/([a-f0-9]{32})$/)?.[1];
  const reportId = route.match(/^\/app\/reports\/([a-f0-9]{32})$/)?.[1];
  if (scanId) return <Scan id={scanId} />;
  if (reportId) return <ReportView id={reportId} />;
  if (route === "/app/scans") return <Reports runs />;
  if (route === "/app/live") return <LiveTest />;
  if (route === "/app/reports") return <Reports />;
  if (route === "/app/settings") return <Settings {...props} />;
  return <NewCheck {...props} />;
}

// Before 2026-12-23 the AI key was kept in this browser. It now lives on the server, encrypted;
// remove any old copy so no secret stays in browser storage.
function forgetOldBrowserSecrets() {
  try {
    localStorage.removeItem("csh_ai_settings");
  } catch {
    /* storage blocked: nothing stored either */
  }
}

export default function App() {
  const [fullRoute, query] = splitRoute(useRoute());
  const route = fullRoute;
  const [user, setUser] = useState(undefined); // undefined = still checking, null = logged out

  useEffect(() => {
    forgetOldBrowserSecrets();
    api("/auth/me").then(setUser).catch(() => setUser(null));
    const onLogout = () => setUser(null);
    window.addEventListener("csh:logout", onLogout);
    return () => window.removeEventListener("csh:logout", onLogout);
  }, []);

  if (user === undefined) return <div className="boot"><span className="spinner spinner-lg" /></div>;

  if (!route.startsWith("/app")) {
    if (route === "/login" || route === "/signup") {
      if (user) return <Redirect to="/app/new" />;
      return <Auth mode={route.slice(1)} query={query} onDone={(u) => { setUser(u); go("/app/new"); }} />;
    }
    return <Landing user={user} />;
  }

  if (!user) return <Redirect to="/login" />;

  const logout = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    go("/");
  };

  return (
    <div className="shell">
      <aside className="sidebar">
        <Logo />
        <nav className="nav">
          {NAV.map((item) => (
            <a key={item.path} href={"#" + item.path}
              className={route.startsWith(item.path) ? "nav-item active" : "nav-item"}>
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="user-chip" title={user.email}>
            <span className="avatar">{user.email[0].toUpperCase()}</span>
            <span className="user-email">{user.email}</span>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={logout}>
            <Icon name="logout" size={16} />
            <span>Log out</span>
          </button>
        </div>
      </aside>
      <main className="content">{pageFor(route, { user, onUser: setUser, query })}</main>
    </div>
  );
}
