import { Link } from "react-router-dom";
import { ArrowIcon, UploadIcon } from "./Icons";

export default function Hero() {
  return (
    <section className="hero">
      <div className="hero-inner">
        <div className="hero-copy">
          <div className="eyebrow">Optical shopping, simplified</div>
          <h1>See clearly.<br/>Choose simply.</h1>
          <p>Premium everyday eyewear, prescription-ready frames and compatible lenses in a low-click shopping experience designed for West Bengal.</p>
          <div className="hero-actions">
            <Link className="btn primary" to="/shop?offer_type=frame_only">Shop frames <ArrowIcon size={16}/></Link>
            <Link className="btn ghost" to="/prescription"><UploadIcon size={16}/> Upload prescription</Link>
          </div>
        </div>
        <div className="hero-visual" aria-label="Featured eyewear">
          <div className="hero-card back"><img src="/products/hero/frame-03-cutout.png" alt="Mauve optical frame" width="1536" height="1024"/></div>
          <div className="hero-card main"><img src="/products/hero/frame-13-cutout.png" alt="Classic black optical frame" width="1672" height="941"/></div>
          <div className="hero-card mini"><img src="/products/hero/frame-14-cutout.png" alt="Blue optical frame" width="1536" height="1024"/></div>
          <div className="hero-note">Frames + powered lenses</div>
        </div>
      </div>
    </section>
  );
}
