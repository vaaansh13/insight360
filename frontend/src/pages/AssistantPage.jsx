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
      <h2>AI Business Intelligence Assistant</h2>
      <div className="card">
        <div className="samples">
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
            placeholder="Ask a business intelligence question..."
          />
          <button onClick={() => submitQuestion(question)} disabled={loading}>
            {loading ? "Analyzing..." : "Ask Insight360"}
          </button>
        </div>
      </div>

      {response && (
        <div className="card">
          <div className="meta">
            <span>Intent: <strong>{response.intent}</strong></span>
            <span>Sources: {response.engine_sources.join(", ")}</span>
            <span>Latency: {response.latency_ms} ms</span>
          </div>
          <p className="answer-box">{response.answer}</p>

          {response.sql_executed && (
            <details open>
              <summary>Executed Read-Only SQL (AST Validated)</summary>
              <pre>{response.sql_executed}</pre>
            </details>
          )}

          {response.rows.length > 0 && (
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
                      <td key={c}>{String(row[c] ?? "")}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
