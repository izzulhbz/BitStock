import type { ReactNode } from "react";

export function SpecTable({ rows, caption }: { rows: [string, ReactNode][]; caption?: string }) {
  return (
    <table className="spec-table">
      {caption ? <caption className="visually-hidden">{caption}</caption> : null}
      <tbody>
        {rows.map(([label, value], index) => (
          <tr key={`${index}-${label}`}>
            <th scope="row">{label}</th>
            <td>{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
