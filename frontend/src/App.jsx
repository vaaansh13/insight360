import React, { useState } from "react";
import { api, getToken, setToken } from "./services/api";
import DashboardPage from "./pages/DashboardPage";
import CustomerIntelligencePage from "./pages/CustomerIntelligencePage";
import AnomalyPage from "./pages/AnomalyPage";
import AssistantPage from "./pages/AssistantPage";

export default function App() {
  const [tokenState, setTokenState] = useState(getToken());
  const [tab, setTab] = useState("dashboard");
  const [email, setEmail] = useState("exec@meridian.demo");
  const [password, setPassword] = useState("insight360-exec");
  const [authError, setAuthError] = useState("");

  const handleLogin = async (e) => {
    e.preventDefault();
    setAuthError("");
    try {
      const res = await api.login(email, password);
      setToken(res.access_token);
      setTokenState(res.access_token);
    } catch (err) {
      setAuthError(err.message);
    }
  };

  if (!tokenState) {
    return (
      <div className="login-wrap">
        <form className="login-card" onSubmit={handleLogin}>
          <div className="brand-row">
            <div className="brand-mark">I3</div>
            <div>
              <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>Insight360</div>
              <div style={{ fontSize: "0.76rem", color: "#64748b" }}>Mastercard Financial Group · Workspace</div>
            </div>
          </div>
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Corporate Email" />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
          />
          {authError && <div className="error">{authError}</div>}
          <button className="btn primary" type="submit">Continue to Workspace</button>
        </form>
      </div>
    );
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div>
          <div className="brand-block">
            <div className="brand-row">
              <div className="brand-mark">I3</div>
              <div className="brand-title">Insight360</div>
            </div>
            <div className="brand-sub">Mastercard Financial</div>
          </div>
          <div className="nav-label">Intelligence</div>
          <nav className="nav">
            <button className={tab === "dashboard" ? "active" : ""} onClick={() => setTab("dashboard")}>
              Executive Overview
            </button>
            <button className={tab === "churn" ? "active" : ""} onClick={() => setTab("churn")}>
              Customer Intelligence
            </button>
            <button className={tab === "anomalies" ? "active" : ""} onClick={() => setTab("anomalies")}>
              Anomaly Monitoring
            </button>
            <button className={tab === "assistant" ? "active" : ""} onClick={() => setTab("assistant")}>
              Query Copilot
            </button>
          </nav>
        </div>
        <div className="sidebar-foot">
          <div className="env-pill">
            <span><span className="dot" />Ledger Active</span>
            <span className="mono">INR</span>
          </div>
          <button
            className="btn ghost"
            onClick={() => {
              setToken("");
              setTokenState("");
            }}
          >
            Sign Out
          </button>
        </div>
      </aside>
      <div className="workspace">
        <header className="topbar">
          <div className="topbar-left">
            <span className="topbar-title">Insight360 Workspace</span>
            <span className="currency-tag">INR · ₹</span>
          </div>
        </header>
        <main>
          {tab === "dashboard" && <DashboardPage />}
          {tab === "churn" && <CustomerIntelligencePage />}
          {tab === "anomalies" && <AnomalyPage />}
          {tab === "assistant" && <AssistantPage />}
        </main>
      </div>
    </div>
  );
}
