import React from "react";
import { Composition } from "remotion";
import { Subtitulos } from "./Subtitulos";
import { Cierre } from "./Cierre";
import type { PropsCierre, PropsSubtitulos } from "./tipos";
import { CATALOGO } from "./mg";
import { POR_DEFECTO } from "./mg/comun";
import { Trailer } from "./piezas/Trailer";
import { Entrada } from "./piezas/Entrada";
import { Paso } from "./piezas/Paso";
import { Portico } from "./base/Portico";
import { Arco } from "./base/Arco";
import { COLORES, FPS as CINE } from "./piezas/comun";

const marca = { fuentes: [], familia: "Archivo", logo: null, colores: COLORES, cuadros: 60 };
const PIEZAS: [string, React.FC<any>, object][] = [
  ["Trailer", Trailer, { ...marca, escenas: [{ tipo: "carta", desde: 0, cuadros: 60, lineas: ["Tu tráiler"] }] }],
  ["Entrada", Entrada, { ...marca, pulso: 13, ventanas: [] }],
  ["Paso", Paso, { ...marca, pulso: 13, antes: "", accion: "", despues: "", tajos: [], paneles: [], arriba: "a la", palabra: "Cocina" }],
];

const ejemplo: PropsSubtitulos = {
  fuentes: [],
  ancho: 1080,
  alto: 1920,
  fps: 30,
  duracion_s: 3,
  estilo: {
    fuente: "Archivo", peso: 800, tamano: 92, color: "#FFFFFF", color_activo: "#F4D3B4", fondo_activo: "",
    borde_color: "#1A0A0E", borde: 0, sombra: true, posicion_y: 0.68, mayusculas: false, animacion: "pop",
    acento_fuente: "Archivo", acento_peso: 900, acento_color: "", acento_escala: 1.35, acento_mayusculas: true,
  },
  grupos: [
    { inicio: 0, fin: 1.4, palabras: [
      { texto: "Nadie", inicio: 0, fin: 0.4 }, { texto: "nace", inicio: 0.45, fin: 0.8 },
      { texto: "aprendida", inicio: 0.85, fin: 1.4 } ] },
    { inicio: 1.4, fin: 3, palabras: [
      { texto: "y", inicio: 1.4, fin: 1.55 }, { texto: "eso", inicio: 1.6, fin: 1.95 },
      { texto: "está", inicio: 2.0, fin: 2.3 }, { texto: "bien.", inicio: 2.35, fin: 2.9 } ] },
  ],
};

const ejemploCierre: PropsCierre = {
  fuentes: [], ancho: 1080, alto: 1920, fps: 30, duracion_s: 4.5,
  estilo: { fuente: "Playfair Display", peso: 600, acento_fuente: "Pinyon Script", acento_peso: 400,
    color: "#F3EFE6", color_acento: "#EBC9A8", color_linea: "#C9B48A", mayusculas_titulo: false },
  lineas: [
    { texto: "Sana tu niño interior", tipo: "acento" },
    { texto: "Retiro de sanación", tipo: "titulo" },
    { texto: "26 y 27 de diciembre", tipo: "texto" },
    { texto: "Reserva tu cupo", tipo: "accion" },
  ],
};

export const Raiz: React.FC = () => (
  <>
  <Composition id="Arco" component={Arco as React.FC<any>} width={1080} height={1920} fps={30} durationInFrames={120}
    defaultProps={{ desde: 0, tinta: "#3A2A20", acento: "#A3553A", cuadros: 120 }} calculateMetadata={({ props }: any) => ({ durationInFrames: props.cuadros ?? 120 })} />
  <Composition id="Portico" component={Portico as React.FC<any>} width={1080} height={1920} fps={30} durationInFrames={270}
    defaultProps={{ fuentes: [], titulos: "Archivo", cuerpo: "Archivo", titulo: ["Tu título"], cuadros: 270,
      colores: { papel: "#E4DECD", luz: "#E3CDA9", sombra: "#8F8874", tinta: "#2B2520", acento: "#A3553A" } }}
    calculateMetadata={({ props }: any) => ({ durationInFrames: props.cuadros ?? 270 })} />
  <Composition
    id="Subtitulos"
    component={Subtitulos}
    defaultProps={ejemplo}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={90}
    calculateMetadata={({ props }) => ({
      width: props.ancho,
      height: props.alto,
      fps: props.fps,
      durationInFrames: Math.max(1, Math.ceil(props.duracion_s * props.fps)),
    })}
  />

  <Composition
    id="Cierre"
    component={Cierre}
    defaultProps={ejemploCierre}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={135}
    calculateMetadata={({ props }) => ({
      width: props.ancho, height: props.alto, fps: props.fps,
      durationInFrames: Math.max(1, Math.ceil(props.duracion_s * props.fps)),
    })}
  />

  {PIEZAS.map(([id, C, d]) => (
    <Composition key={id} id={id} component={C} defaultProps={d as any} width={1920} height={1080} fps={CINE} durationInFrames={60}
      calculateMetadata={({ props }: { props: any }) => ({ durationInFrames: Math.max(1, props.cuadros) })} />
  ))}

  {Object.entries(CATALOGO).map(([id, x]) => (
    <Composition
      key={id}
      id={id}
      component={x.componente as React.FC<any>}
      defaultProps={{ ...POR_DEFECTO, ...x.ejemplo } as any}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={90}
      calculateMetadata={({ props }: { props: any }) => ({
        durationInFrames: Math.max(1, Math.ceil((props.duracion_s ?? 3) * 30)),
      })}
    />
  ))}
  </>
);
