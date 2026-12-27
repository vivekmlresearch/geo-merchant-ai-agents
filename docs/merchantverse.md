# MerchantVerse AI · Autonomous Commerce Digital Twin

## Product vision

Build a living representation of physical and digital commerce that helps each merchant test decisions before investing, authorize the next step and learn from measured outcomes. The long-term ambition is one million merchants. That number is a design goal. The supplied screenshots mention 118 technologies and seven categories without enumerating the 118 items. The visible layers and capabilities are mapped below.

| Business domain | What the current workspace observes or models |
| --- | --- |
| Physical stores | Listing details, hours and a read-only Google Business Profile audit |
| Customer demand | Daily sales quantities, calls, views and visits recorded separately |
| Inventory | Available units, unmet demand and the working budget |
| Supply chain | Unit costs, supplier terms to verify and stock coverage |
| Profitability | Contribution, fixed costs, break-even volume and realized variance |
| Geospatial intelligence | Google Maps and external Earth links in the connected experience |
| Digital commerce | Catalog completeness and issue counts from processed product records |
| Competitor intelligence | Merchant-supplied rival quotes and optional Places comparison |
| Future scenarios | Baseline, proposed volume, downside and uncertainty checks |

The current loop is observe → forecast → simulate → recommend → approve a target → measure the outcome. Approval records an internal target. It never submits orders, modifies prices or publishes listings. The next review can reference the last measured variance. No production model retrains itself.

## Architecture extracted from the screenshots

| Layer | Intended role and current boundary |
| --- | --- |
| Generative experience | Angular, Material, Signals, prerendered HTML, hydration, deferred Lit link, A2UI and Flutter. The local browser lab also runs without the app server once cached. |
| Multi-agent intelligence | Google ADK, A2A and 20 agent skills. Two or three specialists run per decision. The local team uses deterministic guidance and optional model summaries. Existing cloud session and memory integrations remain separate. |
| Physical world twin | Maps, GIS, Street View and Earth. Earth opens externally. Earth Engine analysis requires a separate implementation. |
| Commerce twin | Merchant Center, Business Profile, BigQuery and merchant records. SQLite is local. Firestore is available in the hosted profiles. |
| Predictive intelligence | CPU JAX, Flax NNX, local Gemma via Ollama, optional TimesFM and a transparent weekday baseline. |
| Simulation engine | OR-Tools, JAX/XLA, sensitivity analysis and Pallas CPU interpretation. MaxText and TPU training are research directions. |
| Evaluation and improvement | Local trajectory checks, test cases, scenario simulation, custom scoring and sampled model grounding. Changes require review. |
| Traceability and governance | Authenticated workspaces, explicit approval, per-user quotas, optional Cloud Trace and Logging, restricted BigQuery queries, optional Model Armor in the full stack. Looker and enterprise audit integrations remain future work. |
| Enterprise infrastructure | Cloud Run with zero minimum instances. The starter configuration is separate from the larger paid stack. |

The screenshots place local Gemma before Gemini and identify local or free-tier data and evaluation services. Merchant records remain separate from test fixtures. Only automated tests and research experiments use controlled inputs. Cloud usage can have a cost even where a software license is free.

## Run locally on Windows

From the repository root, run these commands in PowerShell. The first command needs network access to install packages. The launcher binds to loopback and bypasses external data services, model APIs and billing.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe scripts/local.py
~~~

Open [Decision lab](http://127.0.0.1:8080/twin.html), [workspace](http://127.0.0.1:8080/merchant.html), [home dashboard](http://127.0.0.1:8080/), [specialist chat](http://127.0.0.1:8080/chat.html) or [Angular](http://127.0.0.1:8080/ng/). To run A2A in another terminal use `.\.venv\Scripts\python.exe scripts/local.py --a2a`. The card is at [port 8081](http://127.0.0.1:8081/.well-known/agent-card.json). Local mode uses a shared loopback workspace and must stay on a trusted machine. A2A returns guidance without reading workspace data.

1. Record units sold on the dashboard. Blank units are unknown. Zero is an observation.
2. Use the same period, currency and product throughout a comparison. The model assumes every sold unit consumes variable budget. Demand is an input, independent of price until you change it.
3. Enter current and proposed assumptions. The optimizer selects units subject to demand, stock and variable budget. It maximizes contribution and avoids unnecessary units on ties. The baseline continues existing sales even if unprofitable. Fixed expenses are charged in both cases. A demand drop reduces realized sales within planned volume.
4. Optionally supply a standard deviation in units. CPU JAX simulates 4,096 normal demand draws with a fixed seed, rounds to units and caps sales at planned volume. The 10th, 50th and 90th percentiles reflect those assumptions. Consider distributions carefully for sparse or seasonal demand.
5. Review the assumptions before approval. The latest draft replaces earlier drafts. An approved target remains until another target replaces it. Enter the realized result to compare actual and modeled profit.
6. After a successful online visit and service-worker installation the decision lab can reload offline. Browser-only operation supports arithmetic. ADK, saved targets, workspace data and uncertainty require the local server. API responses, credentials and merchant data are excluded from the shell cache.

## Execute a full-team review

Select Execute on any web page to run all twenty local ADK specialists once. Each click uses one daily plan. Normal chat keeps selective routing. Execution uses saved profile data, daily metrics, a saved forecast and the latest scenario comparison or approved target. To include catalog quality, audit a file in Workspace and choose Save only counts. Unsaved edits and product files are excluded. No external changes are made.

The team checks evidence in order, with the CEO summarizing prior findings. Completed means the run finished. Needs input means a specialist requires additional data to make a finding. A failed specialist marks the run failed while allowing the rest to continue.

[AI traceability](http://127.0.0.1:8080/activity.html) shows per-agent evidence, duration, result and next step. Timeline links related proposals. Technology preserves all 58 source entries and their original markers in four categories. Observations reflect explicit instrumentation. The optional remote services are not provisioned by this page. Performance summarizes the latest 50 recorded runs with a local two-second target. History supports filtering and JSON export.

Run records include derived business metrics. Treat exports as confidential. The visible 50-run window is not an automatic data deletion policy. Local development uses one shared loopback workspace. Use the authenticated deployment for multiple merchants.

## Cost controls

| Control | Behavior |
| --- | --- |
| Model routing | Default summaries use rules. Set MV_GEMMA_MODEL to a local Gemma tag already installed in Ollama. Simple summaries use loopback inference. In connected mode only, complex summaries may use Gemini when MV_ALLOW_GEMINI=1, MV_GEMINI_KEY and MV_GEMINI_MODEL are all configured. Use an eligible project and obtain consent for external processing first. |
| Selective activation | Topic aliases and a partner map route to at most three ADK specialists. The lead selector allows an explicit choice. |
| Computation | Scenario monetary inputs are integer minor units. CP-SAT solves the volume problem. A closed-form bound covers installations without OR-Tools. |
| Semantic reuse | Synonyms map to the same intent tuple. Only generic public skill guidance is reused. Live results, account facts, private prompts and predictions never share that cache. |
| Context | Only selected specialist notes enter the summary prompt, capped at 1,400 characters. Output caps are 160 local or 240 Gemini tokens. |
| Forecast batching | On startup and daily while the local server runs, the loopback account gets a seven-day forecast from at least 14 consecutive sales records. The most recent contiguous segment is used. Run python -m geo_agent.batch local:127.0.0.1 for an immediate refresh. Check the displayed cutoff date. |
| SQL | infra/merchant_metrics.sql defines date partitions, required partition filters and tenant, location and SKU clustering for owned tables. The helper uses parameters, a 90-day window and a billing ceiling. No hosted table is created automatically. |
| Evaluation | EVAL_SAMPLE_PERCENT controls existing opt-in cloud grounding checks. The default is 5%. Local scenarios and constraints can be checked on every build. |
| Idle costs | Both Cloud Run definitions have zero minimum instances. The starter omits always-on Redis and load-balancer resources. |
| FinOps | MV_DAILY_PLANS limits server plans by merchant and date. Local counters reset with the process. Hosted reservations use Firestore transactions. Existing request and Places limits remain separate. Optional budget alerts are notifications. |

## Models and research

Ollama weights and TimesFM are optional. No model weights are bundled. For TimesFM install the [2.5 PyTorch implementation](https://huggingface.co/google/timesfm-2.5-200m-pytorch) in a compatible environment and set MV_TIMESFM_DIR to the local checkpoint directory. The batch runs with Hugging Face offline mode. Without this setting, forecasts use prior observations for the corresponding weekday and explicitly identify that method. A broken configured model fails the batch. Check the cutoff date before using any previous result.

| Research direction | Current deliverable |
| --- | --- |
| Multi-agent reinforcement learning | Flax NNX independent categorical policies with a reward baseline in geo_agent/research.py |
| Merchant foundation model | MaxText and TPU pretraining remain unimplemented. Require a rights-cleared corpus, holdout design, hardware and a separate budget. |
| Business reasoning post-training | Optional Gemma inference. Tunix fine-tuning is deferred. No merchant text is exported for training. |
| Differentiable economics | JAX gradients of a price-sensitive choice model, compiled with XLA |
| Monte Carlo acceleration | Compiled CPU Monte Carlo and a Pallas kernel correctness experiment. No TPU benchmark. |
| Probabilistic forecasting | TimesFM batch adapter with point and interval outputs, subject to available weights |
| Market competition | Simultaneous own-price gradient updates for competing merchants. No convergence claim. |
| Multi-objective decisions | CP-SAT prioritizes contribution and breaks ties in favor of fewer units. |
| Agent improvement | Outcome feedback and deterministic scenario rubrics. No autonomous model updates. |
| Semantic retrieval | Local role synonyms and public instructions. Managed embeddings and Vector Search are excluded from the zero-fee path. |

## Google deployment choices

Use **infra/starter** for the smaller hosted profile. It requires a project, prebuilt image, a configured Firebase web app with verified email login and an existing native default Firestore database with direct client access denied. Provide project, image and firebase_web_key as Terraform variables. Set billing_account, currency and alert_units to enable project budget notifications at 50%, 80% and 100%. Review the plan before applying. Cloud Run starts with disabled external commerce APIs and local calculations. This profile does not include a model server, JAX, a hosted forecast worker or a subscription requirement. A hosted batch needs an authorized separate worker. Do not apply the full infra configuration for a no-fee trial.

Use the [connected rollout guide](merchant-rollout.md) for paid integrations. Google Merchant product audits use an explicitly approved OAuth client, the content scope and processed products API. Set GBP_CLIENT_ID to the registered web client and authorize in the dashboard. The read-only audit checks the first page of up to 100 records. Local JSON audits need no Google account. Configure OAuth domains and developer registration before use.

Review [Google Cloud free program](https://cloud.google.com/free/docs/free-cloud-features), [Firestore quota](https://firebase.google.com/docs/firestore/quotas), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) and [billing budgets](https://cloud.google.com/billing/docs/how-to/budgets) for the selected project. Free quotas vary and eligibility does not guarantee a zero invoice. The repository contains Cloud Build, Artifact Registry, monitoring hooks and optional Secret Manager bindings. The starter does not activate extra services such as Functions, Storage, Pub/Sub, Tasks, Scheduler, Cloud Deploy, API Gateway, managed vector retrieval, FCM, Remote Config or Performance Monitoring. They should be evaluated only for a defined workflow and quota.

## Verification

Run python -m pytest -q and python -m evals.commerce_eval. The latter checks specialist selection and verifies each solution against exhaustive enumeration. The Angular project uses Node 24. The Flutter AI Toolkit chat uses AG-UI text streaming. The separate experiments/genui package handles GenUI parsing because its current A2UI dependency conflicts with the mobile renderer. The main Flutter client still needs a hosted identity flow for authenticated deployments.
