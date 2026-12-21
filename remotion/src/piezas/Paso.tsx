// Paso entre escenas a golpe de cuchillo: la imagen se corta en tajadas, caen, y entra la cocina.
import React from "react";
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useFuentes } from "../Subtitulos";
import { cae, centro, CINE, COLORES, PropsMarca, rebote, SALE, temblor, Toma, va } from "./comun";

export type PropsPaso = PropsMarca & {
  pulso: number;
  antes: string; accion: string; despues: string;      // última toma, tomas de acción, primera toma de lo que sigue
  tajos: number[];                                     // cuadros en que cae el cuchillo
  paneles: { video: string; texto: string }[];         // «en la|mesa»: renglón pequeño | renglón grande | …
  lectura?: number;                                    // pulsos de más para leer los paneles
  arriba: string; palabra: string;
};

const INC = 210;                                       // inclinación del filo (px entre arriba y abajo)
const ORDEN = [0.5, 0.27, 0.73, 0.13, 0.87, 0.39];

export const Paso: React.FC<PropsPaso> = (p) => {
  const c = p.colores ?? COLORES;
  useFuentes(p.fuentes);
  const f = useCurrentFrame();
  const P = p.pulso;
  const CAEN = 4 * P, PANELES = 7 * P, SIMBOLO = (10 + (p.lectura ?? 0)) * P;
  const T = p.tajos;
  const ult = [...T, CAEN, 5 * P, PANELES, PANELES + P, PANELES + 2 * P, SIMBOLO].filter((g) => g <= f).slice(-1)[0] ?? -99;
  const [tx, ty] = temblor(f, ult, 10);
  const vivos = T.map((t, i) => ({ t, x: ORDEN[i % ORDEN.length] * (1920 + INC) - INC / 2 })).filter((z) => f >= z.t);
  const xs = [-INC, ...vivos.map((v) => v.x).sort((a, b) => a - b), 1920 + INC];

  const tajadas = f < CAEN + 16 ? xs.slice(0, -1).map((a, i) => {
    const b = xs[i + 1];
    const dir = i % 2 ? 1 : -1;
    const abre = vivos.reduce((s, v) => s + va(f, v.t, v.t + 5) * 9, 0);
    const cay = va(f, CAEN + (i % 3), CAEN + 15, 0, 1, SALE);
    const sep = (i - (xs.length - 2) / 2) * va(f, T[0], T[0] + 6) * 7;
    return (
      <AbsoluteFill key={i} style={{ transform: `translate(${sep}px, ${dir * (abre + cay * 1250)}px) rotate(${dir * cay * 5}deg)`,
        clipPath: `polygon(${a + INC / 2}px 0px, ${b + INC / 2}px 0px, ${b - INC / 2}px 1080px, ${a - INC / 2}px 1080px)` }}>
        <Sequence from={0} layout="none"><OffthreadVideo src={staticFile(p.antes)} muted style={{ width: "100%", height: "100%" }} /></Sequence>
      </AbsoluteFill>);
  }) : null;

  const hoja = [...vivos].reverse()[0];
  const eH = hoja ? f - hoja.t : 99;
  const s = p.logo?.simbolo ? centro(p.logo.simbolo) : null;
  const iris = va(f, SIMBOLO + 4, SIMBOLO + 1.7 * P, 0, 1, SALE);
  const eS = (0.9 + 0.35 * rebote(f, SIMBOLO, 9, 2)) * (1 + iris * 30);
  const med = f - 5 * P;                               // el tajo que parte la palabra
  const tam = Math.min(360, (1920 * 0.9) / (p.palabra.length * 0.9));
  const mitad = (arriba: boolean) => (
    <div style={{ position: "absolute", left: 0, right: 0, top: 455, textAlign: "center", fontFamily: p.familia, fontWeight: 900, fontSize: tam, lineHeight: 1, color: c.crema,
      textTransform: "uppercase", letterSpacing: "-0.01em", whiteSpace: "nowrap",
      clipPath: arriba ? "polygon(0 -20%, 100% -20%, 100% 41%, 0 59%)" : "polygon(0 59%, 100% 41%, 100% 120%, 0 120%)",
      transform: `translate(${(arriba ? -1 : 1) * va(med, 0, 6) * 34}px, ${(arriba ? -1 : 1) * va(med, 0, 6) * 9}px) translateY(${va(f, PANELES - 5, PANELES, 0, arriba ? -900 : 900, SALE)}px)` }}>{p.palabra}</div>
  );

  return (
    <AbsoluteFill style={{ background: c.vino }}>
      <AbsoluteFill style={{ transform: `translate(${tx}px, ${ty}px) scale(1.012)` }}>
        {f >= CAEN && f < PANELES + 2 * P + 8 ? (
          <Sequence from={CAEN} layout="none"><Toma video={p.accion} dur={5 * P} zoom={[1.12, 1.02]} filtro="contrast(1.06) saturate(1.1)" />
            <AbsoluteFill style={{ background: `linear-gradient(180deg, rgba(49,1,7,.15), rgba(49,1,7,.55))` }} /></Sequence>) : null}
        {f >= CAEN + 6 && f < PANELES + 2 ? (
          <AbsoluteFill style={{ opacity: va(f, CAEN + 6, CAEN + 9), transform: `scale(${1.35 - 0.35 * rebote(f, CAEN + 6, 10, 1.4)})` }}>
            <div style={{ position: "absolute", left: 0, right: 0, top: 365, textAlign: "center", fontFamily: p.familia, fontWeight: 600, fontSize: 58, letterSpacing: "0.4em", textIndent: "0.4em", color: c.durazno, textTransform: "uppercase",
              transform: `translateY(${va(f, PANELES - 6, PANELES, 0, -500, SALE)}px)` }}>{p.arriba}</div>
            {mitad(true)}{mitad(false)}
          </AbsoluteFill>) : null}
        {p.paneles.map((q, i) => {
          const a = PANELES + i * P - 3, n = p.paneles.length, w = (1920 + INC) / n;
          if (f < a || f > SIMBOLO + 2 * P) return null;
          const e = va(f, a, a + 9), dir = i % 2 ? 1 : -1, x = i * w - INC / 2;
          const cx = (Math.max(0, x - INC / 2) + Math.min(1920, x + w - INC / 2)) / 2;
          // centro de la franja a la altura del texto grande (el filo está inclinado)
          const ct = (Math.max(0, x - INC * 0.28) + Math.min(1920, x + w - INC * 0.28)) / 2 + (i === n - 1 ? 14 : 0);
          return (
            <AbsoluteFill key={i} style={{ transform: `translateY(${dir * (1 - e) * 1150}px)`,
              clipPath: `polygon(${x + INC / 2 + 5}px 0, ${x + w + INC / 2 - 5}px 0, ${x + w - INC / 2 - 5}px 1080px, ${x - INC / 2 + 5}px 1080px)` }}>
              <Sequence from={a} layout="none">
                <div style={{ position: "absolute", left: x + w / 2 - 960, top: 0, width: 1920, height: 1080 }}><Toma video={q.video} dur={(5 + (p.lectura ?? 0)) * P} zoom={[1.16, 1.04]} filtro="contrast(1.08) saturate(1.16)" /></div>
              </Sequence>
              <AbsoluteFill style={{ background: "linear-gradient(0deg, rgba(40,2,8,.72) 0%, rgba(40,2,8,0) 24%)", ...(q.texto.includes("|") ? { background: "linear-gradient(0deg, rgba(40,2,8,.86) 0%, rgba(40,2,8,.5) 30%, rgba(40,2,8,0) 60%)" } : {}) }} />
              {q.texto.includes("|") ? (
                <div style={{ position: "absolute", left: ct - 400, width: 800, bottom: 96, textAlign: "center", fontFamily: p.familia, color: c.crema, textTransform: "uppercase", textShadow: "0 4px 30px rgba(20,0,4,.6)" }}>
                  {q.texto.split("|").map((r, j) => (
                    <div key={j} style={{ overflow: "hidden", padding: "0 0 6px" }}>
                      <div style={{ fontWeight: j % 2 ? 900 : 600, fontSize: j % 2 ? 104 : 44, letterSpacing: j % 2 ? "-0.01em" : "0.2em", textIndent: j % 2 ? 0 : "0.2em", lineHeight: j % 2 ? 1.04 : 1.35,
                        color: j % 2 ? c.crema : c.durazno, transform: `translateY(${(1 - va(f, a + 4 + j * 2, a + 14 + j * 2)) * 115}%)` }}>{r}</div>
                    </div>))}
                </div>) : <div style={{ position: "absolute", left: cx - 400, width: 800, bottom: 74, textAlign: "center", fontFamily: p.familia, fontWeight: 800, fontSize: 62, color: c.crema, textTransform: "uppercase",
                letterSpacing: "0.02em", textShadow: "0 4px 30px rgba(20,0,4,.75)", transform: `translateY(${(1 - va(f, a + 4, a + 13)) * 160}px)` }}>{q.texto}</div>}
            </AbsoluteFill>);
        })}
        {tajadas}
        {hoja && eH < 6 && f < CAEN + 6 ? (
          <svg width="1920" height="1080" style={{ position: "absolute", mixBlendMode: "screen" }}>
            <line x1={hoja.x + INC / 2} y1={0} x2={hoja.x - INC / 2} y2={1080 * va(eH, 0, 1.5)} stroke="#fff6ea" strokeWidth={Math.max(16 * cae(eH, 0, 1.7), 0.5)} style={{ filter: `drop-shadow(0 0 ${22 * cae(eH, 0, 2)}px #ffd9ad)` }} />
          </svg>) : null}
        {med >= 0 && med < 5 && f < PANELES ? (
          <svg width="1920" height="1080" style={{ position: "absolute", mixBlendMode: "screen" }}>
            <line x1={0} y1={455 + tam * 0.6} x2={1920} y2={455 + tam * 0.4} stroke="#fff6ea" strokeWidth={14 * cae(med, 0, 1.6)} style={{ filter: "drop-shadow(0 0 18px #ffd9ad)" }} /></svg>) : null}
      </AbsoluteFill>
      {f >= SIMBOLO && s ? (<>
        <AbsoluteFill style={{ background: c.rojo, clipPath: `circle(${va(f, SIMBOLO, SIMBOLO + 6, 0, 1150)}px at 50% 50%)` }} />
        <svg width="0" height="0" style={{ position: "absolute" }}><defs><clipPath id="iris">{p.logo!.simbolo!.map((z, i) => <path key={i} d={z.d} clipRule={z.regla} transform={`translate(960 540) rotate(${va(f, SIMBOLO, SIMBOLO + 14, -28, 0)}) scale(${eS}) translate(${-s.x} ${-s.y})`} />)}</clipPath></defs></svg>
        <AbsoluteFill style={iris >= 1 ? {} : { clipPath: "url(#iris)" }}>
          <Sequence from={SIMBOLO} layout="none"><OffthreadVideo src={staticFile(p.despues)} muted style={{ width: "100%", height: "100%" }} /></Sequence>
          <AbsoluteFill style={{ background: c.crema, opacity: va(f, SIMBOLO + 3, SIMBOLO + 9, 1, 0) }} />
        </AbsoluteFill>
      </>) : null}
      <AbsoluteFill style={{ background: "#fff0df", opacity: Math.max(...[...T, CAEN, 5 * P].map((t) => cae(f, t, 1.2) * 0.22)) }} />
    </AbsoluteFill>
  );
};
