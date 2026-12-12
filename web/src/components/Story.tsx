import { motion } from "motion/react";
import { EASE } from "./fx";

const STEPS = [
  ["A card payment arrives", "The shop's payment system sends the amount, the time and 28 anonymised signals about the card and the purchase."],
  ["The model scores it", "A LightGBM model returns a fraud risk in about 0.2 ms, and the 5 signals that pushed the score up or down."],
  ["Risky ones go to a person", "Above the threshold the payment is held for review. The threshold is set by cost: a review costs €10, a missed fraud costs its amount."],
  ["Fraudsters change tactics", "Over time the data drifts. A model that was right last month quietly starts missing fraud."],
  ["The system heals itself", "Monitoring spots the drift, a pipeline retrains, a gate proves the new model is better, and a canary rolls it out."],
];

export function Story() {
  return (
    <section className="border-y border-line bg-card py-16">
      <div className="mx-auto max-w-[1240px] px-5 sm:px-8">
        <p className="mb-8 text-[15px] font-medium text-ink-2">New to fraud detection? Here is the whole idea in five steps.</p>
        <ol className="grid gap-px overflow-hidden rounded-2xl bg-line sm:grid-cols-2 lg:grid-cols-5">
          {STEPS.map(([t, d], i) => (
            <motion.li key={t} initial={{ opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: "-60px" }} transition={{ duration: 0.6, delay: i * 0.08, ease: EASE }}
              className="relative bg-card p-6">
              <span className={`display-2 mb-5 flex h-9 w-9 items-center justify-center rounded-full text-[15px] ${i === 4 ? "bg-violet text-white" : i === 3 ? "bg-v1/15 text-[#9a5f00]" : "bg-violet-soft text-violet"}`}>{i + 1}</span>
              <h3 className="text-[16.5px] font-semibold">{t}</h3>
              <p className="mt-2 text-[14.5px] leading-relaxed text-ink-2">{d}</p>
            </motion.li>
          ))}
        </ol>
      </div>
    </section>
  );
}
