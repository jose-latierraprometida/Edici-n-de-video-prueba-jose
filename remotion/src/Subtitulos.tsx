import React, { useEffect, useState } from "react";
import {
  AbsoluteFill, continueRender, delayRender, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import { SubtitulosMano } from "./SubtitulosMano";
import { SubtitulosCine } from "./SubtitulosCine";
import type { ArchivoFuente, PropsSubtitulos } from "./tipos";

// Carga las fuentes guardadas en el equipo (public/) y espera a que estén listas antes de dibujar.
export const useFuentes = (fuentes: ArchivoFuente[]) => {
  const [handle] = useState(() => delayRender("Cargando fuentes"));
  useEffect(() => {
    Promise.all(
      fuentes.map(async (f) => {
        const ff = new FontFace(f.familia, `url(${staticFile(f.archivo)})`, {
          weight: f.peso,
        });
        document.fonts.add(await ff.load());
      }),
    ).finally(() => continueRender(handle));
  }, [fuentes, handle]);
};

export const Subtitulos: React.FC<PropsSubtitulos> = ({ estilo, grupos, fuentes }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  useFuentes(fuentes);
  const t = frame / fps;
  const escala = width / 1080;
  if (["poema", "tinta", "pelicula"].includes(estilo.animacion)) return <SubtitulosMano estilo={estilo} grupos={grupos} t={t} escala={escala} />;
  if (estilo.animacion === "cine") return <SubtitulosCine estilo={estilo} grupos={grupos} t={t} escala={escala} />;

  const grupo = grupos.find((g) => t >= g.inicio && t < g.fin);
  if (!grupo) return <AbsoluteFill />;

  const desde = Math.round(grupo.inicio * fps);
  const entrada =
    estilo.animacion === "pop"
      ? spring({ frame: frame - desde, fps, config: { damping: 14, stiffness: 220, mass: 0.6 } })
      : 1;
  const escalaGrupo = interpolate(entrada, [0, 1], [0.82, 1]);
  const opacidad = interpolate(entrada, [0, 0.4], [0, 1], { extrapolateRight: "clamp" });

  if (grupo.imagen) {
    // acento hecho en Canva: imagen del lienzo completo con el texto centrado; se lleva a posicion_y
    return (
      <AbsoluteFill style={{ opacity: opacidad }}>
        <Img
          src={staticFile(grupo.imagen)}
          style={{
            width: "100%", height: "100%", objectFit: "contain",
            transform: `translateY(${(estilo.posicion_y - 0.5) * 100}%) scale(${escalaGrupo})`,
            filter: estilo.sombra ? "drop-shadow(0 4px 14px rgba(0,0,0,0.5))" : undefined,
          }}
        />
      </AbsoluteFill>
    );
  }
  const ac = Boolean(grupo.acento);
  const fuente = ac ? estilo.acento_fuente : estilo.fuente;
  const peso = ac ? estilo.acento_peso : estilo.peso;
  const tamano = estilo.tamano * (ac ? estilo.acento_escala : 1);
  const mayus = ac ? estilo.acento_mayusculas : estilo.mayusculas;
  const colorAcento = estilo.acento_color || estilo.color_activo;
  const k = estilo.sombra_fuerza ?? 1;
  const sombra = estilo.sombra
    ? `0 2px 4px rgba(0,0,0,${Math.min(0.55 * k, 0.9)}), 0 0 ${Math.round(16 * k)}px rgba(0,0,0,${Math.min(0.45 * k, 0.85)}), 0 6px ${Math.round(30 * k)}px rgba(0,0,0,${Math.min(0.4 * k, 0.75)})`
    : "none";
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          top: `${estilo.posicion_y * 100}%`,
          transform: `translateY(-50%) scale(${escalaGrupo})`,
          opacity: opacidad,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: `${0.12 * tamano * escala}px ${0.24 * tamano * escala}px`,
          padding: `0 ${70 * escala}px`,
          fontFamily: `"${fuente}", sans-serif`,
          fontWeight: peso,
          fontSize: tamano * escala,
          lineHeight: 1.05,
          letterSpacing: "-0.01em",
          textAlign: "center",
        }}
      >
        {grupo.palabras.map((p, i) => {
          const activa = t >= p.inicio && t < Math.max(p.fin, p.inicio + 0.12);
          const dicha = t >= p.inicio;
          const texto = mayus ? p.texto.toUpperCase() : p.texto;
          if (ac) {
            // acento: toda la frase en la tipografía de acento, sin caja, con el color de acento
            return (
              <span key={i} style={{ color: colorAcento, textShadow: sombra, display: "inline-block",
                opacity: dicha ? 1 : 0.9 }}>
                {texto}
              </span>
            );
          }
          return (
            <span
              key={i}
              style={{
                color: activa ? estilo.color_activo : estilo.color,
                opacity: dicha ? 1 : 0.85,
                WebkitTextStroke: estilo.borde ? `${estilo.borde * escala}px ${estilo.borde_color}` : undefined,
                paintOrder: "stroke fill",
                textShadow: activa && estilo.fondo_activo ? "none" : sombra,
                boxShadow: activa && estilo.fondo_activo ? "0 6px 20px rgba(0,0,0,0.35)" : "none",
                background: activa && estilo.fondo_activo ? estilo.fondo_activo : "transparent",
                borderRadius: 0.18 * estilo.tamano * escala,
                padding: activa && estilo.fondo_activo ? `0 ${0.14 * estilo.tamano * escala}px` : 0,
                transform: activa ? "scale(1.06)" : "scale(1)",
                display: "inline-block",
              }}
            >
              {texto}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
