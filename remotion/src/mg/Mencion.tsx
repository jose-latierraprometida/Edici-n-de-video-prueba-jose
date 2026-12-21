// Nombre de una persona, lugar o marca. Con imagen: el retrato aparece, un aro se dibuja a su alrededor y la placa se abre.
// Sin imagen: solo tipografía, con una línea que se traza.
import React from "react";
import { Img, staticFile } from "remotion";
import { ajustar, borroso, Letra, LLEGA, Marco, mezcla, Panel, PropsAnim, Renglones, useEscena, va } from "./lienzo";
import { rebote } from "../piezas/comun";

export type PropsMencion = PropsAnim & { imagen?: string; ajuste?: "cubrir" | "contener" };

export const Mencion: React.FC<PropsMencion> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g } = e;
  const l: Letra = { fuente: e.titulos, peso: e.peso, aire: -0.02 }, lr: Letra = { fuente: e.cuerpo, peso: 500, aire: 0.01 };
  const a = Math.max(0, g - 0.26);
  const s = e.adios(0), s1 = e.adios(3);
  if (!p.imagen) {
    const n = ajustar(p.texto || "", l, caja.w, 128 * u, 2, Infinity, 1.02);
    const r = p.subtexto ? ajustar(p.subtexto, lr, caja.w, 44 * u, 2) : null;
    const h = n.alto + 34 * u + (r ? r.alto + 22 * u : 0), w = Math.max(n.ancho, r?.ancho ?? 0);
    const y = e.ubicar(h), x = e.vertical || e.zona !== "abajo" ? caja.x + (caja.w - w) / 2 : caja.x;
    const k = va(t, a, a + 0.8);
    return (
      <Marco e={e} y={y} h={h} x={x} w={w} velo={1}>
        <div style={{ position: "absolute", left: x, top: y, width: w }}>
          <Renglones e={e} r={n.renglones} tam={n.tam} l={l} inter={1.02} ini={a} color={e.color} sale={s} />
          <div style={{ height: 7 * u, width: w, margin: `${20 * u}px 0 ${22 * u}px`, borderRadius: 7 * u, background: `linear-gradient(90deg, ${e.acento}, ${mezcla(e.acento, "#ffffff", 0.4)})`,
            transform: `scaleX(${k * (1 - s)})`, transformOrigin: s > 0 ? "100% 50%" : "0 50%" }} />
          {r ? <Renglones e={e} r={r.renglones} tam={r.tam} l={lr} ini={a + 0.28} color={mezcla(e.color, e.acento, 0.5)} sale={s1} /> : null}
        </div>
      </Marco>
    );
  }
  const D = 236 * u, pad = 26 * u, sep = 34 * u, fin = 62 * u;
  const wt = Math.min(caja.w, 1080 * u) - D - 2 * pad - sep - fin;
  const uno = ajustar(p.texto || "", l, wt, 84 * u, 1, Infinity, 1.04);
  const n = uno.tam > 58 * u ? uno : ajustar(p.texto || "", l, wt, 84 * u, 2, Infinity, 1.04);
  const r = p.subtexto ? ajustar(p.subtexto, lr, wt, 38 * u, 2, Infinity, 1.2) : null;
  const ht = n.alto + (r ? r.alto + 12 * u : 0);
  const h = D + 2 * pad, w = D + 2 * pad + sep + Math.max(n.ancho, r?.ancho ?? 0) + fin;
  const y = e.ubicar(h), x = !e.vertical && e.zona === "abajo" ? caja.x : caja.x + (caja.w - w) / 2;
  const b = rebote(t, a, 0.6, 1.5);
  const abre = va(t, a + 0.16, a + 0.95, 0, 1, LLEGA) * (1 - s1);
  const wHoy = h + (w - h) * abre;
  // el conjunto nace centrado y se abre hacia los dos lados
  const corre = !e.vertical && e.zona === "abajo" ? 0 : (w - wHoy) / 2;
  const aro = va(t, a + 0.1, a + 1.0);
  const R = D / 2 + 9 * u, C = 2 * Math.PI * R;
  return (
    <Marco e={e} y={y} h={h} x={x} w={w} velo={0.45}>
      <div style={{ position: "absolute", left: x + corre, top: y, width: wHoy, height: h, opacity: 1 - va(s1, 0.6, 1, 0, 1, (z) => z) }}>
        <Panel e={e} w={wHoy} h={h} radio={h / 2} opaco={0.95} brillo={va(t, g + 0.35, g + 1.2, 0, 1, (z) => z)} estilo={{ opacity: va(t, a, a + 0.2), transform: `scale(${Math.min(b, 1.06)})`, transformOrigin: `${h / 2}px 50%` }}>
          <div style={{ position: "absolute", left: h + sep - pad, top: (h - ht) / 2 }}>
            <Renglones e={e} r={n.renglones} tam={n.tam} l={l} inter={1.04} ini={a + 0.24} color={e.color} sale={s} sombra={false} />
            {r ? <div style={{ marginTop: 12 * u }}><Renglones e={e} r={r.renglones} tam={r.tam} l={lr} inter={1.2} ini={a + 0.4} color={e.acento} sale={s} sombra={false} /></div> : null}
          </div>
        </Panel>
        <div style={{ position: "absolute", left: pad, top: pad, width: D, height: D, transform: `scale(${b}) rotate(${(1 - va(t, a, a + 0.7)) * -24}deg)` }}>
          <div style={{ position: "absolute", inset: 0, borderRadius: D, overflow: "hidden", background: p.ajuste === "contener" ? e.color : e.superficie, filter: borroso((1 - va(t, a, a + 0.35)) * 14 * u) }}>
            <Img src={staticFile(p.imagen)} style={{ width: "100%", height: "100%", objectFit: p.ajuste === "contener" ? "contain" : "cover", padding: p.ajuste === "contener" ? D * 0.16 : 0, boxSizing: "border-box",
              transform: `scale(${1.34 - 0.24 * va(t, a, a + 1.1) - 0.04 * va(t, 0, e.dur, 0, 1, (z) => z)})` }} />
          </div>
        </div>
        <svg width={h} height={h} style={{ position: "absolute", left: 0, top: 0, overflow: "visible", opacity: va(t, a + 0.1, a + 0.2), transform: `scale(${b}) rotate(${-90 + aro * 40}deg)` }}>
          <circle cx={h / 2} cy={h / 2} r={R} fill="none" stroke={e.acento} strokeWidth={5 * u} strokeLinecap="round" strokeDasharray={`${C * aro} ${C}`} />
        </svg>
      </div>
    </Marco>
  );
};
