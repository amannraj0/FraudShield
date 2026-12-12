import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { api, clock, eur, prob, type Prediction, type Txn } from "../lib/api";

type Row = { txn: Txn; p: Prediction };
const VISIBLE = 7;

/** Replays real held-out transactions through the live API, one every ~0.45 s. */
export function LiveStream({ ready }: { ready: boolean }) {
  const [segment, setSegment] = useState<"normal" | "shifted">("normal");
  const [rows, setRows] = useState<Row[]>([]);
  const [c, setC] = useState({ scored: 0, flagged: 0, frauds: 0, caught: 0, falseAlarms: 0, shadowMiss: 0 });
  const [lat, setLat] = useState<number[]>([]);
  const [visible, setVisible] = useState(true);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.1 });
    if (box.current) io.observe(box.current);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    setRows([]);
    setC({ scored: 0, flagged: 0, frauds: 0, caught: 0, falseAlarms: 0, shadowMiss: 0 });
    setLat([]);
  }, [segment]);

  useEffect(() => {
    if (!ready || !visible) return;
    let dead = false;
    let queue: Txn[] = [];
    let offset = Math.floor(Math.random() * 400);
    const tick = async () => {
      if (dead) return;
      try {
        if (!queue.length) {
          const s = await api.stream(segment, offset, 60);
          offset = (s.offset + 60) % Math.max(1, s.total);
          queue = s.transactions;
        }
        const txn = queue.shift()!;
        const p = await api.predict(txn);
        if (dead) return;
        const review = p.decision === "review";
        setRows((r) => [{ txn, p }, ...r].slice(0, VISIBLE));
        setLat((l) => [...l.slice(-199), p.latency_ms]);
        setC((x) => ({
          scored: x.scored + 1, flagged: x.flagged + (review ? 1 : 0), frauds: x.frauds + txn.Class,
          caught: x.caught + (txn.Class && review ? 1 : 0), falseAlarms: x.falseAlarms + (!txn.Class && review ? 1 : 0),
          shadowMiss: x.shadowMiss + (txn.Class && review && p.shadow?.decision === "approve" ? 1 : 0),
        }));
      } catch { /* keep going; the server may be waking up */ }
      if (!dead) setTimeout(tick, 450);
    };
    tick();
    return () => { dead = true; };
  }, [ready, visible, segment]);

  const p99 = lat.length ? [...lat].sort((a, b) => a - b)[Math.min(lat.length - 1, Math.floor(lat.length * 0.99))] : null;

  return (
    <div ref={box} className="halo-border relative rounded-[22px] bg-night text-frost shadow-[0_30px_80px_-30px_rgb(14_26_51/0.55)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-night-line px-5 py-3.5">
        <div className="flex items-center gap-2.5 text-[13px]">
          <span className={`live-dot h-2 w-2 rounded-full ${ready ? "bg-okd" : "bg-haze"}`} />
          <span className="font-medium">{ready ? "Live: scoring held-out transactions" : "Waking up the free server…"}</span>
        </div>
        <div role="tablist" aria-label="Traffic" className="flex rounded-full bg-night-2 p-0.5 text-[12px]">
          {(["normal", "shifted"] as const).map((s) => (
            <button key={s} role="tab" aria-selected={segment === s} onClick={() => setSegment(s)}
              className={`relative whitespace-nowrap rounded-full px-3 py-1 transition-colors ${segment === s ? "text-night" : "text-haze hover:text-frost"}`}>
              {segment === s && <motion.span layoutId="seg" className="absolute inset-0 rounded-full bg-frost" transition={{ type: "spring", stiffness: 400, damping: 32 }} />}
              <span className="relative">{s === "normal" ? "Normal traffic" : "After the shift"}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-[3.2rem_1fr_6.2rem_5.4rem] gap-x-3 px-5 pt-3 text-[11px] text-haze">
        <span>Time</span><span>Transaction</span><span className="text-right">Fraud risk</span><span className="text-right">Decision</span>
      </div>
      <div className="relative h-[372px] overflow-hidden px-3 pb-2">
        {!rows.length && (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-[13px] text-haze">
            <svg className="h-6 w-6 animate-spin text-v2d" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".25" strokeWidth="3" /><path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /></svg>
            {ready ? "Starting the stream" : "Render's free tier sleeps when idle. The first request takes up to a minute."}
          </div>
        )}
        <AnimatePresence initial={false}>
          {rows.map(({ txn, p }) => {
            const review = p.decision === "review";
            const risk = Math.min(1, Math.max(0, (Math.log10(Math.max(p.fraud_probability, 1e-5)) + 5) / 5));
            return (
              <motion.div key={`${segment}-${txn.txn_id}-${p.latency_ms}`} layout initial={{ opacity: 0, y: -24, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }}
                transition={{ type: "spring", stiffness: 380, damping: 34 }}
                className={`mb-1.5 grid grid-cols-[3.2rem_1fr_6.2rem_5.4rem] items-center gap-x-3 rounded-xl px-2 py-2.5 text-[13px] ${review ? "bg-riskd/10 ring-1 ring-riskd/35" : "bg-night-2/70"}`}>
                <span className="tabular text-haze">{clock(txn.Time)}</span>
                <span className="min-w-0">
                  <span className="tabular font-medium">{eur(txn.Amount)}</span>
                  <span className="ml-2 text-[11px] text-haze">#{txn.txn_id}</span>
                  {txn.Class === 1 && <span className="ml-2 inline-block whitespace-nowrap rounded bg-riskd/20 px-1.5 py-0.5 text-[10.5px] text-riskd">fraud</span>}
                  {txn.Class === 1 && review && p.shadow && p.shadow.decision === "approve" && (
                    <span title="The previous model (v1), scoring in shadow mode, would have approved this fraud" className="ml-1.5 inline-block whitespace-nowrap rounded bg-v1d/20 px-1.5 py-0.5 text-[10.5px] text-[#f0b06a]">v1 missed it</span>
                  )}
                </span>
                <span className="flex items-center justify-end gap-2">
                  <span className="h-1.5 w-12 overflow-hidden rounded-full bg-night-3">
                    <motion.span className={`block h-full rounded-full ${review ? "bg-riskd" : "bg-okd"}`} initial={{ width: 0 }} animate={{ width: `${Math.max(4, risk * 100)}%` }} transition={{ duration: 0.6 }} />
                  </span>
                  <span className="tabular w-12 text-right text-[12px]">{prob(p.fraud_probability)}</span>
                </span>
                <span className={`justify-self-end rounded-full px-2.5 py-1 text-[11.5px] font-medium ${review ? "bg-riskd text-white" : "bg-okd/15 text-okd"}`}>
                  {review ? "Review" : "Approve"}
                </span>
              </motion.div>
            );
          })}
        </AnimatePresence>
        <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-night to-transparent" />
      </div>

      <dl className="grid grid-cols-4 border-t border-night-line text-center">
        {[
          ["Scored", String(c.scored)],
          ["Frauds caught", `${c.caught}/${c.frauds}`],
          ["False alarms", String(c.falseAlarms)],
          ["p99 model time", p99 === null ? "–" : `${p99.toFixed(2)} ms`],
        ].map(([k, v]) => (
          <div key={k} className="border-r border-night-line px-2 py-3 last:border-r-0">
            <dd className="tabular text-[17px] font-semibold">{v}</dd>
            <dt className="mt-0.5 text-[11px] text-haze">{k}</dt>
          </div>
        ))}
      </dl>
      <p className="px-5 pb-3.5 pt-1 text-[11.5px] leading-relaxed text-haze">
        {segment === "normal"
          ? "Real transactions the model never trained on. The replay includes every fraud in the sample, so you see a few."
          : `Same model, but the data has shifted: a new fraud ring and new spending patterns.${c.shadowMiss ? ` "v1 missed it" marks frauds the previous model would have let through (${c.shadowMiss} so far).` : ""}`}
      </p>
    </div>
  );
}
