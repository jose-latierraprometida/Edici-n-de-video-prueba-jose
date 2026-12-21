// Una frase que se escribe con la voz: cada palabra aparece cuando se dice, encendida, y luego se asienta.
import React from "react";
import { ajustar, borroso, Letra, LLEGA, Marco, medir, mezcla, PropsAnim, Renglones, useEscena, va } from "./lienzo";

export type PropsCita = PropsAnim & { resaltar?: string[]; comillas?: boolean };
const clave = (x: string) => x.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

export const Cita: React.FC<PropsCita> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g } = e;
  const l: Letra = { fuente: e.titulos, peso: p.peso || 700, aire: -0.018 };
  const w = Math.min(caja.w, e.vertical ? 900 * u : 1380 * u);
  const inter = 1.16;
  const con = p.comillas !== false;
  const hq = con ? 128 * u : 0;
  const aut = p.subtexto ? ajustar(p.subtexto, { fuente: e.cuerpo, peso: 500 }, w - 90 * u, 40 * u, 2) : null;
  const q = ajustar(p.texto || "", l, w, (e.vertical ? 108 : 104) * u, e.vertical ? 8 : 5, caja.y1 - caja.y0 - hq - (aut ? aut.alto + 46 * u : 0), inter);
  const total = hq + q.alto + (aut ? aut.alto + 46 * u : 0);
  const y = e.ubicar(total), x = caja.x + (caja.w - Math.min(w, Math.max(q.ancho, 1))) / 2;
  const n = (p.texto || "").trim().split(/\s+/).length;
  const T = Array.from({ length: n }, (_, i) => p.tiempos?.[i] ?? g + i * 0.24);
  const fuerte = new Set((p.resaltar ?? []).flatMap((z) => z.split(/\s+/)).map(clave));
  const kq = va(t, Math.max(0, g - 0.26), g + 0.5), sq = e.adios(0);
  const esp = medir(" ", q.tam, l);
  let i = -1;
  return (
    <Marco e={e} y={y} h={total} x={x} w={q.ancho} velo={1}>
      {con ? <div style={{ position: "absolute", left: x - 6 * u, top: y - 14 * u, height: hq, width: 260 * u, overflow: "hidden" }}>
        <svg width={132 * u} height={104 * u} viewBox="0 0 132 104" style={{ opacity: Math.min(1, kq * 1.6) * (1 - sq), transform: `translateY(${(1 - kq) * 110 * u - sq * 30 * u}px)` }}>
          {[0, 70].map((dx, j) => <path key={j} transform={`translate(${dx + (1 - kq) * j * 40} 0)`} fill={e.acento} d="M52 4 C24 12 4 36 4 68 C4 88 16 100 32 100 C47 100 58 89 58 75 C58 61 48 51 35 51 C32 51 29 51.500 27 52.500 C30 37 41 24 57 17 Z" />)}
        </svg></div> : null}
      {q.renglones.map((r, k) => {
        let cx = 0;
        return r.split(" ").map((pal) => {
          i++;
          const a = T[i] - 0.1;
          const v = va(t, a, a + 0.5, 0, 1, LLEGA);
          const izq = cx;
          cx += medir(pal, q.tam, l) + esp;
          if (t < a) return null;
          const s = e.adios(k);
          const marca = fuerte.has(clave(pal));
          const encendida = 1 - va(t, T[i] + 0.22, T[i] + 0.95, 0, 1);
          return (
            <span key={i} style={{ position: "absolute", left: x + izq, top: y + hq + k * q.tam * inter, fontFamily: l.fuente, fontWeight: l.peso, fontSize: q.tam, lineHeight: inter, letterSpacing: `${l.aire}em`, whiteSpace: "pre",
              color: marca ? e.acento : mezcla(e.color, e.acento, encendida * 0.9), opacity: Math.min(1, v * 1.7) * (1 - s), filter: borroso((1 - v) * 13 * u + s * 10 * u), transformOrigin: "50% 80%",
              transform: `translateY(${(1 - v) * 34 * u - s * 26 * u}px) scale(${1 + (1 - v) * 0.16})`, textShadow: `0 ${2 * u}px ${24 * u}px rgba(0,0,0,.5)` }}>{pal}</span>
          );
        });
      })}
      {aut ? (() => {
        const a = T[n - 1] + 0.15, k = va(t, a, a + 0.7), s = e.adios(3);
        return <div style={{ position: "absolute", left: x, top: y + total - aut.alto }}>
          <div style={{ position: "absolute", left: 0, top: aut.tam * 0.52, width: 62 * u, height: 4 * u, borderRadius: 4 * u, background: e.acento, transform: `scaleX(${k * (1 - s)})`, transformOrigin: "0 50%" }} />
          <div style={{ position: "absolute", left: 86 * u }}><Renglones e={e} r={aut.renglones} tam={aut.tam} l={{ fuente: e.cuerpo, peso: 500 }} ini={a + 0.12} color={mezcla(e.color, e.acento, 0.35)} sale={s} /></div>
        </div>;
      })() : null}
    </Marco>
  );
};
