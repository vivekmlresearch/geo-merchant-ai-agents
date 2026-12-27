"""Export agent traces to Cloud Trace."""
import logging
import os


def setup() -> None:
    if os.getenv("OTEL_TO_CLOUD", "0") != "1":
        return
    try:
        from google.adk.telemetry.google_cloud import get_gcp_exporters, get_gcp_resource
        from google.adk.telemetry.setup import maybe_set_otel_providers

        maybe_set_otel_providers([get_gcp_exporters(enable_cloud_tracing=True)],
                                 otel_resource=get_gcp_resource(os.environ["GOOGLE_CLOUD_PROJECT"]))
    except Exception:
        logging.getLogger("geo").exception("telemetry disabled")
