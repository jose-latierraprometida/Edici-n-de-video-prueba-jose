// El camino: una línea de luz avanza hasta la siguiente parada justo cuando se nombra ese paso.
import React from "react";
import { ajustar, alfa, borroso, CINE, Letra, Marco, mezcla, PropsAnim, Punto, Renglones, tinta, useEscena, va } from "./lienzo";
import { cae, rebote } from "../piezas/comun";

export type PropsPasos = PropsAnim & { pasos?: Punto[]; numerar?: boolean };

export const Pasos: React.FC<PropsPasos> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g } = e;
  const L = p.pasos ?? [], n = Math.max(L.length, 1);
  const T = e.tiempos(L.length);
  const baja = e.vertical || Boolean(e.lado);
  const lt: Letra = { fuente: e.titulos, peso: e.peso, aire: -0.015 }, ld: Letra = { fuente: e.cuerpo, peso: 400 };
  const w = Math.min(caja.w, (baja ? 900 : 1640) * u), x = caja.x + (caja.w - w) / 2;
  const tit = p.texto ? ajustar(p.texto, { ...lt }, w, 92 * u, 2, Infinity, 1.06) : null;
  const ht = tit ? tit.alto + (baja ? 16 : 48) * u : 0;
  const R = 48 * u, onda = (baja ? 32 : 36) * u;
  const col = 2 * R + 2 * onda + 34 * u, paso = w / n;
  const montar = (z: number) => L.map((q) => {
    const a = ajustar(q.titulo, lt, baja ? w - col : paso - 34 * u, (baja ? 72 : 56) * u * z, baja ? 2 : 3, Infinity, 1.08);
    const b = q.detalle ? ajustar(q.detalle, ld, baja ? w - col : paso - 34 * u, (baja ? 42 : 38) * u * z, 3, Infinity, 1.26) : null;
    return { a, b, h: a.alto + (b ? b.alto + 8 * u : 0) };
  });
  let z = 1, q = montar(1);
  const filas = () => q.map((k) => Math.max(k.h, 2 * R) + 96 * u * z);
  const alto = () => ht + (baja ? filas().reduce((a, b) => a + b, 0) : 2 * R + 2 * onda + 30 * u + Math.max(0, ...q.map((k) => k.h)));
  while (alto() > caja.y1 - caja.y0 && z > 0.4) { z -= 0.05; q = montar(z); }
  const h = alto(), y = e.ubicar(h);
  // paradas sobre una onda suave
  let acum = y + ht;
  const N = L.map((_, i) => {
    if (!baja) return { x: x + paso * (i + 0.5), y: y + ht + R + onda + (i % 2 ? 1 : -1) * onda };
    const f = filas()[i], c = { x: x + R + onda + (i % 2 ? 1 : -1) * onda, y: acum + f / 2 };
    acum += f;
    return c;
  });
  const curva = (i: number, v: number) => {
    const A = N[i], B = N[i + 1], c = (1 - Math.cos(Math.PI * v)) / 2;
    return baja ? { x: A.x + (B.x - A.x) * c, y: A.y + (B.y - A.y) * v } : { x: A.x + (B.x - A.x) * v, y: A.y + (B.y - A.y) * c };
  };
  const via = (hasta: (i: number) => number) => {
    const pts = N.length ? [N[0]] : [];
    for (let i = 0; i + 1 < N.length; i++) {
      const v = hasta(i);
      for (let j = 1; j <= 24 && v > 0; j++) pts.push(curva(i, (v * j) / 24));
      if (v < 1) break;
    }
    return pts;
  };
  const texto = (pts: { x: number; y: number }[]) => pts.map((c, i) => `${i ? "L" : "M"}${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");
  const nace = Math.max(0, g - 0.25);
  const mapa = via((i) => va(t, nace + i * 0.08, nace + 0.5 + i * 0.08));
  const luzV = via((i) => va(t, Math.max(T[i] + 0.12, T[i + 1] - 0.75), T[i + 1] - 0.02, 0, 1, CINE));
  const punta = luzV[luzV.length - 1];
  const viaja = N.length > 1 && t > T[0] && t < T[T.length - 1];
  const s = e.adios(0);
  return (
    <Marco e={e} y={y} h={h} x={x} w={w} velo={1}>
      {tit ? <div style={{ position: "absolute", left: x, width: w, top: y }}>
        <Renglones e={e} r={tit.renglones} tam={tit.tam} l={lt} inter={1.06} ini={nace} color={e.color} sale={s} alinea={baja ? "left" : "center"} /></div> : null}
      <svg width={e.W} height={e.H} style={{ position: "absolute", left: 0, top: 0, opacity: 1 - s, filter: borroso(s * 8 * u) }}>
        <path d={texto(mapa)} fill="none" stroke={alfa(e.color, 0.34)} strokeWidth={4 * u} strokeLinecap="round" strokeDasharray={`${0.1} ${14 * u}`} />
        {luzV.length > 1 ? <>
          <path d={texto(luzV)} fill="none" stroke={alfa(e.acento, 0.5)} strokeWidth={20 * u} strokeLinecap="round" style={{ filter: `blur(${10 * u}px)` }} />
          <path d={texto(luzV)} fill="none" stroke={e.acento} strokeWidth={8 * u} strokeLinecap="round" strokeLinejoin="round" /></> : null}
        {viaja && punta ? <><circle cx={punta.x} cy={punta.y} r={26 * u} fill={alfa(e.acento, 0.55)} style={{ filter: `blur(${9 * u}px)` }} /><circle cx={punta.x} cy={punta.y} r={10 * u} fill="#fff" /></> : null}
        {N.map((c, i) => {
          const k = rebote(t, T[i] - 0.12, 0.5, 1.7), on = cae(t, T[i], 0.3), pre = va(t, nace + 0.1 + i * 0.08, nace + 0.5 + i * 0.08);
          return <g key={i}>
            {t < T[i] ? <circle cx={c.x} cy={c.y} r={11 * u * pre} fill={mezcla(e.superficie, e.color, 0.55)} /> : null}
            {t >= T[i] ? <circle cx={c.x} cy={c.y} r={R + (1 - on) * 54 * u} fill="none" stroke={alfa(e.acento, on * 0.75)} strokeWidth={4 * u} /> : null}
            {k > 0 ? <><circle cx={c.x} cy={c.y} r={R * k + 7 * u} fill={alfa(e.superficie, 0.9)} /><circle cx={c.x} cy={c.y} r={R * k} fill={e.acento} />
              {p.numerar !== false ? <text x={c.x} y={c.y} dy="0.35em" textAnchor="middle" fontFamily={e.titulos} fontWeight={900} fontSize={48 * u * Math.min(k, 1)} fill={tinta(e.acento, e.superficie, "#ffffff")}>{i + 1}</text>
                : <circle cx={c.x} cy={c.y} r={R * 0.34 * k} fill={tinta(e.acento, e.superficie, "#ffffff")} />}</> : null}
          </g>;
        })}
      </svg>
      {L.map((_, i) => {
        const r = q[i], ini = T[i] - 0.16, sa = e.adios(i);
        const activo = i + 1 < L.length ? 1 - va(t, T[i + 1] - 0.2, T[i + 1] + 0.3, 0, 1, CINE) : 1;
        const caja2 = baja ? { left: x + col, top: N[i].y - r.h / 2, width: w - col } : { left: N[i].x - paso / 2 + 17 * u, top: y + ht + 2 * R + 2 * onda + 30 * u, width: paso - 34 * u };
        return <div key={i} style={{ position: "absolute", ...caja2, opacity: 0.68 + 0.32 * activo }}>
          <Renglones e={e} r={r.a.renglones} tam={r.a.tam} l={lt} inter={1.08} ini={ini} color={e.color} sale={sa} alinea={baja ? "left" : "center"} />
          {r.b ? <div style={{ marginTop: 8 * u }}><Renglones e={e} r={r.b.renglones} tam={r.b.tam} l={ld} inter={1.26} ini={ini + 0.14} color={mezcla(e.color, e.acento, 0.3)} sale={sa} alinea={baja ? "left" : "center"} /></div> : null}
        </div>;
      })}
    </Marco>
  );
};
