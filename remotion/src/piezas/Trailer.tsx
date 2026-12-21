// Tráiler: tomas en 2.39:1, tarjetas que respiran, palabras gigantes detrás de la persona.
import React from "react";
import { AbsoluteFill, Sequence, useCurrentFrame } from "remotion";
import { useFuentes } from "../Subtitulos";
import { Barras, Brasas, cae, COLORES, LLEGA, PropsMarca, Toma, va, Vineta } from "./comun";

type Escena = {
  tipo: "negro" | "carta" | "toma"; desde: number; cuadros: number; texto?: string; lineas?: string[]; grande?: boolean;
  video?: string; persona?: string; zoom?: number[]; flash?: number; sacudida?: number; palabra?: string;
};
export type PropsTrailer = PropsMarca & { escenas: Escena[] };

const GRADO = "contrast(1.13) brightness(0.86) saturate(0.96)";

const Carta: React.FC<{ e: Escena; familia: string; c: typeof COLORES }> = ({ e, familia, c }) => {
  const f = useCurrentFrame();
  const n = e.cuadros;
  const largo = Math.max(...(e.lineas ?? [""]).map((l) => l.length));
  const tam = Math.min(e.grande ? 330 : 168, (1920 * 0.8) / (largo * 0.86));
  const barre = va(f, 0, n, -30, 130, (x) => x);
  return (
    <AbsoluteFill style={{ background: "#060203", justifyContent: "center", alignItems: "center" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 60% 55% at 50% 52%, ${c.vino} 0%, rgba(49,1,7,.55) 38%, rgba(6,2,3,0) 72%)`, opacity: 0.55 + 0.45 * cae(f, 0, 7) }} />
      <Brasas n={46} semilla={(e.lineas ?? [""]).join("")} fuerza={0.55} />
      <div style={{ transform: `scale(${va(f, 0, n, 1, 1.075, (x) => x) + cae(f, 0, 3) * 0.12})`, textAlign: "center" }}>
        {(e.lineas ?? []).map((l, i) => {
          const a = i * 5;
          return (
            <div key={i} style={{ opacity: va(f, a, a + 5), filter: `blur(${va(f, a, a + 7, 14, 0)}px)` }}>
              <div style={{
                fontFamily: familia, fontWeight: 800, fontSize: tam, lineHeight: 1.08, textTransform: "uppercase",
                letterSpacing: `${va(f, a, n, 0.0, 0.045, LLEGA)}em`, whiteSpace: "nowrap", color: "transparent",
                WebkitBackgroundClip: "text", backgroundClip: "text",
                backgroundImage: `linear-gradient(105deg, ${c.crema} ${barre - 22}%, #ffffff ${barre - 5}%, ${c.durazno} ${barre + 4}%, ${c.crema} ${barre + 24}%)`,
              }}>{l}</div>
            </div>
          );
        })}
      </div>
      <AbsoluteFill style={{ background: "#fff0df", opacity: cae(f, 0, 1.6) * 0.5 }} />
      <AbsoluteFill style={{ background: "#000", opacity: va(f, n - 4, n - 1, 0, 1, (x) => x) }} />
    </AbsoluteFill>
  );
};

const Palabra: React.FC<{ texto: string; dur: number; familia: string; color: string }> = ({ texto, dur, familia, color }) => {
  const f = useCurrentFrame();
  const tam = Math.min(400, (1920 * 0.9) / (texto.length * 0.88));
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center" }}>
      <div style={{ fontFamily: familia, fontWeight: 900, fontSize: tam, color, letterSpacing: "-0.015em", whiteSpace: "nowrap", textTransform: "uppercase",
        transform: `translateY(-70px) scale(${va(f, 0, 9, 1.5, 1) + va(f, 0, dur, 0, 0.05, (x) => x)})`, opacity: va(f, 0, 3),
        filter: `blur(${va(f, 0, 6, 18, 0)}px)`, textShadow: "0 10px 60px rgba(0,0,0,.35)" }}>{texto}</div>
    </AbsoluteFill>
  );
};

export const Trailer: React.FC<PropsTrailer> = (p) => {
  const c = p.colores ?? COLORES;
  useFuentes(p.fuentes);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {p.escenas.map((e, i) => (
        <Sequence key={i} from={e.desde} durationInFrames={e.cuadros} premountFor={12}>
          {e.tipo === "carta" ? <Carta e={e} familia={p.familia} c={c} /> : e.tipo === "toma" ? (
            <AbsoluteFill>
              <Toma video={e.video!} dur={e.cuadros} zoom={e.zoom} flash={e.flash} sacudida={e.sacudida} filtro={GRADO} />
              {e.palabra ? (<>
                <AbsoluteFill style={{ background: "rgba(10,1,3,.38)" }} />
                <Palabra texto={e.palabra} dur={e.cuadros} familia={p.familia} color={c.crema} />
                {e.persona ? <Toma video={e.persona} dur={e.cuadros} zoom={e.zoom} sacudida={e.sacudida} filtro={GRADO} transparente /> : null}
              </>) : null}
              <Vineta />
            </AbsoluteFill>
          ) : <Negro texto={e.texto} dur={e.cuadros} familia={p.familia} color={c.crema} />}
        </Sequence>
      ))}
      <Barras />
    </AbsoluteFill>
  );
};

const Negro: React.FC<{ texto?: string; dur: number; familia: string; color: string }> = ({ texto, dur, familia, color }) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: "#000", justifyContent: "center", alignItems: "center" }}>
      {texto ? <div style={{ fontFamily: familia, fontWeight: 500, fontSize: 34, color, textTransform: "uppercase",
        letterSpacing: `${va(f, 0, dur, 0.32, 0.46, (x) => x)}em`, opacity: Math.min(va(f, 4, 16), va(f, dur - 10, dur - 2, 1, 0)) }}>{texto}</div> : null}
    </AbsoluteFill>
  );
};
