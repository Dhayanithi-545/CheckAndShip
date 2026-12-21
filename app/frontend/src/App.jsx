// The app shell: who is logged in, which page to show, and the sidebar layout.
import { useEffect, useState } from "react";
import { api, go } from "./api.js";
import { Icon, Logo } from "./components/ui.jsx";
import Landing from "./pages/Landing.jsx";
import Auth from "./pages/Auth.jsx";
import NewCheck from "./pages/NewCheck.jsx";
import LiveTest from "./pages/LiveTest.jsx";
import Reports from "./pages/Reports.jsx";
import ReportView from "./pages/ReportView.jsx";
import Settings from "./pages/Settings.jsx";

const NAV = [
  { path: "/app/new", label: "New check", icon: "plus" },
  { path: "/app/live", label: "Two-user test", icon: "users" },
  { path: "/app/reports", label: "Reports", icon: "file" },
  { path: "/app/settings", label: "AI settings", icon: "key" },
];

function Redirect({ to }) {
  useEffect(() => go(to), [to]);
  return null;
}

function useRoute() {
  const read = () => window.location.hash.slice(1) || "/";
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => {
      setRoute(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export default function App() {
  const route = useRoute();
  const [user, setUser] = useState(undefined); // undefined = still checking, null = logged out

  useEffect(() => {
    api("/auth/me").then(setUser).catch(() => setUser(null));
    const onLogout = () => setUser(null);
    window.addEventListener("csh:logout", onLogout);
    return () => window.removeEventListener("csh:logout", onLogout);
  }, []);

  if (user === undefined) return <div className="boot"><span className="spinner spinner-lg" /></div>;

  if (!route.startsWith("/app")) {
    if (route === "/login" || route === "/signup") {
      if (user) return <Redirect to="/app/new" />;
      return <Auth mode={route.slice(1)} onDone={(u) => { setUser(u); go("/app/new"); }} />;
    }
    return <Landing user={user} />;
  }

  if (!user) return <Redirect to="/login" />;

  const logout = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    go("/");
  };

  const reportId = route.match(/^\/app\/reports\/([a-f0-9]{32})$/)?.[1];
  let page;
  if (reportId) page = <ReportView id={reportId} />;
  else if (route === "/app/live") page = <LiveTest />;
  else if (route === "/app/reports") page = <Reports />;
  else if (route === "/app/settings") page = <Settings />;
  else page = <NewCheck />;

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
      <main className="content">{page}</main>
    </div>
  );
}
