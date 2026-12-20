const SNOWFLAKES = [
  { left: "6%", size: 4, duration: "9s", delay: "0s" },
  { left: "14%", size: 6, duration: "12s", delay: "2s" },
  { left: "23%", size: 4, duration: "10s", delay: "4s" },
  { left: "34%", size: 5, duration: "11s", delay: "1s" },
  { left: "46%", size: 4, duration: "13s", delay: "3s" },
  { left: "58%", size: 6, duration: "9.5s", delay: "0.5s" },
  { left: "69%", size: 4, duration: "11.5s", delay: "2.5s" },
  { left: "78%", size: 5, duration: "10.5s", delay: "1.5s" },
  { left: "89%", size: 4, duration: "12.5s", delay: "3.5s" },
  { left: "95%", size: 5, duration: "9.8s", delay: "0.8s" },
];

export function WinterBackdropSnow() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-0 h-72 overflow-hidden"
    >
      {SNOWFLAKES.map((flake, idx) => (
        <span
          key={idx}
          className="snowflake"
          style={{
            left: flake.left,
            width: `${flake.size}px`,
            height: `${flake.size}px`,
            animationDuration: flake.duration,
            animationDelay: flake.delay,
          }}
        />
      ))}
    </div>
  );
}

export function WinterPixelLandscape() {
  return (
    <div aria-hidden="true" className="w-full overflow-hidden select-none">
      <svg
        viewBox="0 0 960 128"
        className="block h-20 w-full sm:h-28"
        preserveAspectRatio="none"
        shapeRendering="crispEdges"
      >
        {/* Distant Frost Peaks */}
        <polygon points="0,128 0,76 72,36 144,82 224,28 312,84 410,44 504,90 612,30 708,84 804,40 888,78 960,52 960,128" fill="#DFEDF7" />
        {/* Snow Caps on Distant Peaks */}
        <polygon points="72,36 52,48 68,52 84,46 92,48" fill="#FFFFFF" />
        <polygon points="224,28 196,46 216,50 232,44 250,46" fill="#FFFFFF" />
        <polygon points="410,44 388,58 404,60 418,56 432,58" fill="#FFFFFF" />
        <polygon points="612,30 584,48 602,52 622,46 638,48" fill="#FFFFFF" />
        <polygon points="804,40 782,54 798,56 814,52 828,54" fill="#FFFFFF" />

        {/* Mid Glacier Ridge */}
        <polygon points="0,128 0,94 116,66 208,100 328,68 444,104 548,72 676,102 778,66 876,96 960,76 960,128" fill="#B4DDF2" />

        {/* Pixel Pine Trees (Left Cluster) */}
        <g fill="#347B69">
          <rect x="44" y="96" width="8" height="22" fill="#0F2038" />
          <rect x="32" y="88" width="32" height="10" />
          <rect x="36" y="78" width="24" height="10" />
          <rect x="40" y="68" width="16" height="10" />
          <rect x="44" y="60" width="8" height="8" />

          <rect x="92" y="102" width="6" height="16" fill="#0F2038" />
          <rect x="82" y="94" width="26" height="8" />
          <rect x="86" y="86" width="18" height="8" />
          <rect x="90" y="78" width="10" height="8" />
        </g>

        {/* Pixel Cozy Winter Kitchen Cabin */}
        <g>
          <rect x="706" y="84" width="44" height="28" fill="#0F2038" />
          <polygon points="700,84 728,66 756,84" fill="#2468A2" />
          <polygon points="704,84 728,68 752,84" fill="#FFFFFF" opacity="0.7" />
          {/* Warm Amber Hearth Window */}
          <rect x="716" y="92" width="12" height="10" fill="#E9A65A" />
          <rect x="734" y="94" width="8" height="18" fill="#536B82" />
          {/* Chimney + Steam */}
          <rect x="738" y="64" width="6" height="12" fill="#536B82" />
          <rect x="739" y="54" width="4" height="4" fill="#FFFFFF" opacity="0.8" />
          <rect x="742" y="46" width="5" height="4" fill="#FFFFFF" opacity="0.6" />
        </g>

        {/* Pixel Pine Trees (Right Cluster) */}
        <g fill="#347B69">
          <rect x="774" y="96" width="8" height="22" fill="#0F2038" />
          <rect x="762" y="88" width="32" height="10" />
          <rect x="766" y="78" width="24" height="10" />
          <rect x="770" y="68" width="16" height="10" />
          <rect x="774" y="60" width="8" height="8" />

          <rect x="828" y="100" width="6" height="18" fill="#0F2038" />
          <rect x="818" y="92" width="26" height="8" />
          <rect x="822" y="84" width="18" height="8" />
          <rect x="826" y="76" width="10" height="8" />
        </g>

        {/* Snow Ground Drift */}
        <rect x="0" y="110" width="960" height="18" fill="#F4FAFF" />
        <rect x="0" y="108" width="180" height="4" fill="#FFFFFF" />
        <rect x="260" y="108" width="220" height="4" fill="#FFFFFF" />
        <rect x="560" y="108" width="240" height="4" fill="#FFFFFF" />
      </svg>
    </div>
  );
}
