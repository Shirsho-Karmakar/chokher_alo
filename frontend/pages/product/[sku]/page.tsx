import { useParams, useSearchParams } from "react-router-dom";
import ProductClient from "@/components/ProductClient";

export default function ProductPage() {
  const { sku = "" } = useParams();
  const [search] = useSearchParams();
  const query = { prescription_id: search.get("prescription_id"), lens_id: search.get("lens_id") };
  const prescriptionId = query.prescription_id ? Number(query.prescription_id) : undefined;
  const lensId = query.lens_id ? Number(query.lens_id) : undefined;
  return <ProductClient key={sku + search.toString()} sku={sku} initialPrescriptionId={Number.isFinite(prescriptionId) ? prescriptionId : undefined} initialLensId={Number.isFinite(lensId) ? lensId : undefined}/>;
}
