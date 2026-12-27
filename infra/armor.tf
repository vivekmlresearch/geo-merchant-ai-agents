# Model Armor screens prompts; Cloud Armor (needs a domain) rate-limits and filters at the edge.

variable "model_armor_location" {
  type    = string
  default = "us-central1"
}
variable "domain" {
  type        = string
  default     = ""
  description = "DNS name for the HTTPS load balancer. Empty skips the load balancer and Cloud Armor."
}

locals {
  edge = var.domain == "" ? 0 : 1
}

resource "google_project_service" "armor" {
  service            = "modelarmor.googleapis.com"
  disable_on_destroy = false
}

resource "google_model_armor_template" "prompts" {
  location    = var.model_armor_location
  template_id = "geo-agents-prompts"
  filter_config {
    pi_and_jailbreak_filter_settings {
      filter_enforcement = "ENABLED"
      confidence_level   = "MEDIUM_AND_ABOVE"
    }
    malicious_uri_filter_settings {
      filter_enforcement = "ENABLED"
    }
  }
  depends_on = [google_project_service.armor]
}

resource "google_project_iam_member" "armor" {
  project = var.project
  role    = "roles/modelarmor.user"
  member  = "serviceAccount:${google_service_account.app.email}"
}

resource "google_compute_security_policy" "edge" {
  count = local.edge
  name  = "geo-agents-edge"

  rule {
    action   = "deny(403)"
    priority = 900
    match {
      expr { expression = "evaluatePreconfiguredWaf('sqli-v33-stable', {'sensitivity': 1})" }
    }
  }
  rule {
    action   = "throttle"
    priority = 1000
    match {
      versioned_expr = "SRC_IPS_V1"
      config { src_ip_ranges = ["*"] }
    }
    rate_limit_options {
      conform_action = "allow"
      exceed_action  = "deny(429)"
      enforce_on_key = "IP"
      rate_limit_threshold {
        count        = 300
        interval_sec = 60
      }
    }
  }
  rule {
    action   = "allow"
    priority = 2147483647
    match {
      versioned_expr = "SRC_IPS_V1"
      config { src_ip_ranges = ["*"] }
    }
  }
}

resource "google_compute_region_network_endpoint_group" "run" {
  count                 = local.edge
  name                  = "geo-agents"
  region                = var.region
  network_endpoint_type = "SERVERLESS"
  cloud_run { service = google_cloud_run_v2_service.api.name }
}

resource "google_compute_backend_service" "api" {
  count                 = local.edge
  name                  = "geo-agents"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  protocol              = "HTTPS"
  security_policy       = google_compute_security_policy.edge[0].id
  backend { group = google_compute_region_network_endpoint_group.run[0].id }
}

resource "google_compute_url_map" "api" {
  count           = local.edge
  name            = "geo-agents"
  default_service = google_compute_backend_service.api[0].id
}

resource "google_compute_managed_ssl_certificate" "api" {
  count = local.edge
  name  = "geo-agents"
  managed { domains = [var.domain] }
}

resource "google_compute_target_https_proxy" "api" {
  count            = local.edge
  name             = "geo-agents"
  url_map          = google_compute_url_map.api[0].id
  ssl_certificates = [google_compute_managed_ssl_certificate.api[0].id]
}

resource "google_compute_global_address" "api" {
  count = local.edge
  name  = "geo-agents"
}

resource "google_compute_global_forwarding_rule" "api" {
  count                 = local.edge
  name                  = "geo-agents"
  load_balancing_scheme = "EXTERNAL_MANAGED"
  ip_address            = google_compute_global_address.api[0].id
  port_range            = "443"
  target                = google_compute_target_https_proxy.api[0].id
}

output "load_balancer_ip" {
  value = one(google_compute_global_address.api[*].address)
}
