// Arco doble y sol de línea que se dibujan detrás de la persona: el mismo motivo del cierre «Pórtico».
import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { CINE, va } from "../piezas/comun";

const X0 = 118, X1 = 962, TOPE = 268, PISO = 1920, C = 540, SOL = 392;
const arco = (m: number) => { const r = (X1 - X0) / 2 - m; return `M ${X0 + m} ${PISO} V ${TOPE + m + r} A ${r} ${r} 0 0 1 ${X1 - m} ${TOPE + m + r} V ${PISO}`; };

export const Arco: React.FC<{ desde: number; tinta: string; acento: string }> = ({ desde, tinta, acento }) => {
  const { fps, width } = useVideoConfig();
  const s = (useCurrentFrame() - desde) / fps;
  if (s < 0) return <AbsoluteFill />;
  const traza = (a: number, b: number) => ({ pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - va(s, a, b, 0, 1, CINE) });
  return (
    <AbsoluteFill>
      <svg width="100%" height="100%" viewBox="0 0 1080 1920" style={{ filter: `drop-shadow(0 0 ${10 * width / 1080}px rgba(255,250,240,.55))` }}>
        <g fill="none" stroke={tinta} strokeLinecap="round">
          <path d={arco(0)} strokeWidth={5} {...traza(0, 1.7)} />
          <path d={arco(22)} strokeWidth={2.6} {...traza(0.18, 1.85)} />
        </g>
        <g fill="none" stroke={acento} strokeLinecap="round" transform={`rotate(${va(s, 0.8, 5, -14, 6, (x) => x)} ${C} ${SOL})`}>
          <circle cx={C} cy={SOL} r={25} strokeWidth={6} {...traza(0.75, 1.3)} />
          {Array.from({ length: 16 }, (_, i) => {
            const a = (i / 16) * Math.PI * 2 - Math.PI / 2, l = i % 2 ? 54 : 64, k = va(s, 1 + i * 0.035, 1.35 + i * 0.035);
            return k > 0 ? <line key={i} strokeWidth={5} x1={C + Math.cos(a) * 40} y1={SOL + Math.sin(a) * 40} x2={C + Math.cos(a) * (40 + (l - 40) * k)} y2={SOL + Math.sin(a) * (40 + (l - 40) * k)} /> : null;
          })}
        </g>
      </svg>
    </AbsoluteFill>
  );
};
