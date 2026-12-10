"""Lightweight TF-IDF glossary & schema RAG retriever for the AI BI Assistant."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

GLOSSARY_DOCS: List[Tuple[str, str]] = [
    (
        "Gross Transaction Value (GTV)",
        "Sum of completed transaction amounts in core_transactions / ai_views.v_kpi_daily. Excludes failed, pending, and reversed transactions.",
    ),
    (
        "Fee Revenue",
        "Total transaction fees earned from completed transactions in ai_views.v_kpi_daily (total_fee_revenue).",
    ),
    (
        "Customer Churn Risk & Drivers",
        "Churn probability [0,1] and risk_band (Low, Medium, High, Critical) stored in ai_views.v_customer_risk_summary with top_drivers_json from XGBoost TreeSHAP.",
    ),
    (
        "Product Performance & Balances",
        "Product-level open accounts, total balances, completed transaction value, and fee revenue available in ai_views.v_product_performance.",
    ),
    (
        "Transaction Anomaly Queue",
        "Flagged transactions with anomaly_score [0,1], severity (Low, Medium, High, Critical), review_status, and reason_codes_json in ai_views.v_anomaly_queue.",
    ),
    (
        "Regional & Channel Breakdown",
        "v_kpi_daily exposes region_code, region_name, product_line, channel (mobile, web, pos, atm, wire, ach), and status.",
    ),
]


class GlossaryRetriever:
    """In-memory TF-IDF semantic retriever over canonical metric & view definitions."""

    def __init__(self) -> None:
        self.titles = [d[0] for d in GLOSSARY_DOCS]
        corpus = [f"{title}. {body}" for title, body in GLOSSARY_DOCS]
        self.vectorizer = TfidfVectorizer(stop_words="english")
        self.matrix = self.vectorizer.fit_transform(corpus)

    def retrieve(self, query: str, top_k: int = 2) -> List[str]:
        q_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(q_vec, self.matrix).ravel()
        top_idx = np.argsort(sims)[::-1][:top_k]
        return [
            f"{GLOSSARY_DOCS[i][0]}: {GLOSSARY_DOCS[i][1]}"
            for i in top_idx
            if sims[i] > 0.05
        ] or [f"{GLOSSARY_DOCS[0][0]}: {GLOSSARY_DOCS[0][1]}"]


_RETRIEVER = GlossaryRetriever()


def retrieve_glossary_context(question: str, top_k: int = 2) -> List[str]:
    return _RETRIEVER.retrieve(question, top_k=top_k)
