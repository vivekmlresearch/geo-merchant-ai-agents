terraform {
  required_providers {
    google = { source = "hashicorp/google", version = ">= 6.0" }
  }
}
variable "project" { type = string }
variable "image" { type = string }
variable "firebase_web_key" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "billing_account" {
  type    = string
  default = ""
}
variable "alert_units" {
  type    = number
  default = 1
}
variable "currency" {
  type    = string
  default = "USD"
}
provider "google" {
  project = var.project
  region  = var.region
}
resource "google_project_service" "apis" {
  for_each           = toset(concat(["run.googleapis.com", "firestore.googleapis.com", "identitytoolkit.googleapis.com"], var.billing_account == "" ? [] : ["billingbudgets.googleapis.com"]))
  service            = each.key
  disable_on_destroy = false
}
resource "google_service_account" "starter" {
  account_id = "merchantverse-starter"
}
resource "google_project_iam_member" "database" {
  project = var.project
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.starter.email}"
}
# Use the project's existing default database to avoid adding a second database.
resource "google_cloud_run_v2_service" "starter" {
  name     = "merchantverse-starter"
  location = var.region
  template {
    service_account                  = google_service_account.starter.email
    max_instance_request_concurrency = 20
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image = var.image
      resources {
        limits   = { cpu = "1", memory = "1Gi" }
        cpu_idle = true
      }
      dynamic "env" {
        for_each = {
          GOOGLE_CLOUD_PROJECT = var.project
          FIREBASE_WEB_KEY     = var.firebase_web_key
          MERCHANT_DATABASE    = "(default)"
          GEO_AGENT_DEMO       = "0"
          AUTH_MODE            = "firebase"
          MV_LOCAL_ONLY        = "1"
          MV_DAILY_PLANS       = "10"
          REQUESTS_PER_MINUTE  = "12"
          USE_DECISIONS        = "0"
          MV_ALLOW_GEMINI      = "0"
          OTEL_TO_CLOUD        = "0"
        }
        content {
          name  = env.key
          value = env.value
        }
      }
    }
  }
  depends_on = [google_project_service.apis, google_project_iam_member.database]
}
resource "google_cloud_run_v2_service_iam_member" "web" {
  name     = google_cloud_run_v2_service.starter.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
data "google_project" "current" { project_id = var.project }
resource "google_billing_budget" "alerts" {
  count           = var.billing_account == "" ? 0 : 1
  billing_account = var.billing_account
  display_name    = "MerchantVerse project monthly alerts"
  budget_filter {
    projects        = ["projects/${data.google_project.current.number}"]
    calendar_period = "MONTH"
  }
  amount {
    specified_amount {
      currency_code = var.currency
      units         = tostring(var.alert_units)
    }
  }
  dynamic "threshold_rules" {
    for_each = [0.5, 0.8, 1.0]
    content { threshold_percent = threshold_rules.value }
  }
  depends_on = [google_project_service.apis]
}
output "url" { value = google_cloud_run_v2_service.starter.uri }
