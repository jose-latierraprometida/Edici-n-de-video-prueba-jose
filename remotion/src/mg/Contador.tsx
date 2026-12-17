// Número que cuenta hasta su valor con frenado suave (para datos: «+20 proyectos», «3 días»).
import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { POR_DEFECTO, PropsMG, SALIDA } from "./comun";
import { useFuentes } from "../Subtitulos";

export const Contador: React.FC<PropsMG & { valor?: number; prefijo?: string }> = (p) => {
  const q = { ...POR_DEFECTO, valor: 20, prefijo: "+", ...p };
  useFuentes(q.fuentes);
  const f = useCurrentFrame();
  const { fps, width, durationInFrames } = useVideoConfig();
  const u = width / 1080;
  const k = interpolate(f, [0.1 * fps, 1.6 * fps], [0, 1], { easing: SALIDA, extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const op = interpolate(f, [0, 0.25 * fps, durationInFrames - 0.35 * fps, durationInFrames], [0, 1, 1, 0], { extrapolateRight: "clamp" });
  const escala = interpolate(k, [0, 1], [0.92, 1]);
  return (
    <AbsoluteFill style={{ background: q.fondo || undefined, justifyContent: "center", alignItems: "center", opacity: op }}>
      <div style={{ transform: `scale(${escala})`, textAlign: "center" }}>
        <div style={{ fontFamily: q.fuente, fontWeight: 700, fontSize: 260 * u, color: q.color, lineHeight: 1,
          fontVariantNumeric: "tabular-nums" }}>{q.prefijo}{Math.round(q.valor * k)}</div>
        <div style={{ fontFamily: q.fuente, fontWeight: 500, fontSize: 56 * u, color: q.acento, marginTop: 10 * u }}>{q.texto}</div>
      </div>
    </AbsoluteFill>
  );
};
