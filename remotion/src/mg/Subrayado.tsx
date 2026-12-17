// Frase que aparece y una línea que se dibuja debajo, de izquierda a derecha.
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { POR_DEFECTO, PropsMG, SALIDA } from "./comun";
import { useFuentes } from "../Subtitulos";

export const Subrayado: React.FC<PropsMG> = (p) => {
  const q = { ...POR_DEFECTO, ...p };
  useFuentes(q.fuentes);
  const f = useCurrentFrame();
  const { fps, width, durationInFrames } = useVideoConfig();
  const u = width / 1080;
  const op = interpolate(f, [0, 0.4 * fps, durationInFrames - 0.4 * fps, durationInFrames], [0, 1, 1, 0], { extrapolateRight: "clamp" });
  const y = interpolate(f, [0, 0.6 * fps], [30 * u, 0], { easing: SALIDA, extrapolateRight: "clamp" });
  const linea = interpolate(f, [0.35 * fps, 1.1 * fps], [0, 1], { easing: SALIDA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ background: q.fondo || undefined, justifyContent: "center", alignItems: "center" }}>
      <div style={{ opacity: op, transform: `translateY(${y}px)`, display: "inline-flex", flexDirection: "column", alignItems: "stretch" }}>
        <div style={{ fontFamily: q.fuente, fontWeight: 500, fontSize: 96 * u, color: q.color, textAlign: "center" }}>{q.texto}</div>
        <div style={{ height: 6 * u, marginTop: 14 * u, background: q.acento, transformOrigin: "left",
          transform: `scaleX(${linea})`, borderRadius: 3 * u }} />
      </div>
    </AbsoluteFill>
  );
};
