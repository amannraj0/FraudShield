import { motion, useMotionValueEvent, useScroll } from "motion/react";
import { useState } from "react";

const REPO = "https://github.com/amannraj0/FraudShield";
export { REPO };

export function Logo({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" aria-hidden>
      <path d="M16 2.5 4.5 6.8v8.4c0 7 4.8 12.4 11.5 14.3 6.7-1.9 11.5-7.3 11.5-14.3V6.8Z" fill="#5B3DF5" />
      <path d="M8.5 16.5h4l2-4.5 3 8 2-3.5h4" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const LINKS = [["Try it", "#try"], ["The loop", "#loop"], ["Drift lab", "#drift"], ["Registry", "#registry"], ["Results", "#results"]] as const;

export function Nav({ state, models }: { state: string; models: Record<string, number> }) {
  const { scrollY } = useScroll();
  const [solid, setSolid] = useState(false);
  useMotionValueEvent(scrollY, "change", (y) => setSolid(y > 24));
  return (
    <header className={`fixed inset-x-0 top-0 z-40 transition-all duration-300 ${solid ? "border-b border-line/80 bg-paper/80 backdrop-blur-xl" : "border-b border-transparent"}`}>
      <nav className="mx-auto flex h-16 max-w-[1240px] items-center gap-6 px-5 sm:px-8">
        <a href="#top" className="flex items-center gap-2.5 font-semibold tracking-tight"><Logo /><span className="display-2 text-[19px]">FraudShield</span></a>
        <div className="ml-6 hidden gap-1 text-[14px] text-ink-2 md:flex">
          {LINKS.map(([l, h]) => <a key={h} href={h} className="rounded-full px-3 py-1.5 transition-colors hover:bg-ink/5 hover:text-ink">{l}</a>)}
        </div>
        <div className="ml-auto flex items-center gap-3">
          <span className="hidden items-center gap-2 rounded-full border border-line bg-card px-3 py-1.5 text-[12.5px] text-ink-2 sm:flex">
            <span className={`h-1.5 w-1.5 rounded-full ${state === "ready" ? "live-dot bg-ok" : state === "down" ? "bg-risk" : "bg-v1"}`} />
            {state === "ready" ? `API live · v${models.production} in production` : state === "down" ? "API unreachable" : "Waking API…"}
          </span>
          <a href={REPO} className="flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-[13.5px] font-medium text-white transition-transform hover:-translate-y-0.5">
            <svg viewBox="0 0 16 16" className="h-4 w-4" fill="currentColor" aria-hidden><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38v-1.33c-2.23.48-2.7-1.07-2.7-1.07-.36-.92-.89-1.17-.89-1.17-.73-.5.06-.49.06-.49.8.06 1.23.83 1.23.83.72 1.22 1.87.87 2.33.66.07-.52.28-.87.5-1.07-1.78-.2-3.65-.89-3.65-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82a7.6 7.6 0 0 1 4 0c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48v2.2c0 .21.15.46.55.38A8 8 0 0 0 16 8c0-4.42-3.58-8-8-8Z" /></svg>
            GitHub
          </a>
        </div>
      </nav>
    </header>
  );
}

export function SectionHead({ kicker, title, children, dark = false }: { kicker: string; title: string; children?: React.ReactNode; dark?: boolean }) {
  return (
    <div className="max-w-[720px]">
      <motion.p initial={{ opacity: 0, x: -10 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ duration: 0.5 }}
        className={`mb-3 flex items-center gap-2 text-[14px] font-medium ${dark ? "text-v2d" : "text-violet"}`}>
        <span className={`h-px w-6 ${dark ? "bg-v2d" : "bg-violet"}`} />{kicker}
      </motion.p>
      <h2 className={`display text-[clamp(2.1rem,4.4vw,3.5rem)] ${dark ? "text-frost" : "text-ink"}`}>{title}</h2>
      {children && <div className={`mt-4 text-[17px] leading-relaxed ${dark ? "text-haze" : "text-ink-2"}`}>{children}</div>}
    </div>
  );
}
