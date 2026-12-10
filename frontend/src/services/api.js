const API_BASE = "/api/v1";

let authToken = localStorage.getItem("insight360_token") || "";

export function setToken(token) {
  authToken = token;
  if (token) {
    localStorage.setItem("insight360_token", token);
  } else {
    localStorage.removeItem("insight360_token");
  }
}

export function getToken() {
  return authToken;
}

async function request(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(authToken ? { Authorization: `Bearer ${authToken}` } : {}),
    ...(options.headers || {}),
  };
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "API request failed");
  }
  return res.json();
}

export const api = {
  login: (email, password) =>
    request("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  getOverview: (params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    return request(`/analytics/overview${qs ? `?${qs}` : ""}`);
  },
  getTrends: (granularity = "month") => request(`/analytics/trends?granularity=${granularity}`),
  getBreakdown: (dimension = "region") => request(`/analytics/breakdown?dimension=${dimension}`),
  getChurnSummary: () => request("/intelligence/churn/summary"),
  getChurnCustomers: (riskBand = "") =>
    request(`/intelligence/churn/customers${riskBand ? `?risk_band=${riskBand}` : ""}`),
  simulateThreshold: (threshold) =>
    request("/intelligence/churn/simulate-threshold", {
      method: "POST",
      body: JSON.stringify({ threshold }),
    }),
  getForecast: (horizon = 60) => request(`/intelligence/forecast?horizon_days=${horizon}`),
  getAnomalySummary: () => request("/anomalies/summary"),
  getAnomalyAlerts: (severity = "") =>
    request(`/anomalies/alerts${severity ? `?severity=${severity}` : ""}`),
  updateAlertStatus: (alertId, review_status, reviewer_notes = "") =>
    request(`/anomalies/alerts/${alertId}`, {
      method: "PATCH",
      body: JSON.stringify({ review_status, reviewer_notes }),
    }),
  askAssistant: (question) =>
    request("/assistant/query", { method: "POST", body: JSON.stringify({ question }) }),
};
