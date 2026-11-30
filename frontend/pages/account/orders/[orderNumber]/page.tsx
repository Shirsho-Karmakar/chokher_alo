import { useParams } from "react-router-dom";
import RetailOrderClient from "@/components/RetailOrderClient";
export default function OrderPage() {
  const { orderNumber = "" } = useParams();
  return <><div className="container page-hero compact-page-hero"><div className="eyebrow">Account / order</div><h1 className="display-title">Order details.</h1></div><section className="section compact"><div className="container"><RetailOrderClient key={orderNumber} orderNumber={orderNumber}/></div></section></>;
}
