import { Link } from "react-router-dom";
import { useSession } from "@/components/SessionProvider";
import Hero from "@/components/Hero";
import CategoryRail from "@/components/CategoryRail";
import FeaturedProducts from "@/components/FeaturedProducts";
import PrescriptionBanner from "@/components/PrescriptionBanner";
import SectionHeading from "@/components/SectionHeading";

export default function Home() {
  const { session, loading } = useSession();
  // Wait for a confirmed signed-out session so customers never see the
  // wholesale promotion flash while their account is being checked.
  const showWholesale = !loading && session?.authenticated === false;
  return <>
    <Hero/>
    <CategoryRail/>
    <section className="section"><div className="container"><SectionHeading title="Frames worth a closer look" description="A clean, image-first product experience with no prescription wall for ordinary eyewear." href="/shop"/><FeaturedProducts/></div></section>
    <section className="section compact"><div className="container"><PrescriptionBanner/></div></section>
    {showWholesale && <section className="section soft"><div className="container" style={{display: "grid", gridTemplateColumns: "1fr auto", gap: 30, alignItems: "center"}}><div><div className="eyebrow">For optical businesses</div><h2 style={{fontFamily: "Georgia, serif", fontWeight: 500, fontSize: "clamp(38px,5vw,68px)", letterSpacing: "-.04em", margin: 0}}>Wholesale gets its own workspace.</h2></div><Link className="btn primary" to="/wholesale/login">Wholesale login</Link></div></section>}
  </>;
}
