// Tiny hash router: "#/app/reports/123" -> "/app/reports/123". No library needed.
import { useEffect, useState } from "react";

export const go = (path) => {
  window.location.hash = path;
};

export function useRoute() {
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
