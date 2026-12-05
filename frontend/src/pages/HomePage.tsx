import { useAuth } from "../auth/AuthContext";

/** Phase 0 placeholder: collection list lands in Phase 1. */
export function HomePage() {
  const { user } = useAuth();
  const name = user?.email.split("@", 1)[0];

  return (
    <div className="card">
      <h1>Welcome{name ? `, ${name}` : ""}</h1>
      <p>
        Your collection lives here. Puzzle tracking, completions, and stats
        arrive in Phase 1.
      </p>
    </div>
  );
}
