// La palabra clave, enorme: cada letra llega desde el fondo, aterriza en el golpe de voz y un destello la recorre.
// Detrás de la persona: con `silueta` (video transparente de la persona) aquí mismo, o con máscara en hofman/animar.py.
import React from "react";
import { AbsoluteFill, OffthreadVideo, staticFile } from "remotion";
import { ajustar, alfa, borroso, Letra, LLEGA, lineal, Marco, medir, mezcla, PropsAnim, Renglones, useEscena, va } from "./lienzo";

export type PropsPalabra = PropsAnim & { silueta?: string; altura?: number; apoyo?: number; mayusculas?: boolean; eco?: boolean };

export const PalabraGigante: React.FC<PropsPalabra> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, W, H, golpe: g } = e;
  const l: Letra = { fuente: e.titulos, peso: p.peso || 900 };
  const texto = (p.texto || "").trim();
  const palabras = (p.mayusculas === false ? texto : texto.toLocaleUpperCase("es")).split(/\s+/);
  const ancho = e.lado ? e.caja.w : Math.min(W * (e.vertical ? 0.9 : 0.86), W);
  // en vertical, cada palabra ocupa todo el ancho (bloque de afiche); en horizontal va en un renglón si cabe grande
  const grupos = e.vertical || e.lado ? ajustar(palabras.join(" "), l, ancho, 330 * u, 3).renglones : [palabras.join(" ")];
  const lineas = palabras.length <= 3 && (e.vertical || e.lado) ? palabras : grupos;
  const tope = (e.vertical ? 430 : 400) * u;
  let tams = lineas.map((x) => Math.min(tope, (ancho / medir(x, 1, l))));
  const menor = Math.min(...tams);
  tams = tams.map((x) => Math.min(x, menor * 1.9));
  const inter = 0.86;
  const altoMax = (e.caja.y1 - e.caja.y0) * 0.72;
  const alto0 = tams.reduce((a, b) => a + b * inter, 0);
  if (alto0 > altoMax) tams = tams.map((x) => (x * altoMax) / alto0);
  const alto = tams.reduce((a, b) => a + b * inter, 0);
  const sub = p.subtexto ? ajustar(p.subtexto, { fuente: e.cuerpo, peso: 500 }, ancho * 0.9, 46 * u, 2) : null;
  const total = alto + (sub ? sub.alto + 34 * u : 0);
  // apoyo: fila de la cabeza (0-1); el último renglón entra un poco detrás de ella
  const y = p.altura ? H * p.altura - total / 2
    : p.apoyo ? Math.max(e.caja.y0 * 0.8, H * p.apoyo - total + tams[tams.length - 1] * inter * (e.vertical ? 0.36 : 0.2)) : e.ubicar(total);
  const cx = e.caja.x + e.caja.w / 2;
  const empuje = va(t, 0, e.dur, 1, 1.045, lineal);
  const barrido = va(t, g + 0.02, g + 0.95, -0.25, 1.25, (x) => x);
  let sobre = y + (sub ? sub.alto + 34 * u : 0);
  return (
    <AbsoluteFill>
      <Marco e={e} y={y} h={total} velo={0.8}>
        <div style={{ position: "absolute", left: 0, top: 0, width: W, height: H, transform: `scale(${empuje})`, transformOrigin: `${cx}px ${y + total / 2}px`,
          filter: `drop-shadow(0 ${10 * u}px ${34 * u}px rgba(0,0,0,.42))` }}>
          {sub ? <div style={{ position: "absolute", left: cx - ancho / 2, width: ancho, top: y }}>
            <Renglones e={e} r={sub.renglones} tam={sub.tam} l={{ fuente: e.cuerpo, peso: 500 }} ini={Math.max(0, g - 0.18)} color={e.acento} sale={e.adios(0)} alinea="center" />
          </div> : null}
          {lineas.map((x, i) => {
            const tam = tams[i];
            const w = medir(x, tam, l);
            const arriba = sobre;
            sobre += tam * inter;
            const medio = (x.length - 1) / 2;
            const eco = va(t, g + 0.02, g + 0.75);
            return (
              <div key={i} style={{ position: "absolute", left: cx - w / 2, top: arriba, width: w, height: tam * inter }}>
                {p.eco !== false && eco > 0 && eco < 1 ? [0, 1].map((k) => (
                  <div key={k} style={{ position: "absolute", left: 0, top: 0, whiteSpace: "nowrap", fontFamily: l.fuente, fontWeight: l.peso, fontSize: tam, lineHeight: inter, color: "transparent",
                    WebkitTextStroke: `${2 * u}px ${alfa(e.acento, 0.6 * (1 - eco) ** 1.4 * (k ? 0.5 : 1))}`, transform: `scale(${1 + eco * (0.05 + 0.07 * k)}, ${1 + eco * (0.16 + 0.2 * k)})` }}>{x}</div>
                )) : null}
                {x.split("").map((c, j) => {
                  const retraso = Math.abs(j - medio) * (0.1 / Math.max(medio, 1)) + i * 0.07;
                  const a = Math.max(0, g - 0.25) + retraso;
                  const k = va(t, a, a + 0.62, 0, 1, LLEGA);
                  
                  const x0 = medir(x.slice(0, j + 1), tam, l) - medir(c, tam, l);
                  const px = (x0 + medir(c, tam, l) / 2) / w;
                  const s = e.adios((1 - Math.abs(px - 0.5) * 2) * 3);   // se va de los bordes al centro
                  const brillo = Math.max(0, 1 - Math.abs(px - barrido) * 5.2);
                  const lejos = 1 - k;
                  return (
                    <span key={j} style={{ position: "absolute", left: x0 - 0.12 * tam, top: -0.3 * tam, padding: `${0.3 * tam}px ${0.12 * tam}px`, fontFamily: l.fuente, fontWeight: l.peso, fontSize: tam, lineHeight: inter,
                      whiteSpace: "pre", opacity: Math.min(1, k * 1.8) * (1 - s), color: "transparent", WebkitBackgroundClip: "text", backgroundClip: "text",
                      backgroundImage: `linear-gradient(178deg, ${mezcla(e.color, "#ffffff", 0.35 + brillo * 0.65)} 26%, ${mezcla(e.color, brillo > 0 ? "#ffffff" : e.color, brillo * 0.8)} 52%, ${mezcla(e.color, e.acento, 0.8 * (1 - brillo))} 88%)`,
                      transform: `translate(${(px - 0.5) * w * lejos * 0.55 + (px - 0.5) * s * 90 * u}px, ${lejos * 34 * u - s * 26 * u}px) scale(${1 + lejos * 1.15 + s * 0.06}) rotateX(${lejos * -38}deg)`,
                      filter: borroso(lejos * 26 * u + s * 16 * u) }}>{c}</span>
                  );
                })}
              </div>
            );
          })}
        </div>
      </Marco>
      {p.silueta ? <OffthreadVideo src={staticFile(p.silueta)} muted transparent playbackRate={e.fps / e.real}
        style={{ position: "absolute", width: "100%", height: "100%", objectFit: "cover" }} /> : null}
    </AbsoluteFill>
  );
};
