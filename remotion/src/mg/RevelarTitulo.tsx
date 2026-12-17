// Palabras que suben desde una ranura invisible, una tras otra (revelado con máscara).
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { POR_DEFECTO, PropsMG, SALIDA, ENTRADA } from "./comun";
import { useFuentes } from "../Subtitulos";

export const RevelarTitulo: React.FC<PropsMG> = (p) => {
  const q = { ...POR_DEFECTO, ...p };
  useFuentes(q.fuentes);
  const f = useCurrentFrame();
  const { fps, width, durationInFrames } = useVideoConfig();
  const u = width / 1080;
  const palabras = q.texto.split(" ");
  const fin = durationInFrames - Math.round(0.45 * fps);
  return (
    <AbsoluteFill style={{ background: q.fondo || undefined, justifyContent: "center", alignItems: "center" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: `0 ${28 * u}px`,
        maxWidth: 940 * u }}>
        {palabras.map((w, i) => {
          const ini = Math.round(i * 0.09 * fps);
          const entra = interpolate(f, [ini, ini + 0.7 * fps], [1, 0], { easing: SALIDA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const sale = interpolate(f, [fin + i * 2, fin + i * 2 + 0.35 * fps], [0, -1], { easing: ENTRADA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          return (
            <div key={i} style={{ overflow: "hidden", padding: `0 ${4 * u}px ${10 * u}px` }}>
              <div style={{ transform: `translateY(${(entra + sale) * 110}%)`, fontFamily: q.fuente,
                fontWeight: 700, fontSize: 150 * u, lineHeight: 1.02, color: q.color, letterSpacing: "-0.02em" }}>
                {w}
              </div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
