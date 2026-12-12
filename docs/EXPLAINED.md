# FraudShield, explained from zero

This guide assumes no knowledge of machine learning or cloud engineering. Read it top to bottom in about 20 minutes.
Each part ends with **"Where this lives"**, pointing to the file in this repository that does it.

[← Back to the README](../README.md) · [Open the live demo](https://fraudshield-hoh0.onrender.com)

---

## Part 1: The problem

When you pay with a card, the bank has a fraction of a second to decide whether it's really you.
Most payments are fine. In this dataset, **only 492 of 284,807 payments (0.17%) are fraud**.

That makes fraud detection hard in two ways:

- **Finding needles in a haystack.** A lazy system that says "not fraud" every time is right 99.83% of the time and useless.
- **Both mistakes cost money.** Blocking a real customer (a *false alarm*) costs time, and here a manual review costs €10.
  Letting a fraud through (a *missed fraud*) costs the whole amount.

A rule like "block anything over €1,000" is easy to beat. Instead, we let a computer **learn** what fraud looks like from past examples.
That's a *machine-learning model*.

---

## Part 2: The data

We use a public dataset from the Université Libre de Bruxelles: two days of real card payments by European cardholders.
Every payment has:

| Column | Meaning |
|---|---|
| `Time` | Seconds since the first payment in the dataset |
| `Amount` | The amount in euros |
| `V1` … `V28` | 28 numbers that summarise the card and the purchase. The bank transformed the original details (merchant, location …) so no customer can be identified |
| `Class` | 1 if it was fraud, 0 if not. This is what the model learns to predict |

Because data can silently change or get corrupted, the project **pins the exact file by its SHA-256 fingerprint**.
If even one byte differs, training refuses to run. That's a simple form of *data versioning*.

**Where this lives:** [`data/manifest.json`](../data/manifest.json), [`src/fraudshield/data.py`](../src/fraudshield/data.py)

---

## Part 3: Splitting the data honestly

You can't test a student with the questions they practised on. The same goes for models. The data is split into four parts:

| Part | Share | Used for |
|---|---:|---|
| Training | 60% | The model learns from these |
| Validation | 10% | Decides when to stop learning and where to put the threshold |
| Normal stream | 12% | Replayed later as "today's traffic", which the model never saw |
| Shifted stream | 18% | Replayed later as "next month's traffic", after fraud changed |

Every part keeps the same share of fraud (a *stratified* split), so no part is accidentally fraud-free.

**Where this lives:** `split()` in [`data.py`](../src/fraudshield/data.py)

---

## Part 4: The model

### First, a simple baseline

Before using anything fancy, we train **logistic regression**, a simple model that adds up weighted signals. It's the bar to beat:
if a complex model can't beat a simple one, the complexity isn't worth it.

### Then, LightGBM

The main model is **LightGBM**, a "gradient-boosted decision tree" model. In plain words:

1. A **decision tree** is a flowchart of yes/no questions: *"Is V14 below −5? Is the amount above €200?"* → fraud or not.
2. One tree is weak. So we build **hundreds of small trees**, each one trained to fix the mistakes of the trees before it. That's *boosting*.
3. To score a payment, we add up the answers of all trees and turn the total into a probability between 0 and 1.

The production model (v2) has 439 trees and scores a payment in about **0.28 milliseconds**.

**Where this lives:** [`train.py`](../src/fraudshield/train.py), and the features in [`features.py`](../src/fraudshield/features.py)

### Turning numbers into features

The model doesn't get the raw `Time` and `Amount`. Two small changes help it:

- **Amount → log(1 + amount).** The difference between €1 and €10 matters as much as between €100 and €1,000.
- **Time → time of day on a clock.** We turn the hour into a position on a circle (sine and cosine), so 23:59 and 00:01 are close together.

The *same* function prepares data for training and for live scoring, and a test checks that both give identical numbers.
If they ever differed, the model would silently see different data in production than in training. This is called *training/serving skew*.

---

## Part 5: Measuring how good it is

### Precision and recall

Imagine the model flags 100 payments, and 40 of them are really fraud, out of 50 frauds in total:

- **Precision** = 40 / 100 = 40%: of the payments we flagged, how many were fraud?
- **Recall** = 40 / 50 = 80%: of all the frauds, how many did we catch?

Raising the threshold makes the model stricter: precision goes up, recall goes down. There's always a trade-off.

### PR-AUC

**PR-AUC** summarises the trade-off over every possible threshold in one number. 1.0 is perfect, and random guessing scores about 0.002 here.
It's the main score in this project.

| Model, on unseen payments | PR-AUC | Fraud caught |
|---|---:|---:|
| Logistic-regression baseline | 0.847 | – |
| LightGBM v1 | **0.875** | **88%** |

**Where this lives:** [`metrics.py`](../src/fraudshield/metrics.py)

### Choosing the threshold with money

The model outputs a probability. Where do we draw the line between "approve" and "review"? We pick the threshold that **costs the least money**:

```
cost = €10 × (payments sent to review) + (amount of every fraud we missed)
```

with one extra rule: never send more than 1% of payments to review, because a review team has limited time.

---

## Part 6: Serving the model (the API)

A model sitting in a notebook helps nobody. It has to answer requests from the bank's payment system, quickly and reliably.
FraudShield is a web service (**FastAPI**). The payment system sends:

```json
POST /v1/predict
{ "Time": 41234, "Amount": 149.62, "V1": -1.36, "V2": -0.07, ..., "V28": -0.02 }
```

and gets back the fraud probability, the decision, and the 5 signals that most pushed the score up or down (*SHAP* values).

What makes it production-quality:

| Feature | Why it matters |
|---|---|
| **Input validation** (Pydantic) | A missing field, a typo or a negative amount gets a clear error instead of a nonsense score |
| **Health checks** (`/healthz`, `/readyz`) | The hosting platform knows when the server is alive and when a model is loaded |
| **Metrics** (`/metrics`) | Every decision and its speed are recorded for monitoring (Prometheus) |
| **Shadow mode** | The previous model scores every payment too. Its answer is only recorded, to compare |
| **Canary mode** | A new model can answer a fixed 20% of payments while being tested |
| **Speed budget** | The build fails if 1% of requests take longer than 10 ms |

**Where this lives:** [`serving/app.py`](../src/fraudshield/serving/app.py), [`serving/schemas.py`](../src/fraudshield/serving/schemas.py)

---

## Part 7: Drift, or why models go stale

A model learns the past. If the world changes, it doesn't crash. It just gets quietly worse. This is **drift**.

To show this, the project creates a realistic, documented shift in the "next month" data:

- **Spending changes** (*covariate drift*): amounts grow 80%, and a new payment channel changes some signals for 40% of payments.
- **Fraud changes** (*concept drift*): a new fraud ring behaves much more like normal customers, and leaves a new trace the old model never saw.

<p align="center"><img src="img/drift-explained.png" alt="Amounts grew, the new fraud ring looks normal, accuracy fell then recovered" width="100%"></p>

What happened to the first model (v1):

| | PR-AUC |
|---|---:|
| v1 on normal traffic | 0.87 |
| v1 on the new, shifted traffic | **0.42** |

Half its accuracy, gone, and nothing crashed. Only monitoring can catch this.

**Where this lives:** `simulate_shift()` in [`data.py`](../src/fraudshield/data.py)

---

## Part 8: Detecting drift

FraudShield watches for three different warning signs. Any one of them starts retraining.

1. **Inputs changed** (data drift). [Evidently](https://www.evidentlyai.com/) compares each input's distribution today with the training data.
   If 15% or more of inputs have moved, that's an alert. Here **21%** moved (V1, V2, V3, V5, Amount, V4), while normal traffic showed **0%**.
2. **Scores changed** (score drift). If the model's own outputs look very different from before, something is off. Measured with **PSI**
   (population stability index): below 0.1 is stable, above 0.25 is drifted.
3. **Accuracy dropped** (performance). Fraud labels arrive late (a customer disputes a charge weeks later). When they do,
   we check accuracy. Here it fell from **0.87 to 0.42**, far more than the 0.15 allowed.

Why three? Because they catch different things. A clever fraud ring can look normal in the inputs (signal 1 stays quiet), but labels reveal it (signal 3 fires).

**Where this lives:** [`drift.py`](../src/fraudshield/drift.py), `replay_and_detect()` in [`pipelines/core.py`](../src/fraudshield/pipelines/core.py)

---

## Part 9: The self-healing loop

<p align="center"><img src="img/loop.png" alt="The ten-step loop" width="90%"></p>

When a warning fires, the **pipelines** (written with Prefect) take over:

1. **Retrain**: train a new model (v2) on all labelled data, including the newest payments.
2. **Register**: record it in the **MLflow model registry**, with its scores and the exact data fingerprint, labelled `challenger`.
3. **Quality gate**: compare v2 and v1 on the **newest payments neither has seen**. v2 must have a higher PR-AUC, lose no more than 2 points of recall, and stay fast.
   Result: **0.789 vs 0.321**, so it passed.
4. **Canary**: send 20% of traffic to v2 through the real API. 3,000 requests, **0 errors**, fast enough, so it's healthy.
5. **Promote**: v2 becomes `production`. v1 is kept as `previous`, so going back is one step.

Every step is written to [`mlops/history.json`](../mlops/history.json), which the website shows as a timeline.

**Where this lives:** [`pipelines/training.py`](../src/fraudshield/pipelines/training.py), [`pipelines/monitoring.py`](../src/fraudshield/pipelines/monitoring.py),
[`gate.py`](../src/fraudshield/gate.py), [`registry.py`](../src/fraudshield/registry.py)

---

## Part 10: Shipping safely (CI/CD)

Every time code changes, **GitHub Actions** runs a checklist automatically. Nothing reaches the live site unless all of it passes:

| Check | What it catches |
|---|---|
| Lint + 18 tests | Bugs, broken validation, training/serving mismatch |
| **Model quality gate** | Retrains the model with the new code. If it's worse than production, the build fails |
| Docker build | Packages the website, the API and the model into one container |
| **Load test** | Sends 3,000 requests. If 1% of them take over 10 ms, the build fails |
| Kubernetes test | Installs the container on a throwaway Kubernetes cluster (with Helm) and makes a real prediction |
| CodeQL | Scans the code for security problems |

A second workflow runs **every week**: it replays traffic, checks for drift, retrains if needed and commits the updated registry.
That push automatically redeploys the live site on Render.

<p align="center"><img src="img/arch.png" alt="Architecture" width="100%"></p>

**Where this lives:** [`.github/workflows/`](../.github/workflows), [`Dockerfile`](../Dockerfile), [`deploy/helm/`](../deploy/helm)

---

## Part 11: Watching it run (monitoring)

The API exposes numbers at `/metrics`. **Prometheus** collects them every 5 seconds and **Grafana** shows them on a dashboard:

- requests per second, split into approved and held for review
- p50 / p95 / p99 latency against the 10 ms target
- share of inputs drifted and score PSI
- how often the shadow model disagrees
- invalid requests

Alert rules fire when drift or latency cross their limits. Run everything locally with `docker compose up`.

**Where this lives:** [`serving/monitor.py`](../src/fraudshield/serving/monitor.py), [`deploy/prometheus/`](../deploy/prometheus), [`deploy/grafana/`](../deploy/grafana)

---

## Part 12: Try it yourself

1. **Website:** [fraudshield-hoh0.onrender.com](https://fraudshield-hoh0.onrender.com). The first visit can take ~50 s while the free server wakes up.
   - Watch the live stream, then switch to "After the shift".
   - In "Score a transaction", pick "Known fraud" and drag *Signal V14* to the right. Watch the risk fall.
   - Pick "New fraud ring". The new model holds it for review, while the old one would have approved it.
2. **API:** open [/docs](https://fraudshield-hoh0.onrender.com/docs), choose `POST /v1/predict` → *Try it out* → *Execute*.
3. **On your computer:** see [Run it yourself](../README.md#-run-it-yourself) in the README. `make loop` rebuilds every model from scratch in about 1.5 minutes.

---

## Words to know

| Word | Meaning |
|---|---|
| Model | A program that learned patterns from examples |
| Training | Showing the model labelled examples so it learns |
| Feature | One number the model looks at (amount, V14, time of day …) |
| Threshold | The risk level above which a payment is held for review |
| Precision / Recall | Of the flagged payments, how many were fraud / of the frauds, how many were flagged |
| PR-AUC | One score for the precision/recall trade-off; 1.0 is perfect |
| Drift | Today's data no longer looks like the training data |
| PSI | A number for how much a distribution moved |
| MLOps | The engineering that keeps models working after launch |
| Model registry | A catalogue of model versions with labels like `production` |
| Quality gate | An automatic test a model must pass before it ships |
| Shadow mode | A second model scores real traffic, but only for comparison |
| Canary | A new version handles a small share of traffic first |
| p99 latency | 99% of requests are faster than this |
| CI/CD | Automatic testing and deployment on every code change |
| Docker | A way to package software so it runs the same everywhere |
| Kubernetes / Helm | A system for running containers at scale / a way to install apps on it |

[← Back to the README](../README.md)
