export type Palabra = { texto: string; inicio: number; fin: number; chica?: boolean; abajo?: boolean };
// palabra grande ya dibujada con la letra propia de la marca
export type LetraMarca = { archivo: string; w: number; h: number; cap: number; texto: string; trazos?: { d: string; x: number; largo: number }[] };
export type Grupo = { inicio: number; fin: number; acento?: boolean; imagen?: string; letra?: LetraMarca; escribe?: [number, number]; palabras: Palabra[] };

export type EstiloSubtitulos = {
  fuente: string;          // familia de Google Fonts, ej. "Archivo"
  peso: number;            // 400-900
  tamano: number;          // px sobre un lienzo de 1080 de ancho
  color: string;
  color_activo: string;    // la palabra que se está diciendo
  fondo_activo: string;    // "" = sin caja detrás de la palabra activa
  borde_color: string;
  borde: number;           // grosor del contorno en px
  sombra: boolean;
  sombra_fuerza?: number;
  velo?: number;           // sombra difuminada desde abajo, 0 a 1
  posicion_y: number;      // 0 arriba, 1 abajo (centro del texto)
  mayusculas: boolean;
  animacion: "pop" | "cine" | "poema" | "tinta" | "pelicula" | "ninguna";
  trazo?: string;          // trazo a mano bajo los acentos
  acento_fuente: string;   // tipografía de acento de la marca
  acento_peso: number;
  acento_color: string;    // "" = color_activo
  acento_escala: number;   // tamaño respecto al normal
  acento_mayusculas: boolean;
};

export type ArchivoFuente = { familia: string; peso: string; archivo: string }; // archivo: ruta dentro de public/

export type PropsSubtitulos = {
  fuentes: ArchivoFuente[];
  ancho: number;
  alto: number;
  fps: number;
  duracion_s: number;
  estilo: EstiloSubtitulos;
  grupos: Grupo[];
};

// Tarjeta final (llamado a la acción)
export type LineaCierre = { texto: string; tipo: "acento" | "titulo" | "texto" | "accion" };

export type PropsCierre = {
  fuentes: ArchivoFuente[];
  ancho: number;
  alto: number;
  fps: number;
  duracion_s: number;
  estilo: {
    fuente: string; peso: number; acento_fuente: string; acento_peso: number;
    color: string; color_acento: string; color_linea: string; mayusculas_titulo: boolean;
  };
  lineas: LineaCierre[];
};
