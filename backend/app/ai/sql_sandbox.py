"""AST-validated read-only SQL sandbox for Module 3 (AI Business Intelligence Assistant)."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Set, Tuple

import sqlglot
from sqlglot import exp
from sqlalchemy import text
from sqlalchemy.engine import Engine

ALLOWED_VIEWS: Set[str] = {
    "ai_views.v_kpi_daily",
    "ai_views.v_customer_risk_summary",
    "ai_views.v_product_performance",
    "ai_views.v_anomaly_queue",
}

FORBIDDEN_FUNCTIONS: Set[str] = {
    "pg_sleep",
    "pg_read_file",
    "pg_ls_dir",
    "dblink",
    "load_extension",
    "randomblob",
    "zeroblob",
    "sqlite_version",
}

FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Merge,
    exp.Grant,
    exp.Revoke,
)

MAX_ROW_LIMIT = 200


class SQLValidationError(ValueError):
    """Raised when generated SQL violates Insight360 sandbox policies."""


def validate_and_rewrite_sql(raw_sql: str, target_dialect: str = "postgres") -> str:
    """Validate SQL AST strictly and rewrite allowlisted view names for target dialect.

    Rules enforced:
    1. Single statement only.
    2. Top-level expression must be a SELECT (with optional WITH CTEs / UNION of SELECTs).
    3. Zero DML/DDL/Command expressions or dangerous functions anywhere in the AST.
    4. All non-CTE table references must belong to ALLOWED_VIEWS (`ai_views.*`).
    5. Mandatory LIMIT <= 200.
    """
    cleaned = raw_sql.strip().rstrip(";").strip()
    if not cleaned:
        raise SQLValidationError("Empty SQL query.")

    try:
        parsed_list = sqlglot.parse(cleaned, read="postgres")
    except Exception as exc:
        raise SQLValidationError(f"SQL syntax error: {exc}") from exc

    if len(parsed_list) != 1 or parsed_list[0] is None:
        raise SQLValidationError("Exactly one SQL statement is permitted.")

    tree = parsed_list[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLValidationError(f"Only SELECT queries are permitted (got {type(tree).__name__}).")

    # Collect CTE names defined in WITH clauses so they aren't rejected as unknown tables
    cte_names: Set[str] = set()
    for cte in tree.find_all(exp.CTE):
        if cte.alias:
            cte_names.add(cte.alias.lower())

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise SQLValidationError(f"Forbidden SQL operation: {type(node).__name__}")
        if isinstance(node, exp.Anonymous) and node.name.lower() in FORBIDDEN_FUNCTIONS:
            raise SQLValidationError(f"Forbidden SQL function: {node.name}")
        if isinstance(node, exp.Func) and node.sql_name().lower() in FORBIDDEN_FUNCTIONS:
            raise SQLValidationError(f"Forbidden SQL function: {node.sql_name()}")

    for tbl in tree.find_all(exp.Table):
        schema_part = (tbl.db or "").lower()
        name_part = (tbl.name or "").lower()
        full_name = f"{schema_part}.{name_part}" if schema_part else name_part

        if not schema_part and name_part in cte_names:
            continue

        if full_name not in ALLOWED_VIEWS:
            raise SQLValidationError(
                f"Access denied to '{full_name}'. Only curated ai_views.* views are accessible."
            )

        if target_dialect == "sqlite":
            # Rewrite `ai_views.v_name` -> `ai_views_v_name`
            tbl.set("db", None)
            tbl.set("this", exp.to_identifier(f"{schema_part}_{name_part}"))

    # Enforce LIMIT <= MAX_ROW_LIMIT
    if isinstance(tree, exp.Select):
        existing_limit = tree.args.get("limit")
        if existing_limit is None:
            tree = tree.limit(MAX_ROW_LIMIT)
        else:
            try:
                limit_val = int(existing_limit.expression.name)
                if limit_val > MAX_ROW_LIMIT or limit_val <= 0:
                    tree = tree.limit(MAX_ROW_LIMIT)
            except Exception:
                tree = tree.limit(MAX_ROW_LIMIT)

    out_dialect = "sqlite" if target_dialect == "sqlite" else "postgres"
    return tree.sql(dialect=out_dialect)


def execute_safe_sql(ro_engine: Engine, raw_sql: str) -> Tuple[str, List[str], List[Dict[str, Any]], int]:
    """Validate and execute SQL against the strictly read-only engine."""
    is_pg = ro_engine.dialect.name.startswith("postgresql")
    target_dialect = "postgres" if is_pg else "sqlite"
    safe_sql = validate_and_rewrite_sql(raw_sql, target_dialect=target_dialect)

    t0 = time.perf_counter()
    with ro_engine.connect() as conn:
        if is_pg:
            conn.execute(text("SET LOCAL statement_timeout = '3000ms'"))
        result = conn.execute(text(safe_sql))
        columns = list(result.keys())
        rows = [dict(r) for r in result.mappings().all()]
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    return safe_sql, columns, rows, elapsed_ms
