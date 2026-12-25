import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { GoogleLogin } from "@react-oauth/google";
import { useAuth } from "../context/AuthContext.jsx";
import { api } from "../lib/api.js";

export default function Auth() {
  const { user, isGoogleConfigured, handleGoogleCredential } = useAuth();
  const navigate = useNavigate();

  const [isAdult, setIsAdult] = useState(false);
  const [acceptedPrivacy, setAcceptedPrivacy] = useState(false);
  const [error, setError] = useState("");

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  const canSignIn = isGoogleConfigured && isAdult && acceptedPrivacy;

  return (
    <section className="auth-wrap">
      <div className="card">
        <p className="pill">Sign In</p>
        <h1>Sign in to AI Study Coach</h1>
        <p className="muted">
          Sign in with your Google account to keep your uploaded PDFs, searches, and answers
          private to you.
        </p>

        {!isGoogleConfigured && (
          <div className="notice">
            <p>
              <strong>Sign-in unavailable:</strong> Add <code>VITE_GOOGLE_CLIENT_ID</code> to{" "}
              <code>frontend/.env</code> and restart the dev server.
            </p>
          </div>
        )}

        {error && (
          <div className="notice">
            <p>{error}</p>
          </div>
        )}

        <div className="form-stack">
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={isAdult}
              onChange={(e) => {
                setIsAdult(e.target.checked);
                if (e.target.checked && acceptedPrivacy) setError("");
              }}
            />
            <span>I confirm that I am aged 18 or older.</span>
          </label>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={acceptedPrivacy}
              onChange={(e) => {
                setAcceptedPrivacy(e.target.checked);
                if (isAdult && e.target.checked) setError("");
              }}
            />
            <span>
              I agree to the{" "}
              <Link to="/privacy" target="_blank" rel="noreferrer">
                Privacy Policy (DPDP Act)
              </Link>
              .
            </span>
          </label>

          {canSignIn ? (
            <div className="google-btn-wrap">
              <GoogleLogin
                onSuccess={async (credentialResponse) => {
                  try {
                    if (!credentialResponse?.credential) {
                      throw new Error("No credential returned by Google.");
                    }
                    const token = credentialResponse.credential;
                    handleGoogleCredential(token);
                    // Record DPDP consent server-side (non-blocking if DB is warming up)
                    api
                      .saveConsent(token, {
                        confirmedAge18Plus: true,
                        acceptedPrivacyPolicy: true,
                        policyVersion: "1.0",
                      })
                      .catch(() => {});
                    navigate("/dashboard", { replace: true });
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Google sign-in failed.");
                  }
                }}
                onError={() => {
                  setError("Google sign-in failed. Please try again.");
                }}
                useOneTap={false}
                shape="rectangular"
                size="large"
                text="continue_with"
              />
            </div>
          ) : (
            <button
              type="button"
              className="button button-google"
              disabled={!isGoogleConfigured}
              onClick={() =>
                setError(
                  "Please confirm that you are aged 18 or older and accept the Privacy Policy to continue."
                )
              }
            >
              Continue with Google
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
