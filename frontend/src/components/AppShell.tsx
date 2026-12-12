import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { FeedbackDialog } from "./FeedbackDialog";
import { ThemeToggle } from "../theme/ThemeToggle";
import { VersionBadge } from "./VersionBadge";

/** App chrome (spec §7): sticky header; app title + version badge in
 * header-left; actions right-aligned. */
export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();

  return (
    <>
      <header className="app-header">
        <div className="header-left">
          <Link to="/" className="app-title">
            <img src="/logo.jpeg" alt="" width="32" height="32" className="app-logo" />
            PieceKeeper
          </Link>
          <VersionBadge />
        </div>
        <div className="header-actions">
          {user ? (
            <>
              <Link to="/">Collection</Link>
              <Link to="/discover">Discover</Link>
              {/* The fast path, visually called out: a filled accent button
                  rather than a header text link. */}
              <Link to="/quick-add" className="btn">
                Quick Add
              </Link>
              <Link to="/speed">Speed</Link>
              <Link to="/settings">Settings</Link>
              {user?.is_superuser ? <Link to="/admin">Admin</Link> : null}
              <FeedbackDialog />
              <button type="button" className="btn-secondary btn" onClick={() => void logout()}>
                Log out
              </button>
            </>
          ) : (
            <Link to="/login">Log in</Link>
          )}
          <ThemeToggle />
        </div>
      </header>
      <main>{children}</main>
    </>
  );
}
