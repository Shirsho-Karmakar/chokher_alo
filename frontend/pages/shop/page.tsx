import { Suspense } from "react";
import ShopClient from "@/components/ShopClient";

export default function ShopPage() { return <Suspense fallback={<div className="container section"><div className="skeleton" style={{minHeight: 560}}/></div>}><ShopClient/></Suspense>; }
