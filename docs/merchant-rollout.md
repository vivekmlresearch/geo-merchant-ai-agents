# Merchant rollout

Open /merchant.html. Each verified Firebase identity has a single workspace. No team membership or delegation. Record one daily observation per date. Re-saving that date replaces it. Totals cover the latest 90 submitted dates. Reviews are English keyword flags for human review. The Google Business Profile audit reads up to 50 recently updated reviews. Publishing changes requires a separate action in Google Business Profile. Location comparisons are ranked listings, not a demand forecast.

## Local checks

Run the local live command in README.md. Anonymous mode uses a shared development workspace in outputs/merchants.sqlite. Never expose anonymous mode on the network. Use a separate Firebase project and test Stripe account for staging. Remove AUTH_MODE=none from the process environment for authenticated testing. Set AUTH_MODE=firebase and REQUIRE_SUBSCRIPTION=1, then restart.

Run python -m pytest -q and python scripts/load_merchants.py with the project virtual environment. The load script binds an ephemeral loopback port, overrides identity and uses temporary SQLite storage. It writes two records and reads them back for each of 1,000 tenants with 25 concurrent workflows. It exercises no external providers. Repeat under realistic authenticated traffic on a staging deployment before setting a capacity target.

## Cloud prerequisites

1. Use an approved billing-enabled project with an Artifact Registry repository, Terraform credentials and remote state, a Vertex model available in the chosen project, and an Agent Engine session resource. Configure dataset subscriptions for regional analytics. Verify existing default VPC and Redis connectivity requirements in infra/main.tf.
2. Register Firebase web authentication, enable email/password, allow the staging domain and configure verification and reset mail. The API checks verified email on Cloud Run. Keep direct client access to the named Firestore database denied. Use server IAM. Restrict access to Terraform state and test Firestore restore procedures.
3. Enable Maps JavaScript and Places API (New). Restrict the browser key by API and authorized website, the server key by API and appropriate egress restrictions. For IP restrictions use stable Cloud Run egress. Get Business Profile API access, enable Business Information and review APIs, configure the OAuth consent screen, business.manage scope and authorized JS origin. Use the numeric account and location IDs of a profile you manage.
4. Configure one recurring Stripe price, customer portal for that price, and a webhook for customer.subscription.created, updated, deleted, paused and resumed at /v1/merchant/stripe. Use the correct endpoint signing secret. A successful browser redirect alone grants no access. Test purchase, duplicate event delivery, payment failure, recovery and cancellation. Verify portal settings restrict plan changes to supported prices.
5. Create four Secret Manager secrets with active versions for the Maps browser key, Places server key, Stripe secret and Stripe webhook signing secret. Supply only secret names to Terraform. Set small provider quotas and alerts before testing.

## Deployment

Use infra/merchant.example.tfvars as a template for an ignored infra/merchant.auto.tfvars. Build and push the Dockerfile to the selected repository with Cloud Build. For example, run gcloud builds submit --tag IMAGE_URI --project PROJECT_ID from the repo root, replacing placeholders. Set image to the resulting immutable image digest. Set public_origin to the HTTPS origin configured with Stripe and Google.

Run terraform -chdir=infra init, terraform -chdir=infra validate and terraform -chdir=infra plan -out=rollout.tfplan. Review IAM, public ingress, protected database creation, paid resources and region. Apply the reviewed plan with terraform -chdir=infra apply rollout.tfplan. Configure DNS and certificate readiness for the selected domain. Keep the previous image digest for rollback.

## Staging acceptance

Use two separately verified staging accounts with active test subscriptions. Set STAGING_ORIGIN, STAGING_TOKEN_A and STAGING_TOKEN_B in the process environment, then run python scripts/validate_merchants.py. The check reads both workspaces, requires preexisting distinct profile names and makes billable Places calls. Never commit tokens. Confirm a signed-out request fails, the two browsers show only their own data, and Google Maps results match actual addresses. Check listing attribution and coverage in target regions. Authorize a managed profile, compare fields and review counts manually, and compare AI outputs with recorded evidence. Test disabled credentials, quota failures and unavailable regions. Verify email delivery, webhook retry monitoring, billing reconciliation, logging redaction, privacy notices, retention/deletion workflows and recovery before onboarding paying customers.
