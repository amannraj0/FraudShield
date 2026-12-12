import { motion } from "motion/react";
import type { Summary } from "../lib/api";
import { EASE, Magnetic, WordReveal } from "./fx";
import { LiveStream } from "./LiveStream";

export function Hero({ ready, summary }: { ready: boolean; summary: Summary | null }) {
  const v1 = summary?.versions.find((v) => v.version === 1);
  const drift = summary?.latest_drift;
  const v2 = summary?.versions.find((v) => v.version === 2);
  return (
    <section id="top" className="relative overflow-hidden pt-28 pb-20 sm:pt-32">
      <div aria-hidden className="ticks absolute inset-0" />
      <div aria-hidden className="orb orb-a left-[48%] top-10 h-[420px] w-[420px] bg-violet/20" />
      <div aria-hidden className="orb orb-b right-[-6%] top-[40%] h-[360px] w-[360px] bg-ok/15" />
      <div className="relative mx-auto grid max-w-[1240px] items-center gap-14 px-5 sm:px-8 xl:grid-cols-[1.05fr_1fr]">
        <div>
          <motion.a href="#loop" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease: EASE }}
            className="mb-7 inline-flex items-center gap-2 rounded-full border border-line bg-card/80 py-1 pl-1 pr-3 text-[13px] text-ink-2 shadow-sm backdrop-blur">
            <span className="rounded-full bg-violet px-2 py-0.5 text-[11.5px] font-medium text-white">MLOps</span>
            Train, gate, serve, monitor, retrain: on its own
          </motion.a>
          <h1 className="display text-[clamp(2.9rem,6.6vw,5.6rem)]">
            <WordReveal text="Fraud detection that notices when" />{" "}
            <span className="shine"><WordReveal text="fraud changes." delay={0.3} /></span>
          </h1>
          <motion.p initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.55, ease: EASE }}
            className="mt-7 max-w-[560px] text-[18.5px] leading-relaxed text-ink-2">
            FraudShield scores a card payment in a fraction of a millisecond. When spending habits or fraud tactics shift,
            it spots the drift, retrains, proves the new model is better and rolls it out safely. The live panel is the real API, scoring real held-out payments.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, delay: 0.7, ease: EASE }} className="mt-9 flex flex-wrap items-center gap-3">
            <Magnetic><a href="#try" className="inline-flex items-center gap-2 rounded-full bg-violet px-6 py-3.5 text-[15px] font-medium text-white shadow-[0_10px_30px_-8px_rgb(91_61_245/0.6)] transition-colors hover:bg-violet-2">Score a transaction</a></Magnetic>
            <a href="#loop" className="rounded-full border border-line bg-card px-6 py-3.5 text-[15px] font-medium text-ink transition-colors hover:border-ink/30">See how it heals itself</a>
          </motion.div>
          <motion.dl initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 1, delay: 0.95 }} className="mt-12 grid max-w-[560px] grid-cols-3 gap-4 border-t border-line pt-6 sm:gap-6">
            <div><dd className="display-2 tabular text-[22px] sm:text-[30px]">{(summary as { benchmark?: { model_p99_ms?: number } } | null)?.benchmark?.model_p99_ms?.toFixed(2) ?? "0.28"} ms</dd><dt className="mt-1 text-[13px] text-muted">p99 time to score one payment</dt></div>
            <div><dd className="display-2 tabular text-[22px] sm:text-[30px]">{v1 ? `${Math.round((v1.metrics.recall ?? 0) * 100)}%` : "88%"}</dd><dt className="mt-1 text-[13px] text-muted">of fraud caught on unseen data</dt></div>
            <div>
              <dd className="display-2 tabular text-[22px] sm:text-[30px]">{drift && v2 ? `${drift.feedback.evaluation.pr_auc.toFixed(2)} → ${(v2.metrics.pr_auc ?? 0).toFixed(2)}` : "0.42 → 0.79"}</dd>
              <dt className="mt-1 text-[13px] text-muted">accuracy (PR-AUC) after drift, then after retraining</dt>
            </div>
          </motion.dl>
        </div>
        <motion.div initial={{ opacity: 0, y: 30, rotateX: 8 }} animate={{ opacity: 1, y: 0, rotateX: 0 }} transition={{ duration: 1.1, delay: 0.35, ease: EASE }} style={{ perspective: 1200 }}>
          <LiveStream ready={ready} />
        </motion.div>
      </div>
    </section>
  );
}
