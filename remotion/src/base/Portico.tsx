// Base de Hofman · «Pórtico»: cierre en papel, con un arco que se dibuja y letra impresa como sello.
// La diagramación es fija (el favorito de Jose); cada marca pone letra, colores, símbolo y textos.
import React from "react";
import { AbsoluteFill, random, useCurrentFrame, useVideoConfig } from "remotion";
import { useFuentes } from "../Subtitulos";
import type { ArchivoFuente } from "../tipos";
import { CINE, LLEGA, va } from "../piezas/comun";
import type { Trazo } from "../piezas/comun";

export type PropsPortico = {
  fuentes: ArchivoFuente[]; titulos: string; cuerpo: string; peso?: number; sello?: number;
  colores: { papel: string; luz: string; sombra: string; tinta: string; acento: string };
  simbolo?: Trazo[] | null;
  antetitulo?: string; titulo: string[]; bajada?: string; destacado?: string; sub?: string; detalle?: string; accion?: string; firma?: string;
};

const X0 = 124, X1 = 956, TOPE = 298, PISO = 1150, C = 540;
const arco = (m: number) => { const r = (X1 - X0) / 2 - m; return `M ${X0 + m} ${PISO} V ${TOPE + m + r} A ${r} ${r} 0 0 1 ${X1 - m} ${TOPE + m + r} V ${PISO}`; };

// Letra que aparece de izquierda a derecha, como si se estampara
const Estampa: React.FC<{ t: string; desde: number; paso?: number; y: number; tam: number; aire?: number; estilo?: React.CSSProperties }> = ({ t, desde, paso = 0.055, y, tam, aire = 0.16, estilo }) => {
  const s = useCurrentFrame() / useVideoConfig().fps;
  return (
    <div style={{ position: "absolute", left: 0, width: 1080, top: y - tam * 0.62, textAlign: "center", fontSize: tam, lineHeight: 1.24, whiteSpace: "pre", letterSpacing: `${aire}em`, textIndent: `${aire}em`, ...estilo }}>
      {[...t].map((c, i) => <span key={i} style={{ opacity: va(s, desde + i * paso, desde + i * paso + 0.18, 0, 1, (x) => x) }}>{c}</span>)}
    </div>
  );
};

// tamaño que cabe en `ancho` con ese espaciado (0,66 em por letra mayúscula)
const cabe = (l: string[], ancho: number, tope: number, aire: number) => Math.min(tope, ...l.map((x) => ancho / (x.length * (0.66 + aire))));

const Sol: React.FC<{ s: number; color: string }> = ({ s, color }) => (
  <g stroke={color} fill="none" strokeLinecap="round">
    <circle cx={C} cy={464} r={23} strokeWidth={6} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - va(s, 1, 1.5, 0, 1, CINE)} />
    {Array.from({ length: 16 }, (_, i) => {
      const a = (i / 16) * Math.PI * 2 - Math.PI / 2, l = i % 2 ? 48 : 57, k = va(s, 1.15 + i * 0.03, 1.4 + i * 0.03);
      return k > 0 ? <line key={i} strokeWidth={4.5} x1={C + Math.cos(a) * 36} y1={464 + Math.sin(a) * 36} x2={C + Math.cos(a) * (36 + (l - 36) * k)} y2={464 + Math.sin(a) * (36 + (l - 36) * k)} /> : null;
    })}
  </g>
);

const Simbolo: React.FC<{ t: Trazo[]; s: number; color: string }> = ({ t, s, color }) => {
  const x0 = Math.min(...t.map((z) => z.caja[0])), y0 = Math.min(...t.map((z) => z.caja[1])), x1 = Math.max(...t.map((z) => z.caja[2])), y1 = Math.max(...t.map((z) => z.caja[3]));
  const e = 132 / Math.max(x1 - x0, y1 - y0);
  return (
    <g transform={`translate(${C} 458) scale(${e}) translate(${-(x0 + x1) / 2} ${-(y0 + y1) / 2})`}>
      {t.map((z, i) => <path key={i} d={z.d} fillRule={z.regla} fill={color} fillOpacity={va(s, 1.35, 1.8, 0, 1, (x) => x)} stroke={color} strokeWidth={2.4 / e} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - va(s, 0.9, 1.6, 0, 1, CINE)} strokeOpacity={va(s, 1.5, 1.9, 1, 0)} />)}
    </g>
  );
};

export const Portico: React.FC<PropsPortico> = (p) => {
  const f = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  useFuentes(p.fuentes);
  const s = f / fps, c = p.colores, sello = p.sello ?? 2.4;
  // sin una línea, lo de abajo sube: nunca quedan huecos
  const sube = (p.destacado ? 0 : 170) + (p.sub ? 0 : 66) + (p.detalle ? 0 : 46);
  const traza = (a: number, b: number) => ({ pathLength: 1, strokeDasharray: 1, strokeDashoffset: 1 - va(s, a, b, 0, 1, CINE) });
  const aT = 0.13, tam = cabe(p.titulo, 700, 108, aT), alto = tam * 1.03, n = p.titulo.length;
  const y1 = 782 - ((n - 1) * alto) / 2;
  let letras = 0;
  const finTitulo = 1.9 + p.titulo.join("").length * 0.05;
  const luzX = 50 + 22 * Math.sin(s * 0.35), luzY = 26 + 4 * Math.cos(s * 0.3);
  return (
    <AbsoluteFill style={{ background: c.tinta }}>
      <AbsoluteFill style={{ width: 1080, height: 1920, transform: `scale(${width / 1080})`, transformOrigin: "0 0" }}>
        <AbsoluteFill style={{ opacity: va(s, 0, 0.7, 0, 1, (x) => x), background: c.papel }}>
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 60% 30% at ${luzX}% ${luzY}%, ${c.luz} 0%, transparent 100%)`, opacity: 0.75 }} />
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 78% 62% at 50% 46%, transparent 45%, ${c.sombra} 135%)` }} />
          <svg width="1080" height="1920" style={{ position: "absolute", mixBlendMode: "multiply", opacity: 0.3 }}>
            <filter id="grano"><feTurbulence type="fractalNoise" baseFrequency="0.75" numOctaves={3} seed={4} /><feColorMatrix values="0 0 0 0 0.35  0 0 0 0 0.3  0 0 0 0 0.24  0 0 0 1.5 -0.72" /></filter>
            <rect width="1080" height="1920" filter="url(#grano)" />
          </svg>
          <svg width="1080" height="1920" style={{ position: "absolute" }}>
            {Array.from({ length: 34 }, (_, i) => <circle key={i} cx={random(`x${i}`) * 1080 + Math.sin(s * 0.4 + i) * 9} cy={(random(`y${i}`) * 1960 - s * (5 + 12 * random(`v${i}`)) + 1960) % 1960} r={1.3 + 2.4 * random(`r${i}`)} fill={c.acento} opacity={0.13 + 0.16 * random(`o${i}`)} />)}
          </svg>
        </AbsoluteFill>
        <AbsoluteFill style={{ filter: sello ? "url(#sello)" : undefined, transform: `scale(${va(s, 0, 9, 1.018, 1, (x) => x)})`, color: c.tinta }}>
          <svg width="1080" height="1920" style={{ position: "absolute", overflow: "visible" }}>
            <defs><filter id="sello" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="0.16" numOctaves={2} seed={7} result="r" /><feDisplacementMap in="SourceGraphic" in2="r" scale={sello} /></filter></defs>
            <g fill="none" stroke={c.tinta}>
              <path d={arco(0)} strokeWidth={3.4} {...traza(0.35, 1.7)} /><path d={arco(17)} strokeWidth={1.8} {...traza(0.5, 1.8)} />
              <path d={`M 540 ${PISO} H 100`} strokeWidth={3.4} {...traza(0.3, 1)} /><path d={`M 540 ${PISO} H 980`} strokeWidth={3.4} {...traza(0.3, 1)} />
              {p.accion ? <path transform={`translate(0 ${-sube})`} d={`M 540 1470 H 770 A 33 33 0 0 1 770 1536 H 310 A 33 33 0 0 1 310 1470 H 540`} strokeWidth={3} {...traza(5.5, 6.3)} /> : null}
            </g>
            {p.simbolo?.length ? <Simbolo t={p.simbolo} s={s} color={c.acento} /> : <Sol s={s} color={c.acento} />}
            {p.antetitulo ? [-1, 1].map((k) => { const w = p.antetitulo!.length * 17 + 34; return <path key={k} d={`M ${C + k * w} 583 H ${C + k * (w + 66)}`} stroke={c.tinta} strokeOpacity={0.6} strokeWidth={2} {...traza(1.6, 2.1)} />; }) : null}
          </svg>
          <div style={{ fontFamily: p.titulos, fontWeight: p.peso ?? 600 }}>
            {p.antetitulo ? <Estampa t={p.antetitulo.toUpperCase()} desde={1.5} y={583} tam={34} aire={0.24} /> : null}
            {p.titulo.map((l, i) => { const d = 1.9 + letras * 0.05; letras += l.length; return <Estampa key={i} t={l.toUpperCase()} desde={d} paso={0.05} y={y1 + i * alto} tam={tam} aire={aT} />; })}
            {p.destacado ? <Estampa t={p.destacado.toUpperCase()} desde={finTitulo + 0.6} paso={0.06} y={1238} tam={cabe([p.destacado], 640, 128, 0.1)} aire={0.1} estilo={{ color: c.acento }} /> : null}
            {p.sub ? <Estampa t={p.sub.toUpperCase()} desde={finTitulo + 1.1} paso={0.035} y={1332} tam={36} aire={0.2} /> : null}
            {p.accion ? <Estampa t={p.accion.toUpperCase()} desde={5.8} paso={0.03} y={1503 - sube} tam={30} aire={0.14} /> : null}
          </div>
        </AbsoluteFill>
        <AbsoluteFill style={{ color: c.tinta }}>
          <div style={{ fontFamily: p.cuerpo, position: "absolute", left: 210, width: 660, top: 988, textAlign: "center", fontSize: 29, lineHeight: 1.36, textWrap: "balance", opacity: va(s, finTitulo, finTitulo + 0.7), transform: `translateY(${va(s, finTitulo, finTitulo + 0.7, 14, 0, LLEGA)}px)` } as React.CSSProperties}>{p.bajada}</div>
          <div style={{ fontFamily: p.cuerpo }}>
            {p.detalle ? <Estampa t={p.detalle} desde={finTitulo + 1.5} paso={0.018} y={1392 - (p.sub ? 0 : 66)} tam={27} aire={0.05} estilo={{ opacity: 0.8 }} /> : null}
            {p.firma ? <Estampa t={p.firma} desde={6.6} paso={0.025} y={1590 - sube} tam={27} aire={0.07} estilo={{ opacity: 0.75 }} /> : null}
          </div>
        </AbsoluteFill>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
