// Arco doble y sol de línea que se dibujan detrás de la persona. Con `papel`, el sol abre una luz que llena el arco:
// las mismas medidas que el arco del cierre, para que uno se convierta en el otro sin salto.
import React from "react";
import { AbsoluteFill, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { CINE, va } from "../piezas/comun";

export type Medidas = { x0: number; x1: number; tope: number; base: number; sol: number };
const DE_FABRICA: Medidas = { x0: 118, x1: 962, tope: 268, base: 1920, sol: 392 };

export const Arco: React.FC<{ desde: number; tinta: string; acento: string; medidas?: Medidas; papel?: string; llena?: number }> = ({ desde, tinta, acento, medidas, papel, llena }) => {
  const { fps, width } = useVideoConfig();
  const f = useCurrentFrame(), s = (f - desde) / fps;
  if (s < 0) return <AbsoluteFill />;
  const m = medidas ?? DE_FABRICA, C = (m.x0 + m.x1) / 2, piso = m.base < 1920;
  const arco = (q: number) => { const r = (m.x1 - m.x0) / 2 - q; return `M ${m.x0 + q} ${m.base} V ${m.tope + q + r} A ${r} ${r} 0 0 1 ${m.x1 - q} ${m.tope + q + r} V ${m.base}`; };
  const traza = (a: number, b: number) => ({ pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - va(s, a, b, 0, 1, CINE) });
  const u = papel && llena != null ? va((f - llena) / fps, 0, 1.15, 0, 1, CINE) : 0;
  return (
    <AbsoluteFill>
      <svg width="100%" height="100%" viewBox="0 0 1080 1920">
        <defs>
          <clipPath id="hueco"><path d={`${arco(1)} Z`} /></clipPath>
          <radialGradient id="luz" gradientUnits="userSpaceOnUse" cx={C} cy={m.sol} r={Math.max(u * 1500, 1)}><stop offset="0.62" stopColor="#fff" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></radialGradient>
          <mask id="crece"><rect width="1080" height="1920" fill="url(#luz)" /></mask>
        </defs>
        {u > 0 && papel ? <g clipPath="url(#hueco)"><image href={staticFile(papel)} width="1080" height="1920" mask="url(#crece)" /></g> : null}
        <g style={{ filter: `drop-shadow(0 0 ${10 * width / 1080}px rgba(255,250,240,${0.55 * (1 - u)}))` }}>
          <g fill="none" stroke={tinta} strokeLinecap="round">
            <path d={arco(1.5)} strokeWidth={5 - 1.6 * u} {...traza(0, 1.7)} />
            <path d={arco(19)} strokeWidth={2.8 - 0.6 * u} {...traza(0.18, 1.85)} />
            {piso ? <path d={`M ${C} ${m.base} H ${m.x0 - 24} M ${C} ${m.base} H ${m.x1 + 24}`} strokeWidth={3.4} opacity={va(s, 0, 0.5)} /> : null}
          </g>
          <g fill="none" stroke={acento} strokeLinecap="round" transform={`rotate(${va(s, 0.8, 5, -14, 12, (x) => x)} ${C} ${m.sol})`}>
            <circle cx={C} cy={m.sol} r={22} strokeWidth={5.5} {...traza(0.75, 1.3)} />
            {Array.from({ length: 16 }, (_, i) => {
              const a = (i / 16) * Math.PI * 2 - Math.PI / 2, l = i % 2 ? 49 : 57, k = va(s, 1 + i * 0.035, 1.35 + i * 0.035);
              return k > 0 ? <line key={i} strokeWidth={4.5} x1={C + Math.cos(a) * 36} y1={m.sol + Math.sin(a) * 36} x2={C + Math.cos(a) * (36 + (l - 36) * k)} y2={m.sol + Math.sin(a) * (36 + (l - 36) * k)} /> : null;
            })}
          </g>
        </g>
      </svg>
    </AbsoluteFill>
  );
};
