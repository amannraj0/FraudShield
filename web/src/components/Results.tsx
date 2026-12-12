import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { api, eur, type Stats, type Summary } from "../lib/api";
import { CountUp } from "./fx";
import { SectionHead } from "./Shell";

type Bench = { requests: number; concurrency: number; throughput_rps: number; p50_ms: number; p95_ms: number; p99_ms: number; model_p99_ms?: number };

function Grouped({ groups, series }: { groups: string[]; series: { name: string; color: string; values: number[] }[] }) {
  const [hover, setHover] = useState<string | null>(null);
  const W = 560, H = 280, pad = { l: 36, r: 8, t: 24, b: 34 };
  const gw = (W - pad.l - pad.r) / groups.length, bw = Math.min(46, (gw - 40) / series.length);
  const y = (v: number) => pad.t + (1 - v) * (H - pad.t - pad.b);
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Model comparison on unseen shifted data">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}><line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="var(--color-line)" strokeDasharray={t ? "2 4" : undefined} />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--color-muted)">{t.toFixed(2)}</text></g>
        ))}
        {groups.map((g, gi) => {
          const x0 = pad.l + gi * gw + (gw - bw * series.length - 2 * (series.length - 1)) / 2;
          return (
            <g key={g}>
              {series.map((s, si) => {
                const v = s.values[gi], x = x0 + si * (bw + 2), id = `${g}-${s.name}`;
                return (
                  <g key={s.name} onMouseEnter={() => setHover(id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                    <rect x={x - 3} y={pad.t} width={bw + 6} height={H - pad.t - pad.b} fill="transparent" />
                    <motion.path fill={s.color} opacity={hover && hover !== id ? 0.45 : 1}
                      initial={{ d: `M${x} ${y(0)}h${bw}v0h${-bw}Z` }} whileInView={{ d: `M${x} ${y(0)}V${y(v) + 4}q0 -4 4 -4h${bw - 8}q4 0 4 4V${y(0)}Z` }}
                      viewport={{ once: true }} transition={{ duration: 0.9, delay: 0.1 + si * 0.12 + gi * 0.2, ease: [0.22, 1, 0.36, 1] }} />
                    <text x={x + bw / 2} y={y(v) - 7} textAnchor="middle" fontSize="12" fontWeight="600" fill="var(--color-ink)">{v.toFixed(2)}</text>
                  </g>
                );
              })}
              <text x={pad.l + gi * gw + gw / 2} y={H - 10} textAnchor="middle" fontSize="13" fill="var(--color-ink-2)">{g}</text>
            </g>
          );
        })}
      </svg>
      <div className="mt-2 flex flex-wrap gap-4 text-[13px] text-ink-2">
        {series.map((s) => <span key={s.name} className="flex items-center gap-2"><span className="h-3 w-3 rounded-[3px]" style={{ background: s.color }} />{s.name}</span>)}
      </div>
    </div>
  );
}

export function Results({ ready, summary }: { ready: boolean; summary: Summary & { benchmark?: Bench } | null }) {
  const [stats, setStats] = useState<Stats | null>(null);
  useEffect(() => {
    if (!ready) return;
    const go = () => api.stats().then(setStats).catch(() => undefined);
    go();
    const t = setInterval(go, 3000);
    return () => clearInterval(t);
  }, [ready]);

  const v2 = summary?.versions.find((v) => v.aliases.includes("production"));
  const gate = summary?.history.find((e) => e.kind === "gate" && e.version === v2?.version);
  const m = v2?.metrics;
  const b = summary?.benchmark;
  return (
    <section id="results" className="scroll-mt-20 border-t border-line bg-card py-28">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <SectionHead kicker="Results" title="The numbers, measured honestly.">
          Every model is scored on payments it never trained on, in the order they happened. After the shift, the comparison uses the newest
          {" "}{gate ? Number(gate.window_rows).toLocaleString("en") : "25,000"} payments, which neither model has seen.
        </SectionHead>

        <div className="mt-12 grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
          <div className="rounded-3xl border border-line p-6 sm:p-7">
            <h3 className="text-[16px] font-semibold">After the shift: old model, new model, simple baseline</h3>
            <p className="mb-6 mt-1 text-[13.5px] text-muted">PR-AUC rewards catching fraud without crying wolf. Recall is the share of frauds caught at the chosen threshold.</p>
            {m && gate && v2 ? (
              <Grouped groups={["PR-AUC", "Recall"]} series={[
                { name: "Logistic-regression baseline", color: "var(--color-base)", values: [v2.baseline.pr_auc, v2.baseline.recall] },
                { name: "v1 (before retraining)", color: "var(--color-v1)", values: [gate.champion_pr_auc as number, gate.champion_recall as number] },
                { name: `v${v2.version} (retrained, in production)`, color: "var(--color-v2)", values: [m.pr_auc ?? 0, m.recall ?? 0] },
              ]} />
            ) : <div className="h-72 animate-pulse rounded-2xl bg-paper" />}
          </div>

          <div className="flex flex-col gap-6">
            <div className="rounded-3xl border border-line p-6">
              <h3 className="text-[16px] font-semibold">Money, on those {gate ? Number(gate.window_rows).toLocaleString("en") : ""} payments</h3>
              {m && (
                <dl className="mt-5 space-y-3 text-[14px]">
                  <div className="flex justify-between"><dt className="text-ink-2">Fraud attempted</dt><dd className="tabular font-semibold">{eur(m.fraud_amount ?? 0)}</dd></div>
                  <div className="flex justify-between"><dt className="text-ink-2">Fraud stopped</dt><dd className="tabular font-semibold text-ok">{eur(m.fraud_amount_caught ?? 0)}</dd></div>
                  <div className="flex justify-between"><dt className="text-ink-2">Cost of reviews ({m.flagged} × €10)</dt><dd className="tabular font-semibold">{eur(m.review_cost ?? 0)}</dd></div>
                  <div className="flex justify-between border-t border-line pt-3"><dt className="font-medium">Net saving</dt><dd className="display-2 tabular text-[24px] text-violet">{eur(m.net_savings ?? 0, 0)}</dd></div>
                </dl>
              )}
            </div>
            <div className="rounded-3xl border border-line p-6">
              <h3 className="text-[16px] font-semibold">Speed</h3>
              <div className="mt-4 grid grid-cols-2 gap-4">
                <div><div className="display-2 tabular text-[30px]">{b ? <CountUp to={b.p99_ms} format={(x) => `${x.toFixed(1)} ms`} /> : "–"}</div><div className="text-[12.5px] text-muted">p99 end to end at {b?.throughput_rps.toLocaleString("en")} req/s</div></div>
                <div><div className="display-2 tabular text-[30px]">{b?.model_p99_ms ? <CountUp to={b.model_p99_ms} format={(x) => `${x.toFixed(2)} ms`} /> : "–"}</div><div className="text-[12.5px] text-muted">p99 inside the model</div></div>
              </div>
              <p className="mt-3 text-[12.5px] text-muted">Target: p99 under 10 ms. CI fails the build if a change breaks it.</p>
            </div>
          </div>
        </div>

        <div className="mt-6 rounded-3xl border border-line bg-paper p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="flex items-center gap-2 text-[16px] font-semibold"><span className="live-dot h-2 w-2 rounded-full bg-ok" />Live from this server</h3>
            <span className="text-[12.5px] text-muted">{stats ? `routing: ${stats.routing.mode}, refreshed every 3 s` : "connecting…"}</span>
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-6 sm:grid-cols-3 lg:grid-cols-6">
            {[
              ["Predictions served", stats ? (stats.decisions.approve + stats.decisions.review).toLocaleString("en") : "–"],
              ["Held for review", stats ? stats.decisions.review.toLocaleString("en") : "–"],
              ["Model p50", stats?.latency_ms.p50 != null ? `${stats.latency_ms.p50} ms` : "–"],
              ["Model p99", stats?.latency_ms.p99 != null ? `${stats.latency_ms.p99} ms` : "–"],
              ["Shadow disagreements", stats ? String(stats.shadow_disagreements) : "–"],
              ["Uptime", stats ? `${Math.floor(stats.uptime_s / 60)} min` : "–"],
            ].map(([k, v]) => (
              <div key={k}><dd className="tabular text-[22px] font-semibold">{v}</dd><dt className="mt-0.5 text-[12.5px] text-muted">{k}</dt></div>
            ))}
          </dl>
        </div>
      </div>
    </section>
  );
}
