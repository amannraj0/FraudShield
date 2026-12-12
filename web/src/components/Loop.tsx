import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { REPO, SectionHead } from "./Shell";

const STATIONS = [
  { t: "Train", tool: "Prefect · LightGBM", plain: "Learn what fraud looks like from 170,000 labelled past payments, next to a simple baseline it has to beat.",
    eng: "Pinned deps, dataset verified by SHA-256, deterministic LightGBM with early stopping; cost-based threshold capped at 1% of traffic.", file: "src/fraudshield/pipelines/training.py" },
  { t: "Register", tool: "MLflow", plain: "File the model with everything needed to reproduce it: the data version, the settings and every score.",
    eng: "Tracking + model registry on SQLite. Versions move between aliases: challenger → candidate → production → previous.", file: "src/fraudshield/registry.py" },
  { t: "Quality gate", tool: "Python · GitHub Actions", plain: "A new model only ships if it beats the current one on recent data neither of them trained on.",
    eng: "Must beat production PR-AUC, lose ≤ 2 pts recall, and keep p99 latency under 10 ms. Runs in the pipeline and on every pull request.", file: "src/fraudshield/gate.py" },
  { t: "Build & ship", tool: "GitHub Actions · Docker", plain: "Every change is tested, packaged into one container and load-tested before it can go live.",
    eng: "Ruff, pytest, quality gate, multi-stage image (website + API), p99 load test, push to GHCR, Helm install on a kind cluster.", file: ".github/workflows/ci.yml" },
  { t: "Serve", tool: "FastAPI · Pydantic", plain: "Answer \"is this fraud?\" in a fraction of a millisecond, and say why.",
    eng: "Strict input validation, /healthz and /readyz probes, SHAP reasons, shadow and canary routing between model versions.", file: "src/fraudshield/serving/app.py" },
  { t: "Measure", tool: "Prometheus", plain: "Record every decision, how long it took and what the inputs looked like.",
    eng: "Latency histograms, decisions by model version, shadow disagreements, live PSI per input on /metrics.", file: "src/fraudshield/serving/monitor.py" },
  { t: "Detect drift", tool: "Evidently · PSI", plain: "Compare today's payments with the ones the model learned from, and check accuracy as fraud labels come back.",
    eng: "Evidently data-drift report + PSI on inputs and scores + PR-AUC on labelled feedback. Any trigger starts retraining.", file: "src/fraudshield/drift.py" },
  { t: "Alert", tool: "Grafana", plain: "Turn the dashboard red and notify someone when drift or latency crosses a line.",
    eng: "Provisioned dashboard and alert rules: drifted share ≥ 15%, score PSI ≥ 0.25, p99 > 10 ms.", file: "deploy/grafana/dashboards/fraudshield.json" },
  { t: "Retrain", tool: "Prefect", plain: "Learn again from the newest labelled payments, so the model knows the new fraud.",
    eng: "Monitoring flow triggers the training flow with fresh labels; the new version is registered as a challenger.", file: "src/fraudshield/pipelines/monitoring.py" },
  { t: "Canary & promote", tool: "FastAPI router", plain: "Let the new model handle a small slice of real traffic first. Only if it is healthy does it take over.",
    eng: "20% of traffic (sticky hash of the transaction id) for 3,000 requests; 0 errors and p99 under budget → alias moves to production.", file: "src/fraudshield/pipelines/core.py" },
];

const SIZE = 560, R = 222, CX = SIZE / 2, CY = SIZE / 2;
const pos = (i: number) => { const a = -Math.PI / 2 + (i / STATIONS.length) * Math.PI * 2; return [CX + R * Math.cos(a), CY + R * Math.sin(a)] as const; };

export function Loop() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused) return;
    const t = setInterval(() => setActive((a) => (a + 1) % STATIONS.length), 3400);
    return () => clearInterval(t);
  }, [paused]);
  const s = STATIONS[active];
  const arc = ((active + 0.0001) / STATIONS.length) * 2 * Math.PI * R;
  return (
    <section id="loop" className="relative scroll-mt-16 overflow-hidden bg-night py-28 text-frost">
      <div aria-hidden className="night-grid absolute inset-0" />
      <div className="relative mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead dark kicker="The loop" title="Ten steps, one loop, no human in the middle.">
          Most fraud models are trained once and slowly go stale. Here every step is automated, so the model keeps up with fraud.
          Click any step to see what it does and where it lives in the code.
        </SectionHead>

        <div className="mt-14 grid items-center gap-12 lg:grid-cols-[560px_1fr]" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
          <div className="relative mx-auto hidden aspect-square w-full max-w-[560px] sm:block">
            <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className="absolute inset-0 h-full w-full" aria-hidden>
              <circle cx={CX} cy={CY} r={R} fill="none" stroke="var(--color-night-line)" strokeWidth="2" strokeDasharray="3 7" />
              <motion.circle cx={CX} cy={CY} r={R} fill="none" stroke="url(#lg)" strokeWidth="3" strokeLinecap="round" transform={`rotate(-90 ${CX} ${CY})`}
                strokeDasharray={`${2 * Math.PI * R}`} animate={{ strokeDashoffset: 2 * Math.PI * R - arc }} transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }} />
              <defs><linearGradient id="lg" x1="0" x2="1"><stop offset="0" stopColor="#9580ff" /><stop offset="1" stopColor="#34c38f" /></linearGradient></defs>
            </svg>
            {STATIONS.map((st, i) => {
              const [x, y] = pos(i);
              const on = i === active, done = i < active;
              return (
                <button key={st.t} onClick={() => setActive(i)} aria-pressed={on}
                  className="absolute -translate-x-1/2 -translate-y-1/2 text-center" style={{ left: `${(x / SIZE) * 100}%`, top: `${(y / SIZE) * 100}%` }}>
                  <motion.span animate={{ scale: on ? 1.15 : 1 }} className={`mx-auto flex h-12 w-12 items-center justify-center rounded-full border text-[14px] font-semibold transition-colors ${on ? "border-v2d bg-v2d text-night shadow-[0_0_0_8px_rgb(149_128_255/0.18)]" : done ? "border-v2d/60 bg-night-3 text-frost" : "border-night-line bg-night-2 text-haze hover:text-frost"}`}>
                    {i + 1}
                  </motion.span>
                  <span className={`mt-1.5 block whitespace-nowrap text-[12.5px] ${on ? "text-frost" : "text-haze"}`}>{st.t}</span>
                </button>
              );
            })}
            <div className="absolute inset-[24%] flex flex-col items-center justify-center rounded-full border border-night-line bg-night-2/80 p-6 text-center backdrop-blur">
              <AnimatePresence mode="wait">
                <motion.div key={active} initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={{ duration: 0.3 }}>
                  <div className="text-[12px] text-v2d">{s.tool}</div>
                  <div className="display-2 mt-1 text-[26px]">{s.t}</div>
                  <div className="mt-2 text-[12px] text-haze">{active === 8 || active === 9 ? "runs when drift is detected" : active < 4 ? "runs on every release" : "runs on every request"}</div>
                </motion.div>
              </AnimatePresence>
            </div>
          </div>

          <div>
            <AnimatePresence mode="wait">
              <motion.div key={active} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }} transition={{ duration: 0.35 }}
                className="rounded-3xl border border-night-line bg-night-2 p-7">
                <div className="flex items-center gap-3 text-[13px] text-haze"><span className="tabular rounded-full bg-night-3 px-2.5 py-1 text-frost">Step {active + 1} of 10</span>{s.tool}</div>
                <h3 className="display-2 mt-4 text-[30px]">{s.t}</h3>
                <p className="mt-3 text-[17px] leading-relaxed text-frost/90">{s.plain}</p>
                <div className="mt-6 rounded-2xl bg-night p-4">
                  <div className="text-[12px] font-medium text-v2d">For engineers</div>
                  <p className="mt-1.5 text-[14.5px] leading-relaxed text-haze">{s.eng}</p>
                </div>
                <a href={`${REPO}/blob/main/${s.file}`} className="code mt-5 inline-flex items-center gap-2 rounded-lg border border-night-line px-3 py-1.5 text-haze transition-colors hover:border-v2d hover:text-frost">{s.file}</a>
              </motion.div>
            </AnimatePresence>
            <div className="mt-5 flex flex-wrap gap-2 sm:hidden">
              {STATIONS.map((st, i) => (
                <button key={st.t} onClick={() => setActive(i)} className={`rounded-full px-3 py-1.5 text-[13px] ${i === active ? "bg-v2d text-night" : "bg-night-2 text-haze"}`}>{i + 1}. {st.t}</button>
              ))}
            </div>
            <div className="mt-5 flex items-center gap-3">
              <button onClick={() => setActive((a) => (a + STATIONS.length - 1) % STATIONS.length)} className="rounded-full border border-night-line px-4 py-2 text-[14px] text-haze hover:text-frost">Previous</button>
              <button onClick={() => setActive((a) => (a + 1) % STATIONS.length)} className="rounded-full bg-frost px-4 py-2 text-[14px] font-medium text-night">Next step</button>
              <span className="text-[12.5px] text-haze">{paused ? "Paused while you read" : "Advancing automatically"}</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
