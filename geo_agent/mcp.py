"""Optional Google-managed MCP servers, switched on with GEO_MCP=maps,bigquery."""
import os

MAPS_URL = "https://mapstools.googleapis.com/mcp"
BIGQUERY_URL = "https://bigquery.googleapis.com/mcp"


def enabled() -> set:
    return {s.strip() for s in os.getenv("GEO_MCP", "").lower().split(",") if s.strip()}


def _bigquery_headers(_context=None) -> dict:
    import google.auth
    from google.auth.transport.requests import Request

    credentials, project = google.auth.default(scopes=["https://www.googleapis.com/auth/bigquery"])
    credentials.refresh(Request())
    return {"Authorization": f"Bearer {credentials.token}",
            "x-goog-user-project": os.getenv("GOOGLE_CLOUD_PROJECT") or project or ""}


def toolsets() -> list:
    if not enabled():
        return []
    from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

    found = []
    if "maps" in enabled() and os.getenv("GOOGLE_MAPS_API_KEY"):
        found.append(McpToolset(connection_params=StreamableHTTPConnectionParams(
            url=MAPS_URL, headers={"X-Goog-Api-Key": os.environ["GOOGLE_MAPS_API_KEY"]}),
            tool_filter=["search_places", "compute_routes", "lookup_weather"]))
    if "bigquery" in enabled():
        # Read-only tools only. Grant the identity roles/bigquery.dataViewer and set project quotas:
        # model-written SQL does not pass through this app's byte cap.
        found.append(McpToolset(connection_params=StreamableHTTPConnectionParams(url=BIGQUERY_URL),
                                header_provider=_bigquery_headers,
                                tool_filter=["list_dataset_ids", "list_table_ids", "get_table_info",
                                             "execute_sql_readonly"]))
    return found
