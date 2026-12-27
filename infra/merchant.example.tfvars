project = "PROJECT_ID"
region = "us-central1"
image = "IMAGE_URI_AT_DIGEST"
domain = "app.example.com"
agent_engine_id = "ENGINE_ID"
maps_secrets = {
  GOOGLE_MAPS_API_KEY = "maps-browser"
  GOOGLE_PLACES_SERVER_KEY = "places-server"
}
merchant = {
  firebase_web_key = "FIREBASE_PUBLIC_WEB_KEY"
  gbp_client_id = "GOOGLE_OAUTH_CLIENT_ID"
  public_origin = "https://app.example.com"
  stripe_price_id = "price_REPLACE"
  stripe_secret_name = "stripe-secret"
  webhook_secret_name = "stripe-webhook"
  gemini_model = "ENABLED_VERTEX_MODEL"
}
