---
name: Merchant AI
theme:
  default: light
  light: { canvas: "#f4f7fc", surface: "#ffffff", ink: "#18263a", primary: "#125ac5", positive: "#006852" }
  dark: { canvas: "#0e1521", surface: "#182232", ink: "#e5edf9", primary: "#a4c9ff", positive: "#90edce" }
type:
  family: Google Sans Flex
  display: { weight: 590, min: 28px, max: 38px }
  title: { weight: 600, size: 21px }
  body: { weight: 400, size: 15px }
  label: { weight: 700, size: 11px, tracking: 1.4px }
layout:
  rail: 228px
  header: 76px
  surfaceRadius: 24px
  comfortable: 22px
  compact: 13px
  railCollapse: 1150px
  splitCollapse: 890px
motion:
  response: "320ms cubic-bezier(.2,.85,.3,1.15)"
  reduced: none
---

# Merchant AI

## 1. Vision and personas

Help a merchant spot a local problem, inspect evidence, choose a reversible action and track the outcome. A Store Manager reconciles stock before customers travel. A Regional Merchant Lead compares coverage across areas. An Agency Partner reviews spend against attributed revenue. A Compliance Auditor follows a decision from its input and recorded skill to the exported trace. These personas describe workflows. They do not confer authorization.

## 2. Information architecture

- Business → Control tower → Merchant portfolio → Location detail, Workspace, Maps & Earth, Campaigns.
- Intelligence → Agent flow (live ADK graph, events, state), Recommendations → agent evidence or relevant tool, Decision lab → approve a target → record an outcome, Ask agents, Live operations.
- Oversight → AI traceability → Team / Agents / Timeline / Skills / Technology / Performance / History. Evaluation → run comparison. Agent metrics → 20-metric radar, trends and cases. About tech stack → service and agent directory.

## 3. Eight primary views

1. **Control tower.** Four summary tiles lead to a coverage plot and selected location. No sites shows an illustrated setup invitation. Filtering by region and store or SKU updates both the numbered pins and table. Select filtered applies the local checklist to matching records. Show 30 more expands the table. The plot normalizes each axis independently. Distances and routes cannot be inferred. With a configured Maps key, the user can request a Google basemap. The table remains the keyboard alternative.
2. **Location detail.** Edit the region, area, coordinates, public hours, website and one tracked SKU. Each site earns 25 points each for hours present, website present, stock matching the listing and stock above reorder level. A high score indicates these four conditions only. The Workspace page separately owns the primary profile, catalog audit and daily sales history. A stale save requires reloading. Changes stay in the merchant record.
3. **Orchestration.** Live operations separates hourly workspace reviews from short-lived simulation cycles. Individual controls apply to simulations. Skills displays configured chat partners as directed pairs. Search by task, check or partner. Review traces record the skill file revision. The graph describes configuration, while Timeline reports observed activity.
4. **Recommendations.** The latest team review supplies findings. Filter on missing evidence, completed checks or failures. Expand a recommendation to inspect its source, finding and skill, jump to a specific specialist, or open the relevant tool. Feedback is editable. Adoption records the merchant's statement. It sends no public changes.
5. **Evaluation.** Compare any two saved team reviews in the recent window. Completion bars, source coverage and specialist timing expose reliability issues. Without a review, Execute establishes the first baseline. With one run both selectors initially show it.
6. **Trace explorer.** Review cards open evidence, action, rule and safeguards. Timeline presents recorded events and latency. A run ID links from recommendations. Agents shows every ADK agent in the run as a handoff tree with timing, model calls, tokens and tools. JSON export preserves the recorded run. No prompts, private chain of thought, unsupported confidence scores or synthetic provider attestations are added.
7. **Campaigns.** A daily entry belongs to a location, channel and date. Saving the same combination replaces the report. Filter by channel. Separate currency groups prevent invalid sums. Attributed revenue divided by spend gives return on ad spend. Below-spend flags invite an attribution check. These are descriptive signals, not predictions or causal lift.
8. **Decision lab.** Test price, volume and stock assumptions before recording a target. Check the downside, compare profit with baseline, then record actual profit against the target. Approval here saves a target only. Public price changes and ad purchases require separate connected approval flows.

## 4. Component inventory

Material Web supplies filled buttons, outlined buttons, icon buttons and indeterminate loading. The shared web shell adds a tonal rail, command dialog, preference controls and floating execution control. Portfolio components include four metric tiles, illustrated empty state, numbered coordinate buttons, location editor, filtered table, feedback panels, comparison bars and skill cards. Inline SVG icons inherit the current color. The district illustration is decorative and contains no merchant data.

## 5. Code and operation

- `server/static/shell.js` owns navigation, theme, Ctrl/Cmd+K, page links and keyboard focus. Local preferences contain theme and density only. The palette offers store search on the portfolio and passes natural-language drafts to Chat.
- `server/static/studio.js` owns portfolio, recommendations, evaluation and campaigns. User text is inserted as text nodes. `operations.js` handles streaming Execute, traces, skill lookup and JSON export.
- `server/portfolio.py` validates submissions, scopes data by authenticated user and rejects stale revisions. SQLite uses an immediate transaction. Firestore uses a document transaction. One portfolio document is capped at 800,000 serialized bytes. Use per-location documents and pagination before larger deployments.
- `server/review.py` dispatches parallel checks. `geo_agent/commerce.py` loads skills. The latest 50 trace records feed the review and feedback windows.
- Material bundle rebuild from `web/expressive` with `npm ci` then `npx esbuild index.js --bundle --minify --format=esm --outfile=../../server/static/material.js`. The static portal runs through `scripts/local.py`. Google Sans Flex is stored with its OFL license.
- Test keyboard access, focus visibility, zoom, motion and actual screen readers on each target browser before claiming WCAG 2.2 AA conformance. Legacy screens share shell overrides. The new views use native forms and tables with responsive layouts.

## 6. Token decisions

`expressive.css` implements the front matter. Pale blue defines the canvas. White surfaces keep dense records legible. Blue marks selection and primary action. Green accompanies positive labels. Text conveys status independently of color. A compact mode changes padding without reducing the base font size. On narrow windows the rail becomes a drawer and the coverage panel stacks above the table. Reduced motion suppresses transitions and animation.

## 7. Agents and trust

ADK consumes each local SKILL.md. A short file digest identifies the revision loaded by the worker. Restart the process after editing skills. Review execution uses local rules. An ADK event is evidence of a check, not proof of Gemini inference. The CEO waits for specialist results. Optional connected Gemini or MCP integrations require configuration. Trace labels should reflect actual calls only. Agent Identity signatures, Model Armor verification for portfolio edits, and compliance-grade immutable trace storage are not implemented. Technology references are distinct from observed events.

## 8. Quality and boundaries

Completion counts finished checks divided by all reviewed checks. Positive feedback counts useful or adopted responses divided by rated recommendations. Adoption counts adopted responses divided by rated recommendations. Feedback is keyed by run and specialist. The latest choice replaces an earlier one. Inspect the associated run to review evidence. Source coverage counts checks with both a source and a skill. It does not measure truth. Visits, sales and reported revenue are separate outcome observations.

The current build does not implement multi-user live collaboration, persona-based access control, external inventory synchronization, live ad imports, semantic retrieval, automatic retraining, randomized A/B assignment, cryptographic audit signatures or production SLA guarantees. Simulations remain separate from merchant metrics.
