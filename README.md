<p align="center">
  <img src="docs/img/banner.png" alt="FraudShield: fraud detection that notices when fraud changes" width="100%">
</p>

<p align="center">
  <a href="https://fraudshield-hoh0.onrender.com"><b>▶ Open the live demo</b></a> ·
  <a href="docs/EXPLAINED.md"><b>📘 Beginner's guide</b></a> ·
  <a href="https://fraudshield-hoh0.onrender.com/docs">API reference</a> ·
  <a href="#-run-it-yourself">Run it yourself</a> ·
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

**FraudShield** checks card payments for fraud in a fraction of a millisecond, and keeps itself accurate when fraudsters change their tactics.
When the data changes, it notices, retrains, proves the new model is better, and rolls it out safely, without a person in the loop.

<p align="center">
  <img src="docs/img/live-stream.gif" alt="The live API scoring real held-out payments, then switching to traffic after the shift" width="620">
  <br><sub><b>This is the real API</b>, replaying payments the model has never seen. Red rows are frauds it caught. After switching to "After the shift",
  the <i>v1 missed it</i> tag marks frauds the old model would have let through.</sub>
</p>

<table>
<tr>
<td width="33%" valign="top"><b>⚡ Fast</b><br>0.28 ms to score a payment inside the model, 4.3 ms over HTTP at ~1,600 requests per second.</td>
<td width="33%" valign="top"><b>🎯 Accurate</b><br>Catches 88% of fraud on unseen data (PR-AUC 0.875), beating a standard baseline.</td>
<td width="33%" valign="top"><b>🔁 Self-healing</b><br>When fraud changed, accuracy fell from 0.87 to 0.42. Automatic retraining brought it back to 0.79.</td>
</tr>
</table>

---

## 📌 Contents

1. [The project in plain English](#-the-project-in-plain-english)
2. [What happens to one payment](#-what-happens-to-one-payment)
3. [Why models need looking after: drift](#-why-models-need-looking-after-drift)
4. [The self-healing loop](#-the-self-healing-loop)
5. [Results](#-results)
6. [Website tour](#%EF%B8%8F-website-tour)
7. [How it is built](#%EF%B8%8F-how-it-is-built)
8. [Tech stack: what each tool does here](#-tech-stack-what-each-tool-does-here)
9. [Repository tour](#%EF%B8%8F-repository-tour)
10. [Run it yourself](#-run-it-yourself)
11. [Engineering decisions](#-engineering-decisions)
12. [For interviewers](#-for-interviewers)
13. [Glossary](#-glossary)

---

## 🧭 The project in plain English

> No machine-learning knowledge needed. For a longer step-by-step version, read the **[beginner's guide](docs/EXPLAINED.md)**.

Think of a bank's fraud team as a **security guard at a shop door** who glances at every customer and stops the suspicious ones.

- The guard learned what thieves look like from **past CCTV footage**. That's *training a model* on past payments labelled "fraud" or "not fraud".
- The guard has to decide **instantly**, or the queue backs up. That's *serving the model* as a fast API.
- Stopping an innocent customer is annoying (a **false alarm**); letting a thief through is expensive (a **missed fraud**). The guard balances the two.
- One day, **thieves start dressing like normal customers**. The guard, trained on old footage, starts missing them. That's *drift*.

Most projects stop at training the guard. **FraudShield is about what happens next**: it watches for signs that the guard is falling behind,
retrains the guard on the newest footage, tests the new guard against the old one on the same customers, lets the new guard work one door first
(a *canary*), and only then hands over. The old guard stays on standby in case anything goes wrong.

**In five steps:**

| | Step | What it means here |
|---|---|---|
| 1 | A card payment arrives | The bank sends the amount, the time and 28 anonymised signals about the card and the purchase |
| 2 | The model scores it | In ~0.28 ms it returns a fraud risk and the 5 signals that pushed the risk up or down |
| 3 | Risky payments go to a person | Above a threshold the payment is held for review. The threshold is set by money: a review costs €10, a missed fraud costs its amount |
| 4 | Fraudsters change tactics | The data drifts and the model quietly gets worse. Here accuracy fell from **0.87 to 0.42** |
| 5 | The system heals itself | Monitoring notices, a pipeline retrains, a gate proves the new model is better (**0.79 vs 0.32**), a canary rolls it out |

---

## 💳 What happens to one payment

<p align="center"><img src="docs/img/payment.png" alt="The six steps a payment goes through, from arrival to decision" width="100%"></p>

Every request to `POST /v1/predict` goes through these six steps (the code is in [`serving/app.py`](src/fraudshield/serving/app.py)):

1. **Arrives**: JSON with `Time`, `Amount` and `V1`…`V28`.
2. **Checked**: [Pydantic](src/fraudshield/serving/schemas.py) rejects missing fields, unknown fields, wrong types, negative amounts and out-of-range values with a clear `422` error, so bad data never reaches the model.
3. **Turned into features**: [`features.py`](src/fraudshield/features.py) adds the log of the amount and the time of day as a clock angle. Training uses the same function, and a test proves both paths give identical numbers.
4. **Scored**: a LightGBM model returns the fraud probability.
5. **Explained**: LightGBM's built-in SHAP values give each signal's push towards fraud (+) or legitimate (−).
6. **Decided and recorded**: above the threshold, the payment is held for review. Latency, the decision and the inputs are recorded for monitoring.

---

## 📉 Why models need looking after: drift

<p align="center"><img src="docs/img/drift-explained.png" alt="Charts showing amounts increased, the new fraud ring looks like normal payments, and accuracy fell then recovered" width="100%"></p>

A model is a snapshot of the past. When the present stops looking like the past, it gets worse **without any error message**. That's why monitoring matters.

- **Left: spending changed.** After the shift, amounts are 80% higher (median €23 → €41). This is *covariate drift*: the inputs look different.
- **Middle: fraud changed.** The fraud the model learned has very low values of signal V14. The new fraud ring sits much closer to normal payments, so the old rules stop working. This is *concept drift*: what fraud looks like has changed.
- **Right: what it cost.** The first model's accuracy fell from 0.87 to 0.42. The retrained model recovered to 0.79.

The shift is simulated (the dataset only covers two days) in a documented, repeatable way: see [`data.simulate_shift`](src/fraudshield/data.py).
The monitoring code doesn't know that, and it detected the shift on its own.

---

## 🔁 The self-healing loop

<p align="center"><img src="docs/img/loop.png" alt="The ten-step loop: train, register, gate, ship, serve, measure, detect drift, alert, retrain, canary" width="90%"></p>

| Step | In plain words | What actually happens | Code |
|---|---|---|---|
| 1 Train | Learn what fraud looks like | Dataset verified by SHA-256 → checks → split → logistic-regression baseline + LightGBM → threshold chosen by cost (max 1% of payments held) | [`pipelines/training.py`](src/fraudshield/pipelines/training.py), [`train.py`](src/fraudshield/train.py) |
| 2 Register | File the model with everything needed to rebuild it | MLflow run with settings, scores, the dataset hash and feature importance; the version is labelled `challenger` | [`registry.py`](src/fraudshield/registry.py) |
| 3 Quality gate | Only ship a better model | Must beat production's PR-AUC on the newest unseen payments, lose at most 2 points of recall, keep p99 < 10 ms | [`gate.py`](src/fraudshield/gate.py) |
| 4 Build & ship | Test, package, load-test | Lint, 18 tests, quality gate, Docker build, p99 load test, image push, Helm install on a test Kubernetes cluster | [`ci.yml`](.github/workflows/ci.yml) |
| 5 Serve | Answer "is this fraud?" fast, and say why | FastAPI with validation, explanations, health checks, shadow and canary routing | [`serving/app.py`](src/fraudshield/serving/app.py) |
| 6 Measure | Record every decision | Prometheus metrics: latency, decisions per model, shadow disagreements, live drift per input | [`serving/monitor.py`](src/fraudshield/serving/monitor.py) |
| 7 Detect drift | Notice that the world changed | Evidently report + PSI on inputs and scores + accuracy on newly labelled payments. **Any one** of them triggers retraining | [`drift.py`](src/fraudshield/drift.py), [`pipelines/core.py`](src/fraudshield/pipelines/core.py) |
| 8 Alert | Tell a person | Grafana dashboard and alert rules, Prometheus alert rules | [`deploy/`](deploy) |
| 9 Retrain | Learn the new fraud | The monitoring flow starts the training flow on fresh labels | [`pipelines/monitoring.py`](src/fraudshield/pipelines/monitoring.py) |
| 10 Canary | Try the new model on a slice first | 20% of traffic goes to the new model through the real API. With 0 errors and healthy latency it becomes `production`; the old one stays as `previous` | [`pipelines/core.py`](src/fraudshield/pipelines/core.py) |

### What actually happened (from [`mlops/history.json`](mlops/history.json))

```text
① v1 trained          170,884 payments (295 frauds) · PR-AUC 0.875 vs baseline 0.847
② gate passed         first model must clear 0.70 → v1 in production
③ drift check         normal traffic: 0% of inputs drifted
                      shifted traffic: 21% drifted (V1, V2, V3, V5, Amount, V4) · accuracy on new labels 0.87 → 0.42
④ retrain triggered   by two signals: data drift AND accuracy drop
⑤ v2 trained          251,484 payments, including the newly labelled ones
⑥ gate passed         PR-AUC 0.789 vs 0.321 · recall 100% vs 58% · p99 0.14 ms
⑦ canary healthy      589 of 3,000 requests answered by v2 · 0 errors · p99 0.54 ms
⑧ v2 promoted         v1 kept as "previous" for instant rollback
```

This whole story re-runs from scratch with one command (`make loop`), and weekly on GitHub Actions ([latest run](../../actions/workflows/mlops-loop.yml)).

---

## 📊 Results

<p align="center"><img src="docs/img/results.png" alt="Accuracy after the shift, money saved, and speed" width="100%"></p>

<details open>
<summary><b>Detailed numbers</b></summary>

**Before the shift**: v1 on 34,177 held-out payments (59 frauds)

| | PR-AUC | Fraud caught (recall) | Recall at 1% false-alarm rate | Payments held for review |
|---|---:|---:|---:|---:|
| Logistic-regression baseline | 0.847 | – | – | – |
| **LightGBM v1** | **0.875** | **88%** | 92% | 132 (0.39%) |

**After the shift**: the newest 25,633 payments (31 frauds), which neither model trained on

| | PR-AUC | Fraud caught | Fraud € stopped | Net saving after €10 per review |
|---|---:|---:|---:|---:|
| Logistic-regression baseline (retrained) | 0.410 | 81% | – | – |
| v1, the model before retraining | 0.321 | 58% | – | – |
| **v2, retrained automatically** | **0.789** | **100%** | **€6,268 of €6,268** | **€4,298** |

**Speed** (one API worker, 2 CPU cores, [`benchmark.json`](serving_model/benchmark.json); GitHub's CI runner measured 5.7 ms p99)

| Measure | Result | Target |
|---|---:|---:|
| Time inside the model, p99 | **0.28 ms** | – |
| End to end over HTTP, p99, at 1,596 requests/s | **4.3 ms** | < 10 ms (CI fails the build above it) |
| Errors in 4,000 requests | 0 | 0 |

</details>

> **Why PR-AUC and not accuracy?** Only 0.17% of payments are fraud. A model that always says "not fraud" is 99.83% accurate and catches nothing.
> PR-AUC measures how well a model finds fraud without raising false alarms. 1.0 is perfect, and random guessing scores about 0.002.

---

## 🖥️ Website tour

**[fraudshield-hoh0.onrender.com](https://fraudshield-hoh0.onrender.com)** is served by the same container as the API, so everything on it is live.
*(It's on a free server that sleeps when unused, so the first visit can take ~50 s.)*

### Score a transaction yourself

<p align="center"><img src="docs/img/try-it.gif" alt="Choosing a known fraud, dragging its strongest signal towards normal and watching the risk drop, then the new fraud ring" width="100%"></p>

Pick a real payment, then drag the amount, the time or the strongest signals. The gauge, the decision and the explanation update on every change.
In the recording, a real fraud scores 99.9%. Dragging its strongest signal (V14) towards normal drops the risk to 7.8%. For the new fraud ring,
the new model says "review" while the old model, scoring in shadow mode, would have said "approve".

### Every section

| | |
|---|---|
| <img src="docs/img/site-hero.png" alt="Home page with live stream"><br>**Live stream**: real held-out payments scored by the real API, with a switch to traffic after the shift. | <img src="docs/img/site-loop.png" alt="Interactive loop"><br>**The loop**: click any of the 10 steps for a plain explanation, the engineering detail and the file in this repo. |
| <img src="docs/img/site-drift.png" alt="Drift lab"><br>**Drift lab**: drift of every input, computed live, for normal vs shifted traffic, plus what it did to accuracy and why retraining started. | <img src="docs/img/site-registry.png" alt="Registry"><br>**Registry**: every model version, its data fingerprint and scores, and the full timeline of what the pipelines did. |
| <img src="docs/img/site-results.png" alt="Results"><br>**Results**: old model, new model and baseline on the same unseen payments, money saved, speed and live server stats. | <img src="docs/img/site-mobile.png" alt="Mobile" width="230"><br>**Mobile**: every section works on a phone. |

---

## 🏗️ How it is built

<p align="center"><img src="docs/img/arch.png" alt="Architecture: pipelines, CI/CD and the live service" width="100%"></p>

- **Pipelines** (left) make and check models. They run weekly on GitHub Actions and write the model registry into this repo, so every version is visible in Git.
- **CI/CD** (middle) runs on every change. Nothing reaches the live site unless the tests, the model quality gate and the latency test pass.
- **The live service** (right) is a single Docker container: the API, the model and the website. Prometheus and Grafana run alongside it in `docker compose`.

**Why the model is inside the image:** the API needs no database, model server or network at runtime. A new model means a new image, which is
tested and rolled out like any code change, and rolling back means redeploying the previous image.

---

## 🧰 Tech stack: what each tool does here

| Tool | Its job in this project | Why this one |
|---|---|---|
| **LightGBM** | The fraud model | Best standard choice for tables of numbers; trains in seconds on a CPU, scores in microseconds, explains itself (SHAP) |
| **scikit-learn** | Logistic-regression baseline | A simple model every new model must beat, to prove the complexity is worth it |
| **Prefect** | Runs the training and monitoring pipelines | Pipelines are plain Python functions with retries, logging and a UI |
| **MLflow** | Experiment tracking and model registry | Records every run's settings, scores and data hash; aliases (`production`, `previous`) make promotion and rollback one call |
| **FastAPI + Pydantic** | The scoring API and input validation | Async, fast, automatic `/docs`, strict typed validation |
| **Evidently** | Statistical drift reports | Per-feature drift tests and a shareable HTML report ([example](https://fraudshield-hoh0.onrender.com/api/drift/report/drift-shifted.html)) |
| **PSI** (own code) | Lightweight live drift on the API | Cheap enough to compute continuously inside the server |
| **Prometheus** | Collects metrics from `/metrics` | Industry standard for service metrics and alert rules |
| **Grafana** | Dashboard and alerts | Provisioned as code in [`deploy/grafana`](deploy/grafana), so it's reproducible |
| **Docker** | Packages website + API + model | Same container on a laptop, in CI, on Render and on Kubernetes |
| **GitHub Actions** | CI/CD and the weekly MLOps loop | Tests, quality gate, load test, image build, kind deploy, scheduled retraining |
| **Helm + kind** | Kubernetes deployment | The chart has probes, autoscaling and rolling updates; CI installs it on a throwaway cluster |
| **React + Vite + Tailwind + Motion** | The website | Interactive explanations that call the real API |
| **uv** | Pinned dependencies | Three lock files ([`requirements/`](requirements)): small serving image, pipelines, development |

---

## 🗂️ Repository tour

```text
src/fraudshield/
  data.py            download + SHA-256 check, validation, split, simulated shift
  features.py        the one feature function shared by training and serving
  train.py           LightGBM + logistic-regression baseline
  metrics.py         PR-AUC, recall at a false-alarm rate, cost-based threshold, € saved
  gate.py            the quality gate (also used by CI)
  drift.py           PSI + Evidently report
  registry.py        MLflow registry: aliases, promotion, export for serving
  pipelines/         Prefect flows: training.py, monitoring.py, core.py (the steps)
  serving/           FastAPI app, Pydantic schemas, model bundle, Prometheus monitor
tools/               replay.py (send traffic), loadtest.py (p99), quality_gate.py (CI gate)
tests/               feature parity, metrics, drift, shift, gate, API: 18 tests
serving_model/       the exported production + previous models and the data the site shows
mlops/               MLflow database + artifacts, and history.json (the registry timeline)
reports/drift/       Evidently HTML reports for normal and shifted traffic
deploy/              Prometheus rules, Grafana dashboard + alerts, Helm chart
web/                 the website (React)
.github/workflows/   ci.yml · mlops-loop.yml · codeql.yml
```

**Suggested reading order (30 minutes):** [`features.py`](src/fraudshield/features.py) → [`train.py`](src/fraudshield/train.py) →
[`gate.py`](src/fraudshield/gate.py) → [`pipelines/core.py`](src/fraudshield/pipelines/core.py) → [`serving/app.py`](src/fraudshield/serving/app.py) →
[`ci.yml`](.github/workflows/ci.yml).

---

## 🚀 Run it yourself

**Easiest:** open the [live site](https://fraudshield-hoh0.onrender.com) or the [interactive API docs](https://fraudshield-hoh0.onrender.com/docs).

**On your computer** (Python 3.12, Node 22, [uv](https://docs.astral.sh/uv/)):

```bash
git clone https://github.com/amannraj0/FraudShield && cd FraudShield
make setup        # virtualenv with pinned dependencies + website packages
make loop         # download + verify data, train v1, detect drift, retrain v2, gate, canary, promote (~1.5 min)
make web serve    # build the website and start everything on http://localhost:8000
python tools/replay.py --segment shifted   # send traffic like a payment system would
make test         # lint + 18 tests
make loadtest     # p99 latency check (API must be running)
```

**Full stack with monitoring** (Docker):

```bash
docker compose up --build
# Website + API  http://localhost:8000     Grafana     http://localhost:3000
# MLflow UI      http://localhost:5000     Prometheus  http://localhost:9090
python tools/replay.py --segment shifted   # watch the Grafana drift panels turn red
```

**Kubernetes:** `helm install fs deploy/helm/fraudshield --set routing.mode=shadow`

### The API

```bash
curl -X POST "https://fraudshield-hoh0.onrender.com/v1/predict?explain=true" \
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
| `POST /v1/predict` | Score one payment (`?explain=true` adds the top-5 reasons) |
| `POST /v1/predict/batch` | Up to 500 payments |
| `GET /healthz`, `GET /readyz` | Is the server alive? Is a model loaded? |
| `GET /metrics` | Prometheus metrics |
| `GET /api/models`, `/api/stats`, `/api/drift` | Registry summary, live stats, live drift (used by the website) |
| `GET /docs` | Interactive API reference |

### CI/CD

| Workflow | When | What it does |
|---|---|---|
| [`ci.yml`](.github/workflows/ci.yml) | Every push and pull request | Lint + 18 tests → **model quality gate** (retrain with this commit's code; must match or beat production) → Docker build → **p99 < 10 ms load test** → push image → **Helm install on a kind cluster** and a real prediction |
| [`mlops-loop.yml`](.github/workflows/mlops-loop.yml) | Weekly + on demand | Runs the Prefect flows, writes a summary, commits the new registry; the push redeploys the live site |
| [`codeql.yml`](.github/workflows/codeql.yml) | Push, PR, weekly | Security analysis of the Python and TypeScript code |

---

## 🧠 Engineering decisions

<details>
<summary><b>Why a random (stratified) split instead of a time split?</b></summary>

I started with a time-ordered split. The monitoring job then flagged **83% of features as drifted on perfectly normal traffic**.
The cause: the dataset covers only two days and several features follow the time of day, so "the next few hours" always looks different
from "yesterday". With a fraud-stratified random holdout, normal traffic shows **0% drift** and the simulated shift is the only drift, so the
detector is tested properly. Each part is still replayed in time order.
</details>

<details>
<summary><b>How is the shift simulated, and is the comparison fair?</b></summary>

[`data.simulate_shift`](src/fraudshield/data.py) is documented and seeded:
- **Covariate shift:** amounts grow 80%, and 40% of payments come through a new channel that moves V1 to V5.
- **Concept shift:** a new fraud ring whose usual signatures (V14, V12, V10 …) move 70% of the way towards normal payments, and which leaves a new trace on V21 and V27.

The gate compares old and new models on the newest half of the shifted stream, which neither model trained on.
</details>

<details>
<summary><b>Three retraining triggers, because changed inputs ≠ worse predictions</b></summary>

- **Data drift** (Evidently): share of inputs whose distribution moved. Alert at 15%.
- **Score drift** (PSI of the model's output): has the model's behaviour changed? Alert at 0.25.
- **Performance** (PR-AUC on labels that came back, e.g. chargebacks): alert if it falls 0.15 below the release value.

Concept drift can be invisible in the inputs, so the performance check matters. In this run both data drift and performance fired.
</details>

<details>
<summary><b>How the threshold is chosen</b></summary>

By money, not a default of 0.5: minimise `€10 × reviews + Σ missed fraud amounts` on validation data, with at most 1% of payments held
(a review team has limited capacity). Without that cap, the cheapest-looking threshold for the retrained model collapsed to 0.
</details>

<details>
<summary><b>Train/serve consistency without a feature store</b></summary>

Training uses pandas; serving uses plain Python dictionaries. Both go through [`features.py`](src/fraudshield/features.py), and a
[test](tests/test_features.py) asserts both paths produce identical features. Feast would add value for features that need history
(e.g. a card's spending in the last hour); every feature here comes from the request itself, so one shared function is the simpler choice.
</details>

<details>
<summary><b>Shadow vs canary</b></summary>

- **Shadow** (the default on the live site): production answers, and the previous model scores the same payment in the same request. Disagreements are counted. Zero risk, full comparison.
- **Canary** (used during promotion): a fixed 20% of transaction ids is *answered* by the new model. Real exposure, limited damage. Healthy means no errors and p99 within budget.
</details>

<details>
<summary><b>Reproducibility</b></summary>

- Dependencies pinned with `uv pip compile`.
- The dataset is pinned by URL + SHA-256 in [`data/manifest.json`](data/manifest.json); training refuses a different file, and each MLflow run records the hash.
- LightGBM runs in deterministic mode: CI retrains from scratch on GitHub's machine and gets **exactly** production's PR-AUC (0.7887 = 0.7887).
- MLflow artifacts use a `/mlops/artifacts` root, so the committed registry works on any machine.
</details>

---

## 🎯 For interviewers

**A five-minute tour**
1. Open the [live site](https://fraudshield-hoh0.onrender.com) and switch the stream to "After the shift". Then try the "Score it yourself" panel.
2. Read [`gate.py`](src/fraudshield/gate.py) (about 60 lines) and see where [CI](.github/workflows/ci.yml) uses it.
3. Read `replay_and_detect` in [`pipelines/core.py`](src/fraudshield/pipelines/core.py): the three retraining triggers.
4. Skim [`serving/app.py`](src/fraudshield/serving/app.py): validation, shadow and canary routing, metrics.
5. Open the latest [MLOps loop run](../../actions/workflows/mlops-loop.yml) and [`mlops/history.json`](mlops/history.json).

**Questions I expect**

<details><summary>Why LightGBM and not a neural network?</summary>
For tables of numbers, gradient-boosted trees are the strongest standard choice. They train in seconds on a CPU, score in microseconds and give exact explanations cheaply. The baseline shows the extra model is worth it (0.875 vs 0.847, and 0.789 vs 0.410 after the shift).</details>

<details><summary>Isn't 100% recall for v2 suspicious?</summary>
It's 31 frauds, at a threshold that holds 0.77% of payments for review (precision 16%). The headline metric is PR-AUC (0.789), and the gate checks both. With so few frauds in a window, I'd add confidence intervals before trusting a one- or two-point difference.</details>

<details><summary>What if a bad model passes the gate?</summary>
The canary limits exposure to 20% of traffic and checks errors and latency, shadow mode compares decisions with the previous model, and `previous` stays loaded, so rollback is one alias change or redeploying the previous image. Prometheus alerts on drift, latency and invalid requests.</details>

<details><summary>Fraud labels arrive weeks later. How does that fit?</summary>
That's why there are three triggers. Data and score drift are available immediately. The performance check uses whatever labels have come back (here, the first half of the shifted stream), and the gate uses the newest labelled window.</details>

<details><summary>How would you scale it?</summary>
The API is stateless and CPU-bound: ~1,600 requests/s per worker at 4.3 ms p99. Add workers and replicas (the Helm chart has autoscaling). The live drift window is per process; at scale I'd compute drift from logged requests in a stream processor or in the batch job, which already exists.</details>

---

## 📖 Glossary

| Term | Meaning |
|---|---|
| **Model** | A program that learned patterns from examples, here past payments labelled fraud / not fraud |
| **MLOps** | The engineering that keeps a model working after launch: versioning, testing, deployment, monitoring, retraining |
| **Drift** | Live data no longer looks like training data. *Covariate drift*: inputs change. *Concept drift*: what fraud looks like changes |
| **PSI** | Population Stability Index: how far a distribution moved. Below 0.1 stable, 0.1–0.25 watch, above 0.25 drifted |
| **Recall** | Share of frauds caught |
| **Precision** | Share of flagged payments that really were fraud |
| **PR-AUC** | One number combining precision and recall across all thresholds. 1.0 is perfect |
| **Threshold** | The risk above which a payment is held for review |
| **Model registry** | A catalogue of model versions with labels such as `production` and `previous` |
| **Quality gate** | An automatic check a model must pass before it can be deployed |
| **Shadow deployment** | A second model scores real traffic, but its answers are only recorded |
| **Canary release** | A new version serves a small share of real traffic before taking over |
| **SHAP** | A method that splits a prediction into each input's contribution |
| **p99 latency** | 99% of requests are faster than this |

---

## ⚠️ Honest limitations

- The shift is **simulated** (documented and seeded) because the dataset covers only two days. The goal is to exercise the loop, not to claim real-world drift.
- The 28 signals are anonymised by the dataset's authors, so explanations say "V14" rather than "merchant type".
- Live drift on the website is computed per server process over recent requests; the scheduled job is the source of truth.
- The free server sleeps when idle, so the first request can take ~50 s.

## Data and licence

Dataset: [ULB Machine Learning Group, Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud): 284,807 card payments by European cardholders over two days, 492 frauds, ODbL licence.
Dal Pozzolo et al., *Calibrating Probability with Undersampling for Unbalanced Classification*, IEEE SSCI 2015.
The file is downloaded and checksum-verified on first run; it isn't stored in this repository.

Code: MIT © Aman Raj
