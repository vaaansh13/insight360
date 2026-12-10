import React, { useEffect, useState } from "react";
import Plot from "react-plotly.js";
import { api } from "../services/api";

const fmtINR = (val) =>
  "₹" + Number(val || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });

export default function CustomerIntelligencePage() {
  const [summary, setSummary] = useState(null);
  const [customers, setCustomers] = useState([]);
  const [forecast, setForecast] = useState(null);
  const [threshold, setThreshold] = useState(0.5);
  const [simResult, setSimResult] = useState(null);

  useEffect(() => {
    Promise.all([
      api.getChurnSummary(),
      api.getChurnCustomers(""),
      api.getForecast(60),
      api.simulateThreshold(0.5),
    ]).then(([s, c, f, sim]) => {
      setSummary(s);
      setCustomers(c);
      setForecast(f);
      setSimResult(sim);
    });
  }, []);

  const handleThresholdChange = async (val) => {
    const num = parseFloat(val);
    setThreshold(num);
    const res = await api.simulateThreshold(num);
    setSimResult(res);
  };

  if (!summary || !forecast) return <div className="card">Loading customer intelligence...</div>;

  return (
    <div className="page">
      <div className="section-head">
        <div>
          <h1>Predictive Customer Intelligence</h1>
          <p>Segment churn propensity, retention threshold economics, and 60-day revenue projections.</p>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <div className="card-head">
            <h3>Churn Risk by Segment</h3>
            <span className="card-sub">Mean scored probability (%)</span>
          </div>
          <Plot
            data={[
              {
                x: summary.segment_risk.map((s) => s.segment),
                y: summary.segment_risk.map((s) => +(s.avg_churn_probability * 100).toFixed(2)),
                type: "bar",
                marker: { color: "#e11d48" },
              },
            ]}
            layout={{
              autosize: true,
              height: 290,
              yaxis: { title: "Mean Probability (%)" },
              margin: { t: 20, b: 40, l: 55, r: 20 },
              paper_bgcolor: "rgba(0,0,0,0)",
              plot_bgcolor: "rgba(0,0,0,0)",
            }}
            config={{ displayModeBar: false }}
            style={{ width: "100%" }}
          />
        </div>

        <div className="card">
          <div className="card-head">
            <h3>Retention Threshold Simulator</h3>
            <span className="card-sub">Outreach cost @ ₹2,000 / customer</span>
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.85rem" }}>
            <span>Probability Cutoff</span>
            <strong className="mono">{threshold.toFixed(2)}</strong>
          </div>
          <input
            type="range"
            min="0.15"
            max="0.85"
            step="0.05"
            value={threshold}
            onChange={(e) => handleThresholdChange(e.target.value)}
            style={{ width: "100%", margin: "12px 0", accentColor: "#4f46e5" }}
          />
          {simResult && (
            <div className="kpi-grid" style={{ marginBottom: 0 }}>
              <div className="kpi-card">
                <span className="kpi-label">Flagged Accounts</span>
                <strong className="kpi-val">{simResult.flagged_customers.toLocaleString("en-IN")}</strong>
                <span className="kpi-sub">{simResult.flagged_pct}% of portfolio</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Outreach Budget</span>
                <strong className="kpi-val">{fmtINR(simResult.estimated_outreach_cost)}</strong>
                <span className="kpi-sub">Estimated campaign cost</span>
              </div>
              <div className="kpi-card">
                <span className="kpi-label">Precision / Recall</span>
                <strong className="kpi-val">
                  {simResult.validation_precision ?? "-"} / {simResult.validation_recall ?? "-"}
                </strong>
                <span className="kpi-sub">Validation F1: {simResult.validation_f1 ?? "-"}</span>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-head">
          <h3>60-Day Fee Revenue Forecast</h3>
          <span className="card-sub">Seasonal ridge projection (₹)</span>
        </div>
        <Plot
          data={[
            {
              x: forecast.history.map((h) => h.date),
              y: forecast.history.map((h) => h.revenue),
              type: "scatter",
              mode: "lines",
              name: "Historical (₹)",
              line: { color: "#0f172a" },
            },
            {
              x: forecast.forecast.map((f) => f.date),
              y: forecast.forecast.map((f) => f.predicted_revenue),
              type: "scatter",
              mode: "lines",
              name: "Forecast (₹)",
              line: { color: "#4f46e5", dash: "dash" },
            },
          ]}
          layout={{ autosize: true, height: 300, margin: { t: 20, b: 40, l: 55, r: 20 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)" }}
          config={{ displayModeBar: false }}
          style={{ width: "100%" }}
        />
      </div>

      <div className="card">
        <div className="card-head">
          <h3>Priority Retention Watchlist</h3>
          <span className="card-sub">Top feature attributions per account</span>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Account Ref</th>
                <th>Segment</th>
                <th>Region</th>
                <th>Churn Prob</th>
                <th>Risk Tier</th>
                <th>Primary Drivers</th>
              </tr>
            </thead>
            <tbody>
              {customers.slice(0, 15).map((c) => (
                <tr key={c.customer_id}>
                  <td className="mono">{c.external_ref}</td>
                  <td>{c.segment}</td>
                  <td>{c.region_name}</td>
                  <td className="mono">{(c.churn_probability * 100).toFixed(1)}%</td>
                  <td>
                    <span className={`badge ${c.risk_band.toLowerCase()}`}>{c.risk_band}</span>
                  </td>
                  <td className="wrap">
                    {c.top_drivers.map((d) => `${d.feature} (${d.impact > 0 ? "+" : ""}${d.impact})`).join(", ")}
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
