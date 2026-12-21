// Un celular en 3D de verdad (con canto y reflejo) que gira hasta mostrar la pantalla: captura o video adentro.
import React from "react";
import { Img, OffthreadVideo, staticFile } from "remotion";
import { ajustar, CINE, lineal, Marco, mezcla, PropsAnim, Renglones, useEscena, va } from "./lienzo";

export type PropsCelular = PropsAnim & {
  medio?: string; es_video?: boolean;
  desplazar?: number;     // 0-1: cuánto baja por la captura si es más larga que la pantalla
  desplazar_en?: number;  // segundo en que empieza a bajar
  giro?: number;          // grados con que queda mirando (negativo = hacia la izquierda)
};

export const Celular: React.FC<PropsCelular> = (p) => {
  const e = useEscena(p);
  if (!e.listo) return null;
  const { t, u, caja, golpe: g, H } = e;
  const txt = Boolean(p.texto || p.subtexto);
  const alLado = !e.vertical && !e.lado && txt;
  const anchoT = alLado ? caja.w * 0.44 : Math.min(caja.w, 860 * u);
  const tit = p.texto ? ajustar(p.texto, { fuente: e.titulos, peso: e.peso, aire: -0.018 }, anchoT, (alLado ? 92 : 68) * u, alLado ? 3 : 2, Infinity, 1.06) : null;
  const sub = p.subtexto ? ajustar(p.subtexto, { fuente: e.cuerpo, peso: 400 }, anchoT, 40 * u, 3, Infinity, 1.3) : null;
  const ht = (tit?.alto ?? 0) + (sub ? sub.alto + 16 * u : 0);
  const libre = caja.y1 - caja.y0 - (alLado || !txt ? 0 : ht + 72 * u);
  const h = Math.min(libre * 0.96, (e.vertical ? 1160 : 890) * u), w = h * 0.486;
  const total = alLado || !txt ? h : h + 72 * u + ht;
  const y = e.ubicar(total);
  const cx = alLado ? caja.x + caja.w * 0.27 : caja.x + caja.w / 2;
  const a = Math.max(0, g - 0.34);
  const k = va(t, a, a + 1.15);
  const pasea = va(t, a + 0.3, e.dur, 0, 1, lineal);
  const s = e.adios(3, 0.04, 0.55);
  const final = p.giro ?? -20;
  const ry = 82 * (1 - k) + final * k + pasea * -final * 0.75 + s * 50;
  const rx = 24 * (1 - k) + 7 * k - pasea * 5;
  const rz = -16 * (1 - k) + 2.5 * k - pasea * 2.5 - s * 8;
  const grosor = 30 * u, capas = 16, radio = w * 0.155, borde = w * 0.026;
  const pw = w - 2 * borde, ph = h - 2 * borde;
  const baja = va(t, p.desplazar_en ?? g + 1.0, Math.max((p.desplazar_en ?? g + 1.0) + 1.2, e.dur - 0.9), 0, p.desplazar ?? 0, CINE);
  const metal = mezcla(e.superficie, "#ffffff", 0.3);
  return (
    <Marco e={e} y={y} h={total} velo={0.8} quieto>
      <div style={{ position: "absolute", left: cx - w / 2, top: y, width: w, height: h, transformStyle: "preserve-3d",
        transform: `translate3d(0, ${(1 - k) * H * 0.62 + s * H * 1.25 + Math.sin(t * 1.3) * 5 * u}px, ${(1 - k) * -500 * u + pasea * 36 * u}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg)` }}>
        {Array.from({ length: capas }, (_, i) => {
          const z = -grosor / 2 + (grosor * i) / (capas - 1);
          const canto = Math.abs(i / (capas - 1) - 0.5) * 2;   // los bordes del marco atrapan más luz que el centro
          return <div key={i} style={{ position: "absolute", inset: canto * canto * 1.6 * u, borderRadius: radio, transform: `translateZ(${z}px)`, background: i === capas - 1 ? "#050505" : undefined,
            boxShadow: i ? undefined : `0 ${50 * u}px ${120 * u}px rgba(0,0,0,.55), 0 ${14 * u}px ${40 * u}px rgba(0,0,0,.35)`,
            border: `${borde * 0.5}px solid ${mezcla(metal, i === capas - 1 ? "#ffffff" : "#000000", i === capas - 1 ? 0.22 : 0.42 - canto * 0.3)}`, boxSizing: "border-box" }} />;
        })}
        {/* botones */}
        {[[-1, 0.2, 0.05], [-1, 0.28, 0.085], [1, 0.25, 0.12]].map(([q, y0, al], i) => (
          <div key={`b${i}`} style={{ position: "absolute", left: q < 0 ? -4 * u : w - 2 * u, top: h * y0, width: 6 * u, height: h * al, borderRadius: 3 * u, background: metal }} />))}
        <div style={{ position: "absolute", left: borde, top: borde, width: pw, height: ph, borderRadius: radio - borde, overflow: "hidden", transform: `translateZ(${grosor / 2 + 1 * u}px)`,
          background: `linear-gradient(160deg, ${mezcla(e.superficie, e.acento, 0.5)}, ${e.superficie})` }}>
          {p.medio ? (p.es_video
            ? <OffthreadVideo src={staticFile(p.medio)} muted playbackRate={e.fps / e.real} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
            : <Img src={staticFile(p.medio)} style={p.desplazar ? { position: "absolute", width: "100%", top: `${baja * 100}%`, transform: `translateY(${-baja * 100}%)` }
              : { width: "100%", height: "100%", objectFit: "cover", objectPosition: "50% 0" }} />) : null}
          <div style={{ position: "absolute", left: "50%", top: pw * 0.032, width: pw * 0.29, height: pw * 0.083, marginLeft: -pw * 0.145, borderRadius: pw, background: "#000" }} />
          {/* reflejo: se mueve con el giro, como un vidrio */}
          <div style={{ position: "absolute", top: "-20%", height: "140%", width: "60%", left: `${36 - ry * 1.9}%`, transform: "rotate(18deg)", background: "linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.17) 42%, rgba(255,255,255,.07) 43%, rgba(255,255,255,0))" }} />
          <div style={{ position: "absolute", inset: 0, borderRadius: radio - borde, boxShadow: `inset 0 0 0 ${1.5 * u}px rgba(0,0,0,.7)` }} />
        </div>
      </div>
      {txt ? <div style={{ position: "absolute", left: alLado ? caja.x + caja.w - anchoT : caja.x + (caja.w - anchoT) / 2, width: anchoT, top: alLado ? y + (h - ht) / 2 : y + h + 72 * u }}>
        {tit ? <Renglones e={e} r={tit.renglones} tam={tit.tam} l={{ fuente: e.titulos, peso: e.peso, aire: -0.018 }} inter={1.06} ini={g + 0.12} color={e.color} sale={e.adios(0)} alinea={alLado ? "left" : "center"} /> : null}
        {sub ? <div style={{ marginTop: 16 * u }}><Renglones e={e} r={sub.renglones} tam={sub.tam} l={{ fuente: e.cuerpo, peso: 400 }} inter={1.3} ini={g + 0.34} color={mezcla(e.color, e.acento, 0.4)} sale={e.adios(0)} alinea={alLado ? "left" : "center"} /></div> : null}
      </div> : null}
    </Marco>
  );
};
