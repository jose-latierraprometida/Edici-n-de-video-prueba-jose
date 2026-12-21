// Un número que rueda como un contador mecánico y se clava dígito por dígito, con su unidad y una línea de contexto.
import React from "react";
import { ajustar, Estela, Letra, Marco, medir, mezcla, numero, PropsAnim, Renglones, useEscena, va } from "./lienzo";
import { cae } from "../piezas/comun";

export type PropsCifra = PropsAnim & { valor?: number; prefijo?: string; sufijo?: string; decimales?: number };
const freno = (x: number) => 1 - Math.pow(1 - x, 3.4);

export const Cifra: React.FC<PropsCifra> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g } = e;
  const l: Letra = { fuente: e.titulos, peso: p.peso || 900, aire: -0.02 };
  const cuerpo = numero(p.valor ?? 0, p.decimales ?? 0);
  const signos = [...(p.prefijo || "")].map((c) => ({ c, rueda: false })).concat([...cuerpo].map((c) => ({ c, rueda: /\d/.test(c) })), [...(p.sufijo || "")].map((c) => ({ c, rueda: false })));
  const anchoDig = Math.max(..."0123456789".split("").map((d) => medir(d, 1, l)));
  const anchos = signos.map((s) => (s.rueda ? anchoDig : medir(s.c, 1, l)));
  const suma = anchos.reduce((a, b) => a + b, 0);
  const wMax = Math.min(caja.w, e.vertical ? 940 * u : e.lado ? caja.w : 1250 * u);
  const tam = Math.min((e.vertical ? 430 : 400) * u, wMax / suma);
  const uni = p.texto ? ajustar(p.texto, { fuente: e.titulos, peso: 700, aire: -0.01 }, wMax, 86 * u, 2) : null;
  const ctx = p.subtexto ? ajustar(p.subtexto, { fuente: e.cuerpo, peso: 400 }, wMax * 0.9, 46 * u, 2, Infinity, 1.3) : null;
  const alto = tam * 1.0;
  const total = alto + (uni ? uni.alto + 10 * u : 0) + 44 * u + (ctx ? ctx.alto : 0);
  const y = e.ubicar(total);
  const cx = caja.x + caja.w / 2;
  const ini = Math.max(0, g - 0.3);
  const digitos = signos.filter((s) => s.rueda).length;
  const clava = (j: number) => g + 0.42 + j * (0.4 / Math.max(digitos - 1, 1));
  const fin = clava(digitos - 1);
  const s = e.adios(0);
  let x = cx - (suma * tam) / 2, d = -1;
  const late = 1 + cae(t, fin, 0.09) * 0.022;
  return (
    <Marco e={e} y={y} h={total} velo={1}>
      <div style={{ position: "absolute", inset: 0, transformOrigin: `${cx}px ${y + alto / 2}px`, transform: `scale(${late * (1 - s * 0.05)}) translateY(${-s * 40 * u}px)`, opacity: 1 - s, filter: `drop-shadow(0 ${8 * u}px ${30 * u}px rgba(0,0,0,.4))${s > 0 ? ` blur(${s * 14 * u}px)` : ""}` }}>
        {signos.map((sg, i) => {
          const w = anchos[i] * tam, izq = x;
          x += w;
          const base: React.CSSProperties = { fontFamily: l.fuente, fontWeight: l.peso, fontSize: tam, lineHeight: 1, textAlign: "center", width: w, height: tam * 1.0 };
          const relleno = (bri: number): React.CSSProperties => ({ color: "transparent", WebkitBackgroundClip: "text", backgroundClip: "text",
            backgroundImage: `linear-gradient(180deg, ${mezcla(e.color, "#ffffff", 0.5 + bri * 0.5)} 18%, ${mezcla(e.color, "#ffffff", bri)} 50%, ${mezcla(e.color, e.acento, 0.85 * (1 - bri))} 92%)` });
          if (!sg.rueda) {
            const k = va(t, ini + 0.12 + (d + 1) * 0.05, ini + 0.75 + (d + 1) * 0.05);
            return <div key={i} style={{ ...base, position: "absolute", left: izq, top: y, color: i < (p.prefijo || "").length || i >= signos.length - (p.sufijo || "").length ? e.acento : e.color, opacity: k, whiteSpace: "pre",
              transform: `translateY(${(1 - k) * 46 * u}px) scale(${0.7 + 0.3 * k})` }}>{sg.c}</div>;
          }
          d++;
          const vueltas = 9 + d * 7, a = ini + d * 0.03, b = clava(d);
          const pos = (z: number) => Number(sg.c) + vueltas * (freno(va(z, a, b, 0, 1, (q) => q)) - 1);
          const v = Math.abs(pos(t + 0.5 / e.real) - pos(t - 0.5 / e.real));
          const q = pos(t), piso = Math.floor(q), res = q - piso;
          const id = `cifra${i}`;
          const difu = Math.min(v * tam * 0.16, tam * 0.16);
          const entra = va(t, a, a + 0.28);
          const bri = cae(t, b, 0.16);
          return (
            <div key={i} style={{ position: "absolute", left: izq - 0.04 * tam, width: w + 0.08 * tam, top: y - 0.16 * tam, height: tam * 1.32, overflow: "hidden", opacity: entra,
              WebkitMaskImage: "linear-gradient(transparent 1%, #000 15%, #000 85%, transparent 99%)" }}>
              <Estela id={id} y={difu} />
              <div style={{ position: "absolute", left: 0.04 * tam, top: 0.16 * tam, filter: difu > 0.4 ? `url(#${id})` : undefined }}>
                {[0, 1].map((h) => (
                  <div key={h} style={{ ...base, position: "absolute", left: 0, top: 0, paddingBottom: 0.1 * tam, ...relleno(bri), transform: `translateY(${(h - res) * tam * 1.16}px)` }}>{(((piso + h) % 10) + 10) % 10}</div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
      {uni ? <div style={{ position: "absolute", left: cx - wMax / 2, width: wMax, top: y + alto + 10 * u }}>
        <Renglones e={e} r={uni.renglones} tam={uni.tam} l={{ fuente: e.titulos, peso: 700, aire: -0.01 }} ini={g + 0.02} color={e.color} sale={e.adios(1)} alinea="center" /></div> : null}
      <div style={{ position: "absolute", left: cx - 150 * u, width: 300 * u, top: y + alto + (uni ? uni.alto + 10 * u : 0) + 20 * u, height: 4 * u, borderRadius: 4 * u,
        background: `linear-gradient(90deg, transparent, ${e.acento} 22%, ${e.acento} 78%, transparent)`, transform: `scaleX(${va(t, g, fin + 0.15) * (1 - e.adios(1))})` }} />
      {ctx ? <div style={{ position: "absolute", left: cx - wMax / 2, width: wMax, top: y + total - ctx.alto }}>
        <Renglones e={e} r={ctx.renglones} tam={ctx.tam} l={{ fuente: e.cuerpo, peso: 400 }} inter={1.3} ini={g + 0.3} color={mezcla(e.color, e.acento, 0.35)} sale={e.adios(2)} alinea="center" /></div> : null}
    </Marco>
  );
};
