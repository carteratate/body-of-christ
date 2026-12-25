import Link from "next/link";
import { cohortArms } from "@/lib/format";
import { Suspense } from "react";
import { Explain } from "./Explain";
import { Indicators } from "./Indicators";
import { ProfileBar } from "./ProfileBar";
import { RunNav, type Tab } from "./RunNav";
import {
  GRADE_HELP,
  POOL_HELP,
  SAME_QUESTIONS_HELP,
  SETUP_HELP,
  SWITCH_HELP,
  TAB_LABEL,
  VIEW_INTRO,
} from "@/lib/plain";
import type { ViewHead } from "@/lib/types";

// The views the score's weights and the comparison setup change; the others hide the controls.
const WEIGHTED = new Set<Tab>(["Overview", "Quality", "Reliability", "Citations"]);

// What every view starts with: where you are, what the view is for, what in the run is not
// real, the six tabs, the scoring controls, and which questions the setups are compared on.
export function ViewShell({
  head,
  active,
  query,
  children,
}: {
  head: ViewHead;
  active: Tab;
  query: string;
  children: React.ReactNode;
}) {
  const intro = VIEW_INTRO[active];
  const n = head.paired_cases.length;
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <span style={{ overflowWrap: "anywhere" }}>{head.run.run_id}</span>
      </p>
      <h1>{TAB_LABEL[active]}</h1>
      <p className="intro" data-testid="view-intro">
        <strong>{intro.question}</strong> {intro.read}
      </p>
      <Explain label="What are setups and grades?" testid="setup-help">
        <p>{SETUP_HELP}</p>
        <ul>
          {SWITCH_HELP.map(([name, help]) => (
            <li key={name}>
              <strong>{name}</strong> {help}
            </li>
          ))}
        </ul>
        <p>{GRADE_HELP}</p>
      </Explain>
      <Indicators ind={head.indicators} />
      <RunNav runId={head.run.run_id} active={active} query={query} selection={head.indicators.final_selection} models={head.indicators.model_comparison} thresholds={head.indicators.threshold_study} />
      {WEIGHTED.has(active) ? (
        <Suspense>
          <ProfileBar
            exploratory={head.exploratory}
            arms={cohortArms(head).map((a) => a.arm_id)}
            baseline={head.baseline}
          />
        </Suspense>
      ) : null}
      {head.no_comparison ? (
        <p className="empty" data-testid="no-comparison">
          {head.no_comparison}
        </p>
      ) : (
        <div className="small muted" data-testid="compared-on">
          Setups are scored on the same {n} question{n === 1 ? "" : "s"}, measured against setup{" "}
          <strong>{head.baseline ?? "—"}</strong>. <Explain label="Why only these?">{SAME_QUESTIONS_HELP}</Explain>
        </div>
      )}
      {WEIGHTED.has(active) && (
        <div className="small muted" data-testid="pool-note">
          {head.pool.note.replace(/'[^']*'/g, (m) => m.replace(/-/g, "\u2011"))}{" "}
          <Explain label="What does this mean?">{POOL_HELP}</Explain>
        </div>
      )}
      {children}
    </>
  );
}
