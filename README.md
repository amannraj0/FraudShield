<p align="center">
  <img src="docs/img/banner.png" alt="FraudShield: fraud detection that notices when fraud changes" width="100%">
</p>

<p align="center">
  <a href="https://fraudshield-hoh0.onrender.com"><b>Live demo</b></a> ·
  <a href="#-the-whole-idea-in-30-seconds">The idea in 30 seconds</a> ·
  <a href="#-results">Results</a> ·
  <a href="#-the-mlops-loop">The loop</a> ·
  <a href="#-run-it-yourself">Run it</a> ·
  <a href="#-for-interviewers">For interviewers</a>
</p>

<p align="center">
  <a href="https://github.com/amannraj0/FraudShield/actions/workflows/ci.yml"><img src="https://github.com/amannraj0/FraudShield/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amannraj0/FraudShield/actions/workflows/mlops-loop.yml"><img src="https://github.com/amannraj0/FraudShield/actions/workflows/mlops-loop.yml/badge.svg" alt="MLOps loop"></a>
  <a href="https://github.com/amannraj0/FraudShield/actions/workflows/codeql.yml"><img src="https://github.com/amannraj0/FraudShield/actions/workflows/codeql.yml/badge.svg" alt="CodeQL"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/p99%20latency-4.3%20ms-5B3DF5" alt="p99 latency 4.3 ms">
  <img src="https://img.shields.io/badge/license-MIT-0E9F6E" alt="MIT licence">
</p>

**FraudShield** is a card-fraud model served as a real-time API, wrapped in a complete MLOps loop.
It scores a payment in **0.28 ms**. When spending habits or fraud tactics change, it **detects the drift, retrains itself,
proves the new model is better, and rolls it out with a canary**, with no human in the middle.

<p align="center">
  <img src="docs/img/live-stream.gif" alt="The live API scoring real held-out transactions, then switching to traffic after the shift" width="640">
  <br><sub>The <a href="https://fraudshield-hoh0.onrender.com">live site</a> replays real held-out payments through the real API. After the switch to "after the shift", the badge shows frauds the old model would have missed.</sub>
</p>

---

## 🧭 The whole idea in 30 seconds

> No machine-learning knowledge needed for this part.

1. **A card payment arrives.** The bank's system sends the amount, the time and 28 anonymised signals about the card and the purchase.
2. **The model scores it.** In about a quarter of a millisecond it answers "how likely is this to be fraud?" and names the 5 signals that pushed the answer up or down.
3. **Risky payments go to a person.** Above a threshold the payment is held for review. The threshold is set by money: a review costs €10, a missed fraud costs its amount.
4. **Fraudsters change tactics.** Over time the data drifts, and a model that was right last month quietly starts missing fraud.
   Here, a simulated shift dropped the first model's accuracy from **0.87 to 0.42**.
5. **The system heals itself.** Monitoring notices, a pipeline retrains on fresh labels, a quality gate proves the new model is better
   (**0.79** against the old model's **0.32** on the same unseen payments), and a canary release lets it handle 20% of traffic before it takes over.

Most student fraud projects stop at step 2. This one is about steps 3 to 5: everything that keeps a model useful after the notebook.

---

## 📊 Results

All numbers come from the committed registry ([`serving_model/summary.json`](serving_model/summary.json)) and are reproduced from scratch by `make loop`.
Every model is scored on payments it never trained on.

**Before the shift**: model v1 on 34,177 held-out payments (59 frauds)

| | PR-AUC | Fraud caught (recall) | Recall at 1% false-positive rate | Payments held for review |
|---|---:|---:|---:|---:|
| Logistic-regression baseline | 0.847 | – | – | – |
| **LightGBM v1** | **0.875** | **88%** | 92% | 132 (0.39%) |

**After the shift**: the newest 25,633 payments (31 frauds), which neither model trained on

| | PR-AUC | Fraud caught | Fraud € stopped | Net saving after €10 per review |
|---|---:|---:|---:|---:|
| Logistic-regression baseline (retrained) | 0.410 | 81% | – | – |
| v1, the model before retraining | 0.321 | 58% | – | – |
| **v2, retrained automatically** | **0.789** | **100%** | **€6,268 of €6,268** | **€4,298** |

**Speed** (single API worker, 2 CPU cores, [`serving_model/benchmark.json`](serving_model/benchmark.json))

| Measure | Result | Target |
|---|---:|---:|
| Time inside the model, p99 | **0.28 ms** | – |
| End to end over HTTP, p99, at 1,596 requests/s | **4.3 ms** | < 10 ms (CI fails the build above it) |
| Errors in 4,000 requests | 0 | 0 |

> **Why PR-AUC and not accuracy?** Only 0.17% of payments are fraud. A model that says "never fraud" is 99.83% accurate and useless.
> PR-AUC measures how well the model finds fraud without raising false alarms; a random guess scores about 0.002.

---

## 🔁 The MLOps loop

```mermaid
flowchart LR
    subgraph Release["Every release"]
        T["① Train<br/><sub>Prefect · LightGBM</sub>"] --> R["② Register<br/><sub>MLflow</sub>"] --> G{"③ Quality gate<br/><sub>beat production?</sub>"}
        G -- pass --> CI["④ Build & ship<br/><sub>GitHub Actions · Docker</sub>"]
    end
    subgraph Live["Every request"]
        S["⑤ Serve<br/><sub>FastAPI</sub>"] --> M["⑥ Measure<br/><sub>Prometheus</sub>"]
    end
    subgraph Watch["When data changes"]
        D{"⑦ Detect drift<br/><sub>Evidently · PSI · labels</sub>"} -- alert --> A["⑧ Alert<br/><sub>Grafana</sub>"] --> RT["⑨ Retrain<br/><sub>Prefect</sub>"] --> C["⑩ Canary<br/><sub>20% of traffic</sub>"]
    end
    CI --> S
    M --> D
    RT --> R
    C -- healthy --> S
    G -- fail --> X["production unchanged"]
```

| Step | In plain words | What actually happens | Code |
|---|---|---|---|
| ① Train | Learn what fraud looks like from 170k labelled payments | Dataset verified by SHA-256 → validation → stratified split → logistic-regression baseline + LightGBM with early stopping → cost-based threshold (capped at 1% of traffic) | [`pipelines/training.py`](src/fraudshield/pipelines/training.py), [`train.py`](src/fraudshield/train.py) |
| ② Register | File the model with everything needed to reproduce it | MLflow run with params, metrics, dataset input, feature importance; new version gets the `challenger` alias | [`registry.py`](src/fraudshield/registry.py) |
| ③ Quality gate | Only ship a model that is better | Must beat production PR-AUC on the newest unseen window, lose ≤ 2 points of recall, keep p99 < 10 ms | [`gate.py`](src/fraudshield/gate.py) |
| ④ Build & ship | Test, package, load-test | Ruff + pytest + gate + Docker build + p99 load test + GHCR push + Helm install on kind | [`ci.yml`](.github/workflows/ci.yml) |
| ⑤ Serve | Answer "is this fraud?" fast, and say why | Pydantic validation, SHAP reasons, `/healthz` + `/readyz`, shadow and canary routing | [`serving/app.py`](src/fraudshield/serving/app.py) |
| ⑥ Measure | Record every decision | Latency histograms, decisions by model version, shadow disagreements, live PSI per input on `/metrics` | [`serving/monitor.py`](src/fraudshield/serving/monitor.py) |
| ⑦ Detect drift | Notice that the world changed | Evidently data-drift report + PSI of inputs and scores + PR-AUC on newly labelled payments; any trigger starts retraining | [`drift.py`](src/fraudshield/drift.py) |
| ⑧ Alert | Wake someone up | Provisioned Grafana dashboard + alert rules (and Prometheus rules) | [`deploy/grafana`](deploy/grafana), [`deploy/prometheus`](deploy/prometheus) |
| ⑨ Retrain | Learn the new fraud | Monitoring flow calls the training flow on fresh labels | [`pipelines/monitoring.py`](src/fraudshield/pipelines/monitoring.py) |
| ⑩ Canary & promote | Try it on a slice first | 20% of traffic (sticky hash of transaction id) through the real API; 0 errors and healthy p99 → `production` alias moves, old model kept as `previous` for instant rollback | [`pipelines/core.py`](src/fraudshield/pipelines/core.py) |

### What really happened in the registry

This is the history the pipelines wrote ([`mlops/history.json`](mlops/history.json)):

1. **v1 trained** on 170,884 payments (295 frauds). PR-AUC 0.875 against 0.847 for the baseline.
2. **Gate passed** (first model: must clear a 0.70 floor) → **v1 in production**.
3. **Drift check.** Normal traffic: 0% of inputs drifted. Shifted traffic: **21% of inputs drifted** (V1, V2, V3, V5, Amount, V4), and PR-AUC on newly labelled payments **fell to 0.42**.
4. **Retraining triggered** by two independent signals: data drift and a performance drop.
5. **v2 trained** on 251,484 payments including the newly labelled ones.
6. **Gate passed**: PR-AUC **0.789 vs 0.321**, recall 100% vs 58%, p99 0.14 ms.
7. **Canary**: 589 of 3,000 requests served by v2, **0 errors**, p99 0.54 ms → healthy.
8. **v2 promoted** to production; v1 kept as `previous`.

---

## 🖥️ The website

The site is served by the same container as the API, so everything on it is live.

<p align="center"><img src="docs/img/try-it.gif" alt="Scoring a transaction: switching between examples and dragging a signal" width="100%"></p>

| | |
|---|---|
| ![Hero with the live stream](docs/img/hero.png) **Live stream**: real held-out payments scored by the real API | ![The interactive loop](docs/img/loop.png) **The loop**: click any of the 10 steps to see what it does and where the code is |
| ![Drift lab](docs/img/drift.png) **Drift lab**: PSI of every input, normal vs shifted, and what it did to accuracy | ![Registry timeline](docs/img/registry.png) **Registry**: every version, its data fingerprint and why it was promoted |
| ![Results](docs/img/results.png) **Results**: old model vs new model vs baseline on the same unseen payments | <img src="docs/img/mobile.png" alt="Mobile view" width="260"> **Mobile**: fully responsive |

---

## 🏗️ Architecture

```mermaid
flowchart TB
    subgraph Offline["Pipelines (Prefect, run by GitHub Actions weekly or with make loop)"]
        DATA[("creditcard.csv<br/>pinned by SHA-256")] --> TRAIN["training flow"]
        TRAIN --> MLF[("MLflow<br/>tracking + registry")]
        MON["monitoring flow<br/>Evidently + PSI + labels"] -- drift --> TRAIN
        MLF --> BUNDLE["serving_model/<br/>production · previous<br/>reference · summary"]
    end
    subgraph Online["Docker image (Render free tier, docker-compose, or Helm)"]
        API["FastAPI<br/>/v1/predict · /metrics · /api/*"] --- WEB["React site<br/>(served by the API)"]
    end
    BUNDLE -- baked into the image --> API
    API -- /metrics --> PROM[("Prometheus")] --> GRAF["Grafana<br/>dashboard + alerts"]
    CLIENT(["Payment system"]) -- POST /v1/predict --> API
```

**Why the model is baked into the image:** the API needs no MLflow, database or network at runtime. A new model means a new image,
which is tested, load-tested and rolled out like any other release, and rollback is redeploying the previous image (or switching the alias).

---

## 🧠 Engineering decisions worth discussing

<details open>
<summary><b>Why a random (stratified) split instead of a time split?</b></summary>

I started with a time-ordered split. The monitoring job then flagged **83% of features as drifted on perfectly normal traffic**.
The cause: the dataset covers only two days and several PCA features follow the time of day, so "the next few hours" always looks different
from "yesterday". A time split would have made the drift demo meaningless (every window alarms). With a fraud-stratified random holdout, the
normal stream shows **0% drift** and the injected shift is the only drift, so the detector is tested properly. Each part is still replayed in time order.
</details>

<details>
<summary><b>How is the shift simulated, and is it fair?</b></summary>

[`data.simulate_shift`](src/fraudshield/data.py) is documented and deterministic (seeded):
- **Covariate shift:** amounts grow 80%; 40% of payments come through a new channel that moves V1 to V5.
- **Concept shift:** a new fraud ring whose usual signatures (V14, V12, V10 …) move 70% of the way towards normal payments, and which leaves a new trace on V21 and V27.

The old model cannot see the new trace; a retrained model can learn it from fresh labels. The gate compares both on the newest 50% of the shifted stream,
which neither saw, so v2's advantage is earned, not leaked.
</details>

<details>
<summary><b>Three drift signals, because drift in inputs is not the same as worse predictions</b></summary>

- **Data drift** (Evidently DataDriftPreset): share of inputs whose distribution moved. Alert at 15%.
- **Score drift** (PSI of the model's output): did the model's behaviour change? Alert at 0.25.
- **Performance** (PR-AUC on labels that came back, e.g. chargebacks): alert if it falls 0.15 below the release value.

Concept drift (fraud imitating normal behaviour) can be invisible in the inputs, so the performance check matters. In this run both data drift and performance fired.
</details>

<details>
<summary><b>How is the threshold chosen?</b></summary>

By money, not by a default of 0.5: minimise `€10 × reviews + Σ missed fraud amounts` on validation data, with the constraint that at most 1% of payments
can be held (a review team has finite capacity). Without the cap, the cost-optimal threshold for the retrained model collapsed to 0.
</details>

<details>
<summary><b>Train/serve consistency without a feature store</b></summary>

Training uses pandas, serving uses plain Python dicts. Both go through [`features.py`](src/fraudshield/features.py), and
[`tests/test_features.py`](tests/test_features.py) asserts the two paths produce identical features. Feast would add an online store for features that need
history (e.g. "card's spend in the last hour"); every feature here is computed from the request itself, so a shared function is the simpler, correct choice.
</details>

<details>
<summary><b>Shadow vs canary</b></summary>

- **Shadow** (the default on the live site): production answers; the previous model scores the same payment in the same request and disagreements are counted (`fraudshield_shadow_disagreements_total`). Zero risk, full comparison.
- **Canary** (used by the promotion pipeline): a sticky 20% of transaction ids is *answered* by the candidate. Real exposure, limited blast radius. Health = no errors and p99 within budget.
</details>

<details>
<summary><b>Reproducibility and data versioning</b></summary>

- Dependencies pinned with `uv pip compile` into three lock files ([`requirements/`](requirements)): serving (small image), pipeline, dev.
- The dataset is pinned by URL + SHA-256 in [`data/manifest.json`](data/manifest.json); training refuses to run on a different file. Each MLflow run records the hash and logs the dataset as an input.
- LightGBM runs in deterministic mode: CI retrains from scratch and gets **exactly** the production model's PR-AUC (0.7887 = 0.7887).
- MLflow artifacts use the `/mlops/artifacts` root, so the committed registry works on any machine (a symlink in CI, a volume in docker-compose).
</details>

---

## 🚀 Run it yourself

```bash
git clone https://github.com/amannraj0/FraudShield && cd FraudShield
make setup        # Python 3.12 venv with pinned deps (uv) + website deps
make loop         # downloads + verifies the data, trains v1, detects drift, retrains v2, gates, canaries, promotes (~1.5 min)
make web serve    # build the site and start the API on http://localhost:8000
python tools/replay.py --segment shifted   # replay traffic like a payment switch
make loadtest     # p99 latency check
```

The full stack with monitoring:

```bash
docker compose up --build
# API + site  http://localhost:8000     Grafana     http://localhost:3000
# MLflow UI   http://localhost:5000     Prometheus  http://localhost:9090
python tools/replay.py --segment shifted   # watch the Grafana drift panels turn red
```

Kubernetes (any cluster; CI does this on kind):

```bash
helm install fs deploy/helm/fraudshield --set routing.mode=shadow
```

### The API

```bash
curl -X POST https://fraudshield-hoh0.onrender.com/v1/predict?explain=true \
  -H 'content-type: application/json' \
  -d '{"Time": 41234, "Amount": 149.62, "V1": -1.36, "V2": -0.07, "V3": 2.54, "V4": 1.38, "V5": -0.34, "V6": 0.46,
       "V7": 0.24, "V8": 0.10, "V9": 0.36, "V10": 0.09, "V11": -0.55, "V12": -0.62, "V13": -0.99, "V14": -0.31,
       "V15": 1.47, "V16": -0.47, "V17": 0.21, "V18": 0.03, "V19": 0.40, "V20": 0.25, "V21": -0.02, "V22": 0.28,
       "V23": -0.11, "V24": 0.07, "V25": 0.13, "V26": -0.19, "V27": 0.13, "V28": -0.02}'
```

```json
{
  "transaction_id": null,
  "fraud_probability": 6e-06,
  "decision": "approve",
  "threshold": 0.000277,
  "model_version": 2,
  "served_by": "production",
  "shadow": { "model_version": 1, "alias": "previous", "fraud_probability": 0.000125, "decision": "approve", "agrees": true },
  "reasons": [
    { "feature": "V4",  "contribution": 0.9187, "value": 1.38 },
    { "feature": "V12", "contribution": 0.6482, "value": -0.62 },
    { "feature": "V3",  "contribution": -0.4662, "value": 2.54 },
    { "feature": "V24", "contribution": -0.3208, "value": 0.07 },
    { "feature": "V18", "contribution": 0.317, "value": 0.03 }
  ],
  "latency_ms": 0.3883
}
```

| Endpoint | Purpose |
|---|---|
| `POST /v1/predict` | Score one payment (`?explain=true` adds the top-5 SHAP reasons) |
| `POST /v1/predict/batch` | Up to 500 payments |
| `GET /healthz`, `GET /readyz` | Liveness and readiness probes |
| `GET /metrics` | Prometheus metrics |
| `GET /api/models`, `/api/stats`, `/api/drift` | Registry summary, live stats, live drift (used by the site) |
| `GET /docs` | Interactive OpenAPI reference |

Invalid input gets a clear `422` (`{"error": "invalid transaction", "details": [...]}`): missing fields, unknown fields, wrong types, negative amounts and out-of-range values are all rejected.

---

## 🗂️ Repository tour

```
src/fraudshield/
  data.py            dataset download + SHA-256 check, validation, split, simulated shift
  features.py        the one feature function shared by training and serving
  train.py           LightGBM + logistic-regression baseline
  metrics.py         PR-AUC, recall at FPR, cost-based threshold, € savings
  gate.py            the quality gate (also used by CI)
  drift.py           PSI + Evidently report
  registry.py        MLflow registry: aliases, promotion, bundle export
  pipelines/         Prefect flows: training.py, monitoring.py, core.py (the steps)
  serving/           FastAPI app, Pydantic schemas, model bundle, Prometheus monitor
tools/               replay.py, loadtest.py, quality_gate.py
tests/               features parity, metrics, drift, shift, gate, API (18 tests)
serving_model/       exported production + previous models, drift reference, site data
mlops/               MLflow database + artifacts, registry history
reports/drift/       Evidently HTML reports
deploy/              Prometheus rules, Grafana dashboard + alerts, Helm chart
web/                 React + Vite + Tailwind + Motion website
.github/workflows/   ci.yml · mlops-loop.yml · codeql.yml
```

### CI/CD

| Workflow | When | What |
|---|---|---|
| [`ci.yml`](.github/workflows/ci.yml) | every push and PR | lint + 18 tests → **model quality gate** (retrain with this commit's code, must match or beat production) → Docker build → **p99 < 10 ms load test** → push to GHCR → **Helm install on a kind cluster** and a real prediction |
| [`mlops-loop.yml`](.github/workflows/mlops-loop.yml) | weekly + on demand | runs the Prefect flows, writes a summary, commits the new registry; the push redeploys Render |
| [`codeql.yml`](.github/workflows/codeql.yml) | push, PR, weekly | security analysis of Python and TypeScript |

---

## 🎯 For interviewers

**Five-minute tour**
1. Open the [live site](https://fraudshield-hoh0.onrender.com) (the free server may take ~50 s to wake). Switch the stream to "After the shift".
2. Read [`gate.py`](src/fraudshield/gate.py) (60 lines) and the [gate step in CI](.github/workflows/ci.yml).
3. Read `replay_and_detect` in [`pipelines/core.py`](src/fraudshield/pipelines/core.py): three independent retraining triggers.
4. Skim [`serving/app.py`](src/fraudshield/serving/app.py): validation, shadow/canary routing, metrics.
5. Check the [MLOps loop run](../../actions/workflows/mlops-loop.yml) summary and [`mlops/history.json`](mlops/history.json).

**Questions I expect, and short answers**

<details><summary>Why LightGBM and not a neural network?</summary>
Tabular data with 30 features: gradient-boosted trees are the strongest standard choice, train in seconds on a CPU, score in microseconds and give exact SHAP values cheaply. The baseline proves the extra model is worth it (0.875 vs 0.847, and 0.789 vs 0.410 after the shift).</details>

<details><summary>Isn't 100% recall for v2 suspicious?</summary>
It is on 31 frauds, at a threshold that holds 0.77% of payments for review (precision 16%). The headline metric is PR-AUC (0.789), and the gate requires both PR-AUC and recall. With so few frauds in a window, I would also report confidence intervals before trusting a 1–2 point difference.</details>

<details><summary>What happens if a bad model passes the gate?</summary>
The canary limits exposure to 20% of traffic and checks errors and latency; shadow mode compares decisions with the previous model; `previous` stays loaded, so rollback is one alias change or redeploying the previous image. Prometheus alerts on drift, latency and invalid requests.</details>

<details><summary>Labels arrive weeks later in real life. How does that fit?</summary>
That is why there are three triggers. Data and score drift are available immediately; the performance check runs on whatever labels have come back (here, the first half of the shifted stream). The gate then uses the newest labelled window.</details>

<details><summary>How would you scale this?</summary>
The API is stateless and CPU-bound: ~1,600 req/s per worker at p99 4.3 ms. Scale out with more workers/replicas (the Helm chart has an HPA). The drift window is per-process; at scale I'd compute drift from logged requests in a stream processor or in the batch job, which already exists.</details>

---

## 📖 Glossary

| Term | Meaning |
|---|---|
| **MLOps** | The engineering that keeps a model working in production: versioning, testing, deployment, monitoring, retraining |
| **Drift** | When live data stops looking like training data. *Covariate drift*: inputs change. *Concept drift*: what fraud looks like changes |
| **PSI** | Population Stability Index: how much a distribution moved. < 0.1 stable, 0.1–0.25 watch, > 0.25 drifted |
| **PR-AUC** | Area under the precision–recall curve: finding fraud without false alarms. 1.0 is perfect |
| **Recall** | Share of frauds caught. **Precision**: share of flagged payments that really were fraud |
| **Model registry** | A catalogue of model versions with labels (aliases) such as `production` and `previous` |
| **Quality gate** | An automatic check a model must pass before it can be deployed |
| **Shadow deployment** | A second model scores real traffic, but its answers are only recorded |
| **Canary release** | A new version serves a small share of real traffic before it takes over |
| **SHAP** | A way to split a prediction into each feature's contribution |
| **p99 latency** | 99% of requests are faster than this |

---

## ⚠️ Honest limitations

- The shift is **simulated** (documented and seeded) because the dataset covers only two days. The point is to exercise the loop, not to claim real-world drift.
- The 28 features are anonymised PCA components, so explanations name "V14" rather than "merchant category".
- Live drift on the website is computed per server process over recent requests; the scheduled job is the source of truth.
- The free Render instance sleeps when idle, so the first request can take ~50 s.

## Data and licence

Dataset: [ULB Machine Learning Group, Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud): 284,807 European card payments over two days, 492 frauds, ODbL licence.
Dal Pozzolo et al., *Calibrating Probability with Undersampling for Unbalanced Classification*, IEEE SSCI 2015. The CSV is downloaded and verified on first run; it is not stored in this repository.

Code: MIT © Aman Raj
