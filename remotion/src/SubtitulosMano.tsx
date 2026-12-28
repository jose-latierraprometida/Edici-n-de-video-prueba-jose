// Subtítulos «a mano»: la frase entra entera y en calma, como en el cine, y la palabra importante se escribe de verdad,
// trazo por trazo, con la letra de la marca. Nada salta palabra por palabra ni cambia de color.
//   poema     alineado a la izquierda; el renglón anterior se queda arriba, apagándose, como versos
//   tinta     centrado; la frase brota como tinta que el papel absorbe
//   pelicula  centrado y pequeño, como subtítulo de cine
import React from "react";
import { AbsoluteFill, Easing, interpolate, staticFile } from "remotion";
import type { EstiloSubtitulos, Grupo, LetraMarca } from "./tipos";

const CALMA = Easing.bezier(0.33, 0, 0.2, 1);
const va = (t: number, a: number, b: number, e: (x: number) => number = CALMA) => interpolate(t, [a, Math.max(b, a + 0.001)], [0, 1], { easing: e, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
const ANTES = 0.06, SALE = 0.22;

// la palabra de la marca se descubre siguiendo el trazo de cada letra, en el orden en que la haría una mano
const Escrita: React.FC<{ L: LetraMarca; t: number; a: number; dur: number; k: number; id: string }> = ({ L, t, a, dur, k, id }) => {
  const tz = L.trazos ?? [], largo = tz.reduce((s, x) => s + x.largo, 0) || 1, s = L.cap / 100;
  let corre = 0;
  return (
    <svg width={L.w * k} height={L.h * k} viewBox={`0 0 ${L.w} ${L.h}`} style={{ display: "block", overflow: "visible" }}>
      <mask id={id} maskUnits="userSpaceOnUse" x={-20} y={-20} width={L.w + 40} height={L.h + 40}>
        <g transform={`translate(0 ${L.h - L.cap - 1}) scale(${s})`} fill="none" stroke="#fff" strokeWidth={36} strokeLinecap="round" strokeLinejoin="round">
          {tz.map((x, i) => {
            const i0 = a + (corre / largo) * dur; corre += x.largo;
            const i1 = a + (corre / largo) * dur + 0.05, v = va(t, i0, i1, Easing.inOut(Easing.sin));
            return v > 0 ? <path key={i} transform={`translate(${x.x} 0)`} d={x.d} pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - v} /> : null;
          })}
        </g>
      </mask>
      <image href={staticFile(L.archivo)} width={L.w} height={L.h} mask={tz.length ? `url(#${id})` : undefined} />
    </svg>
  );
};

export const SubtitulosMano: React.FC<{ estilo: EstiloSubtitulos; grupos: Grupo[]; t: number; escala: number }> = ({ estilo: e, grupos, t, escala: k }) => {
  const i = grupos.findIndex((x) => t >= x.inicio - ANTES && t < x.fin), g = i >= 0 ? grupos[i] : undefined;
  const fv = e.velo ?? 0.5;
  const pasos = Array.from({ length: 11 }, (_, j) => { const u = j / 10; return `rgba(26,18,12,${(fv * u ** 1.25 * (1.25 - 0.25 * u)).toFixed(3)}) ${44 + 56 * u}%`; });
  const velo = <AbsoluteFill style={{ background: `linear-gradient(180deg, ${pasos.join(", ")})`, opacity: va(t, 0, 0.6) }} />;
  if (!g) return <AbsoluteFill>{velo}</AbsoluteFill>;
  const modo = e.animacion, izq = modo === "poema", fu = e.sombra_fuerza ?? 1;
  const tam = e.tamano * (modo === "pelicula" ? 0.8 : 0.9), alto = tam * 1.22, margen = 92;
  const sombra = `0 ${2 * k}px ${6 * k}px rgba(20,12,8,${Math.min(0.36 * fu, 0.8)}), 0 0 ${28 * k}px rgba(20,12,8,${Math.min(0.26 * fu, 0.6)})`;
  const sube = va(t, g.inicio - ANTES - 0.02, g.inicio + 0.2), entra = va(t, g.inicio + (izq ? 0.04 : -ANTES), g.inicio + 0.46), sigue = grupos[i + 1];
  const pegado = (a?: Grupo, b?: Grupo) => Boolean(izq && a && b && !a.acento && !b.acento && b.inicio - a.fin < 0.3 && !/[.?!…]$/.test(a.palabras[a.palabras.length - 1].texto));      // tras un punto empieza otra estrofa
  const fuera = pegado(g, sigue) ? 0 : va(t, g.fin - SALE, g.fin, Easing.in(Easing.sin));
  const dice = (x: Grupo) => x.palabras.map((p) => p.texto).join(" ");
  const base: React.CSSProperties = { fontFamily: `"${e.fuente}", sans-serif`, fontWeight: modo === "pelicula" ? 500 : e.peso, fontSize: tam * k, lineHeight: 1.22, letterSpacing: "-0.01em", color: e.color, textShadow: sombra, whiteSpace: "nowrap" };
  // la luz recorre la frase una sola vez, suave, de izquierda a derecha
  const luz = (v: number): React.CSSProperties => { const m = `linear-gradient(96deg, #000 ${v * 160 - 60}%, transparent ${v * 160}%)`; return v < 1 ? { WebkitMaskImage: m, maskImage: m } : {}; };
  const brota: React.CSSProperties = modo === "tinta" ? (entra < 1 ? { filter: "url(#brota)" } : {}) : modo === "pelicula" ? { opacity: entra } : luz(entra);
  const filtro = modo === "tinta" ? (
    <svg width={0} height={0} style={{ position: "absolute" }}><filter id="brota" x="-10%" y="-30%" width="120%" height="160%" colorInterpolationFilters="sRGB">
      <feTurbulence type="fractalNoise" baseFrequency={0.028 / k} numOctaves={3} seed={7 + i} result="n" />
      <feColorMatrix in="n" type="matrix" values={`0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  5 0 0 0 ${-4.2 + 6.4 * entra}`} result="m" />
      <feComposite in="SourceGraphic" in2="m" operator="in" result="c" />
      <feGaussianBlur in="c" stdDeviation={(1 - entra) * 2.2 * k} />
    </filter></svg>) : null;
  const caja = (extra: React.CSSProperties): React.CSSProperties => ({ position: "absolute", left: izq ? margen * k : 0, right: izq ? undefined : 0, display: "flex", flexDirection: "column", alignItems: izq ? "flex-start" : "center", opacity: 1 - fuera, ...extra });

  if (!g.acento) {
    const previo = pegado(grupos[i - 1], g) ? grupos[i - 1] : undefined, antes = previo && pegado(grupos[i - 2], previo) ? grupos[i - 2] : undefined;
    return (
      <AbsoluteFill>{velo}{filtro}
        <div style={caja({ top: `calc(${e.posicion_y * 100}% - ${(alto / 2) * k}px)` })}>
          {antes && sube < 1 ? <div style={{ ...base, position: "absolute", top: -alto * (1 + sube) * k, opacity: 0.42 * (1 - va(sube, 0, 0.5)) }}>{dice(antes)}</div> : null}
          {previo ? <div style={{ ...base, position: "absolute", top: -alto * sube * k, opacity: 1 - 0.58 * sube }}>{dice(previo)}</div> : null}
          <div style={{ ...base, ...brota, padding: `0 ${10 * k}px`, margin: `0 ${-10 * k}px` }}>{dice(g)}</div>
        </div>
      </AbsoluteFill>
    );
  }
  const L = g.letra, chicas = g.palabras.filter((p) => p.chica && !p.abajo), abajo = g.palabras.filter((p) => p.abajo), grandes = g.palabras.filter((p) => !p.chica);
  const [a, dur] = g.escribe ?? [grandes[0].inicio - 0.1, Math.min(Math.max(grandes[grandes.length - 1].fin - grandes[0].inicio + 0.1, 0.6), 1.15)];
  const alta = L ? L.h : tam * 2;
  const chico = (ps: Grupo["palabras"], cuando: number) => ps.length ? <div style={{ ...base, fontSize: tam * 0.86 * k, ...(modo === "pelicula" ? { opacity: va(t, cuando, cuando + 0.4) } : modo === "tinta" ? brota : luz(va(t, cuando, cuando + 0.4))) }}>{ps.map((p) => p.texto).join(" ")}</div> : null;
  return (
    <AbsoluteFill>{velo}{filtro}
      <div style={caja({ top: `calc(${e.posicion_y * 100}% - ${((alta + (chicas.length ? tam * 1.05 : 0)) / 2) * k}px)` })}>
        <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start" }}>
          {chico(chicas, g.inicio - ANTES)}
          <div style={{ marginTop: (chicas.length ? 6 : 0) * k, filter: `drop-shadow(0 ${3 * k}px ${7 * k}px rgba(20,12,8,.6)) drop-shadow(0 0 ${20 * k}px rgba(20,12,8,.4))` }}>
            {L ? <Escrita L={L} t={t} a={a} dur={dur} k={k} id={`mano${i}`} /> : <div style={{ ...base, fontFamily: `"${e.acento_fuente}"`, fontWeight: e.acento_peso, fontSize: tam * 2 * k, ...luz(va(t, a, a + dur)) }}>{grandes.map((p) => p.texto).join(" ")}</div>}
          </div>
          {abajo.length ? <div style={{ marginTop: 12 * k }}>{chico(abajo, abajo[0].inicio - ANTES)}</div> : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};
