import React, { useEffect, useState } from "react";
import { api } from "../services/api";

export default function AnomalyPage() {
  const [summary, setSummary] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [severityFilter, setSeverityFilter] = useState("");

  const loadData = () => {
    Promise.all([api.getAnomalySummary(), api.getAnomalyAlerts(severityFilter)]).then(
      ([s, a]) => {
        setSummary(s);
        setAlerts(a);
      }
    );
  };

  useEffect(() => {
    loadData();
  }, [severityFilter]);

  const handleReview = async (alertId, status) => {
    await api.updateAlertStatus(alertId, status, `Reviewed in UI as ${status}`);
    loadData();
  };

  if (!summary) return <div className="card">Loading anomaly monitoring...</div>;

  const xgb = summary.benchmark_metrics?.xgboost || {};
  const iso = summary.benchmark_metrics?.isolation_forest || {};

  return (
    <div className="page">
      <div className="toolbar">
        <h2>Transaction Anomaly Intelligence</h2>
        <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All Severities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
        </select>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <span>Open Alerts</span>
          <strong>{summary.open_alerts}</strong>
        </div>
        <div className="kpi-card">
          <span>Flagged Exposure</span>
          <strong>${summary.total_flagged_exposure.toLocaleString()}</strong>
        </div>
        <div className="kpi-card">
          <span>XGBoost PR-AUC / F1</span>
          <strong>
            {xgb.pr_auc ?? "-"} / {xgb.f1 ?? "-"}
          </strong>
        </div>
        <div className="kpi-card">
          <span>XGBoost False Positive Rate</span>
          <strong>{xgb.false_positive_rate ?? "-"}</strong>
        </div>
        <div className="kpi-card">
          <span>Isolation Forest PR-AUC</span>
          <strong>{iso.pr_auc ?? "-"}</strong>
        </div>
      </div>

      <div className="card">
        <h3>Investigation Queue</h3>
        <table>
          <thead>
            <tr>
              <th>Alert</th>
              <th>Amount</th>
              <th>Score</th>
              <th>Severity</th>
              <th>Reason Codes</th>
              <th>Status</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {alerts.slice(0, 25).map((a) => (
              <tr key={a.alert_id}>
                <td>
                  #{a.alert_id} ({a.customer_ref || "N/A"})
                </td>
                <td>${a.amount.toLocaleString()}</td>
                <td>{a.anomaly_score.toFixed(3)}</td>
                <td>
                  <span className={`badge ${a.severity.toLowerCase()}`}>{a.severity}</span>
                </td>
                <td>{a.reason_codes.map((r) => r.detail).join("; ")}</td>
                <td>{a.review_status}</td>
                <td>
                  <button onClick={() => handleReview(a.alert_id, "confirmed_fraud")}>Confirm</button>{" "}
                  <button onClick={() => handleReview(a.alert_id, "false_positive")}>False Pos</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
