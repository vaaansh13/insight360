import React, { useState } from "react";
import { api } from "../services/api";

const SAMPLE_QUESTIONS = [
  "Which customer segment has the highest churn risk, and what factors are associated with it?",
  "Compare transaction volume and revenue by region.",
  "Summarize open transaction anomaly alerts by severity.",
  "Which product line generates the highest fee revenue?",
];

export default function AssistantPage() {
  const [question, setQuestion] = useState(SAMPLE_QUESTIONS[0]);
  const [response, setResponse] = useState(null);
  const [loading, setLoading] = useState(false);

  const submitQuestion = async (qText) => {
    setLoading(true);
    try {
      const res = await api.askAssistant(qText);
      setResponse(res);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="page">
      <div className="section-head">
        <div>
          <h1>Query Copilot</h1>
          <p>Natural-language analytical queries routed through validated read-only views and risk models.</p>
        </div>
      </div>
      <div className="card">
        <div className="chips">
          {SAMPLE_QUESTIONS.map((q) => (
            <button key={q} className="chip" onClick={() => { setQuestion(q); submitQuestion(q); }}>
              {q}
            </button>
          ))}
        </div>
        <div className="ask-row">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask an analytical or risk question..."
          />
          <button className="btn primary" onClick={() => submitQuestion(question)} disabled={loading}>
            {loading ? "Querying..." : "Run Query"}
          </button>
        </div>
      </div>

      {response && (
        <div className="card">
          <div className="meta">
            <span>Route: <strong>{response.intent}</strong> · {response.engine_sources.join(", ")}</span>
            <span className="mono">{response.latency_ms} ms</span>
          </div>
          <p className="answer-panel">{response.answer}</p>

          {response.sql_executed && (
            <details style={{ marginTop: "12px" }}>
              <summary style={{ cursor: "pointer", fontSize: "0.82rem", fontWeight: 600 }}>
                View Executed Read-Only Query
              </summary>
              <pre>{response.sql_executed}</pre>
            </details>
          )}

          {response.rows.length > 0 && (
            <div className="table-wrap" style={{ marginTop: "14px" }}>
              <table>
                <thead>
                  <tr>
                    {response.columns.map((c) => (
                      <th key={c}>{c}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {response.rows.map((row, idx) => (
                    <tr key={idx}>
                      {response.columns.map((c) => (
                        <td className="mono" key={c}>{String(row[c] ?? "")}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
