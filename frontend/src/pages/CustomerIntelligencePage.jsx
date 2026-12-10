import React, { useEffect, useState } from "react";
import Plot from "react-plotly.js";
import { api } from "../services/api";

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
      <h2>Predictive Customer Intelligence</h2>

      <div className="charts-grid">
        <div className="card">
          <h3>Churn Risk by Customer Segment</h3>
          <Plot
            data={[
              {
                x: summary.segment_risk.map((s) => s.segment),
                y: summary.segment_risk.map((s) => +(s.avg_churn_probability * 100).toFixed(2)),
                type: "bar",
                marker: { color: "#dc2626" },
              },
            ]}
            layout={{
              autosize: true,
              height: 290,
              yaxis: { title: "Avg Churn Probability (%)" },
              margin: { t: 20, b: 40, l: 55, r: 20 },
            }}
            style={{ width: "100%" }}
          />
        </div>

        <div className="card">
          <h3>Threshold Sensitivity Simulator</h3>
          <label>
            Classification Threshold: <strong>{threshold.toFixed(2)}</strong>
          </label>
          <input
            type="range"
            min="0.15"
            max="0.85"
            step="0.05"
            value={threshold}
            onChange={(e) => handleThresholdChange(e.target.value)}
            style={{ width: "100%", margin: "12px 0" }}
          />
          {simResult && (
            <div className="kpi-grid">
              <div className="kpi-card">
                <span>Flagged Customers</span>
                <strong>
                  {simResult.flagged_customers} ({simResult.flagged_pct}%)
                </strong>
              </div>
              <div className="kpi-card">
                <span>Est. Outreach Cost</span>
                <strong>${simResult.estimated_outreach_cost.toLocaleString()}</strong>
              </div>
              <div className="kpi-card">
                <span>Val Precision / Recall</span>
                <strong>
                  {simResult.validation_precision ?? "-"} / {simResult.validation_recall ?? "-"}
                </strong>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h3>60-Day Fee Revenue Forecast (90% Confidence Bounds)</h3>
        <Plot
          data={[
            {
              x: forecast.history.map((h) => h.date),
              y: forecast.history.map((h) => h.revenue),
              type: "scatter",
              mode: "lines",
              name: "Historical Revenue",
              line: { color: "#1e293b" },
            },
            {
              x: forecast.forecast.map((f) => f.date),
              y: forecast.forecast.map((f) => f.predicted_revenue),
              type: "scatter",
              mode: "lines",
              name: "Forecast",
              line: { color: "#2563eb", dash: "dash" },
            },
          ]}
          layout={{ autosize: true, height: 300, margin: { t: 20, b: 40, l: 55, r: 20 } }}
          style={{ width: "100%" }}
        />
      </div>

      <div className="card">
        <h3>Highest-Risk Customers & Top TreeSHAP Drivers</h3>
        <table>
          <thead>
            <tr>
              <th>Customer Ref</th>
              <th>Segment</th>
              <th>Region</th>
              <th>Probability</th>
              <th>Risk Band</th>
              <th>Top Drivers</th>
            </tr>
          </thead>
          <tbody>
            {customers.slice(0, 15).map((c) => (
              <tr key={c.customer_id}>
                <td>{c.external_ref}</td>
                <td>{c.segment}</td>
                <td>{c.region_name}</td>
                <td>{(c.churn_probability * 100).toFixed(1)}%</td>
                <td>
                  <span className={`badge ${c.risk_band.toLowerCase()}`}>{c.risk_band}</span>
                </td>
                <td>
                  {c.top_drivers.map((d) => `${d.feature} (${d.impact > 0 ? "+" : ""}${d.impact})`).join(", ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
