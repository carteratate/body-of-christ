import Link from "next/link";
import { cohortArms } from "@/lib/format";
import { Suspense } from "react";
import { Indicators } from "./Indicators";
import { ProfileBar } from "./ProfileBar";
import { RunNav, type Tab } from "./RunNav";
import type { ViewHead } from "@/lib/types";

// What every view starts with: where you are, what in the run is synthetic, the six tabs and
// the scoring profile.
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
  return (
    <>
      <p className="small">
        <Link href="/">Runs</Link> / <span style={{ overflowWrap: "anywhere" }}>{head.run.run_id}</span>
      </p>
      <h1>{active}</h1>
      <Indicators ind={head.indicators} />
      <RunNav runId={head.run.run_id} active={active} query={query} />
      <Suspense>
        <ProfileBar exploratory={head.exploratory} arms={cohortArms(head).map((a) => a.arm_id)} baseline={head.baseline} />
      </Suspense>
      <p className="small muted">
        Profile {head.profile.name} · baseline {head.baseline ?? "—"} · {head.paired_cases.length} paired open
        question(s): every arm is compared only on those.
      </p>
      {children}
    </>
  );
}
