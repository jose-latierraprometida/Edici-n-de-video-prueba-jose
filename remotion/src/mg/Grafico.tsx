// Gráfico de una serie: columnas que crecen o línea que se dibuja, cada dato cuando se nombra. Escala siempre desde cero.
import React from "react";
import { ajustar, alfa, borroso, CINE, Letra, LLEGA, Marco, mezcla, numero, Panel, PropsAnim, Renglones, useEscena, va } from "./lienzo";
import { cae } from "../piezas/comun";

export type Dato = { etiqueta: string; valor: number };
export type PropsGrafico = PropsAnim & { forma?: "barras" | "linea"; datos?: Dato[]; prefijo?: string; sufijo?: string; decimales?: number; resaltar?: string };

export const Grafico: React.FC<PropsGrafico> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g } = e;
  const D = p.datos ?? [], n = Math.max(D.length, 1);
  const T = e.tiempos(D.length);
  const linea = p.forma === "linea";
  const w = Math.min(caja.w, (e.vertical ? 904 : 1300) * u), pad = 54 * u;
  const an = w - 2 * pad;
  const lt: Letra = { fuente: e.titulos, peso: e.peso, aire: -0.015 };
  const tit = p.texto ? ajustar(p.texto, lt, an, 62 * u, 2, Infinity, 1.08) : null;
  const sub = p.subtexto ? ajustar(p.subtexto, { fuente: e.cuerpo, peso: 400 }, an, 38 * u, 2, Infinity, 1.25) : null;
  const cab = (tit ? tit.alto : 0) + (sub ? sub.alto + 8 * u : 0) + (tit || sub ? 30 * u : 0);
  const paso = an / n;
  const cada = D.map((d) => ajustar(d.etiqueta, { fuente: e.cuerpo, peso: 500 }, paso * 0.9, 38 * u, 2, Infinity, 1.15));
  const tamE = Math.min(38 * u, ...cada.map((x) => x.tam));
  const eti = D.map((d) => ajustar(d.etiqueta, { fuente: e.cuerpo, peso: 500 }, paso * 0.9, tamE, 2, Infinity, 1.15));
  const pie = Math.max(0, ...eti.map((x) => x.alto)) + 24 * u;
  const vtxt = (v: number) => `${p.prefijo || ""}${numero(v, p.decimales ?? 0)}${p.sufijo || ""}`;
  const lv: Letra = { fuente: e.titulos, peso: 800, aire: -0.02 };
  const tamV = Math.min(62 * u, ...D.map((d) => ajustar(vtxt(d.valor), lv, paso * 0.92, 62 * u, 1).tam));
  const area = Math.min((e.vertical ? 560 : 440) * u, caja.y1 - caja.y0 - cab - pie - 2 * pad - tamV * 1.4);
  const h = 2 * pad + cab + tamV * 1.4 + area + pie;
  const y = e.ubicar(h), x = caja.x + (caja.w - w) / 2;
  const a = Math.max(0, g - 0.3), k = va(t, a, a + 0.8), s = e.adios(0);
  const max = Math.max(...D.map((d) => d.valor), 1e-9);
  const base = pad + cab + tamV * 1.4 + area;
  const brilla = p.resaltar ? D.findIndex((d) => d.etiqueta === p.resaltar) : D.length - 1;
  const P = D.map((d, i) => ({ x: pad + paso * (i + 0.5), y: base - (area * 0.94 * d.valor) / max }));
  // curva suave que nunca se pasa de los datos (tangentes horizontales a la mitad)
  const tramo = (i: number, z: number) => {
    const A = P[i], B = P[i + 1];
    // bezier cúbica con controles a media distancia
    const m = (A.x + B.x) / 2, q = 1 - z;
    return { x: q ** 3 * A.x + 3 * q * q * z * m + 3 * q * z * z * m + z ** 3 * B.x, y: q ** 3 * A.y + 3 * q * q * z * A.y + 3 * q * z * z * B.y + z ** 3 * B.y };
  };
  const pts: { x: number; y: number }[] = P.length ? [P[0]] : [];
  if (linea) for (let i = 0; i + 1 < P.length; i++) {
    const z = va(t, Math.max(T[i] + 0.02, T[i + 1] - 0.7), T[i + 1] + 0.06, 0, 1, CINE);
    for (let j = 1; j <= 26 && z > 0; j++) pts.push(tramo(i, (z * j) / 26));
    if (z < 1) break;
  }
  const d = pts.map((q, i) => `${i ? "L" : "M"}${q.x.toFixed(1)} ${q.y.toFixed(1)}`).join(" ");
  const punta = pts[pts.length - 1];
  const muda = mezcla(e.superficie, e.color, 0.42);
  return (
    <Marco e={e} y={y} h={h} velo={0.8}>
      <div style={{ position: "absolute", left: x, top: y, width: w, height: h, opacity: Math.min(1, k * 2) * (1 - s), filter: borroso((1 - k) * 14 * u + s * 10 * u), transformOrigin: "50% 100%",
        transform: `translateY(${(1 - k) * 130 * u - s * 44 * u}px) scale(${0.9 + 0.1 * k - s * 0.04}) rotateX(${(1 - k) * -28}deg)` }}>
        <Panel e={e} w={w} h={h} radio={42 * u} opaco={0.97} brillo={va(t, g, g + 1, 0, 1, (z) => z)}>
          <div style={{ position: "absolute", left: pad, top: pad }}>
            {tit ? <Renglones e={e} r={tit.renglones} tam={tit.tam} l={lt} inter={1.08} ini={a + 0.12} color={e.color} sombra={false} /> : null}
            {sub ? <div style={{ marginTop: 8 * u, opacity: 0.74 }}><Renglones e={e} r={sub.renglones} tam={sub.tam} l={{ fuente: e.cuerpo, peso: 400 }} inter={1.25} ini={a + 0.24} color={e.color} sombra={false} /></div> : null}
          </div>
          <svg width={w} height={h} style={{ position: "absolute", left: 0, top: 0 }}>
            <defs>
              <linearGradient id="vivo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={mezcla(e.acento, "#ffffff", 0.35)} /><stop offset="1" stopColor={e.acento} /></linearGradient>
              <linearGradient id="calma" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={mezcla(muda, "#ffffff", 0.14)} /><stop offset="1" stopColor={mezcla(muda, e.superficie, 0.35)} /></linearGradient>
              <linearGradient id="bajo" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={alfa(e.acento, 0.36)} /><stop offset="1" stopColor={alfa(e.acento, 0)} /></linearGradient>
            </defs>
            {[0.47, 0.94].map((z, i) => <line key={i} x1={pad} x2={pad + an * va(t, a + 0.2 + i * 0.06, a + 1.1)} y1={base - area * z} y2={base - area * z} stroke={alfa(e.color, 0.09)} strokeWidth={1.5 * u} />)}
            <line x1={pad} x2={pad + an * va(t, a + 0.15, a + 1)} y1={base} y2={base} stroke={alfa(e.color, 0.38)} strokeWidth={2 * u} />
            {!linea ? D.map((_, i) => {
              const z = va(t, T[i] - 0.26, T[i] + 0.55, 0, 1, LLEGA), bw = Math.min(paso * 0.56, 132 * u), al = (base - P[i].y) * z, r = Math.min(12 * u, al);
              return al > 0.5 ? <path key={i} fill={i === brilla ? "url(#vivo)" : "url(#calma)"} d={`M${P[i].x - bw / 2} ${base - u} v${-(al - r)} q0 ${-r} ${r} ${-r} h${bw - 2 * r} q${r} 0 ${r} ${r} v${al - r} Z`} /> : null;
            }) : null}
            {linea && pts.length > 1 ? <>
              <path d={`${d} L${punta.x} ${base} L${P[0].x} ${base} Z`} fill="url(#bajo)" />
              <path d={d} fill="none" stroke={alfa(e.acento, 0.32)} strokeWidth={20 * u} strokeLinecap="round" strokeLinejoin="round" style={{ filter: `blur(${9 * u}px)` }} />
              <path d={d} fill="none" stroke={e.acento} strokeWidth={7 * u} strokeLinecap="round" strokeLinejoin="round" />
              <circle cx={punta.x} cy={punta.y} r={26 * u} fill={alfa(e.acento, 0.28)} style={{ filter: `blur(${7 * u}px)` }} />
              <circle cx={punta.x} cy={punta.y} r={9 * u} fill="#fff" />
            </> : null}
            {linea ? P.map((q, i) => {
              const z = va(t, T[i] - 0.08, T[i] + 0.35), on = cae(t, T[i], 0.25);
              return z > 0 ? <g key={i}><circle cx={q.x} cy={q.y} r={(13 + (1 - on) * 26) * u} fill="none" stroke={alfa(e.acento, on * 0.7)} strokeWidth={3 * u} />
                <circle cx={q.x} cy={q.y} r={12 * u * z} fill={i === brilla ? e.acento : e.color} stroke={e.superficie} strokeWidth={4 * u} /></g> : null;
            }) : null}
          </svg>
          {D.map((q, i) => {
            const z = va(t, T[i] - 0.26, T[i] + 0.55, 0, 1, LLEGA);
            // en la línea, el número esquiva el trazo: debajo si es un valle, corrido a la izquierda si lo que sigue sube
            const sube = i + 1 < P.length ? P[i].y - P[i + 1].y : 0, venia = i ? P[i].y - P[i - 1].y : 0;
            const valle = linea && i > 0 && venia > 0 && sube > 0 && P[i].y + tamV * 1.6 < base;
            const corre = linea && !valle && sube > tamV * 0.8 ? -Math.min(tamV * 0.55, paso * 0.18) : 0;
            const yv = valle ? P[i].y + tamV * 0.42 : linea ? P[i].y - tamV * 1.5 : base - (base - P[i].y) * z - tamV * 1.28;
            return <React.Fragment key={i}>
              <div style={{ position: "absolute", left: P[i].x - paso / 2, width: paso, top: yv, textAlign: "center", fontFamily: e.titulos, fontWeight: 800, fontSize: tamV, lineHeight: 1.15, letterSpacing: "-0.02em", whiteSpace: "nowrap", color: e.color,
                opacity: va(t, T[i] - 0.16, T[i] + 0.1), transform: linea ? `translate(${corre}px, ${(1 - z) * 18 * u}px)` : undefined }}>{vtxt(q.valor * (linea ? 1 : va(t, T[i] - 0.2, T[i] + 0.45)))}</div>
              <div style={{ position: "absolute", left: P[i].x - paso / 2, width: paso, top: base + 18 * u, opacity: 0.4 + (i === brilla ? 0.6 : 0.42) * va(t, T[i] - 0.15, T[i] + 0.2) }}>
                <Renglones e={e} r={eti[i].renglones} tam={eti[i].tam} l={{ fuente: e.cuerpo, peso: 500 }} inter={1.15} ini={Math.min(T[i] - 0.2, a + 0.3 + i * 0.05)} color={e.color} alinea="center" sombra={false} /></div>
            </React.Fragment>;
          })}
        </Panel>
      </div>
    </Marco>
  );
};
