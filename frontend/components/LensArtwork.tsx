import { useId } from "react";

/** Original SVG illustrations for the lens selector; no bitmap dependencies. */
export default function LensArtwork({ kind }: { kind: string }) {
  const id = useId();
  const gradient = `${id}-glass`;
  const clip = `${id}-lens`;
  const blue = kind.includes("blue") || kind === "zero";
  const multifocal = kind.includes("progressive") || kind === "multifocal";

  return <svg className="lens-artwork" viewBox="0 0 144 112" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id={gradient} x1="43" y1="22" x2="96" y2="96" gradientUnits="userSpaceOnUse">
        <stop stopColor={blue ? "#e8f2ff" : "#f3fffb"}/><stop offset=".5" stopColor={blue ? "#b9d7fa" : "#bce6d8"}/><stop offset="1" stopColor={blue ? "#7faddc" : "#72b5a4"}/>
      </linearGradient>
      <clipPath id={clip}><circle cx="72" cy="54" r="34"/></clipPath>
    </defs>
    <ellipse cx="73" cy="96" rx="43" ry="5" fill="#163b39" opacity=".08"/>
    {kind === "power" || kind === "frame" ? <g stroke="#163d3c" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="m17 48-8-7m118 7 8-7M59 52c8-5 18-5 26 0"/>
      <path d="M17 45c10-4 29-4 39 0 5 5 4 24-2 29-7 5-27 5-32-2-4-6-7-22-5-27Z" fill={kind === "power" ? `url(#${gradient})` : "#fff"}/>
      <path d="M127 45c-10-4-29-4-39 0-5 5-4 24 2 29 7 5 27 5 32-2 4-6 7-22 5-27Z" fill={kind === "power" ? `url(#${gradient})` : "#fff"}/>
      <path d="m24 49 7-1m66 0 8 1" stroke="white" strokeWidth="3.5"/>
      {kind === "power" ? <><circle cx="107" cy="25" r="12" fill="#fff" stroke="#58a18d" strokeWidth="1.5"/><path d="M102 25h10m-5-5v10" stroke="#36816e" strokeWidth="2"/><circle cx="35" cy="25" r="9" fill="#fff" stroke="#8ab4a8" strokeWidth="1.3"/><path d="M31 25h8" stroke="#36816e" strokeWidth="1.8"/></> : <><path d="m61 27 3 3m19-3-3 3m-8-9v5" stroke="#b7a787" strokeWidth="2"/><path d="M29 57h18m51 0h17" stroke="#d9e5e1" strokeDasharray="2 4" strokeWidth="1.3"/></>}
    </g> : kind === "zero" ? <g strokeLinecap="round" strokeLinejoin="round">
      <rect x="23" y="20" width="96" height="62" rx="7" fill="#fff" stroke="#355b78" strokeWidth="2.4"/>
      <rect x="30" y="27" width="82" height="46" rx="3" fill={`url(#${gradient})`}/>
      <path d="M64 82v9m17-9v9M53 92h39" stroke="#355b78" strokeWidth="2.5"/>
      <path d="m46 39 7-5m-5 13 16-12" stroke="#fff" strokeWidth="3"/>
      <path d="m108 51 17 7v12c0 12-9 20-17 23-8-3-17-11-17-23V58l17-7Z" fill="#d9f5ea" stroke="#438b79" strokeWidth="2"/>
      <path d="m100 71 6 6 11-13" stroke="#438b79" strokeWidth="2.5"/>
      <path d="M16 40h-6m9-11-5-4m5 27-5 4" stroke="#8cb6e3" strokeWidth="2"/>
    </g> : kind === "manual" || kind === "upload" ? <g strokeLinecap="round" strokeLinejoin="round">
      <rect x="40" y="17" width="62" height="77" rx="7" fill="#fff" stroke="#477e74" strokeWidth="2.3"/>
      <path d="M53 35h35m-35 12h24m-24 13h35m-35 12h16" stroke="#b4d6cc" strokeWidth="3"/>
      {kind === "manual" ? <><path d="m86 84-14 4 4-14 31-31 10 10-31 31Z" fill="#c7ebdc" stroke="#477e74" strokeWidth="2"/><path d="m101 49 10 10" stroke="#477e74" strokeWidth="2"/></> : <><circle cx="99" cy="75" r="21" fill="#dceee8" stroke="#477e74" strokeWidth="2"/><path d="M99 85V65m-8 8 8-8 8 8" stroke="#477e74" strokeWidth="2.5"/></>}
    </g> : <g strokeLinecap="round" strokeLinejoin="round">
      <circle cx="72" cy="54" r="37" fill="#fff" stroke={blue ? "#769cc8" : "#74a89a"} strokeWidth="1.5"/>
      <circle cx="72" cy="54" r="34" fill={`url(#${gradient})`}/>
      <g clipPath={`url(#${clip})`}>
        {multifocal ? <><path d="M28 50c20-17 34 24 55 7s26-7 35-9v48H28Z" fill={blue ? "#4f89c0" : "#4c9a87"} opacity=".4"/><path d="M31 68c22-20 34 20 55 4s22-7 30-8" stroke="#fff" strokeWidth="1.5" opacity=".9"/><path d="M32 43c22-18 36 19 55 6s25-4 30-5" stroke="#fff" strokeWidth="1.5" opacity=".9"/>
          {kind === "multifocal" && <><path d="m55 39 8-9 13 13 9-7 9 8" stroke="#588e7e" strokeWidth="1.7"/><path d="M58 75h29m-29 6h21" stroke="#fff" strokeWidth="2"/></>}
        </> : kind === "bifocal_d" ? <path d="M50 60h44v10a22 22 0 0 1-44 0V60Z" fill="#70b6a0" stroke="#fff" strokeWidth="1.8"/> : kind === "bifocal_kt" ? <circle cx="72" cy="72" r="18" fill="#70b6a0" stroke="#fff" strokeWidth="1.8"/> : <path d="M40 73 102 30" stroke="#fff" strokeWidth="22" opacity=".2"/>}
        <path d="m49 43 14-14m-17 24 27-27" stroke="#fff" strokeWidth="3" opacity=".8"/>
      </g>
      {blue ? <><path d="m13 36 19 10m-19 8h18M16 72l17-10" stroke="#7aace0" strokeWidth="2.3"/><path d="m111 33 13-8m-11 18 16-2" stroke="#aac6e8" strokeWidth="2"/><path d="m106 67 13 5v9c0 8-7 15-13 17-6-2-13-9-13-17v-9l13-5Z" fill="#fff" stroke="#547caa" strokeWidth="1.6"/><path d="m100 81 4 4 8-9" stroke="#547caa" strokeWidth="2"/></> : <><path d="M113 26v12m-6-6h12m-91 34v8m-4-4h8" stroke="#75aa9a" strokeWidth="2"/><path d="m15 37 17 8m-16 9h15m-15 17 16-9" stroke="#c3dcd2" strokeWidth="2"/></>}
    </g>}
  </svg>;
}
