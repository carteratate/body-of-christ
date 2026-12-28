import type { ReactNode } from "react";

/** One row per setup, one numeric column per measure. */
export function ArmTable<A extends { arm_id: string }>({
  arms,
  columns,
  testid,
  className,
  cellClass = "n",
}: {
  arms: A[];
  columns: { key: string | number; label: ReactNode; cell: (arm: A) => ReactNode }[];
  testid?: string;
  className?: string;
  cellClass?: string;
}) {
  return (
    <div className="scroll">
      <table data-testid={testid} className={className}>
        <thead>
          <tr>
            <th>Setup</th>
            {columns.map((c) => (
              <th className="n" key={c.key}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {arms.map((a) => (
            <tr key={a.arm_id}>
              <td>{a.arm_id}</td>
              {columns.map((c) => (
                <td className={cellClass} key={c.key}>
                  {c.cell(a)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
