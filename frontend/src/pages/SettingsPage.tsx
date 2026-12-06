import { useAuth } from "../auth/AuthContext";
import { ModerationPanel } from "../components/ModerationPanel";
import { useTheme } from "../theme/ThemeContext";

/** Preferred dark variant picker (spec §10): Blue (default) / AMOLED Black.
 * Applies immediately when the app is currently in a dark theme.
 * Superusers also get the catalog moderation tools (plan §12 Phase 4). */
export function SettingsPage() {
  const { darkVariant, setDarkVariant } = useTheme();
  const { user } = useAuth();

  return (
    <>
      <div className="card settings-section">
        <h1>Settings</h1>
        <h2>Preferred dark variant</h2>
        <p className="form-hint">
          The header toggle switches between light and this variant.
        </p>
        <label className="choice-row">
          <input
            type="radio"
            name="dark-variant"
            value="dark"
            checked={darkVariant === "dark"}
            onChange={() => setDarkVariant("dark")}
          />
          Blue (default)
        </label>
        <label className="choice-row">
          <input
            type="radio"
            name="dark-variant"
            value="amoled"
            checked={darkVariant === "amoled"}
            onChange={() => setDarkVariant("amoled")}
          />
          AMOLED Black
        </label>
      </div>
      {user?.is_superuser ? <ModerationPanel /> : null}
    </>
  );
}
