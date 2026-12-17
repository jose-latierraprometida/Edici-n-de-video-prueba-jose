// Catálogo de la biblioteca: id de la composición → componente. Para sumar uno nuevo,
// créalo en esta carpeta (props PropsMG) y agrégalo aquí.
import { RevelarTitulo } from "./RevelarTitulo";
import { Subrayado } from "./Subrayado";
import { TercioInferior } from "./TercioInferior";
import { Contador } from "./Contador";

export const CATALOGO = {
  "MG-RevelarTitulo": { componente: RevelarTitulo, ejemplo: { texto: "Coloreando Corazones" } },
  "MG-Subrayado": { componente: Subrayado, ejemplo: { texto: "sanar nuestras heridas" } },
  "MG-TercioInferior": { componente: TercioInferior, ejemplo: { texto: "Diana", subtexto: "Participante del retiro", duracion_s: 4 } },
  "MG-Contador": { componente: Contador, ejemplo: { texto: "proyectos", valor: 20, prefijo: "+" } },
} as const;
