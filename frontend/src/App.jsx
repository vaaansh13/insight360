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
        <form className="card login-card" onSubmit={handleLogin}>
          <h1>Insight360</h1>
          <p>Meridian Financial Group — Enterprise Intelligence</p>
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
          />
          {authError && <div className="error">{authError}</div>}
          <button type="submit">Sign In</button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">Insight360</div>
        <nav>
          <button className={tab === "dashboard" ? "active" : ""} onClick={() => setTab("dashboard")}>
            Executive Dashboard
          </button>
          <button className={tab === "churn" ? "active" : ""} onClick={() => setTab("churn")}>
            Customer Intelligence
          </button>
          <button className={tab === "anomalies" ? "active" : ""} onClick={() => setTab("anomalies")}>
            Transaction Monitoring
          </button>
          <button className={tab === "assistant" ? "active" : ""} onClick={() => setTab("assistant")}>
            AI Assistant
          </button>
        </nav>
        <button
          className="logout"
          onClick={() => {
            setToken("");
            setTokenState("");
          }}
        >
          Sign Out
        </button>
      </header>
      <main>
        {tab === "dashboard" && <DashboardPage />}
        {tab === "churn" && <CustomerIntelligencePage />}
        {tab === "anomalies" && <AnomalyPage />}
        {tab === "assistant" && <AssistantPage />}
      </main>
    </div>
  );
}
