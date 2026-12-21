// Entrada del podcast: el símbolo se enciende, se llena de vino, se vuelve ventana a las tomas y remata con el título.
import React from "react";
import { AbsoluteFill, OffthreadVideo, Sequence, staticFile, useCurrentFrame } from "remotion";
import { useFuentes } from "../Subtitulos";
import { Brasas, cae, centro, CINE, COLORES, ola, PropsMarca, rebote, SALE, temblor, Trazo, va } from "./comun";

export type PropsEntrada = PropsMarca & {
  pulso: number;
  ventanas: { video: string; desde: number; cuadros: number }[];   // se ven a través del símbolo
  pan?: string;            // textura dentro de la palabra «pan»
  episodio?: string;
  despues?: { video: string; cuadros: number };                    // lo que sigue en el episodio, detrás de las puertas
};

const Dibujo: React.FC<{ t?: Trazo[]; fill?: string }> = ({ t = [], fill }) => (<>{t.map((z, i) => <path key={i} d={z.d} fillRule={z.regla} fill={fill} />)}</>);

export const Entrada: React.FC<PropsEntrada> = (p) => {
  const c = p.colores ?? COLORES;
  useFuentes(p.fuentes);
  const f = useCurrentFrame();
  const P = p.pulso;
  const L = p.logo;
  if (!L?.simbolo || !L.titulo) return <AbsoluteFill style={{ background: c.rojo }} />;
  const s = centro(L.simbolo);
  // momentos (en pulsos)
  const LLENA = 2 * P, VENTANA = 4 * P, ENTRA = 7 * P, TITULO = 8 * P, CIERRE = 12 * P, PUERTAS = p.cuadros - Math.round(1.25 * P);
  const golpes = [LLENA, VENTANA, ...p.ventanas.map((v) => v.desde), ENTRA, TITULO, TITULO + P, TITULO + 2 * P].filter((g, i, a) => a.indexOf(g) === i);
  const energia = Math.max(...golpes.map((g) => cae(f, g, 3.4)));
  const ult = [...golpes].reverse().find((g) => g <= f) ?? 0;
  const [tx, ty] = temblor(f, ult, f > VENTANA ? 9 : 4);

  const simbolo = (escala: number, giro: number, x = 960, y = 540) => `translate(${x} ${y}) rotate(${giro}) scale(${escala}) translate(${-s.x} ${-s.y})`;
  const nivel = va(f, LLENA - 4, VENTANA - 2, 0, 1, CINE);
  const enVentana = f >= VENTANA && f < TITULO;
  const eS = f < VENTANA ? va(f, 0, VENTANA, 1.12, 1.3, (x) => x) : 1.42 + (f - VENTANA) * 0.0022 + energia * 0.075;
  const entra = va(f, ENTRA - 2, TITULO, 0, 1, SALE);
  const eV = eS * (1 + entra * 26);
  const giro = f < VENTANA ? va(f, 0, VENTANA, -7, 0) : Math.sin((f - VENTANA) / 26) * 2.4;
  // al entrar se pasa por la panza de la S, que es sólida
  const px = 960 - entra * (1470 - s.x) * eV * 0.0, py = 540;
  const video = p.ventanas.filter((v) => v.desde <= f).slice(-1)[0];

  if (f < TITULO) {
    return (
      <AbsoluteFill style={{ background: "#050102" }}>
        <AbsoluteFill style={{ opacity: enVentana ? 1 : 0, background: c.rojo }} />
        {enVentana ? <AbsoluteFill style={{ background: `radial-gradient(circle at 50% 50%, rgba(255,190,150,${0.10 + energia * 0.25}) 0%, rgba(49,1,7,0) 55%)` }} /> : (
          <AbsoluteFill style={{ background: `radial-gradient(ellipse 45% 60% at 50% 56%, #7a1118 0%, rgba(49,4,8,.7) 42%, rgba(5,1,2,0) 78%)`, opacity: va(f, 0, LLENA, 0, 0.9) + energia * 0.2 }} />)}
        {!enVentana ? <Brasas n={90} fuerza={va(f, 3, 22)} /> : null}
        <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{ position: "absolute", transform: `translate(${tx}px, ${ty}px)` }}>
          <defs>
            <clipPath id="s"><g transform={simbolo(eV, giro, px, py)}>{L.simbolo.map((z, i) => <path key={i} d={z.d} clipRule={z.regla} />)}</g></clipPath>
            <clipPath id="s2">{L.simbolo.map((z, i) => <path key={i} d={z.d} clipRule={z.regla} transform={simbolo(eV, giro, px, py)} />)}</clipPath>
            <linearGradient id="vino" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#c02440" /><stop offset=".25" stopColor={c.rojo} /><stop offset="1" stopColor={c.vino} /></linearGradient>
            <filter id="luz" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="16" /></filter>
          </defs>
          {f < VENTANA ? (<>
            {[["url(#luz)", 11, 0.95], [undefined, 2.6, 1]].map(([fil, g, op], k) => (
              <g key={k} transform={simbolo(eS, giro)} filter={fil as string} opacity={(op as number) * va(f, 2, 12)}>
                {L.simbolo!.map((z, i) => <path key={i} d={z.d} fill="none" stroke={k ? "#ffe2bd" : "#ff7a2c"} strokeWidth={g as number} pathLength={1}
                  strokeDasharray="1 1" strokeDashoffset={1 - va(f, 1 + i * 5, LLENA + 3 + i * 3, 0, 1, CINE)} strokeLinecap="round" />)}
              </g>))}
            <g clipPath="url(#s2)">
              <path d={ola(300, 1620, 130, 950, nivel * 0.98, f, 20, 1.7)} fill={c.vino} opacity={0.85} />
              <path d={ola(300, 1620, 130, 950, nivel, f, 17)} fill="url(#vino)" />
              <rect x="300" y="0" width="1320" height="1080" fill={c.crema} opacity={va(f, VENTANA - 5, VENTANA, 0, 1, SALE)} />
            </g>
          </>) : null}
        </svg>
        {enVentana && video ? (
          <AbsoluteFill style={{ clipPath: "url(#s2)", transform: `translate(${tx}px, ${ty}px)` }}>
            {p.ventanas.map((v, i) => (
              <Sequence key={i} from={v.desde} durationInFrames={v.cuadros} premountFor={10}>
                <OffthreadVideo src={staticFile(v.video)} muted style={{ width: "100%", height: "100%", objectFit: "cover", transform: `scale(${1.12 - 0.08 * cae(f, v.desde, 5)})`, filter: "contrast(1.06) saturate(1.08)" }} />
              </Sequence>))}
          </AbsoluteFill>) : null}
        {enVentana ? (
          <svg width="1920" height="1080" style={{ position: "absolute", transform: `translate(${tx}px, ${ty}px)`, opacity: 1 - entra }}>
            <g transform={simbolo(eV, giro, px, py)}>{L.simbolo.map((z, i) => <path key={i} d={z.d} fill="none" stroke={c.crema} strokeWidth={2.4 + energia * 5} />)}</g>
          </svg>) : null}
        <AbsoluteFill style={{ background: "#fff0df", opacity: Math.max(cae(f, VENTANA, 2) * 0.8, va(f, TITULO - 3, TITULO, 0, 1, SALE)) }} />
      </AbsoluteFill>
    );
  }

  // ---- título
  const pal = [0, 1, 2, 3, 4, 5, 6];
  const cuando = [TITULO, TITULO + 2, TITULO + Math.round(P / 2), TITULO + P, TITULO + P + 2, TITULO + P + Math.round(P / 2) - 1, TITULO + 2 * P];
  const sale = va(f, PUERTAS, p.cuadros - 1, 0, 1, CINE);
  const X = 1248.5;
  const linea = va(f, TITULO + 2 * P, TITULO + 4 * P, 0, 1, CINE);
  const escena = (
    <>
      <AbsoluteFill style={{ background: c.rojo }} />
      <AbsoluteFill style={{ background: "radial-gradient(ellipse 80% 90% at 42% 40%, rgba(255,150,110,.10) 0%, rgba(30,0,6,.42) 100%)" }} />
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{ position: "absolute" }}>
        <defs>
          <clipPath id="pan">{L.titulo!.filter((z) => z.palabra === 1 || z.palabra === 2).map((z, i) => <path key={i} d={z.d} clipRule={z.regla} />)}</clipPath>
          {[5, 6].map((w) => L.titulo!.filter((z) => z.palabra === w).map((z, i) => <clipPath id={`l${w}_${i}`} key={`${w}${i}`}><path d={z.d} clipRule={z.regla} /></clipPath>))}
        </defs>
        <g transform={`translate(${tx * 0.7} ${ty * 0.7}) translate(960 540) scale(${1 + (f - TITULO) * 0.00022}) translate(-960 -540)`}>
          {pal.map((w) => {
            const t = L.titulo!.filter((z) => z.palabra === w);
            const k = centro(t), a = cuando[w];
            if (f < a) return null;
            const e = rebote(f, a, 11, 1.5);
            const vinoP = w === 5 || w === 6;
            return (
              <g key={w} transform={`translate(${k.x} ${k.y1}) scale(${1.5 - 0.5 * e}) translate(${-k.x} ${-k.y1})`} opacity={va(f, a, a + 2)}>
                {vinoP ? (<>
                  <g fill="none" stroke={c.crema} strokeWidth={2.2}><Dibujo t={t} /></g>
                  {t.map((z, i) => (
                    <g key={i} clipPath={`url(#l${w}_${i})`}>
                      <path d={ola(z.caja[0] - 20, z.caja[2] + 20, k.y0, k.y1, va(f, a + 2 + i * 2, a + 2.2 * P + i * 2, 0, 1, CINE), f, 7, w)} fill={c.crema} /></g>))}
                </>) : <Dibujo t={t} fill={c.crema} />}
              </g>);
          })}
          <g><rect x="1248" y={0} width="1" height={1080 * linea} fill={c.crema} opacity={0.35} /></g>
          <g transform={(() => { const e = rebote(f, TITULO + 2 * P, 15, 1.2); return `translate(${s.x + (1 - e) * 560} ${s.y}) rotate(${(1 - e) * 55}) scale(${0.6 + 0.4 * e}) translate(${-s.x} ${-s.y})`; })()} opacity={va(f, TITULO + 2 * P, TITULO + 2 * P + 3)}>
            <Dibujo t={L.simbolo} fill={c.crema} /></g>
          {(L.antetitulo ?? []).map((z, i) => <path key={i} d={z.d} fillRule={z.regla} fill={c.durazno} opacity={va(f, TITULO + 3 * P + i, TITULO + 3 * P + i + 6)} />)}
          {(L.marca ?? []).map((z, i) => { const e = va(f, CIERRE - P + i * 1.5, CIERRE - P + i * 1.5 + 12); return <path key={i} d={z.d} fillRule={z.regla} fill={c.crema} opacity={e} transform={`translate(0 ${(1 - e) * 26})`} />; })}
          <rect x="410" y={902} width="1" height={62 * va(f, CIERRE - 4, CIERRE + 8)} fill={c.crema} opacity=".4" />
          <clipPath id="firma"><rect x="430" y="860" width={240 * va(f, CIERRE, CIERRE + 1.7 * P, 0, 1, CINE)} height="140" /></clipPath>
          <g clipPath="url(#firma)"><Dibujo t={L.firma} fill={c.crema} /></g>
          {(L.lema ?? []).map((z, i) => <path key={i} d={z.d} fillRule={z.regla} fill={c.crema} opacity={0.9 * va(f, CIERRE + i * 0.8, CIERRE + i * 0.8 + 8)} />)}
        </g>
      </svg>
      {p.pan ? (
        <AbsoluteFill style={{ clipPath: "url(#pan)", opacity: f >= cuando[2] + 3 ? va(f, TITULO + 2.4 * P, TITULO + 3.6 * P, 1, 0, CINE) : 0 }}>
          <Sequence from={TITULO} layout="none"><OffthreadVideo src={staticFile(p.pan)} muted style={{ position: "absolute", left: 360, top: 250, width: 740, height: 416, objectFit: "cover", filter: "brightness(1.25) saturate(1.15)" }} /></Sequence>
        </AbsoluteFill>) : null}
      {p.episodio ? <div style={{ position: "absolute", left: 1366, top: 108, fontFamily: p.familia, fontWeight: 600, fontSize: 24, letterSpacing: "0.22em", color: c.durazno, textTransform: "uppercase",
        opacity: va(f, TITULO + 3 * P + 4, TITULO + 4 * P) }}>{p.episodio}</div> : null}
      <Brasas n={26} semilla="t" color="#ffc79a" fuerza={0.35} />
    </>
  );
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {p.despues ? <Sequence from={p.cuadros - p.despues.cuadros} premountFor={10}><OffthreadVideo src={staticFile(p.despues.video)} muted style={{ width: "100%", height: "100%", transform: `scale(${1.05 - 0.05 * sale})` }} /></Sequence> : null}
      <AbsoluteFill style={{ clipPath: `inset(0 ${1920 - X}px 0 0)`, transform: `translateX(${-sale * (X + 4)}px)` }}>{escena}</AbsoluteFill>
      <AbsoluteFill style={{ clipPath: `inset(0 0 0 ${X}px)`, transform: `translateX(${sale * (1924 - X)}px)` }}>{escena}</AbsoluteFill>
      <AbsoluteFill style={{ background: "#fff0df", opacity: cae(f, TITULO, 2.2) }} />
    </AbsoluteFill>
  );
};
