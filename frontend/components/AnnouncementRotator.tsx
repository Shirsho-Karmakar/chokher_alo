const retail = [
  "Now serving selected PIN codes across West Bengal",
  "Upload a prescription only when you need powered lenses",
  "Shop eyeglasses, sunglasses and prescription-compatible lenses",
  "Razorpay payments · Cash on Delivery where available",
];
const trade = [
  "Wholesale stock lenses for verified optical businesses",
  "50 same-power lenses per sealed box",
  "Trade pricing and bulk ordering in your wholesale workspace",
];

export default function AnnouncementRotator({ wholesale }: { wholesale: boolean }) {
  const messages = wholesale ? trade : retail;
  return <div className="announcement announcement-ticker" role="region" aria-label="Store announcements">
    <div className="announcement-track" key={wholesale ? "trade" : "retail"}>
      {[0, 1].map(copy => <div className="announcement-group" key={copy} aria-hidden={copy === 1 ? true : undefined}>
        {messages.map(message => <span className="announcement-message" key={message}>{message}</span>)}
      </div>)}
    </div>
  </div>;
}
