import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, eur, prob, type Prediction, type Txn } from "../lib/api";
import { SectionHead } from "./Shell";

type Preset = { key: string; label: string; note: string; txn: Txn };
const SIGNALS = [
  ["V14", "Signal V14", "the strongest fraud signal in this data"],
  ["V12", "Signal V12", "low values are typical of fraud"],
  ["V10", "Signal V10", "low values are typical of fraud"],
  ["V4", "Signal V4", "high values are typical of fraud"],
] as const;

/** Log-scale gauge: fraud probabilities span 0.001% to 99%, so a linear arc would sit at zero. */
const LO = -5; // 10^-5 = 0.001%
const pos = (x: number) => Math.min(1, Math.max(0, (Math.log10(Math.max(x, 10 ** LO)) - LO) / -LO));
function Gauge({ p, threshold, review }: { p: number; threshold: number; review: boolean }) {
  const R = 88, C = Math.PI * R;
  const ang = (x: number) => Math.PI * (1 - pos(x));
  const pt = (x: number, r: number) => [100 + r * Math.cos(ang(x)), 104 - r * Math.sin(ang(x))] as const;
  const [a1, b1] = pt(threshold, R - 13), [a2, b2] = pt(threshold, R + 13);
  return (
    <svg viewBox="0 0 200 112" className="w-full" role="img" aria-label={`Fraud risk ${prob(p)}, review threshold ${prob(threshold)}`}>
      <path d="M12 104a88 88 0 0 1 176 0" fill="none" stroke="var(--color-line)" strokeWidth="14" strokeLinecap="round" />
      <motion.path d="M12 104a88 88 0 0 1 176 0" fill="none" stroke={review ? "var(--color-risk)" : "var(--color-ok)"} strokeWidth="14" strokeLinecap="round"
        strokeDasharray={C} initial={false} animate={{ strokeDashoffset: C * (1 - Math.max(0.01, pos(p))) }} transition={{ type: "spring", stiffness: 90, damping: 18 }} />
      <line x1={a1} y1={b1} x2={a2} y2={b2} stroke="var(--color-ink)" strokeWidth="2.5" strokeLinecap="round" />
      {[[1e-4, "0.01%"], [1e-2, "1%"]].map(([v, l]) => {
        const [x, y] = pt(v as number, R - 27);
        return <text key={l as string} x={x} y={y + 3} textAnchor="middle" fontSize="8.5" fill="var(--color-muted)">{l}</text>;
      })}
    </svg>
  );
}

export function TryIt({ ready }: { ready: boolean }) {
  const [presets, setPresets] = useState<Preset[]>([]);
  const [active, setActive] = useState(0);
  const [txn, setTxn] = useState<Txn | null>(null);
  const [res, setRes] = useState<Prediction | null>(null);
  const [tab, setTab] = useState<"why" | "api">("why");
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (!ready) return;
    (async () => {
      const [n, s] = await Promise.all([api.stream("normal", 0, 500), api.stream("shifted", 0, 500)]);
      const legit = n.transactions.find((t) => !t.Class && t.Amount > 20 && t.Amount < 90)!;
      const fraud = n.transactions.find((t) => t.Class && t.V14 < -6)!;
      const ring = s.transactions.find((t) => t.Class && t.V21 > 1.5)!;
      const ps = [
        { key: "legit", label: "Everyday purchase", note: "A normal payment from the held-out data.", txn: legit },
        { key: "fraud", label: "Known fraud", note: "A real fraud the model has never seen.", txn: fraud },
        { key: "ring", label: "New fraud ring", note: "Fraud after the shift. Compare the two models below.", txn: ring },
      ].filter((p) => p.txn) as Preset[];
      setPresets(ps);
      setTxn({ ...ps[0].txn });
    })().catch(() => undefined);
  }, [ready]);

  useEffect(() => {
    if (!txn) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => { api.predict(txn, true).then(setRes).catch(() => undefined); }, 120);
  }, [txn]);

  const set = (k: string, v: number) => setTxn((t) => (t ? ({ ...t, [k]: v } as Txn) : t));
  const hour = txn ? Math.floor((txn.Time % 86400) / 3600) : 0;
  const review = res?.decision === "review";
  const maxC = useMemo(() => Math.max(0.5, ...(res?.reasons ?? []).map((r) => Math.abs(r.contribution))), [res]);

  const body = txn ? JSON.stringify({ Time: txn.Time, Amount: txn.Amount, V1: +txn.V1.toFixed(3), V2: +txn.V2.toFixed(3), "…": "V3 … V28" }) : "";

  return (
    <section id="try" className="scroll-mt-20 py-28">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead kicker="Try it" title="Score a transaction yourself.">
          Pick a real transaction, then change the amount, the time or the strongest signals and watch the model react.
          The two models in the registry answer side by side: the one in production and the one it replaced.
        </SectionHead>

        <div className="mt-12 grid gap-6 lg:grid-cols-[0.95fr_1.05fr]">
          <div className="rounded-3xl border border-line bg-card p-6 sm:p-7">
            <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Example transaction">
              {presets.map((p, i) => (
                <button key={p.key} role="radio" aria-checked={active === i} onClick={() => { setActive(i); setTxn({ ...p.txn }); }}
                  className={`rounded-2xl border px-3 py-3 text-left transition-all ${active === i ? "border-violet bg-violet-soft shadow-[inset_0_0_0_1px_var(--color-violet)]" : "border-line hover:border-ink/25"}`}>
                  <span className="block text-[14px] font-semibold">{p.label}</span>
                  <span className="mt-1 block text-[12px] leading-snug text-muted">{p.note}</span>
                </button>
              ))}
              {!presets.length && <p className="col-span-3 py-6 text-center text-[14px] text-muted">{ready ? "Loading examples…" : "Waiting for the API to wake up…"}</p>}
            </div>
            {txn && (
              <div className="mt-7 space-y-6">
                <label className="block">
                  <span className="flex justify-between text-[14px]"><span className="font-medium">Amount</span><span className="tabular text-ink-2">{eur(txn.Amount)}</span></span>
                  <input type="range" className="slider mt-3 w-full" min={0} max={100} step={0.5} value={Math.log10(txn.Amount + 1) / Math.log10(5001) * 100}
                    style={{ "--p": `${Math.log10(txn.Amount + 1) / Math.log10(5001) * 100}%` } as React.CSSProperties}
                    onChange={(e) => set("Amount", Math.round((10 ** ((+e.target.value / 100) * Math.log10(5001)) - 1) * 100) / 100)} />
                </label>
                <label className="block">
                  <span className="flex justify-between text-[14px]"><span className="font-medium">Time of day</span><span className="tabular text-ink-2">{String(hour).padStart(2, "0")}:00</span></span>
                  <input type="range" className="slider mt-3 w-full" min={0} max={23} value={hour} style={{ "--p": `${(hour / 23) * 100}%` } as React.CSSProperties}
                    onChange={(e) => set("Time", Math.floor(txn.Time / 86400) * 86400 + +e.target.value * 3600 + (txn.Time % 3600))} />
                </label>
                {SIGNALS.map(([k, label, hint]) => {
                  const v = (txn as unknown as Record<string, number>)[k];
                  const p = ((v + 20) / 30) * 100;
                  return (
                    <label key={k} className="block">
                      <span className="flex justify-between text-[14px]"><span><span className="font-medium">{label}</span><span className="ml-2 text-[12.5px] text-muted">{hint}</span></span><span className="tabular text-ink-2">{v.toFixed(2)}</span></span>
                      <input type="range" className="slider mt-3 w-full" min={-20} max={10} step={0.05} value={v} style={{ "--p": `${p}%` } as React.CSSProperties} onChange={(e) => set(k, +e.target.value)} />
                    </label>
                  );
                })}
                <p className="text-[12.5px] leading-relaxed text-muted">The dataset hides card details behind 28 anonymised PCA signals (V1–V28) to protect cardholders. The other 24 stay as they were in the real transaction.</p>
              </div>
            )}
          </div>

          <div className="flex flex-col gap-6">
            <div className="relative overflow-hidden rounded-3xl border border-line bg-card p-6 sm:p-7">
              <div aria-hidden className={`absolute -right-20 -top-20 h-60 w-60 rounded-full blur-3xl transition-colors duration-700 ${review ? "bg-risk/20" : "bg-ok/15"}`} />
              <div className="relative flex flex-wrap items-center gap-6">
                <div className="relative mb-6 w-[250px]">
                  <Gauge p={res?.fraud_probability ?? 0} threshold={res?.threshold ?? 0.01} review={review} />
                  <div className="absolute inset-x-0 bottom-0 translate-y-6 text-center">
                    <div className="display tabular text-[40px]">{res ? prob(res.fraud_probability) : "–"}</div>
                    <div className="text-[12.5px] text-muted">fraud risk <span className="text-[11px]">(log scale)</span></div>
                  </div>
                </div>
                <div className="min-w-[200px] flex-1">
                  <AnimatePresence mode="wait">
                    <motion.div key={res?.decision ?? "none"} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.25 }}
                      className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-[15px] font-semibold ${review ? "bg-risk text-white" : "bg-ok-soft text-ok"}`}>
                      {review ? "Hold for review" : "Approve"}
                    </motion.div>
                  </AnimatePresence>
                  {res && (
                    <dl className="mt-4 space-y-1.5 text-[13.5px] text-ink-2">
                      <div className="flex justify-between gap-4"><dt>Decided by</dt><dd className="font-medium text-ink">model v{res.model_version} (production)</dd></div>
                      <div className="flex justify-between gap-4"><dt>Review threshold</dt><dd className="tabular">{(res.threshold * 100).toFixed(3)}% <span className="text-muted">(the black mark)</span></dd></div>
                      <div className="flex justify-between gap-4"><dt>Model time</dt><dd className="tabular">{res.latency_ms.toFixed(3)} ms</dd></div>
                    </dl>
                  )}
                </div>
              </div>
              {res?.shadow && (
                <div className={`relative mt-5 flex items-center justify-between gap-3 rounded-2xl px-4 py-3 text-[13.5px] ${res.shadow.agrees ? "bg-paper text-ink-2" : "bg-v1/10 text-[#7a4b00]"}`}>
                  <span>Previous model v{res.shadow.model_version}, scoring the same payment in shadow mode:</span>
                  <span className="shrink-0 font-semibold">{prob(res.shadow.fraud_probability)} · {res.shadow.decision === "review" ? "Review" : "Approve"}{!res.shadow.agrees && " (disagrees)"}</span>
                </div>
              )}
            </div>

            <div className="rounded-3xl border border-line bg-card">
              <div className="flex gap-1 border-b border-line p-2" role="tablist">
                {(["why", "api"] as const).map((t) => (
                  <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)} className={`relative rounded-xl px-4 py-2 text-[14px] font-medium ${tab === t ? "text-ink" : "text-muted hover:text-ink"}`}>
                    {tab === t && <motion.span layoutId="trytab" className="absolute inset-0 rounded-xl bg-paper" />}
                    <span className="relative">{t === "why" ? "Why this score" : "The API call"}</span>
                  </button>
                ))}
              </div>
              <div className="p-6">
                {tab === "why" ? (
                  <div>
                    <p className="mb-4 text-[13.5px] text-muted">Each bar shows how much a signal pushed this score <span className="font-medium text-risk">towards fraud</span> or <span className="font-medium text-ok">towards legitimate</span> (SHAP values from LightGBM).</p>
                    <ul className="space-y-2.5">
                      {(res?.reasons ?? []).map((r) => {
                        const w = (Math.abs(r.contribution) / maxC) * 50;
                        const up = r.contribution > 0;
                        return (
                          <li key={r.feature} className="grid grid-cols-[6.5rem_1fr_4rem] items-center gap-3 text-[13.5px]">
                            <span className="truncate font-medium">{r.feature}</span>
                            <span className="relative h-6 rounded-md bg-paper">
                              <span className="absolute inset-y-0 left-1/2 w-px bg-line" />
                              <motion.span className={`absolute inset-y-1 rounded ${up ? "left-1/2 bg-risk" : "right-1/2 bg-ok"}`} initial={false} animate={{ width: `${w}%` }} transition={{ type: "spring", stiffness: 160, damping: 22 }} />
                            </span>
                            <span className={`tabular text-right ${up ? "text-risk" : "text-ok"}`}>{up ? "+" : ""}{r.contribution.toFixed(2)}</span>
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                ) : (
                  <pre className="code scroll-thin overflow-x-auto rounded-xl bg-night p-4 text-frost">
{`curl -X POST $HOST/v1/predict?explain=true \\
  -H 'content-type: application/json' \\
  -d '${body}'

`}<span className="text-haze">{"# response"}</span>{"\n"}{res ? JSON.stringify({ ...res, reasons: res.reasons.slice(0, 2).concat([{ feature: "…", contribution: 0, value: 0 }]) }, null, 2) : ""}
                  </pre>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
