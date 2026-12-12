import { motion, useScroll, useSpring } from "motion/react";
import { useRef } from "react";
import type { HistoryEvent, Summary } from "../lib/api";
import { SectionHead } from "./Shell";

const f2 = (x: unknown) => (typeof x === "number" ? x.toFixed(3) : "–");
const n = (x: unknown) => (typeof x === "number" ? x.toLocaleString("en") : String(x));

function describe(e: HistoryEvent): { title: string; body: string; tone: "violet" | "ok" | "risk" | "ink" } {
  switch (e.kind) {
    case "trained":
      return { tone: "violet", title: `v${e.version} trained${e.scenario === "retrain" ? " on fresh labels" : ""}`,
        body: `${n(e.train_rows)} payments (${n(e.train_frauds)} frauds). PR-AUC ${f2(e.gate_pr_auc)} on held-out data, against ${f2(e.baseline_pr_auc)} for the logistic-regression baseline.` };
    case "gate":
      return { tone: e.passed ? "ok" : "risk", title: `Quality gate ${e.passed ? "passed" : "failed"} for v${e.version}`, body: (e.reasons as string[]).join(" · ") };
    case "promoted":
      return { tone: "ok", title: `v${e.version} is now in production`, body: e.previous ? `v${e.previous} is kept as "previous", so a rollback is one alias change.` : "First production model." };
    case "drift":
      return { tone: "risk", title: `Drift check on v${e.production_version}`,
        body: `${Math.round((e.shifted_share as number) * 100)}% of inputs drifted (normal traffic: ${Math.round((e.normal_share as number) * 100)}%). PR-AUC on newly labelled payments fell to ${f2(e.feedback_pr_auc)}.` };
    case "retrain_triggered":
      return { tone: "risk", title: "Retraining triggered", body: (e.reasons as string[]).join(" · ") };
    case "canary":
      return { tone: e.healthy ? "ok" : "risk", title: `Canary for v${e.version}: ${e.healthy ? "healthy" : "unhealthy"}`,
        body: `${Math.round((e.share as number) * 100)}% of ${n(e.requests)} requests went to v${e.version}: ${e.errors} errors, p99 ${e.candidate_p99_ms} ms.` };
    default:
      return { tone: "ink", title: e.kind, body: "" };
  }
}
const TONE = { violet: "bg-violet", ok: "bg-ok", risk: "bg-risk", ink: "bg-ink" };

export function Registry({ summary }: { summary: Summary | null }) {
  const ref = useRef<HTMLOListElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start 75%", "end 60%"] });
  const h = useSpring(scrollYProgress, { stiffness: 120, damping: 30 });
  const versions = [...(summary?.versions ?? [])].reverse();
  return (
    <section id="registry" className="scroll-mt-20 py-28">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead kicker="Model registry" title="Every model has a paper trail.">
          This is the real history of the registry the site is serving from, written by the pipelines into MLflow and committed to GitHub.
          Each version records its data fingerprint, settings, scores and why it was or wasn't allowed into production.
        </SectionHead>

        <div className="mt-12 grid gap-10 lg:grid-cols-[0.85fr_1.15fr]">
          <div className="space-y-4 lg:sticky lg:top-24 lg:self-start">
            {versions.map((v) => {
              const prod = v.aliases.includes("production");
              return (
                <motion.div key={v.version} initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.6 }}
                  className={`rounded-3xl border bg-card p-6 ${prod ? "border-violet shadow-[0_20px_50px_-25px_rgb(91_61_245/0.5)]" : "border-line"}`}>
                  <div className="flex items-center justify-between">
                    <div className="flex items-baseline gap-3"><span className="display-2 text-[34px]">v{v.version}</span><span className="text-[13px] text-muted">{v.scenario === "retrain" ? "retrained after drift" : "first model"}</span></div>
                    <div className="flex gap-1.5">{v.aliases.map((a) => <span key={a} className={`rounded-full px-2.5 py-1 text-[12px] font-medium ${a === "production" ? "bg-violet text-white" : "bg-paper text-ink-2"}`}>{a}</span>)}</div>
                  </div>
                  <dl className="mt-5 grid grid-cols-3 gap-4 text-[13px]">
                    <div><dt className="text-muted">PR-AUC</dt><dd className="tabular mt-0.5 text-[18px] font-semibold">{v.metrics.pr_auc?.toFixed(3)}</dd></div>
                    <div><dt className="text-muted">Recall</dt><dd className="tabular mt-0.5 text-[18px] font-semibold">{Math.round((v.metrics.recall ?? 0) * 100)}%</dd></div>
                    <div><dt className="text-muted">Trained on</dt><dd className="tabular mt-0.5 text-[18px] font-semibold">{Math.round(v.train_rows / 1000)}k</dd></div>
                  </dl>
                  <div className="mt-5 space-y-1 border-t border-line pt-4 text-[12.5px] text-muted">
                    <div className="flex justify-between gap-3"><span>MLflow run</span><code className="code text-ink-2">{v.run_id.slice(0, 12)}</code></div>
                    <div className="flex justify-between gap-3"><span>Dataset SHA-256</span><code className="code text-ink-2">{v.data_sha256?.slice(0, 12)}</code></div>
                    <div className="flex justify-between gap-3"><span>Gate</span><span className={v.gate === "passed" ? "font-medium text-ok" : "font-medium text-risk"}>{v.gate}</span></div>
                  </div>
                </motion.div>
              );
            })}
          </div>

          <ol ref={ref} className="relative pl-10">
            <div className="absolute bottom-2 left-[11px] top-2 w-0.5 rounded bg-line" />
            <motion.div className="absolute left-[11px] top-2 w-0.5 origin-top rounded bg-gradient-to-b from-violet to-ok" style={{ scaleY: h, height: "calc(100% - 16px)" }} />
            {(summary?.history ?? []).map((e, i) => {
              const d = describe(e);
              return (
                <motion.li key={i} initial={{ opacity: 0, x: 18 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true, margin: "-40px" }} transition={{ duration: 0.5 }} className="relative pb-7 last:pb-0">
                  <span className={`absolute -left-[37px] top-1 h-4 w-4 rounded-full ring-4 ring-paper ${TONE[d.tone]}`} />
                  <div className="text-[12px] text-muted">{new Date(e.at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</div>
                  <h3 className="mt-0.5 text-[16.5px] font-semibold">{d.title}</h3>
                  <p className="mt-1 text-[14.5px] leading-relaxed text-ink-2">{d.body}</p>
                </motion.li>
              );
            })}
          </ol>
        </div>
      </div>
    </section>
  );
}
