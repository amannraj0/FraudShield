import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { api, type DriftSim, type Summary } from "../lib/api";
import { SectionHead } from "./Shell";

const MAX = 1.2;

export function DriftLab({ ready, summary }: { ready: boolean; summary: Summary | null }) {
  const [seg, setSeg] = useState<"normal" | "shifted">("shifted");
  const [d, setD] = useState<Record<string, DriftSim>>({});
  useEffect(() => {
    if (!ready) return;
    Promise.all([api.drift("normal"), api.drift("shifted")]).then(([n, s]) => setD({ normal: n, shifted: s })).catch(() => undefined);
  }, [ready]);
  const cur = d[seg];
  const feats = cur ? Object.entries(cur.features).sort((a, b) => b[1] - a[1]).slice(0, 12) : [];
  const alert = cur && cur.drifted.length > 0;
  const ld = summary?.latest_drift;
  const v2 = summary?.versions.find((v) => v.aliases.includes("production"));
  const acc = ld && v2 ? [
    { k: "Before the shift", sub: "v1 on normal traffic", v: ld.windows.normal.evaluation.pr_auc, c: "bg-v1d" },
    { k: "After the shift", sub: "v1 on new labelled payments", v: ld.feedback.evaluation.pr_auc, c: "bg-v1d" },
    { k: "After retraining", sub: `v${v2.version} on unseen shifted payments`, v: v2.metrics.pr_auc ?? 0, c: "bg-v2d" },
  ] : [];

  return (
    <section id="drift" className="relative scroll-mt-16 border-t border-night-line bg-night py-28 text-frost">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead dark kicker="Drift lab" title="See drift the way the monitor sees it.">
          Switch between normal traffic and traffic after a simulated shift: amounts grow 80%, a new payment channel appears and a new fraud ring copies normal behaviour.
          Each bar is the <span className="text-frost">PSI</span> (population stability index) of one input: how far its distribution has moved from the training data. Above 0.25 counts as drifted.
        </SectionHead>

        <div className="mt-12 grid gap-6 lg:grid-cols-[1.25fr_0.75fr]">
          <div className="rounded-3xl border border-night-line bg-night-2 p-6 sm:p-7">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div role="tablist" className="flex rounded-full bg-night p-1 text-[13.5px]">
                {(["normal", "shifted"] as const).map((s) => (
                  <button key={s} role="tab" aria-selected={seg === s} onClick={() => setSeg(s)} className={`relative rounded-full px-4 py-1.5 ${seg === s ? "text-night" : "text-haze hover:text-frost"}`}>
                    {seg === s && <motion.span layoutId="dseg" className="absolute inset-0 rounded-full bg-frost" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
                    <span className="relative">{s === "normal" ? "Normal traffic" : "After the shift"}</span>
                  </button>
                ))}
              </div>
              <AnimatePresence mode="wait">
                <motion.span key={String(alert)} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }}
                  className={`rounded-full px-3 py-1.5 text-[13px] font-semibold ${!cur ? "bg-night-3 text-haze" : alert ? "bg-riskd text-white" : "bg-okd/15 text-okd"}`}>
                  {!cur ? "Measuring…" : alert ? `Drift detected in ${cur.drifted.length} inputs` : "No drift"}
                </motion.span>
              </AnimatePresence>
            </div>

            <div className="relative mt-10">
              <div className="pointer-events-none absolute inset-y-0 left-[5.5rem] right-[3.75rem]">
                {[0.1, 0.25].map((t) => (
                  <div key={t} className="absolute inset-y-0 border-l border-dashed border-haze/40" style={{ left: `${(t / MAX) * 100}%` }}>
                    <span className="absolute -top-6 -translate-x-1/2 whitespace-nowrap text-[11px] text-haze">{t === 0.1 ? "watch 0.10" : "drift 0.25"}</span>
                  </div>
                ))}
              </div>
              <ul className="space-y-2">
                {feats.map(([f, v], i) => (
                  <motion.li key={f} layout transition={{ type: "spring", stiffness: 300, damping: 30 }} className="grid grid-cols-[4.5rem_1fr_2.75rem] items-center gap-4 text-[13px]">
                    <span className="text-right text-haze">{f === "Amount" ? "Amount" : `Signal ${f}`}</span>
                    <span className="relative h-5 overflow-hidden rounded-r-md bg-night">
                      <motion.span className={`absolute inset-y-0 left-0 rounded-r-md ${v >= 0.25 ? "bg-riskd" : v >= 0.1 ? "bg-frost/45" : "bg-night-3"}`}
                        initial={{ width: 0 }} animate={{ width: `${Math.min(100, (v / MAX) * 100)}%` }} transition={{ type: "spring", stiffness: 120, damping: 20, delay: i * 0.03 }} />
                    </span>
                    <span className={`tabular text-right ${v >= 0.25 ? "text-riskd" : "text-haze"}`}>{v.toFixed(2)}</span>
                  </motion.li>
                ))}
                {!feats.length && <li className="py-16 text-center text-[14px] text-haze">{ready ? "Computing PSI…" : "Waiting for the API…"}</li>}
              </ul>
            </div>
            <p className="mt-6 text-[13px] leading-relaxed text-haze">
              Computed live by the API on {cur?.rows ?? 800} replayed payments. The weekly pipeline runs the same check on the full stream with
              {" "}<a className="text-frost underline decoration-night-line underline-offset-4 hover:decoration-v2d" href="/api/drift/report/drift-shifted.html" target="_blank" rel="noreferrer">a full Evidently report</a>
              {" "}(<a className="underline decoration-night-line underline-offset-4 hover:decoration-v2d" href="/api/drift/report/drift-normal.html" target="_blank" rel="noreferrer">normal traffic for comparison</a>).
            </p>
          </div>

          <div className="flex flex-col gap-6">
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-3xl border border-night-line bg-night-line">
              <div className="bg-night-2 p-5"><div className="tabular display-2 text-[34px]">{cur ? `${Math.round(cur.drift_share * 100)}%` : "–"}</div><div className="mt-1 text-[12.5px] text-haze">of inputs drifted (PSI ≥ 0.25 on this sample)</div></div>
              <div className="bg-night-2 p-5"><div className="tabular display-2 text-[34px]">{cur?.score_psi?.toFixed(2) ?? "–"}</div><div className="mt-1 text-[12.5px] text-haze">PSI of the model's scores</div></div>
            </div>
            <div className="rounded-3xl border border-night-line bg-night-2 p-6">
              <h3 className="text-[16px] font-semibold">What the shift did to accuracy</h3>
              <p className="mt-1 text-[13px] text-haze">PR-AUC: 1.0 is perfect, and a model that guesses scores about 0.002 on this data.</p>
              <ul className="mt-5 space-y-4">
                {acc.map((a, i) => (
                  <li key={a.k}>
                    <div className="flex items-baseline justify-between text-[13.5px]"><span><span className="font-medium">{a.k}</span><span className="ml-2 text-[12px] text-haze">{a.sub}</span></span><span className="tabular font-semibold">{a.v.toFixed(2)}</span></div>
                    <div className="mt-1.5 h-2.5 rounded-full bg-night">
                      <motion.div className={`h-full rounded-full ${a.c}`} initial={{ width: 0 }} whileInView={{ width: `${a.v * 100}%` }} viewport={{ once: true }} transition={{ duration: 1, delay: 0.2 + i * 0.25, ease: [0.22, 1, 0.36, 1] }} />
                    </div>
                  </li>
                ))}
              </ul>
              {ld && (
                <div className="mt-6 rounded-2xl bg-night p-4 text-[13px]">
                  <div className="font-medium text-riskd">Why retraining started</div>
                  <ul className="mt-2 space-y-1 text-haze">{ld.triggers.map((t) => <li key={t}>• {t}</li>)}</ul>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
