import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { googleLogout } from "@react-oauth/google";

const STORAGE_KEY = "ai_study_coach_google_token";
const AuthContext = createContext(null);

function decodeJwtPayload(token) {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const base64 = part.replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      atob(base64)
        .split("")
        .map((c) => `%${c.charCodeAt(0).toString(16).padStart(2, "0")}`)
        .join("")
    );
    return JSON.parse(json);
  } catch {
    return null;
  }
}

function parseValidSession(token) {
  if (!token) return null;
  const payload = decodeJwtPayload(token);
  if (!payload || !payload.sub || !payload.exp) return null;
  if (payload.exp * 1000 <= Date.now()) return null;
  return {
    token,
    user: {
      id: payload.sub,
      email: payload.email || "",
      name: payload.name || "",
      picture: payload.picture || "",
    },
  };
}

export function AuthProvider({ children, googleClientId }) {
  const isGoogleConfigured = Boolean(googleClientId);
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      const valid = parseValidSession(saved);
      if (valid) {
        setSession(valid);
      } else if (saved) {
        localStorage.removeItem(STORAGE_KEY);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const handleGoogleCredential = useCallback((credential) => {
    const valid = parseValidSession(credential);
    if (!valid) {
      throw new Error("Could not read Google sign-in token.");
    }
    localStorage.setItem(STORAGE_KEY, credential);
    setSession(valid);
  }, []);

  const signOut = useCallback(() => {
    try {
      googleLogout();
    } catch {
      // Safe fallback if GSI script isn't loaded
    }
    localStorage.removeItem(STORAGE_KEY);
    setSession(null);
  }, []);

  const value = {
    user: session?.user || null,
    accessToken: session?.token || "",
    loading,
    isGoogleConfigured,
    handleGoogleCredential,
    signOut,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
