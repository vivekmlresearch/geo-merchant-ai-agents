"""Authenticated staging check. No payment, profile update or review writes."""
import os
from urllib.parse import urlsplit

import httpx


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    origin = os.environ["STAGING_ORIGIN"].rstrip("/")
    url = urlsplit(origin)
    check(url.scheme == "https" and url.hostname and not url.username and not url.path
          and not url.query and not url.fragment, "Set the trusted HTTPS staging origin")
    with httpx.Client(base_url=origin, timeout=30, follow_redirects=False) as client:
        check(client.get("/v1/merchant").status_code == 401, "Anonymous requests must fail")
        cfg = client.get("/config").raise_for_status().json()
        check(cfg["live"] and cfg["places_configured"] and not cfg["local"], "Check live settings")
        names = []
        for key in ["STAGING_TOKEN_A", "STAGING_TOKEN_B"]:
            headers = {"Authorization": "Bearer " + os.environ[key]}
            d = client.get("/v1/merchant", headers=headers).raise_for_status().json()
            names.append(d["profile"]["name"])
            check(d["subscription"] in ["active", "trialing"], "Check staging subscriptions")
        check(names[0] != names[1], "Expected two distinct preconfigured staging businesses")
        result = client.post("/v1/merchant/compare", headers=headers, json={
            "category": "cafes", "first": "Pune, India", "second": "Nairobi, Kenya"})
        groups = result.raise_for_status().json()
        check(len(groups) == 2 and all(g["matches"] for g in groups), "No live matches")
        for group in groups:
            for pin in group["matches"]:
                props = pin["properties"]
                check(props["source"] == "google_maps" and props["place_id"], "Invalid source")
                lng, lat = pin["geometry"]["coordinates"]
                check(-180 <= lng <= 180 and -90 <= lat <= 90, "Invalid coordinates")
    print("Staging access, distinct profiles, subscriptions and live Places response checks passed.")


if __name__ == "__main__":
    main()
