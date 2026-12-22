# Coloreando Corazones: reglas propias

**Todo lo de este archivo es exclusivo de esta marca.** No se usa en ningún otro cliente. Lo que vale para todos está en `CLAUDE.md`.
Aprobado por Jose el 21 dic 2026 con el reel de testimonio (retiro «Sanación del Niño Interior»).

## Letra
- **Raíz**, letra propia: títulos, palabras acentuadas de los subtítulos, cinta y cierre. Solo MAYÚSCULAS y textos cortos (Ñ, tildes, números y &).
  No es fuente instalable: `fuentes/raiz.js` (no se sube), del repositorio coloreando-corazones, `tipografia/lettering.js`.
- **Google Sans**: palabras pequeñas de los subtítulos, minúsculas y textos largos.
- Descartadas por Jose en los reels: Playfair, Fraunces y Pinyon Script. Ninguna otra letra sin preguntarle.

## Colores
| Color | Código | Uso |
|---|---|---|
| Papel crema | `#EDE7D6` | fondo del cierre, texto de la cinta |
| Tinta café | `#2B2420` | títulos, fondo de la cinta |
| Gris tostado | `#6B5D4C` | textos secundarios |
| Terracota | `#9B5137` | acento sobre papel |
| Crema cálido | `#F6D9A8` | la fecha en la cinta |

Sobre video, el trazo bajo la palabra acentuada va en `#C9714F` y el solecito de la cinta en `#C9785A`: el terracota oficial se pierde en lo oscuro.

## Símbolos y concepto
- **El arco doble con el sol** es de esta marca. Se dibuja detrás de la persona en la frase más emotiva (`arco: frase` en `detras.txt`) y se vuelve el cierre.
- **Papel** crema con textura, y la información que se escribe a mano, con roce de lápiz suave.
- **Trazo terracota** a mano bajo la palabra acentuada. **Solecito** entre los textos de la cinta.
- El nombre «COLOREANDO CORAZONES» aparece grande detrás de la persona cuando lo dice.

## Cierre
- Se usa el que manda Jose, con su información tal cual. Al cambiarlo: medir otra vez el arco y los tiempos de cada renglón, y alargar o acortar la música.
- Transición: la toma entera se va en luz desde el sol, el arco se queda quieto y «RETIRO» empieza a escribirse.
- Retiro de un día: las fechas van con «o» («26 o 27»), igual en la cinta y en el cierre.

## Imagen
- Look `old-money` con la piel corregida por persona (`piel.cube`), porque ese look la deja verdosa.
- Sombra difuminada solo desde abajo, `velo = 0.78`; sombra de letras suave, `sombra_fuerza = 1.4`.

## Sonido
- Piano en re mayor con cuerdas muy suaves; destellos del mismo piano en las palabras acentuadas.
- Pajaritos reales de jardín a -46 dB, y más lejos en el cierre.

## Palabras
- Voz natural de quien guía los retiros, sin lenguaje de publicista ni frases tipo «no es X, es Y».
- La medicina se nombra solo en la página del retiro, nunca en pauta, y sin promesas clínicas.

## Testimonios en serie
- Receta en `receta/`: `a_mano.py` (cortes) y `sonido.py` (piano propio según la duración, destellos, lápiz, pajaritos y cinta). El cierre es el mismo.
- Título de detrás: palabras que ella dice («Coloreando Corazones» si lo nombra; si no, «no estoy sola», «como en paz»…).
- Criterio de Claude, por confirmar con Jose: dejar fuera comparaciones con psiquiatría o psicología y frases íntimas contra la familia.

## Cierre del corazón (atardecer)
- Es el segundo cierre de la marca, nocturno. No lleva arco detrás ni luz (`"luz": false` en `portal.json`): anochece desde los bordes y el corazón
  se enciende donde estaba la persona. Sus renglones y tiempos van en `portal.json` (`renglones`, `titulos`, `fechas`, `fuerza`).
- Este cierre dice «26 & 27»: la cinta de ese reel dice lo mismo (`cinta.png` en la carpeta del reel).

## Portada del reel
- Foto sonriente ya con color, arco con sol detrás, título en Raíz con palabras de ella y «TESTIMONIO» grande. Todo dentro del recorte 3:4 de la cuadrícula.

## Pedido de Jose, 22 dic 2026
- **Música:** triste, melancólica y nostálgica, y distinta en cada reel (`sonido.py CARPETA VIDEO MUNDO HERRAMIENTAS`). Mundos: vals, guitarra,
  cinta, chelo, cajita, marea, noche, camino. Diana conserva la suya, ya aprobada. Anotar qué mundo lleva cada reel para comparar resultados.
- **Subtítulos «Poema»** (propuesta de Claude, pendiente de que Jose la apruebe): versos a la izquierda en Google Sans y la palabra importante
  escrita a mano en Raíz. Sin color de resaltado.

## Símbolos en línea (familia del portal, 22 dic 2026, en prueba con Jose)
- Línea crema con un toque terracota, detrás de la persona, dibujándose despacio al ritmo de la frase. Formas universales, sin copiar símbolos de ningún pueblo.
- Espiral (el patrón que se repite), hilos (lo heredado), portal (el niño que espera), lunas (cerrar y empezar), brote (vida nueva), ondas (emoción), montañas (el lugar).
- Pocos por video: cada aparición tiene que pesar. Nunca con forma de corona ni de cachos sobre la cabeza.
