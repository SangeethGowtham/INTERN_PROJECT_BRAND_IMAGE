import React from 'react';

export default function ScoreRing({ confidence, size = 'default' }) {
  const pct = Math.round(confidence * 100);
  
  // Define dimensions based on size prop
  const isSmall = size === 'small';
  const width = isSmall ? 40 : 100;
  const height = isSmall ? 40 : 100;
  const cx = width / 2;
  const cy = height / 2;
  const r = isSmall ? 16 : 36;
  const strokeWidth = isSmall ? 3 : 8;
  const textSize = isSmall ? 'text-[9px]' : 'text-2xl';
  
  const circ = 2 * Math.PI * r;
  const strokeDash = circ * confidence;
  
  // Emerald for high score, amber for medium, rose for low
  const color = pct >= 60 ? '#34d399' : pct >= 30 ? '#fbbf24' : '#f43f5e';

  return (
    <div className={`relative inline-flex items-center justify-center drop-shadow-md`}>
      <svg width={width} height={height} className="rotate-[-90deg]">
        <circle cx={cx} cy={cy} r={r} fill="none" stroke="rgba(255,255,255,0.1)" strokeWidth={strokeWidth} />
        <circle
          cx={cx} cy={cy} r={r}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeDasharray={`${strokeDash} ${circ}`}
          strokeLinecap="round"
          style={{ transition: 'stroke-dasharray 0.8s cubic-bezier(0.4, 0, 0.2, 1)' }}
        />
      </svg>
      <div className="absolute flex flex-col items-center justify-center inset-0 pointer-events-none">
        <span className={`font-bold font-mono leading-none ${textSize}`} style={{ color }}>
          {pct}{isSmall ? '' : '%'}
        </span>
        {!isSmall && <span className="text-[9px] text-zinc-500 uppercase tracking-wider mt-1">Score</span>}
      </div>
    </div>
  );
}
