import { MotionConfig } from "motion/react";
import { DriftLab } from "./components/DriftLab";
import { ScrollProgress } from "./components/fx";
import { Hero } from "./components/Hero";
import { Loop } from "./components/Loop";
import { Registry } from "./components/Registry";
import { Results } from "./components/Results";
import { Nav } from "./components/Shell";
import { Footer, Stack } from "./components/Stack";
import { Story } from "./components/Story";
import { TryIt } from "./components/TryIt";
import { useServer } from "./lib/useApi";

export function App() {
  const { state, summary, models } = useServer();
  const ready = state === "ready";
  return (
    <MotionConfig reducedMotion="user">
      <div className="grain">
        <ScrollProgress />
        <Nav state={state} models={models} />
        <main>
          <Hero ready={ready} summary={summary} />
          <Story />
          <TryIt ready={ready} />
          <Loop />
          <DriftLab ready={ready} summary={summary} />
          <Registry summary={summary} />
          <Results ready={ready} summary={summary} />
          <Stack />
        </main>
        <Footer />
      </div>
    </MotionConfig>
  );
}
