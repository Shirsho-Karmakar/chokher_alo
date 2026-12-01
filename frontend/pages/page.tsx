import Hero from "@/components/Hero";
import CategoryRail from "@/components/CategoryRail";
import FeaturedProducts from "@/components/FeaturedProducts";
import PrescriptionBanner from "@/components/PrescriptionBanner";
import SectionHeading from "@/components/SectionHeading";

export default function Home() {
  return <>
    <Hero/>
    <CategoryRail/>
    <section className="section"><div className="container"><SectionHeading title="Frames worth a closer look" description="A clean, image-first product experience with no prescription wall for ordinary eyewear." href="/shop"/><FeaturedProducts/></div></section>
    <section className="section compact"><div className="container"><PrescriptionBanner/></div></section>
  </>;
}
