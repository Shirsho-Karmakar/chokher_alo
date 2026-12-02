import type { Prescription } from "@/lib/api-types";

export default function PrescriptionValues({ prescription }: { prescription: Pick<Prescription, "eye_values"> }) {
  if (!prescription.eye_values.length) return null;
  return <div className="prescription-values"><table>
    <caption>Prescription powers</caption>
    <thead><tr><th scope="col">Eye</th><th scope="col">SPH</th><th scope="col">CYL</th><th scope="col">Axis</th><th scope="col">ADD</th><th scope="col">PD (mm)</th></tr></thead>
    <tbody>{prescription.eye_values.map(eye => <tr key={eye.eye}><th scope="row">{eye.eye_label}</th><td>{eye.sphere ?? "—"}</td><td>{eye.cylinder ?? "—"}</td><td>{eye.axis ?? "—"}</td><td>{eye.add_power ?? "—"}</td><td>{eye.distance_pd_mm ?? "—"}</td></tr>)}</tbody>
  </table></div>;
}
