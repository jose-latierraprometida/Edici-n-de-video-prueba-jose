import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { useFuentes } from "./Subtitulos";
import type { PropsCierre } from "./tipos";

// Tarjeta final: líneas que entran una tras otra, con la tipografía de la marca.
export const Cierre: React.FC<PropsCierre> = ({ fuentes, estilo, lineas }) => {
  useFuentes(fuentes);
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const u = width / 1080;
  const tam = { acento: 120, titulo: 64, texto: 44, accion: 46 };
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", padding: 90 * u }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 34 * u }}>
        {lineas.map((l, i) => {
          const ini = Math.round((0.15 + i * 0.3) * fps);
          const p = spring({ frame: frame - ini, fps, config: { damping: 200 } });
          const y = interpolate(p, [0, 1], [24 * u, 0]);
          const acento = l.tipo === "acento";
          const accion = l.tipo === "accion";
          return (
            <React.Fragment key={i}>
              {accion && (
                <div style={{ width: 120 * u * p, height: 2 * u, background: estilo.color_linea, opacity: p,
                  marginTop: 10 * u }} />
              )}
              <div style={{
                opacity: p, transform: `translateY(${y}px)`, textAlign: "center",
                fontFamily: acento ? estilo.acento_fuente : estilo.fuente,
                fontWeight: acento ? estilo.acento_peso : l.tipo === "titulo" ? estilo.peso : 400,
                fontSize: tam[l.tipo] * u, lineHeight: 1.15,
                color: acento || accion ? estilo.color_acento : estilo.color,
                letterSpacing: l.tipo === "titulo" || accion ? `${0.06 * (accion ? 1.5 : 1)}em` : undefined,
                textTransform: (l.tipo === "titulo" && estilo.mayusculas_titulo) || accion ? "uppercase" : undefined,
                textShadow: "0 2px 18px rgba(0,0,0,0.45)",
                // renglones parejos: nunca una palabra sola abajo (pasaba con «BIO»)
                textWrap: "balance",
              } as React.CSSProperties}>
                {accion
                  ? l.texto.split(/\s+·\s+/).map((x, k) => <div key={k} style={{ whiteSpace: "nowrap" }}>{x}</div>)
                  : l.texto}
              </div>
            </React.Fragment>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
