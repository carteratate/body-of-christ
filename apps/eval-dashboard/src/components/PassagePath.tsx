import { DECISION, reasonText, stageName } from "@/lib/plain";
import type { TraceEvent } from "@/lib/types";

// One passage's whole path: what each step of the search did with it.
export function PassagePath({ events }: { events: TraceEvent[] }) {
  return (
    <table data-testid="loss-trace">
      <thead>
        <tr>
          <th>#</th>
          <th>Step</th>
          <th>Decision</th>
          <th className="n">Place in</th>
          <th className="n">Place out</th>
          <th className="n">Score</th>
          <th>Why</th>
        </tr>
      </thead>
      <tbody>
        {events.map((e, i) => (
          <tr key={i} className={["dropped", "merged", "not_selected"].includes(e.decision) ? "removed" : ""}>
            <td>{e.stage_seq}</td>
            <td>
              {stageName(e.stage)}
              {e.path_label ? <span className="muted small"> {e.path_label}</span> : null}
            </td>
            <td>{DECISION[e.decision] ?? e.decision}</td>
            <td className="n">{e.input_rank ?? "—"}</td>
            <td className="n">{e.output_rank ?? "—"}</td>
            <td className="n">{e.raw_score ?? "—"}</td>
            <td className="small">{reasonText(e.reason) ?? ""}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
