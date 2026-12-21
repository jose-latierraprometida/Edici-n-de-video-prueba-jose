// Nombre y rol abajo a la izquierda: una barra entra, el texto sale de detrás de ella y todo se va igual.
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { POR_DEFECTO, PropsMG, SALIDA, ENTRADA } from "./comun";
import { useFuentes } from "../Subtitulos";

export const TercioInferior: React.FC<PropsMG> = (p) => {
  const q = { ...POR_DEFECTO, ...p };
  useFuentes(q.fuentes);
  const f = useCurrentFrame();
  const { fps, width, height, durationInFrames } = useVideoConfig();
  const u = Math.min(width, height) / 1080;
  const fin = durationInFrames - 0.6 * fps;
  const barra = interpolate(f, [0, 0.5 * fps, fin, fin + 0.5 * fps], [0, 1, 1, 0], { easing: SALIDA, extrapolateRight: "clamp" });
  const texto = interpolate(f, [0.25 * fps, 0.9 * fps, fin - 0.1 * fps, fin + 0.3 * fps], [-1, 0, 0, -1], { easing: SALIDA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const sub = interpolate(f, [0.45 * fps, 1.1 * fps], [0, 1], { easing: SALIDA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: q.fondo || undefined }}>
      {/* sombra suave en la esquina: el nombre se lee también sobre fondos claros */}
      {!q.fondo && <AbsoluteFill style={{ opacity: barra,
        background: "radial-gradient(ellipse 62% 48% at 8% 84%, rgba(0,0,0,0.62), rgba(0,0,0,0.30) 48%, transparent 100%)" }} />}
      <div style={{ position: "absolute", left: 80 * u, top: height * 0.72, display: "flex", gap: 22 * u }}>
        <div style={{ width: 8 * u, background: q.acento, transformOrigin: "top", transform: `scaleY(${barra})` }} />
        <div style={{ overflow: "hidden" }}>
          <div style={{ transform: `translateX(${texto * 105}%)`, fontFamily: q.fuente, fontWeight: 700,
            fontSize: 72 * u, color: q.color, lineHeight: 1.1 }}>{q.texto}</div>
          <div style={{ opacity: sub * (1 + Math.min(0, texto)), fontFamily: q.fuente, fontWeight: 400,
            fontSize: 40 * u, color: q.acento, marginTop: 8 * u, letterSpacing: "0.08em", textTransform: "uppercase" }}>
            {q.subtexto}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};
