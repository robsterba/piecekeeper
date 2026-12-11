import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";

function friendlyError(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.detail) {
      case "REGISTRATION_INVITE_REQUIRED":
        return "An invite token is required to register";
      case "REGISTRATION_INVITE_INVALID":
        return "That invite token is invalid, expired, or already used";
    }
    if (err.status === 400 && err.detail.includes("PASSWORD")) {
      return "Password must be at least 8 characters";
    }
    if (err.status === 400 && err.detail.includes("ALREADY_EXISTS")) {
      return "An account with that email already exists";
    }
  }
  return "Registration failed; try again";
}

export function RegisterPage() {
  const { register, login } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  // A household invite link lands logged-out visitors here with the token
  // already in hand (route /invite/:token), so it never needs retyping.
  const [inviteToken, setInviteToken] = useState(searchParams.get("token") ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await register({
        email,
        password,
        invite_token: inviteToken || undefined,
        display_name: displayName.trim() || undefined,
      });
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="auth-form card" onSubmit={onSubmit} aria-label="Register">
      <h1>Create your account</h1>
      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}
      <label>
        Name
        <input
          type="text"
          name="display_name"
          autoComplete="name"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="Sam"
        />
        <span className="form-hint">Optional — how household members see you</span>
      </label>
      <label>
        Email
        <input
          type="email"
          name="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>
      <label>
        Password
        <input
          type="password"
          name="password"
          autoComplete="new-password"
          required
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <span className="form-hint">At least 8 characters</span>
      </label>
      <label>
        Invite token
        <input
          type="text"
          name="invite_token"
          value={inviteToken}
          onChange={(e) => setInviteToken(e.target.value)}
        />
        <span className="form-hint">Only needed to join a family/shared catalog</span>
      </label>
      <button className="btn" type="submit" disabled={busy}>
        {busy ? "Creating account…" : "Register"}
      </button>
      <p className="auth-switch">
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </form>
  );
}
