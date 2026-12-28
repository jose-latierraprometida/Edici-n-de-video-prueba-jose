// Subtítulos «cine»: cada palabra sube y se enfoca justo cuando se dice; en las frases clave, lo pequeño
// queda arriba y la palabra importante se escribe grande, con un trazo a mano que se dibuja debajo.
import React from "react";
import { AbsoluteFill, Easing, Img, interpolate, staticFile } from "remotion";
import type { EstiloSubtitulos, Grupo } from "./tipos";

const LLEGA = Easing.bezier(0.16, 1, 0.3, 1);
const va = (t: number, a: number, b: number, e = LLEGA) => interpolate(t, [a, Math.max(b, a + 0.001)], [0, 1], { easing: e, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
const SALE = 0.14, ANTES = 0.05;

// Tinta de la letra grande: cuánto sube el pedazo que queda debajo de lo pequeño, y dónde empieza
let lienzo: CanvasRenderingContext2D | null = null;
const tinta = (texto: string, fuente: string, hasta: number) => {
  lienzo = lienzo || document.createElement("canvas").getContext("2d")!;
  lienzo.font = fuente;
  let n = 1;
  while (n < texto.length && lienzo.measureText(texto.slice(0, n)).width < hasta) n++;
  const m = lienzo.measureText(texto.slice(0, n));
  return { sube: m.actualBoundingBoxAscent, izq: -m.actualBoundingBoxLeft };
};
const mide = (texto: string, fuente: string) => { lienzo = lienzo || document.createElement("canvas").getContext("2d")!; lienzo.font = fuente; return lienzo.measureText(texto).width; };

export const SubtitulosCine: React.FC<{ estilo: EstiloSubtitulos; grupos: Grupo[]; t: number; escala: number }> = ({ estilo: e, grupos, t, escala: k }) => {
  const g = grupos.find((x) => t >= x.inicio - ANTES && t < x.fin);
  // un velo muy suave abajo, para que el marfil se lea sobre ropa clara
  // sube difuminado desde abajo (curva suave, sin borde) y nunca llega a la cara; `velo` es su fuerza en el borde inferior
  const fv = e.velo ?? 0.5;
  const pasos = Array.from({ length: 11 }, (_, i) => { const u = i / 10; return `rgba(26,18,12,${(fv * u ** 1.25 * (1.25 - 0.25 * u)).toFixed(3)}) ${44 + 56 * u}%`; });
  const velo = <AbsoluteFill style={{ background: `linear-gradient(180deg, ${pasos.join(", ")})`, opacity: va(t, 0, 0.6) }} />;
  if (!g) return <AbsoluteFill>{velo}</AbsoluteFill>;
  const fu = e.sombra_fuerza ?? 1;
  const sombra = `0 ${2 * k}px ${5 * k}px rgba(20,12,8,${Math.min(0.32 * fu, 0.8)}), 0 0 ${26 * k}px rgba(20,12,8,${Math.min(0.24 * fu, 0.6)})`;
  const fuera = va(t, g.fin - SALE, g.fin, Easing.in(Easing.quad));
  const palabra = (p: Grupo["palabras"][number], i: number) => {
    const v = va(t, p.inicio - ANTES, p.inicio + 0.3);
    const dice = t >= p.inicio && t < Math.max(p.fin, p.inicio + 0.15);
    return (
      <span key={i} style={{ display: "inline-block", opacity: Math.min(v * 1.6, 1), transform: `translateY(${(1 - v) * 34 * k}px)`, filter: v < 0.98 ? `blur(${(1 - v) * 9 * k}px)` : undefined, color: dice ? e.color_activo : e.color }}>
        {e.mayusculas ? p.texto.toUpperCase() : p.texto}
      </span>
    );
  };
  const fila: React.CSSProperties = { display: "flex", flexWrap: "wrap", justifyContent: "center", gap: `0 ${0.25 * e.tamano * k}px`, fontFamily: `"${e.fuente}", sans-serif`, fontWeight: e.peso, letterSpacing: "-0.012em", lineHeight: 1.16, textShadow: sombra };
  const caja: React.CSSProperties = { position: "absolute", left: 0, right: 0, top: `${e.posicion_y * 100}%`, padding: `0 ${80 * k}px`, textAlign: "center", opacity: 1 - fuera, transform: `translateY(-50%) translateY(${-fuera * 14 * k}px)` };
  if (!g.acento) return <AbsoluteFill>{velo}<div style={{ ...caja, ...fila, fontSize: e.tamano * k }}>{g.palabras.map(palabra)}</div></AbsoluteFill>;

  const chicas = g.palabras.filter((p) => p.chica && !p.abajo), abajo = g.palabras.filter((p) => p.abajo), grandes = g.palabras.filter((p) => !p.chica);
  const texto = grandes.map((p) => p.texto).join(" ").replace(/[.,;:]$/, "");
  const a = g.escribe ? g.escribe[0] + 0.05 : grandes[0].inicio, dur = Math.min(g.escribe ? g.escribe[1] : Math.max(grandes[grandes.length - 1].fin - a, 0.45), 0.85);
  const L = g.letra;
  const tam = L ? L.cap * 1.25 : Math.min(e.tamano * e.acento_escala, 860 / (texto.length * 0.445));
  const v = va(t, a - ANTES, a + dur, Easing.bezier(0.45, 0.05, 0.3, 1));
  const linea = va(t, a + 0.18, a + 0.18 + 0.7, Easing.bezier(0.65, 0, 0.35, 1));
  const ancho = L ? L.w : Math.min(texto.length * tam * 0.38 + 60, 860);
  // lo pequeño va pegado encima de la palabra grande y arranca donde ella arranca
  const chico = e.tamano * 0.86, fam = `"${e.acento_fuente}"`;
  const largo = mide(chicas.map((p) => p.texto).join(" "), `${e.peso} ${chico}px "${e.fuente}"`);
  // con la letra de la marca: la tilde (o la virgulilla) solo estorba si queda debajo de lo pequeño
  const tilde = L ? [...L.texto].findIndex((c) => "ÁÉÍÓÚÑÜ".includes(c)) : -1;
  const arriba = L ? { sube: tilde >= 0 && (tilde / L.texto.length) * L.w < largo + 0.2 * L.cap ? L.h : L.cap, izq: 0 } : tinta(texto, `${e.acento_peso} ${tam}px ${fam}`, largo + 0.1 * tam);
  const color = e.trazo || e.acento_color || e.color_activo;
  return (
    <AbsoluteFill>
      {velo}
      <div style={caja}>
        <div style={{ fontFamily: `"${e.acento_fuente}", cursive`, fontWeight: e.acento_peso, fontSize: tam * k, lineHeight: 1.12, color: e.color, whiteSpace: "nowrap", WebkitTextStroke: `${1.6 * k}px ${e.color}`,
          margin: `0 ${-80 * k}px`, padding: `0 ${80 * k}px`,
          transform: `scale(${1 + 0.035 * va(t, a, g.fin, (x) => x)})` }}>
          {chicas.length ? <span style={{ position: "relative", display: "inline-block", width: 0, height: 0 }}>
            <span style={{ ...fila, flexWrap: "nowrap", position: "absolute", left: (L ? 0 : 0.35 * tam + arriba.izq) * k, bottom: (arriba.sube + (L ? 0.5 : 0.1) * chico) * k, fontSize: chico * k, lineHeight: 0.92, WebkitTextStroke: "0", whiteSpace: "nowrap" }}>{chicas.map(palabra)}</span>
          </span> : null}
          {/* la sombra fuerte es solo de la palabra grande: lo pequeño ya trae la suya y dos juntas ensucian */}
          <span style={{ display: "inline-block", filter: `drop-shadow(0 ${3 * k}px ${7 * k}px rgba(20,12,8,.62)) drop-shadow(0 0 ${22 * k}px rgba(20,12,8,.42))` }}>
          {L ? <Img src={staticFile(L.archivo)} style={{ display: "inline-block", verticalAlign: "baseline", width: L.w * k, height: L.h * k, WebkitMaskImage: `linear-gradient(100deg, #000 ${v * 128 - 26}%, transparent ${v * 128}%)`, maskImage: `linear-gradient(100deg, #000 ${v * 128 - 26}%, transparent ${v * 128}%)` }} /> :
          <span style={{ display: "inline-block", padding: `${0.18 * tam * k}px ${0.35 * tam * k}px`, margin: `${-0.18 * tam * k}px 0`, WebkitMaskImage: `linear-gradient(100deg, #000 ${v * 128 - 26}%, transparent ${v * 128}%)`, maskImage: `linear-gradient(100deg, #000 ${v * 128 - 26}%, transparent ${v * 128}%)` }}>{texto}</span>}
          </span>
        </div>
        <svg width={ancho * k} height={34 * k} viewBox={`0 0 ${ancho} 34`} style={{ display: "block", margin: `${(L ? 4 : -0.13 * tam) * k}px auto ${(L ? 16 : 10) * k}px`, overflow: "visible", filter: `drop-shadow(0 ${2 * k}px ${4 * k}px rgba(20,12,8,.45))` }}>
          <path d={`M 4 24 C ${ancho * 0.24} 9, ${ancho * 0.62} 5, ${ancho - 4} 15`} fill="none" stroke={color} strokeWidth={6} strokeLinecap="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - linea} opacity={linea > 0 ? 1 : 0} />
          <path d={`M ${ancho * 0.93} 25 C ${ancho * 0.72} 15, ${ancho * 0.42} 17, ${ancho * 0.2} 31`} fill="none" stroke={color} strokeWidth={3} strokeLinecap="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - va(t, a + 0.7, a + 1.25)} opacity={t > a + 0.7 ? 0.9 : 0} />
        </svg>
        {abajo.length ? <div style={{ ...fila, fontSize: e.tamano * 0.78 * k, marginTop: 0.02 * tam * k, padding: `0 ${(abajo.map((p) => p.texto).join(" ").length > 27 ? 130 : 0) * k}px` }}>{abajo.map(palabra)}</div> : null}
      </div>
    </AbsoluteFill>
  );
};
