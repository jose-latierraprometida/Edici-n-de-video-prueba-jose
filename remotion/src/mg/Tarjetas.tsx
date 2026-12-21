// Lista numerada: cada tarjeta entra cuando se nombra. La que se está diciendo va encendida con el color de la marca;
// al llegar la siguiente, se apaga y le deja el foco.
import React from "react";
import { ajustar, alfa, borroso, CINE, Letra, LLEGA, Marco, mezcla, Panel, PropsAnim, Punto, Renglones, tinta, useEscena, va } from "./lienzo";
import { rebote } from "../piezas/comun";

export type PropsTarjetas = PropsAnim & { items?: Punto[]; numerar?: boolean };

export const Tarjetas: React.FC<PropsTarjetas> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja } = e;
  const items = p.items ?? [];
  const n = items.length;
  const T = e.tiempos(n);
  const columna = e.vertical || Boolean(e.lado);
  const lt: Letra = { fuente: e.titulos, peso: e.peso, aire: -0.012 }, ld: Letra = { fuente: e.cuerpo, peso: 400 };
  const hueco = 20 * u;
  const conNumero = p.numerar !== false;
  const montar = (z: number) => {
    const w = columna ? Math.min(caja.w, 900 * u) : Math.min(556 * u, (caja.w - hueco * (n - 1)) / n);
    const col = conNumero ? 172 * u * z : 48 * u * z;
    const pad = 38 * u * z;
    const wt = columna ? w - col - pad : w - 2 * pad;
    const q = items.map((x) => {
      const a = ajustar(x.titulo, lt, wt, (columna ? 64 : 56) * u * z, columna ? 2 : 3);
      const b = x.detalle ? ajustar(x.detalle, ld, wt, 39 * u * z, 3, Infinity, 1.28) : null;
      return { a, b, h: a.alto + (b ? b.alto + 10 * u * z : 0) };
    });
    let hs = q.map((x) => (columna ? Math.max(x.h + 2 * pad * 0.86, 148 * u * z) : x.h + 2 * pad + (conNumero ? 128 * u * z : 0)));
    if (!columna) hs = hs.map(() => Math.max(...hs));
    const tit = p.texto ? ajustar(p.texto, { fuente: e.titulos, peso: e.peso, aire: -0.015 }, Math.min(caja.w, columna ? 900 * u : 1500 * u), 78 * u * z, 2, Infinity, 1.08) : null;
    return { w, col, pad, q, hs, tit, ht: tit ? tit.alto + 40 * u * z : 0, z };
  };
  let m = montar(1);
  const alto = (x: typeof m) => x.ht + (columna ? x.hs.reduce((a, b) => a + b, 0) + hueco * (n - 1) : x.hs[0] ?? 0);
  for (let z = 0.95; alto(m) > caja.y1 - caja.y0 && z > 0.35; z -= 0.05) m = montar(z);
  const H = alto(m);
  // lugar que ya ocupa cada tarjeta (0-1): el bloque se acomoda con suavidad cuando llega una nueva
  const sitio = T.map((x) => va(t, x - 0.36, x + 0.3, 0, 1, CINE));
  const ocupado = columna ? m.ht + m.hs.reduce((a, h, i) => a + (h + (i ? hueco : 0)) * sitio[i], 0) : H;
  const fijo = e.ubicar(H);
  const y0 = e.zona === "abajo" ? caja.y1 - ocupado : e.zona === "centro" ? fijo + (H - ocupado) / 2 : fijo;
  const anchoFila = columna ? m.w : sitio.reduce((a, k, i) => a + (m.w + (i ? hueco : 0)) * k, 0);
  const x0 = caja.x + (caja.w - anchoFila) / 2;
  const xt = columna ? x0 : caja.x;
  let cae = 0;
  return (
    <Marco e={e} y={fijo} h={H} velo={0.85}>
      {m.tit ? <div style={{ position: "absolute", left: xt, top: y0, width: columna ? m.w : caja.w }}>
        <Renglones e={e} r={m.tit.renglones} tam={m.tit.tam} l={{ fuente: e.titulos, peso: e.peso, aire: -0.015 }} inter={1.08} ini={Math.max(0, e.golpe - 0.24)} color={e.color} sale={e.adios(0)} alinea={columna ? "left" : "center"} />
      </div> : null}
      {items.map((_, i) => {
        const a = T[i] - 0.24;
        const x = columna ? x0 : x0 + cae;
        const y = y0 + m.ht + (columna ? cae : 0);
        cae += ((columna ? m.hs[i] : m.w) + hueco) * sitio[i];
        if (t < a) return null;
        const k = va(t, a, a + 0.6, 0, 1, LLEGA);
        const r = rebote(t, a, 0.62, 1.15);
        const foco = va(t, a, a + 0.2) * (i + 1 < n ? 1 - va(t, T[i + 1] - 0.22, T[i + 1] + 0.18, 0, 1, CINE) : 1);
        const s = e.adios(i);
        const tono = mezcla(e.superficie, e.acento, foco);
        const letra = foco > 0.5 ? tinta(e.acento, e.superficie, e.color, "#120D0C") : e.color;
        const q = m.q[i];
        const num = 118 * u * m.z;
        return (
          <div key={i} style={{ position: "absolute", left: x, top: y, width: m.w, height: m.hs[i], transformStyle: "preserve-3d", transformOrigin: columna ? "50% 0%" : "50% 100%",
            opacity: Math.min(1, k * 2.4) * (1 - s), filter: borroso((1 - k) * 12 * u + s * 9 * u),
            transform: `translate3d(0, ${(1 - r) * 170 * u - s * 60 * u}px, ${(1 - k) * -420 * u + foco * 26 * u - (1 - foco) * 30 * u}px) rotateX(${(1 - r) * -46 + s * 14}deg)` }}>
            <Panel e={e} w={m.w} h={m.hs[i]} radio={32 * u * m.z} tono={tono} opaco={0.94 + 0.06 * foco} brillo={va(t, T[i] - 0.02, T[i] + 0.8, 0, 1, (z) => z)}>
              {conNumero ? <div style={{ position: "absolute", left: columna ? 0 : m.pad * 0.82, width: columna ? m.col : undefined, textAlign: "center", top: columna ? 0 : m.pad * 0.66, height: columna ? "100%" : num,
                display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
                <div style={{ fontFamily: e.titulos, fontWeight: 900, fontSize: num, lineHeight: 1, letterSpacing: "-0.05em", color: foco > 0.5 ? letra : e.acento, opacity: foco > 0.5 ? 1 : 0.92,
                  transform: `translateY(${(1 - va(t, a + 0.08, a + 0.66)) * 115}%)` }}>{i + 1}</div>
              </div> : null}
              <div style={{ position: "absolute", left: columna ? m.col : m.pad, top: columna ? (m.hs[i] - q.h) / 2 : m.pad + (conNumero ? 128 * u * m.z : 0) }}>
                <Renglones e={e} r={q.a.renglones} tam={q.a.tam} l={lt} ini={a + 0.1} color={letra} sombra={false} />
                {q.b ? <div style={{ marginTop: 10 * u * m.z, opacity: 0.84 }}>
                  <Renglones e={e} r={q.b.renglones} tam={q.b.tam} l={ld} inter={1.28} ini={a + 0.2} color={letra} sombra={false} /></div> : null}
              </div>
              <div style={{ position: "absolute", inset: 0, borderRadius: 32 * u * m.z, boxShadow: `inset 0 0 ${60 * u}px ${alfa("#ffffff", 0.16 * foco)}` }} />
            </Panel>
          </div>
        );
      })}
    </Marco>
  );
};
