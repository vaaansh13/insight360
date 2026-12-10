import React, { useEffect, useState } from "react";
import Plot from "react-plotly.js";
import { api } from "../services/api";

const fmtINR = (val, decimals = 0) =>
  "₹" + Number(val || 0).toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

const fmtCompactINR = (val) => {
  const n = Number(val || 0);
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} L`;
  return fmtINR(n);
};

export default function DashboardPage() {
  const [overview, setOverview] = useState(null);
  const [trends, setTrends] = useState([]);
  const [breakdown, setBreakdown] = useState([]);
  const [dimension, setDimension] = useState("region");
  const [granularity, setGranularity] = useState("month");
  const [regionFilter, setRegionFilter] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      api.getOverview({ region_code: regionFilter }),
      api.getTrends(granularity),
      api.getBreakdown(dimension),
    ])
      .then(([ov, tr, br]) => {
        setOverview(ov);
        setTrends(tr);
        setBreakdown(br);
      })
      .catch((e) => setError(e.message));
  }, [dimension, granularity, regionFilter]);

  if (error) return <div className="card error">{error}</div>;
  if (!overview) return <div className="card">Loading enterprise analytics...</div>;

  return (
    <div className="page">
      <div className="section-head">
        <div>
          <h1>Enterprise Performance</h1>
          <p>Settlement throughput, fee yield, and regional distribution across Meridian product lines.</p>
        </div>
        <div className="controls">
          <select value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)}>
            <option value="">All Regions</option>
            <option value="NA-EAST">NA-EAST</option>
            <option value="NA-WEST">NA-WEST</option>
            <option value="EU-CENTRAL">EU-CENTRAL</option>
            <option value="UK-LON">UK-LON</option>
            <option value="APAC-SG">APAC-SG</option>
          </select>
          <select value={granularity} onChange={(e) => setGranularity(e.target.value)}>
            <option value="month">Monthly</option>
            <option value="week">Weekly</option>
            <option value="day">Daily</option>
          </select>
          <select value={dimension} onChange={(e) => setDimension(e.target.value)}>
            <option value="region">Dimension: Region</option>
            <option value="product">Dimension: Product Line</option>
            <option value="segment">Dimension: Segment</option>
            <option value="channel">Dimension: Channel</option>
          </select>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Gross Transaction Value</span>
          <strong className="kpi-val">{fmtCompactINR(overview.gross_transaction_value)}</strong>
          <span className="kpi-sub">{fmtINR(overview.gross_transaction_value)}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Fee Revenue</span>
          <strong className="kpi-val">{fmtCompactINR(overview.total_fee_revenue)}</strong>
          <span className="kpi-sub">{fmtINR(overview.total_fee_revenue)}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Processed Volume</span>
          <strong className="kpi-val">{overview.total_transactions.toLocaleString("en-IN")}</strong>
          <span className="kpi-sub">All payment channels</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Active Customers</span>
          <strong className="kpi-val">{overview.active_customers.toLocaleString("en-IN")}</strong>
          <span className="kpi-sub">Distinct transacting accounts</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Exception Rate</span>
          <strong className="kpi-val">{overview.exception_rate_pct}%</strong>
          <span className="kpi-sub">Failed & reversed share</span>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <div className="card-head">
            <h3>Gross Transaction Value & Rolling Trend</h3>
            <span className="card-sub">Completed settlements (₹)</span>
          </div>
          <Plot
            data={[
              {
                x: trends.map((t) => t.period),
                y: trends.map((t) => t.gtv),
                type: "bar",
                name: "GTV (₹)",
                marker: { color: "#4f46e5" },
              },
              {
                x: trends.map((t) => t.period),
                y: trends.map((t) => t.rolling_3p_gtv),
                type: "scatter",
                mode: "lines+markers",
                name: "3P Rolling Avg",
                line: { color: "#059669", width: 2.5 },
              },
            ]}
            layout={{ autosize: true, height: 320, margin: { t: 20, b: 40, l: 55, r: 20 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)" }}
            config={{ displayModeBar: false }}
            style={{ width: "100%" }}
          />
        </div>

        <div className="card">
          <div className="card-head">
            <h3>Volume Breakdown</h3>
            <span className="card-sub">Ranked by completed GTV</span>
          </div>
          <Plot
            data={[
              {
                x: breakdown.map((b) => b.gtv),
                y: breakdown.map((b) => b.label),
                type: "bar",
                orientation: "h",
                marker: { color: "#0f172a" },
              },
            ]}
            layout={{ autosize: true, height: 320, margin: { t: 20, b: 40, l: 145, r: 20 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)" }}
            config={{ displayModeBar: false }}
            style={{ width: "100%" }}
          />
        </div>
      </div>
    </div>
  );
}
