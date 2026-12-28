import { useId } from "react";
import { cn } from "@/lib/utils";

interface GraphicProps {
  className?: string;
}

/**
 * Decorative grainy Electric Blue (#4da2ff) tubular ribbon.
 * Uses flat solid layered fills + SVG noise filter (zero gradients, zero shadows).
 */
export function SlushRibbon({
  className,
  variant = "hero",
}: GraphicProps & { variant?: "hero" | "band" }) {
  const uid = useId().replace(/:/g, "");
  const filterId = `slush-grain-${uid}`;

  if (variant === "band") {
    return (
      <svg
        viewBox="0 0 1200 180"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className={cn("pointer-events-none select-none", className)}
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <filter id={filterId} x="0%" y="0%" width="100%" height="100%">
            <feTurbulence
              type="fractalNoise"
              baseFrequency="0.72"
              numOctaves="2"
              seed="7"
              result="noise"
            />
            <feColorMatrix
              type="matrix"
              values="0 0 0 0 0   0 0 0 0 0   0 0 0 0 0  0 0 0 0.14 0"
              in="noise"
              result="monoNoise"
            />
            <feComposite in="monoNoise" in2="SourceGraphic" operator="in" result="clipped" />
            <feBlend in="SourceGraphic" in2="clipped" mode="multiply" />
          </filter>
        </defs>
        <path
          d="M-60 112 C 180 20, 420 175, 680 78 C 900 -4, 1080 148, 1270 52"
          stroke="#000000"
          strokeWidth="66"
          strokeLinecap="round"
        />
        <path
          d="M-60 112 C 180 20, 420 175, 680 78 C 900 -4, 1080 148, 1270 52"
          stroke="#4da2ff"
          strokeWidth="64"
          strokeLinecap="round"
          filter={`url(#${filterId})`}
        />
        <path
          d="M-60 98 C 180 6, 420 161, 680 64 C 900 -18, 1080 134, 1270 38"
          stroke="#dceeff"
          strokeWidth="8"
          strokeLinecap="round"
          opacity="0.72"
        />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 1440 420"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("pointer-events-none select-none", className)}
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <filter id={filterId} x="-5%" y="-5%" width="110%" height="110%">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.65"
            numOctaves="2"
            seed="11"
            result="noise"
          />
          <feColorMatrix
            type="matrix"
            values="0 0 0 0 0   0 0 0 0 0   0 0 0 0 0  0 0 0 0.16 0"
            in="noise"
            result="tintedNoise"
          />
          <feComposite in="tintedNoise" in2="SourceGraphic" operator="in" result="maskedNoise" />
          <feBlend in="SourceGraphic" in2="maskedNoise" mode="multiply" />
        </filter>
      </defs>

      {/* Flat Carbon underside offset for crisp tubular depth (no blur/shadow) */}
      <path
        d="M-90 296 C 140 82, 340 364, 588 188 C 824 22, 972 346, 1210 156 C 1330 62, 1435 128, 1540 84"
        stroke="#000000"
        strokeWidth="128"
        strokeLinecap="round"
        strokeLinejoin="round"
        transform="translate(0 16)"
      />

      {/* Crisp 1px outer black stroke shell */}
      <path
        d="M-90 296 C 140 82, 340 364, 588 188 C 824 22, 972 346, 1210 156 C 1330 62, 1435 128, 1540 84"
        stroke="#000000"
        strokeWidth="128"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Primary flat grainy Electric Blue (#4da2ff) tube body */}
      <path
        d="M-90 296 C 140 82, 340 364, 588 188 C 824 22, 972 346, 1210 156 C 1330 62, 1435 128, 1540 84"
        stroke="#4da2ff"
        strokeWidth="124"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter={`url(#${filterId})`}
      />

      {/* Flat tubular underside crease */}
      <path
        d="M-90 326 C 140 112, 340 394, 588 218 C 824 52, 972 376, 1210 186 C 1330 92, 1435 158, 1540 114"
        stroke="#000000"
        strokeWidth="2"
        strokeLinecap="round"
        opacity="0.35"
      />

      {/* Flat Sky Wash highlight strip along the top edge of the tube */}
      <path
        d="M-90 258 C 140 44, 340 326, 588 150 C 824 -16, 972 308, 1210 118 C 1330 24, 1435 90, 1540 46"
        stroke="#dceeff"
        strokeWidth="16"
        strokeLinecap="round"
        opacity="0.82"
      />
      <path
        d="M-90 246 C 140 32, 340 314, 588 138 C 824 -28, 972 296, 1210 106 C 1330 12, 1435 78, 1540 34"
        stroke="#ffffff"
        strokeWidth="4"
        strokeLinecap="round"
        opacity="0.7"
      />
    </svg>
  );
}

/** Flat 1px black-outlined Rocket Sticker (#fb4903 Ember) */
export function RocketSticker({ className }: GraphicProps) {
  return (
    <svg
      viewBox="0 0 88 88"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("select-none", className)}
    >
      {/* Flame */}
      <path
        d="M27 61 L16 74 L30 69 L26 80 L40 67 Z"
        fill="#ffd731"
        stroke="#000000"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      {/* Left & Right Fins */}
      <path
        d="M31 44 L16 49 L25 59 L35 55 Z"
        fill="#ffffff"
        stroke="#000000"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      <path
        d="M46 59 L42 74 L32 65 L36 55 Z"
        fill="#ffffff"
        stroke="#000000"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      {/* Body */}
      <path
        d="M69 18 C 56 16, 40 24, 30 39 L26 53 L36 63 L50 59 C 65 49, 73 33, 69 18 Z"
        fill="#fb4903"
        stroke="#000000"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      {/* Nose stripe */}
      <path
        d="M57 20 C 62 19, 66 19, 69 18 C 68 22, 68 26, 66 30 L57 20 Z"
        fill="#000000"
      />
      {/* Porthole */}
      <circle
        cx="50"
        cy="39"
        r="8.5"
        fill="#dceeff"
        stroke="#000000"
        strokeWidth="1.25"
      />
      <circle cx="48" cy="37" r="2.2" fill="#ffffff" />
      {/* Base nozzle */}
      <path
        d="M27 54 L35 62 L32 66 L23 57 Z"
        fill="#000000"
      />
    </svg>
  );
}

/** Flat 1px black-outlined Coin Sticker (#ffd731 Sunburst) */
export function CoinSticker({ className }: GraphicProps) {
  return (
    <svg
      viewBox="0 0 88 88"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("select-none", className)}
    >
      {/* Offset rim for flat coin thickness */}
      <circle
        cx="46"
        cy="47"
        r="34"
        fill="#000000"
      />
      {/* Coin face */}
      <circle
        cx="42"
        cy="42"
        r="34"
        fill="#ffd731"
        stroke="#000000"
        strokeWidth="1.25"
      />
      {/* Inner ring */}
      <circle
        cx="42"
        cy="42"
        r="25"
        fill="#ffffff"
        fillOpacity="0.28"
        stroke="#000000"
        strokeWidth="1.1"
        strokeDasharray="4 3"
      />
      {/* Crisp center 4-point spark */}
      <path
        d="M42 23 L46.5 37.5 L61 42 L46.5 46.5 L42 61 L37.5 46.5 L23 42 L37.5 37.5 Z"
        fill="#000000"
      />
      <circle cx="42" cy="42" r="3.5" fill="#ffd731" />
    </svg>
  );
}

/** Flat 1px black-outlined Check Sticker (#55db9c Mint Pop) */
export function CheckSticker({ className }: GraphicProps) {
  return (
    <svg
      viewBox="0 0 88 88"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("select-none", className)}
    >
      {/* Scalloped stamp silhouette */}
      <path
        d="M44 7 L51.5 14 L62 12 L65.5 22 L75.5 25 L73.5 35.5 L81 43.5 L73.5 51.5 L75.5 62 L65.5 65 L62 75 L51.5 73 L44 80 L36.5 73 L26 75 L22.5 65 L12.5 62 L14.5 51.5 L7 43.5 L14.5 35.5 L12.5 25 L22.5 22 L26 12 L36.5 14 Z"
        fill="#55db9c"
        stroke="#000000"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      <circle
        cx="44"
        cy="43.5"
        r="24"
        fill="#ffffff"
        stroke="#000000"
        strokeWidth="1.25"
      />
      <path
        d="M32.5 44 L40.5 52 L56.5 35.5"
        stroke="#000000"
        strokeWidth="5.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Flat 1px black-outlined MCP Wallet / Node Sticker (#5c4ade Voltage Violet) */
export function McpWalletSticker({ className }: GraphicProps) {
  return (
    <svg
      viewBox="0 0 88 88"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("select-none", className)}
    >
      {/* Back card peeking out */}
      <rect
        x="22"
        y="14"
        width="44"
        height="26"
        rx="7"
        transform="rotate(-8 22 14)"
        fill="#e9ccff"
        stroke="#000000"
        strokeWidth="1.25"
      />
      {/* Wallet body */}
      <rect
        x="11"
        y="25"
        width="66"
        height="48"
        rx="12"
        fill="#5c4ade"
        stroke="#000000"
        strokeWidth="1.25"
      />
      {/* Connector nodes inside */}
      <path
        d="M27 50 H44 M35 42 V58"
        stroke="#ffffff"
        strokeWidth="3.5"
        strokeLinecap="round"
      />
      {/* Clasp tab */}
      <rect
        x="52"
        y="40"
        width="25"
        height="18"
        rx="9"
        fill="#ffffff"
        stroke="#000000"
        strokeWidth="1.25"
      />
      {/* Live status dot */}
      <circle
        cx="61"
        cy="49"
        r="5"
        fill="#55db9c"
        stroke="#000000"
        strokeWidth="1.25"
      />
    </svg>
  );
}

/** Crisp flat geometric QR-inspired matrix for the Voltage Violet Upload Files card */
export function QrUploadPattern({ className }: GraphicProps) {
  const dots: Array<[number, number]> = [
    [4, 0], [5, 0], [7, 0],
    [4, 1], [6, 1],
    [5, 2], [6, 2], [7, 2],
    [4, 3], [7, 3],
    [0, 4], [2, 4], [3, 4], [5, 4], [7, 4], [8, 4], [10, 4],
    [1, 5], [4, 5], [6, 5], [9, 5], [10, 5],
    [0, 6], [2, 6], [4, 6], [5, 6], [7, 6], [8, 6], [10, 6],
    [4, 7], [6, 7], [8, 7], [9, 7],
    [5, 8], [7, 8], [10, 8],
    [4, 9], [6, 9], [7, 9], [9, 9],
    [4, 10], [5, 10], [8, 10], [10, 10],
  ];

  return (
    <svg
      viewBox="0 0 110 110"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={cn("select-none", className)}
    >
      {/* Top-left finder */}
      <rect x="0" y="0" width="30" height="30" rx="6" fill="#000000" />
      <rect x="6" y="6" width="18" height="18" rx="3" fill="#ffffff" />
      <rect x="10" y="10" width="10" height="10" rx="2" fill="#5c4ade" />

      {/* Top-right finder */}
      <rect x="80" y="0" width="30" height="30" rx="6" fill="#000000" />
      <rect x="86" y="6" width="18" height="18" rx="3" fill="#ffffff" />
      <rect x="90" y="10" width="10" height="10" rx="2" fill="#000000" />

      {/* Bottom-left finder */}
      <rect x="0" y="80" width="30" height="30" rx="6" fill="#000000" />
      <rect x="6" y="86" width="18" height="18" rx="3" fill="#ffffff" />
      <rect x="10" y="90" width="10" height="10" rx="2" fill="#000000" />

      {/* Matrix cells */}
      {dots.map(([x, y]) => (
        <rect
          key={`${x}-${y}`}
          x={x * 10 + 1}
          y={y * 10 + 1}
          width="8"
          height="8"
          rx="2"
          fill="#000000"
        />
      ))}
    </svg>
  );
}
