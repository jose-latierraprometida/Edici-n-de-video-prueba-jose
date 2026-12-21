// Lenguaje visual común de las piezas del podcast: tomas con cámara viva, brasas, líquido y logo en vectores.
import React from "react";
import { AbsoluteFill, Easing, interpolate, OffthreadVideo, random, Sequence, staticFile, useCurrentFrame } from "remotion";
import type { ArchivoFuente } from "../tipos";

export const FPS = 24000 / 1001;
export type Trazo = { d: string; regla: "nonzero" | "evenodd"; caja: [number, number, number, number]; palabra?: number; linea?: number };
export type Logo = { ancho: number; alto: number } & Partial<Record<"antetitulo" | "titulo" | "simbolo" | "marca" | "firma" | "lema", Trazo[]>>;
export type Colores = { rojo: string; vino: string; hondo: string; crema: string; durazno: string; rosa: string };
export type PropsMarca = { fuentes: ArchivoFuente[]; familia: string; logo: Logo | null; colores: Colores; cuadros: number };
export const COLORES: Colores = { rojo: "#8A1024", vino: "#4D0720", hondo: "#310107", crema: "#F5EBE3", durazno: "#F4D3B4", rosa: "#C08C7F" };

export const LLEGA = Easing.bezier(0.16, 1, 0.3, 1);
export const SALE = Easing.bezier(0.7, 0, 0.84, 0);
export const CINE = Easing.bezier(0.65, 0, 0.35, 1);
export const va = (f: number, a: number, b: number, de = 0, hasta = 1, e: (x: number) => number = LLEGA) =>
  interpolate(f, [a, Math.max(b, a + 0.001)], [de, hasta], { easing: e, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
// golpe con rebote corto: pasa de largo y se asienta
export const rebote = (f: number, a: number, dur = 12, fuerza = 1.9) => {
  const x = Math.min(Math.max((f - a) / dur, 0), 1);
  return x <= 0 ? 0 : 1 + (fuerza + 1) * Math.pow(x - 1, 3) + fuerza * Math.pow(x - 1, 2);
};
export const cae = (f: number, a: number, k = 5) => (f < a ? 0 : Math.exp(-(f - a) / k)); // energía de un golpe que se apaga
export const temblor = (f: number, a: number, fuerza: number, k = 4) => {
  const e = cae(f, a, k) * fuerza;
  return [Math.sin(f * 2.9 + a) * e, Math.cos(f * 3.7 + a * 1.3) * e] as const;
};

// Toma con cámara viva: empuje lento, sacudida y destello en el golpe
export const Toma: React.FC<{ video: string; dur: number; zoom?: number[]; flash?: number; sacudida?: number; filtro?: string; estilo?: React.CSSProperties; hijos?: React.ReactNode; transparente?: boolean; origen?: string }> =
  ({ video, dur, zoom = [1, 1.06], flash = 0, sacudida = 0, filtro, estilo, hijos, transparente, origen = "50% 42%" }) => {
    const f = useCurrentFrame();
    const z = interpolate(f, [0, dur], zoom, { extrapolateRight: "clamp" }) + cae(f, 0, 3.2) * 0.07 * sacudida;
    const [x, y] = temblor(f, 0, 13 * sacudida);
    return (
      <AbsoluteFill style={{ overflow: "hidden", ...estilo }}>
        <AbsoluteFill style={{ transform: `translate(${x}px, ${y}px) scale(${z})`, transformOrigin: origen, filter: filtro }}>
          <OffthreadVideo src={staticFile(video)} muted transparent={transparente} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        </AbsoluteFill>
        {hijos}
        {flash > 0 ? <AbsoluteFill style={{ background: "#fff3e4", opacity: cae(f, 0, 1.7) * flash, mixBlendMode: "screen" }} /> : null}
      </AbsoluteFill>
    );
  };

export const En: React.FC<{ de: number; dur: number; children: React.ReactNode }> = ({ de, dur, children }) => (
  <Sequence from={de} durationInFrames={dur} layout="none">{children}</Sequence>
);

// Brasas que suben: capas con distinta profundidad y foco
export const Brasas: React.FC<{ n?: number; semilla?: string; color?: string; fuerza?: number }> = ({ n = 70, semilla = "b", color = "#ffb066", fuerza = 1 }) => {
  const f = useCurrentFrame();
  return (
    <svg width="1920" height="1080" style={{ position: "absolute", opacity: fuerza }}>
      {Array.from({ length: n }, (_, i) => {
        const r = (k: string) => random(`${semilla}${k}${i}`);
        const cerca = r("z");
        const v = 1.1 + 5.5 * cerca * cerca;
        const y = 1130 - ((r("y") * 1250 + f * v) % 1250);
        const x = r("x") * 1920 + Math.sin(f / (17 + 20 * r("w")) + r("p") * 6.28) * (18 + 45 * cerca);
        const vive = 0.35 + 0.65 * Math.abs(Math.sin(f / (5 + 9 * r("t")) + r("q") * 6));
        const tam = 0.9 + cerca * cerca * 6;
        return <circle key={i} cx={x} cy={y} r={tam} fill={color} opacity={vive * (0.75 - cerca * 0.45) * va(y, 30, 260, 0, 1, (z) => z)}
          style={{ filter: cerca > 0.7 ? "blur(3px)" : undefined }} />;
      })}
    </svg>
  );
};

// Superficie de un líquido: dos ondas; nivel 0 = vacío, 1 = lleno
export const ola = (x0: number, x1: number, arriba: number, abajo: number, nivel: number, f: number, alto = 16, fase = 0) => {
  const y = (x: number) => abajo + 60 - (abajo - arriba + 120) * nivel + Math.sin(x / 95 + f / 3.4 + fase) * alto + Math.sin(x / 41 - f / 2.3 + fase * 2) * alto * 0.45;
  let d = `M ${x0} ${abajo + 80} L ${x0} ${y(x0)}`;
  for (let x = x0; x <= x1; x += 14) d += ` L ${x} ${y(x).toFixed(1)}`;
  return d + ` L ${x1} ${y(x1)} L ${x1} ${abajo + 80} Z`;
};

export const Barras: React.FC<{ abre?: number }> = ({ abre = 0 }) => {   // 2.39:1
  const h = 138 * (1 - abre);
  return (<><div style={{ position: "absolute", top: 0, left: 0, right: 0, height: h, background: "#000" }} />
    <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: h, background: "#000" }} /></>);
};

export const Vineta: React.FC<{ fuerza?: number }> = ({ fuerza = 0.6 }) => (
  <AbsoluteFill style={{ background: `radial-gradient(ellipse 75% 72% at 50% 47%, rgba(0,0,0,0) 45%, rgba(8,2,3,${fuerza}) 100%)` }} />
);

export const centro = (t: Trazo[]) => {
  const a = [Math.min(...t.map((z) => z.caja[0])), Math.min(...t.map((z) => z.caja[1])), Math.max(...t.map((z) => z.caja[2])), Math.max(...t.map((z) => z.caja[3]))];
  return { x: (a[0] + a[2]) / 2, y: (a[1] + a[3]) / 2, x0: a[0], y0: a[1], x1: a[2], y1: a[3] };
};
