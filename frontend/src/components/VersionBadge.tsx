import { useEffect, useState } from "react";

import { fetchVersion } from "../api/auth";

/** Version pipeline (spec §7.3): root VERSION file -> GET /api/version ->
 * `v{version}` badge in header-left. Hidden when the fetch fails. */
export function VersionBadge() {
  const [version, setVersion] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchVersion().then((v) => {
      if (!cancelled) setVersion(v);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!version) return null;
  return <span className="version-badge">v{version}</span>;
}
