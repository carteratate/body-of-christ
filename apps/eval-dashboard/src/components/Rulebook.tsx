import { Explain } from "./Explain";

export type RulebookArm = {
  arm_id: string;
  label: string;
  ranking: string;
  source_cap: boolean;
  guarantee: boolean;
  quota: boolean;
};

const RANKED: Record<string, string> = { cohere: "No final AI step", production: "Today's prompt", "holistic-v2": "The new prompt" };

/** Which rules each setup keeps, with those that break the reader's own choice set apart. */
export function Rulebook({ arms }: { arms: RulebookArm[] }) {
  const keeps = arms.filter((a) => a.quota && a.ranking !== "cohere");
  const groups: [string, RulebookArm[]][] = [
    ["Could go live: keeps the number of passages per collection the reader chose", keeps],
    ["For understanding only: could not go live as it is", arms.filter((a) => !keeps.includes(a))],
  ];
  const yes = (on: boolean) => <td className={on ? "" : "muted"}>{on ? "Yes" : "No"}</td>;
  return (
    <>
      <div className="scroll">
        <table className="wrap-head" data-testid="rulebook">
          <thead>
            <tr>
              <th>Setup</th>
              <th>Ranked by</th>
              <th>Reader&apos;s limit per collection</th>
              <th>At most 2 passages per work</th>
              <th>A place for every collection</th>
            </tr>
          </thead>
          {groups
            .filter(([, g]) => g.length > 0)
            .map(([name, g]) => (
              <tbody key={name}>
                <tr>
                  <th colSpan={5} className="small">
                    {name}
                  </th>
                </tr>
                {g.map((a) => (
                  <tr key={a.arm_id}>
                    <td className="arm-meaning">{a.label}</td>
                    <td>{RANKED[a.ranking] ?? a.ranking}</td>
                    {a.quota ? (
                      <td>Yes</td>
                    ) : (
                      <td>
                        <strong>No: ignores the reader&apos;s choice</strong>
                      </td>
                    )}
                    {yes(a.source_cap)}
                    {yes(a.guarantee)}
                  </tr>
                ))}
              </tbody>
            ))}
        </table>
      </div>
      <Explain label="What are these rules?">
        <p>
          <strong>The reader&apos;s limit</strong> is a promise: readers choose 3, 4 or 5 passages per collection, or 10 from a single one. These
          runs used 3. The other two rules are the site&apos;s own editing. <strong>At most 2 per work</strong> stops one book from filling a list
          (a chapter counts as a work in the Bible, the Summa, the Catechism and church law). <strong>A place for every collection</strong> brings
          in the best passage of a collection that would otherwise be missing, if the AI scored it 0.25 or more.
        </p>
      </Explain>
    </>
  );
}
