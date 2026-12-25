const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function request(path, { token, method = "GET", body, isFormData = false } = {}) {
  const headers = { Accept: "application/json" };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  if (body && !isFormData) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
  });

  if (response.status === 204) {
    return null;
  }

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const message = data?.detail || `Request failed (HTTP ${response.status})`;
    throw new Error(message);
  }

  return data;
}

export const api = {
  baseUrl: API_URL,
  health: () => request("/health"),
  getMe: (token) => request("/api/me", { token }),
  listDocuments: (token) => request("/api/documents", { token }),
  uploadDocument: (token, file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/documents/upload", {
      token,
      method: "POST",
      body: formData,
      isFormData: true,
    });
  },
  deleteDocument: (token, documentId) =>
    request(`/api/documents/${encodeURIComponent(documentId)}`, {
      token,
      method: "DELETE",
    }),
  searchNotes: (token, { query, documentId, topK = 5 }) =>
    request("/api/search", {
      token,
      method: "POST",
      body: {
        query,
        document_id: documentId || null,
        top_k: topK,
      },
    }),
  askNotes: (token, { question, documentId, topK = 5 }) =>
    request("/api/qa/ask", {
      token,
      method: "POST",
      body: {
        question,
        document_id: documentId || null,
        top_k: topK,
      },
    }),
  getQaHistory: (token) => request("/api/qa/history", { token }),

  // Phase 3: Step 8 — Auto Quiz & Reporting
  generateQuiz: (token, { documentId, topic, numQuestions = 5 }) =>
    request("/api/quizzes/generate", {
      token,
      method: "POST",
      body: {
        document_id: documentId,
        topic: topic || null,
        num_questions: numQuestions,
      },
    }),
  listQuizzes: (token) => request("/api/quizzes", { token }),
  getQuiz: (token, quizId, includeAnswers = false) =>
    request(
      `/api/quizzes/${encodeURIComponent(quizId)}?include_answers=${includeAnswers ? "true" : "false"}`,
      { token }
    ),
  submitQuiz: (token, quizId, answers) =>
    request(`/api/quizzes/${encodeURIComponent(quizId)}/submit`, {
      token,
      method: "POST",
      body: { answers },
    }),
  reportQuestion: (token, quizId, questionId, { reason, details }) =>
    request(
      `/api/quizzes/${encodeURIComponent(quizId)}/questions/${encodeURIComponent(questionId)}/report`,
      {
        token,
        method: "POST",
        body: { reason, details: details || null },
      }
    ),
  shareQuiz: (token, quizId) =>
    request(`/api/quizzes/${encodeURIComponent(quizId)}/share`, {
      token,
      method: "POST",
    }),
  getSharedQuiz: (shareToken) =>
    request(`/api/shared-quizzes/${encodeURIComponent(shareToken)}`),
  submitSharedQuiz: (shareToken, { answers, takerName }) =>
    request(`/api/shared-quizzes/${encodeURIComponent(shareToken)}/submit`, {
      method: "POST",
      body: { answers, taker_name: takerName || null },
    }),

  // Phase 3: Step 9 — TextRank Key-Point Highlights
  getHighlights: (token, documentId) =>
    request(`/api/documents/${encodeURIComponent(documentId)}/highlights`, { token }),

  // Phase 3: Step 10 — Revise Today (Spaced Repetition)
  getReviseToday: (token) => request("/api/revision/today", { token }),
  reviewTopic: (token, { topic, rating, documentId }) =>
    request("/api/revision/review", {
      token,
      method: "POST",
      body: {
        topic,
        rating,
        document_id: documentId || null,
      },
    }),

  // Phase 3: Step 11 — Weak-Topic Dashboard & Email Reminders
  getDashboardSummary: (token) => request("/api/dashboard/summary", { token }),
  getReminderPreferences: (token) => request("/api/preferences/reminders", { token }),
  updateReminderPreferences: (token, prefs) =>
    request("/api/preferences/reminders", {
      token,
      method: "PUT",
      body: prefs,
    }),
  getReminderPreview: (token) => request("/api/reminders/preview", { token }),

  // Phase 4: Production Readiness (AI Usage, DPDP Privacy, Beta Feedback)
  getUsage: (token) => request("/api/usage/me", { token }),
  getConsent: (token) => request("/api/privacy/consent", { token }),
  saveConsent: (token, { confirmedAge18Plus, acceptedPrivacyPolicy, policyVersion = "1.0" }) =>
    request("/api/privacy/consent", {
      token,
      method: "POST",
      body: {
        confirmed_age_18_plus: confirmedAge18Plus,
        accepted_privacy_policy: acceptedPrivacyPolicy,
        policy_version: policyVersion,
      },
    }),
  exportMyData: (token) => request("/api/privacy/export", { token }),
  deleteAccount: (token, confirmText) =>
    request("/api/privacy/account", {
      token,
      method: "DELETE",
      body: { confirm_text: confirmText },
    }),
  submitFeedback: (token, { category, message, pagePath }) =>
    request("/api/feedback", {
      token,
      method: "POST",
      body: {
        category,
        message,
        page_path: pagePath || null,
      },
    }),
  listFeedback: (token) => request("/api/feedback", { token }),

  // Phase 6: Launch Month (Leaderboard, Waitlist & Referral Metrics)
  getSharedQuizLeaderboard: (shareToken) =>
    request(`/api/shared-quizzes/${encodeURIComponent(shareToken)}/leaderboard`),
  joinWaitlist: ({ email, name, college, referralCode, confirmedAge18Plus }) =>
    request("/api/waitlist", {
      method: "POST",
      body: {
        email,
        name: name || null,
        college: college || null,
        referral_code: referralCode || null,
        confirmed_age_18_plus: confirmedAge18Plus,
      },
    }),
  getLaunchMetrics: (token) => request("/api/launch/metrics", { token }),
};
