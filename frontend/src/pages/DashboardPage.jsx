import React, { useEffect, useState } from "react";
import Plot from "react-plotly.js";
import { api } from "../services/api";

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
      <div className="toolbar">
        <h2>Executive Analytics Dashboard</h2>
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
            <option value="month">Monthly Trend</option>
            <option value="week">Weekly Trend</option>
            <option value="day">Daily Trend</option>
          </select>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <span>Gross Transaction Value</span>
          <strong>${overview.gross_transaction_value.toLocaleString()}</strong>
        </div>
        <div className="kpi-card">
          <span>Fee Revenue</span>
          <strong>${overview.total_fee_revenue.toLocaleString()}</strong>
        </div>
        <div className="kpi-card">
          <span>Total Transactions</span>
          <strong>{overview.total_transactions.toLocaleString()}</strong>
        </div>
        <div className="kpi-card">
          <span>Active Customers</span>
          <strong>{overview.active_customers.toLocaleString()}</strong>
        </div>
        <div className="kpi-card">
          <span>Exception Rate</span>
          <strong>{overview.exception_rate_pct}%</strong>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3>Gross Transaction Value & Rolling Average</h3>
          <Plot
            data={[
              {
                x: trends.map((t) => t.period),
                y: trends.map((t) => t.gtv),
                type: "bar",
                name: "GTV ($)",
                marker: { color: "#2563eb" },
              },
              {
                x: trends.map((t) => t.period),
                y: trends.map((t) => t.rolling_3p_gtv),
                type: "scatter",
                mode: "lines+markers",
                name: "3-Period Rolling Avg",
                line: { color: "#10b981", width: 2.5 },
              },
            ]}
            layout={{ autosize: true, height: 320, margin: { t: 20, b: 40, l: 55, r: 20 } }}
            style={{ width: "100%" }}
          />
        </div>

        <div className="card">
          <div className="toolbar">
            <h3>Performance Breakdown</h3>
            <select value={dimension} onChange={(e) => setDimension(e.target.value)}>
              <option value="region">By Region</option>
              <option value="product">By Product Line</option>
              <option value="segment">By Segment</option>
              <option value="channel">By Channel</option>
            </select>
          </div>
          <Plot
            data={[
              {
                x: breakdown.map((b) => b.gtv),
                y: breakdown.map((b) => b.label),
                type: "bar",
                orientation: "h",
                marker: { color: "#4f46e5" },
              },
            ]}
            layout={{ autosize: true, height: 320, margin: { t: 20, b: 40, l: 140, r: 20 } }}
            style={{ width: "100%" }}
          />
        </div>
      </div>
    </div>
  );
}
