import React, { useEffect, useState } from "react";
import { api } from "../services/api";

const fmtINR = (val, decimals = 2) =>
  "₹" + Number(val || 0).toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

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
    await api.updateAlertStatus(alertId, status, `Disposition logged via console: ${status}`);
    loadData();
  };

  if (!summary) return <div className="card">Loading anomaly monitoring...</div>;

  const xgb = summary.benchmark_metrics?.xgboost || {};

  return (
    <div className="page">
      <div className="section-head">
        <div>
          <h1>Transaction Anomaly Monitoring</h1>
          <p>Outlier triage queue ranked by multivariate anomaly score and transaction exposure.</p>
        </div>
        <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All Severities</option>
          <option value="Critical">Critical</option>
          <option value="High">High</option>
          <option value="Medium">Medium</option>
        </select>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Open Queue</span>
          <strong className="kpi-val">{summary.open_alerts}</strong>
          <span className="kpi-sub">Pending analyst review</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Flagged Exposure</span>
          <strong className="kpi-val">{fmtINR(summary.total_flagged_exposure, 0)}</strong>
          <span className="kpi-sub">Total alerted amount (INR)</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">XGBoost PR-AUC / F1</span>
          <strong className="kpi-val">
            {xgb.pr_auc ?? "-"} / {xgb.f1 ?? "-"}
          </strong>
          <span className="kpi-sub">Fraud benchmark</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">False Positive Rate</span>
          <strong className="kpi-val">{xgb.false_positive_rate ?? "-"}</strong>
          <span className="kpi-sub">Evaluated on test split</span>
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h3>Flagged Transactions Queue</h3>
          <span className="card-sub">Disposition updates persist to audit ledger</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Alert ID</th>
                <th>Amount</th>
                <th>Score</th>
                <th>Severity</th>
                <th>Trigger Signals</th>
                <th>Disposition</th>
                <th>Review</th>
              </tr>
            </thead>
            <tbody>
              {alerts.slice(0, 25).map((a) => (
                <tr key={a.alert_id}>
                  <td className="mono">
                    #{a.alert_id} · {a.customer_ref || "N/A"}
                  </td>
                  <td className="mono">{fmtINR(a.amount)}</td>
                  <td className="mono">{a.anomaly_score.toFixed(3)}</td>
                  <td>
                    <span className={`badge ${a.severity.toLowerCase()}`}>{a.severity}</span>
                  </td>
                  <td className="wrap">{a.reason_codes.map((r) => r.detail).join("; ")}</td>
                  <td>{a.review_status}</td>
                  <td>
                    <button className="btn primary sm" onClick={() => handleReview(a.alert_id, "confirmed_fraud")}>
                      Confirm
                    </button>{" "}
                    <button className="btn outline sm" onClick={() => handleReview(a.alert_id, "false_positive")}>
                      Dismiss
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
