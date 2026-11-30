import { useParams } from "react-router-dom";
import WholesaleNav from "@/components/WholesaleNav";
import WholesaleOrderClient from "@/components/WholesaleOrderClient";
export default function Page(){const{orderNumber=""}=useParams();return <><WholesaleNav/><div className="container page-hero compact-page-hero"><div className="eyebrow">Trade / order</div><h1 className="display-title">Order details.</h1></div><section className="section compact"><div className="container"><WholesaleOrderClient key={orderNumber} orderNumber={orderNumber}/></div></section></>}
