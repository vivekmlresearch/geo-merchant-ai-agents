terraform {
  required_providers {
    google = { source = "hashicorp/google", version = ">= 6.0" }
  }
}

variable "project" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "image" { type = string }
variable "agent_engine_id" {
  type        = string
  description = "Agent Engine instance used for shared sessions"
}
variable "max_instances" {
  type    = number
  default = 100
}
variable "maps_secrets" {
  description = "Secret Manager secret names, not the key values"
  type        = object({ GOOGLE_MAPS_API_KEY = string, GOOGLE_PLACES_SERVER_KEY = string })
}

variable "merchant" {
  description = "Public client configuration and Stripe Secret Manager resource names"
  type = object({
    firebase_web_key    = string
    gbp_client_id       = string
    public_origin       = string
    stripe_price_id     = string
    stripe_secret_name  = string
    webhook_secret_name = string
    gemini_model        = string
  })
}

locals {
  app_secrets = merge(var.maps_secrets, {
    STRIPE_SECRET_KEY     = var.merchant.stripe_secret_name
    STRIPE_WEBHOOK_SECRET = var.merchant.webhook_secret_name
  })
}

resource "google_firestore_database" "merchant" {
  project                           = var.project
  name                              = "merchants"
  location_id                       = var.region
  type                              = "FIRESTORE_NATIVE"
  delete_protection_state           = "DELETE_PROTECTION_ENABLED"
  point_in_time_recovery_enablement = "POINT_IN_TIME_RECOVERY_ENABLED"
  depends_on                        = [google_project_service.apis]
}

provider "google" {
  project = var.project
  region  = var.region
}

resource "google_project_service" "apis" {
  for_each = toset(["firestore.googleapis.com", "places.googleapis.com", "maps-backend.googleapis.com", "secretmanager.googleapis.com", "run.googleapis.com", "aiplatform.googleapis.com", "redis.googleapis.com",
  "bigquery.googleapis.com", "cloudtrace.googleapis.com", "compute.googleapis.com", "identitytoolkit.googleapis.com", "isochrones.googleapis.com", "routeoptimization.googleapis.com"])
  service            = each.value
  disable_on_destroy = false
}

resource "google_service_account" "app" {
  account_id = "geo-agents"
}

resource "google_project_iam_member" "app" {
  for_each = toset(["roles/datastore.user", "roles/aiplatform.user", "roles/bigquery.jobUser", "roles/bigquery.dataViewer",
    "roles/storage.objectViewer", "roles/discoveryengine.viewer", "roles/cloudtrace.agent",
  "roles/logging.logWriter", "roles/routeoptimization.editor"])
  project = var.project
  role    = each.value
  member  = "serviceAccount:${google_service_account.app.email}"
}

resource "google_redis_instance" "cache" {
  name               = "geo-agents"
  tier               = "STANDARD_HA"
  memory_size_gb     = 1
  authorized_network = "default"
  depends_on         = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "maps" {
  for_each   = local.app_secrets
  secret_id  = each.value
  role       = "roles/secretmanager.secretAccessor"
  member     = "serviceAccount:${google_service_account.app.email}"
  depends_on = [google_project_service.apis]
}

resource "google_cloud_run_v2_service" "api" {
  name     = "geo-agents"
  location = var.region
  # With a domain, traffic must come through the load balancer so Cloud Armor cannot be bypassed.
  ingress = var.domain == "" ? "INGRESS_TRAFFIC_ALL" : "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  template {
    service_account                  = google_service_account.app.email
    timeout                          = "300s"
    max_instance_request_concurrency = 40
    scaling {
      min_instance_count = 0
      max_instance_count = var.max_instances
    }
    vpc_access {
      egress = "PRIVATE_RANGES_ONLY"
      network_interfaces {
        network    = "default"
        subnetwork = "default"
      }
    }
    containers {
      image = var.image
      resources { limits = { cpu = "2", memory = "2Gi" } }
      dynamic "env" {
        for_each = {
          GOOGLE_CLOUD_PROJECT      = var.project
          GOOGLE_CLOUD_LOCATION     = "global"
          GOOGLE_GENAI_USE_VERTEXAI = "TRUE"
          REGION                    = var.region
          GEMINI_MODEL              = var.merchant.gemini_model
          MERCHANT_DATABASE         = google_firestore_database.merchant.name
          FIREBASE_WEB_KEY          = var.merchant.firebase_web_key
          GBP_CLIENT_ID             = var.merchant.gbp_client_id
          PUBLIC_ORIGIN             = var.merchant.public_origin
          STRIPE_PRICE_ID           = var.merchant.stripe_price_id
          REQUIRE_SUBSCRIPTION      = "1"
          GEO_AGENT_DEMO            = "0"
          USE_DECISIONS             = "1"
          AUTH_MODE                 = "firebase"
          OTEL_TO_CLOUD             = "1"
          MODEL_ARMOR_TEMPLATE      = google_model_armor_template.prompts.name
          AGENT_ENGINE_ID           = var.agent_engine_id
          REDIS_URL                 = "redis://${google_redis_instance.cache.host}:${google_redis_instance.cache.port}"
        }
        content {
          name  = env.key
          value = env.value
        }
      }
      dynamic "env" {
        for_each = local.app_secrets
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }
      startup_probe {
        http_get { path = "/healthz" }
      }
    }
  }
  depends_on = [google_project_service.apis, google_project_iam_member.app, google_secret_manager_secret_iam_member.maps]
}

# The service is reachable publicly; the app itself requires a signed-in user for every API call.
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.api.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "url" { value = google_cloud_run_v2_service.api.uri }
