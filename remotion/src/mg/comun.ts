// Biblioteca de motion graphics de Hofman. Cada componente: props simples, todo medido en
// unidades del ancho (u = width / 1080) para que sirva en vertical y horizontal.
import { Easing } from "remotion";

export type PropsMG = {
  texto: string;
  subtexto?: string;
  color?: string;        // texto
  acento?: string;       // líneas, barras, detalles
  fondo?: string;        // "" = transparente
  fuente?: string;
  duracion_s?: number;
};

export const POR_DEFECTO: Required<Omit<PropsMG, "subtexto">> & { subtexto: string } = {
  texto: "Coloreando Corazones", subtexto: "Retiro de sanación", color: "#F3EFE6", acento: "#EBC9A8",
  fondo: "#2F3E2E", fuente: "Google Sans, Helvetica Neue, Arial, sans-serif", duracion_s: 3,
};

// curvas de cine: salida rápida y llegada suave
export const SALIDA = Easing.bezier(0.16, 1, 0.3, 1);
export const ENTRADA = Easing.bezier(0.7, 0, 0.84, 0);
