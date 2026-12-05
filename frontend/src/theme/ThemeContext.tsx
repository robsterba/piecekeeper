import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type Theme = "light" | "dark" | "amoled";
export type DarkVariant = "dark" | "amoled";

const THEME_KEY = "piecekeeper-theme";
const VARIANT_KEY = "piecekeeper-dark-variant";

interface ThemeContextValue {
  theme: Theme;
  darkVariant: DarkVariant;
  /** Flips between light and the user's preferred dark variant only. */
  toggleTheme: () => void;
  /** Changes the preferred dark variant; applies immediately in dark mode. */
  setDarkVariant: (variant: DarkVariant) => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function currentTheme(): Theme {
  const value = document.documentElement.dataset.theme;
  return value === "dark" || value === "amoled" ? value : "light";
}

function savedVariant(): DarkVariant {
  return localStorage.getItem(VARIANT_KEY) === "amoled" ? "amoled" : "dark";
}

function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(THEME_KEY, theme);
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(currentTheme);
  const [darkVariant, setVariant] = useState<DarkVariant>(savedVariant);

  useEffect(() => {
    // Keep React state in sync if the theme attr changes elsewhere.
    const observer = new MutationObserver(() => setTheme(currentTheme()));
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);

  const toggleTheme = useCallback(() => {
    const next: Theme =
      document.documentElement.dataset.theme === "light" ? darkVariant : "light";
    applyTheme(next);
    setTheme(next);
  }, [darkVariant]);

  const setDarkVariant = useCallback((variant: DarkVariant) => {
    localStorage.setItem(VARIANT_KEY, variant);
    setVariant(variant);
    const active = currentTheme();
    if (active !== "light") {
      applyTheme(variant);
      setTheme(variant);
    }
  }, []);

  const value = useMemo(
    () => ({ theme, darkVariant, toggleTheme, setDarkVariant }),
    [theme, darkVariant, toggleTheme, setDarkVariant],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within ThemeProvider");
  return ctx;
}
