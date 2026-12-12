import { motion } from "motion/react";
import { REPO, SectionHead } from "./Shell";

const STACK = [
  ["LightGBM", "The fraud model: gradient-boosted trees, scoring in about 0.2 ms."],
  ["scikit-learn", "The logistic-regression baseline every model must beat."],
  ["Prefect", "Runs the training and monitoring pipelines with retries and logs."],
  ["MLflow", "Experiment tracking and the model registry with version aliases."],
  ["FastAPI + Pydantic", "The scoring API, with strict validation of every field."],
  ["Evidently", "Statistical drift reports comparing live data with training data."],
  ["Prometheus", "Collects latency, decisions and drift from /metrics every 5 s."],
  ["Grafana", "The dashboard and alert rules, provisioned as code."],
  ["Docker", "One image holds the website and the API; it runs anywhere."],
  ["GitHub Actions", "Tests, quality gate, load test, image build and the weekly MLOps loop."],
  ["Helm + kind", "A Kubernetes chart, installed on a throwaway cluster in CI."],
  ["React + Motion", "This website: live replay, explanations and the drift lab."],
];

export function Stack() {
  return (
    <section className="py-24">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead kicker="Built with" title="Standard tools, wired together properly." />
        <ul className="mt-10 grid gap-px overflow-hidden rounded-3xl border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
          {STACK.map(([t, d], i) => (
            <motion.li key={t} initial={{ opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} transition={{ duration: 0.5, delay: (i % 4) * 0.06 }} className="bg-card p-5">
              <div className="text-[15.5px] font-semibold">{t}</div>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-2">{d}</p>
            </motion.li>
          ))}
        </ul>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="bg-night text-frost">
      <div className="mx-auto max-w-[1240px] px-5 py-20 sm:px-8">
        <div className="grid gap-10 lg:grid-cols-[1.4fr_1fr]">
          <div>
            <h2 className="display text-[clamp(2.2rem,4.6vw,3.8rem)]">Read the code, run the loop.</h2>
            <p className="mt-4 max-w-[560px] text-[16.5px] leading-relaxed text-haze">
              One command reproduces the whole registry history from the raw dataset: <code className="code rounded bg-night-2 px-1.5 py-0.5 text-frost">make loop</code>.
              The README explains every part in plain language first, then in engineering detail.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <a href={REPO} className="rounded-full bg-frost px-6 py-3 text-[15px] font-medium text-night transition-transform hover:-translate-y-0.5">Open the repository</a>
              <a href="/docs" className="rounded-full border border-night-line px-6 py-3 text-[15px] font-medium text-frost hover:border-v2d">API reference</a>
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-6 text-[14px]">
            <div><dt className="text-haze">Dataset</dt><dd className="mt-1">ULB credit-card fraud, 284,807 European card payments over two days (ODbL)</dd></div>
            <div><dt className="text-haze">Endpoints</dt><dd className="code mt-1 text-[12.5px] text-frost/90">/v1/predict · /readyz · /metrics · /docs</dd></div>
            <div><dt className="text-haze">Author</dt><dd className="mt-1">Aman Raj · B.Tech CSE, BIT Mesra</dd></div>
            <div><dt className="text-haze">Licence</dt><dd className="mt-1">MIT (code), ODbL (data)</dd></div>
          </dl>
        </div>
      </div>
    </footer>
  );
}
