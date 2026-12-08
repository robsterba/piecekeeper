import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  login as apiLogin,
  logout as apiLogout,
  register as apiRegister,
  updateMe as apiUpdateMe,
} from "../api/auth";
import type { RegisterBody, UserUpdate } from "../api/auth";
import {
  clearAuth,
  getStoredAuth,
  storeAuth,
  type TokenPair,
  type UserRead,
} from "../api/client";

interface AuthContextValue {
  user: UserRead | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (body: RegisterBody) => Promise<UserRead>;
  logout: () => Promise<void>;
  updateProfile: (body: UserUpdate) => Promise<UserRead>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const USER_KEY = "piecekeeper-user";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserRead | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Restore a session from localStorage; the stored access token is verified
    // lazily by API calls (the client refreshes or clears it on 401).
    const storedUser = localStorage.getItem(USER_KEY);
    if (storedUser && getStoredAuth()) {
      try {
        setUser(JSON.parse(storedUser) as UserRead);
      } catch {
        localStorage.removeItem(USER_KEY);
      }
    }
    setReady(true);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokens: TokenPair = await apiLogin({ email, password });
    storeAuth(tokens);
    const me = await fetch("/api/v1/users/me", {
      headers: { Authorization: `Bearer ${tokens.access_token}` },
    });
    if (!me.ok) throw new Error("Login succeeded but /users/me failed");
    const profile = (await me.json()) as UserRead;
    localStorage.setItem(USER_KEY, JSON.stringify(profile));
    setUser(profile);
  }, []);

  const register = useCallback(async (body: RegisterBody) => {
    return apiRegister(body);
  }, []);

  const updateProfile = useCallback(async (body: UserUpdate) => {
    const profile = await apiUpdateMe(body);
    localStorage.setItem(USER_KEY, JSON.stringify(profile));
    setUser(profile);
    return profile;
  }, []);

  const logout = useCallback(async () => {
    const auth = getStoredAuth();
    // Clear local state first: a navigation during the best-effort
    // revocation request must not resurrect this session on the next
    // page load.
    clearAuth();
    localStorage.removeItem(USER_KEY);
    if (auth) {
      try {
        await apiLogout(auth.refresh_token);
      } catch {
        /* revocation is best-effort; local state is already cleared */
      }
    }
    // SW caches are keyed by URL, not user: on a shared device the next
    // login must not read the previous user's cached collection.
    if ("caches" in window) {
      try {
        const keys = await caches.keys();
        await Promise.all(
          keys
            .filter((key) => key.startsWith("piecekeeper-"))
            .map((key) => caches.delete(key)),
        );
      } catch {
        /* cache cleanup is best-effort */
      }
    }
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, ready, login, register, logout, updateProfile }),
    [user, ready, login, register, logout, updateProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
