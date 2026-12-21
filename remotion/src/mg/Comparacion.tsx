// Dos lados: el primero ocupa todo el panel; cuando se nombra el segundo, su color avanza con un corte en diagonal y toma su mitad.
import React from "react";
import { ajustar, alfa, borroso, CINE, Letra, LLEGA, Marco, mezcla, PropsAnim, Punto, Renglones, tinta, useEscena, va } from "./lienzo";

export type PropsComparacion = PropsAnim & { izquierda?: Punto; derecha?: Punto; entre?: string; gana?: "izquierda" | "derecha" };

export const Comparacion: React.FC<PropsComparacion> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja } = e;
  const lados = [p.izquierda ?? { titulo: "" }, p.derecha ?? { titulo: "" }];
  const [t1, t2] = e.tiempos(2);
  const apilado = e.vertical || Boolean(e.lado);
  const w = Math.min(caja.w, apilado ? 904 * u : 1500 * u);
  const tit = p.texto ? ajustar(p.texto, { fuente: e.titulos, peso: e.peso, aire: -0.015 }, w, 70 * u, 2, Infinity, 1.08) : null;
  const ht = tit ? tit.alto + 36 * u : 0;
  const lt: Letra = { fuente: e.titulos, peso: e.peso, aire: -0.018 }, ld: Letra = { fuente: e.cuerpo, peso: 400 };
  const sesgo = (apilado ? 46 : 62) * u;                       // media inclinación de la diagonal
  const util = apilado ? w - 130 * u : w / 2 - 2 * sesgo - 60 * u;
  const q = lados.map((x) => {
    const a = ajustar(x.titulo, lt, util, 98 * u, apilado ? 2 : 3, Infinity, 1.05);
    const b = x.detalle ? ajustar(x.detalle, ld, util, 43 * u, 3, Infinity, 1.3) : null;
    return { a, b, h: a.alto + (b ? b.alto + 16 * u : 0) };
  });
  const mayor = Math.max(...q.map((x) => x.h));
  const h = apilado ? 2 * (mayor + 2 * sesgo + 70 * u) : Math.max(mayor + 170 * u, 420 * u);
  const total = ht + h;
  const y = e.ubicar(total), x = caja.x + (caja.w - w) / 2;
  const a = Math.max(0, t1 - 0.26);
  const k = va(t, a, a + 0.75, 0, 1, LLEGA);
  const corte = va(t, t2 - 0.3, t2 + 0.42, 0, 1, (z) => 1 - Math.pow(1 - z, 4));
  const s = e.adios(0);
  const hoy = apilado ? h * (0.62 + 0.38 * corte) : h, ancho = apilado ? w : w * (0.62 + 0.38 * corte);
  const L = apilado ? hoy : ancho;
  const c = L + 2 * sesgo - (L / 2 + 2 * sesgo) * corte;        // dónde va la diagonal
  const poli = (lado: 0 | 1, aire = 0) => {
    const a0 = c - sesgo + (lado ? aire : -aire), a1 = c + sesgo + (lado ? aire : -aire);
    const pts = apilado
      ? lado ? [[0, a1], [ancho, a0], [ancho, hoy + 9], [0, hoy + 9]] : [[0, 0], [ancho, 0], [ancho, a0], [0, a1]]
      : lado ? [[a1, 0], [ancho + 9, 0], [ancho + 9, hoy], [a0, hoy]] : [[0, 0], [a1, 0], [a0, hoy], [0, hoy]];
    return `polygon(${pts.map(([i, j]) => `${i}px ${j}px`).join(",")})`;
  };
  const gana = p.gana === "izquierda" ? 0 : 1;
  const barre = va(t, t2 + 0.02, t2 + 0.95, 0, 1, (z) => z);
  const ang = apilado ? Math.atan2(-2 * sesgo, ancho) : Math.atan2(hoy, -2 * sesgo);
  const largo = apilado ? Math.hypot(ancho, 2 * sesgo) : Math.hypot(hoy, 2 * sesgo);
  return (
    <Marco e={e} y={y} h={total} velo={0.85}>
      {tit ? <div style={{ position: "absolute", left: x, top: y, width: w }}>
        <Renglones e={e} r={tit.renglones} tam={tit.tam} l={{ fuente: e.titulos, peso: e.peso, aire: -0.015 }} inter={1.08} ini={Math.max(0, e.golpe - 0.24)} color={e.color} sale={s} alinea="center" /></div> : null}
      <div style={{ position: "absolute", left: x + (w - ancho) / 2, top: y + ht + (h - hoy) / 2, width: ancho, height: hoy, borderRadius: 42 * u, overflow: "hidden",
        opacity: Math.min(1, k * 2) * (1 - s), filter: borroso((1 - k) * 16 * u + s * 12 * u),
        transform: `translateY(${(1 - k) * 150 * u - s * 50 * u}px) scale(${0.86 + 0.14 * k - s * 0.05}) rotateX(${(1 - k) * -26}deg) rotateY(${(1 - k) * 9}deg)`,
        boxShadow: `0 ${34 * u}px ${90 * u}px rgba(0,0,0,.46), 0 ${6 * u}px ${18 * u}px rgba(0,0,0,.3)` }}>
        {lados.map((d, i) => {
          const vivo = i === gana;
          const fondo = vivo ? e.acento : e.superficie;
          const letra = vivo ? tinta(e.acento, e.superficie, e.color, "#120D0C") : e.color;
          const ini = i ? t2 - 0.12 : a + 0.12;
          const r = q[i];
          // el texto del primer lado se corre a su mitad mientras avanza el segundo
          const libre = c - sesgo;
          const cy = apilado ? (i ? (c + hoy) / 2 + 2 * u : Math.min(hoy, c) / 2) : hoy / 2;
          const cxl = apilado ? ancho / 2 : i ? (c + ancho) / 2 : Math.min(ancho, Math.max(libre + sesgo, 0)) / 2;
          const apaga = !vivo && i === 0 ? corte * 0.28 : 0;
          return (
            <div key={i} style={{ position: "absolute", inset: 0, clipPath: poli(i as 0 | 1), background: `linear-gradient(${i ? 160 : 140}deg, ${alfa(mezcla(fondo, "#ffffff", 0.12), vivo ? 1 : 0.97)}, ${alfa(fondo, vivo ? 1 : 0.97)} 55%, ${alfa(mezcla(fondo, "#000000", 0.16), vivo ? 1 : 0.97)})` }}>
              <div style={{ position: "absolute", left: cxl - util / 2, width: util, top: cy - r.h / 2, opacity: 1 - apaga }}>
                <Renglones e={e} r={r.a.renglones} tam={r.a.tam} l={lt} inter={1.05} ini={ini} color={letra} alinea="center" sombra={false} />
                {r.b ? <div style={{ marginTop: 16 * u, opacity: 0.86 }}><Renglones e={e} r={r.b.renglones} tam={r.b.tam} l={ld} inter={1.3} ini={ini + 0.14} color={letra} alinea="center" sombra={false} /></div> : null}
              </div>
            </div>
          );
        })}
        {/* la costura: un filo de luz que recorre la diagonal */}
        {corte > 0.01 ? <div style={{ position: "absolute", left: apilado ? 0 : c + sesgo, top: apilado ? c + sesgo : 0, width: largo, height: 5 * u, marginTop: -2.5 * u, transformOrigin: "0 50%", transform: `rotate(${ang}rad)`,
          background: `linear-gradient(90deg, rgba(255,255,255,.28), rgba(255,255,255,.28)), linear-gradient(90deg, transparent ${barre * 150 - 50}%, #fff ${barre * 150 - 25}%, transparent ${barre * 150}%)` }} /> : null}
        <div style={{ position: "absolute", inset: 0, borderRadius: 42 * u, boxShadow: `inset 0 ${1.6 * u}px 0 rgba(255,255,255,.22), inset 0 0 0 ${1.2 * u}px rgba(255,255,255,.08)` }} />
      </div>
      {p.entre ? (() => {
        const z = va(t, t2 + 0.05, t2 + 0.6), d = 112 * u;
        const aj = ajustar(p.entre, { fuente: e.titulos, peso: 800 }, d * 0.66, 44 * u, 1);
        return <div style={{ position: "absolute", left: x + w / 2 - d / 2, top: y + ht + h / 2 - d / 2, width: d, height: d, borderRadius: d, background: e.color, color: tinta(e.color, e.superficie, "#ffffff"), display: "flex", alignItems: "center", justifyContent: "center",
          fontFamily: e.titulos, fontWeight: 800, fontSize: aj.tam, opacity: Math.min(1, z * 2) * (1 - s), transform: `scale(${z * (1 - s * 0.3)}) rotate(${(1 - z) * -90}deg)`, boxShadow: `0 ${10 * u}px ${34 * u}px rgba(0,0,0,.4)` }}>{p.entre}</div>;
      })() : null}
    </Marco>
  );
};
