// Catálogo de la biblioteca: id de la composición → componente. Para sumar uno nuevo,
// créalo en esta carpeta (props PropsMG) y agrégalo aquí.
import { RevelarTitulo } from "./RevelarTitulo";
import { Subrayado } from "./Subrayado";
import { TercioInferior } from "./TercioInferior";
import { Contador } from "./Contador";
import { PalabraGigante } from "./PalabraGigante";
import { Tarjetas } from "./Tarjetas";
import { Cifra } from "./Cifra";
import { Comparacion } from "./Comparacion";
import { Mencion } from "./Mencion";
import { Celular } from "./Celular";
import { Cita } from "./Cita";
import { Grafico } from "./Grafico";
import { Pasos } from "./Pasos";

export const CATALOGO = {
  "MG-RevelarTitulo": { componente: RevelarTitulo, ejemplo: { texto: "Coloreando Corazones" } },
  "MG-Subrayado": { componente: Subrayado, ejemplo: { texto: "sanar nuestras heridas" } },
  "MG-TercioInferior": { componente: TercioInferior, ejemplo: { texto: "Diana", subtexto: "Participante del retiro", duracion_s: 4 } },
  "MG-Contador": { componente: Contador, ejemplo: { texto: "proyectos", valor: 20, prefijo: "+" } },
  // Animaciones que caen en la palabra (las arma hofman/animar.py). Los textos de aquí son solo de muestra.
  "MG-PalabraGigante": { componente: PalabraGigante, ejemplo: { texto: "Empieza", subtexto: "" } },
  "MG-Tarjetas": { componente: Tarjetas, ejemplo: { texto: "Tres ideas", subtexto: "", duracion_s: 5, golpe: 0.3, tiempos: [0.9, 1.9, 2.9],
    items: [{ titulo: "Primera idea" }, { titulo: "Segunda idea" }, { titulo: "Tercera idea" }] } },
  "MG-Cifra": { componente: Cifra, ejemplo: { valor: 1250, prefijo: "+", texto: "unidades", subtexto: "Línea de contexto" } },
  "MG-Comparacion": { componente: Comparacion, ejemplo: { texto: "", subtexto: "", duracion_s: 4, tiempos: [0.3, 1.5],
    izquierda: { titulo: "Antes" }, derecha: { titulo: "Después" } } },
  "MG-Mencion": { componente: Mencion, ejemplo: { texto: "Nombre Apellido", subtexto: "Su oficio" } },
  "MG-Celular": { componente: Celular, ejemplo: { texto: "Título de la pantalla", subtexto: "", duracion_s: 4 } },
  "MG-Cita": { componente: Cita, ejemplo: { texto: "Una frase que aparece palabra por palabra", subtexto: "", duracion_s: 4 } },
  "MG-Grafico": { componente: Grafico, ejemplo: { texto: "Título del gráfico", subtexto: "", duracion_s: 5,
    datos: [{ etiqueta: "Uno", valor: 12 }, { etiqueta: "Dos", valor: 19 }, { etiqueta: "Tres", valor: 31 }] } },
  "MG-Pasos": { componente: Pasos, ejemplo: { texto: "El camino", subtexto: "", duracion_s: 5,
    pasos: [{ titulo: "Primer paso" }, { titulo: "Segundo paso" }, { titulo: "Tercer paso" }] } },
} as const;
