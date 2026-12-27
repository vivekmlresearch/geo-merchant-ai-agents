"""Parameterised, cost-capped BigQuery access."""
import re

from ..config import settings

_IDENT = re.compile(r"^[A-Za-z0-9_\-]+(\.[A-Za-z0-9_\-]+)?$")


def table(dataset: str, name: str) -> str:
    """Fully-qualified table id. Identifiers cannot be query parameters, so validate."""
    cfg = settings()
    if not dataset or not _IDENT.match(dataset):
        raise ValueError(f"Invalid or missing dataset: {dataset!r}. Check your .env file.")
    prefix = dataset if "." in dataset else f"{cfg.project}.{dataset}"
    return f"`{prefix}.{name}`"


def run(sql: str, params: dict) -> list:
    from google.cloud import bigquery

    cfg = settings()
    kinds = {bool: "BOOL", int: "INT64", float: "FLOAT64", str: "STRING"}
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter(k, kinds[type(v)], v) for k, v in params.items()
        ],
        maximum_bytes_billed=cfg.max_bytes,
        labels={"app": "geo-agent"},
    )
    client = bigquery.Client(project=cfg.project or None)
    return [dict(r) for r in client.query(sql, job_config=job_config).result()]


def merchant_daily(dataset, uid, first, last):
    """Authenticated server callers supply the UID. Query at most 90 partitions."""
    import hashlib
    from datetime import date
    start, end = date.fromisoformat(first), date.fromisoformat(last)
    if not 0 <= (end-start).days < 90:
        raise ValueError("Expected one to ninety days")
    return run(f"""SELECT day, SUM(units) AS units, SUM(revenue_minor) AS revenue_minor
        FROM {table(dataset, 'merchant_metrics')}
        WHERE tenant_key = @owner AND day BETWEEN DATE(@first) AND DATE(@last)
        GROUP BY day ORDER BY day""",
        {"owner": hashlib.sha256(uid.encode()).hexdigest(), "first": first, "last": last})
