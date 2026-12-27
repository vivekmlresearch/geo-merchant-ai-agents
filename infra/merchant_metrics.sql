-- Run only in an explicitly approved BigQuery project with a default dataset.
CREATE TABLE IF NOT EXISTS merchant_metrics (
  day DATE NOT NULL,
  tenant_key STRING NOT NULL,
  location_key STRING NOT NULL,
  sku STRING NOT NULL,
  units INT64,
  revenue_minor INT64
)
PARTITION BY day
CLUSTER BY tenant_key, location_key, sku
OPTIONS(require_partition_filter=TRUE);
