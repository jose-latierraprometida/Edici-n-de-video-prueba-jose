# Hofman

Editor de video personal de Jose, operado desde Claude Code en su Mac (MacBook Pro M3 Pro, 18 GB). Todo en español.

## Principios
- **Modular por proyecto:** nada atado a una marca. Marca, looks y ajustes de cada cliente viven en `proyectos/<nombre>/`.
- Herramientas locales y gratuitas: ffmpeg, Python + numpy. Más adelante: mlx-whisper, MediaPipe, Remotion.
- Antes de exportar algo largo, mostrar una vista previa y esperar el visto bueno.

## Reglas de edición de Jose (no se negocian; cada una nació de un error real)
Hofman tiene dos palabras mayores: **ORGÁNICO y CINEMATOGRÁFICO**.
- **Cortes orgánicos:** no cortar pausas normales (hasta 0,9 s) ni respiraciones; las pausas largas se
  acortan dejando 0,15 s antes y 0,2 s después; nunca un corte que solo quite silencio y ahorre < 0,5 s;
  nunca dejar palabras sin terminar ni partes del guion que se pisen.
- **Inicio:** el reel arranca con la voz. Nada de segundos muertos ni la persona mirando al camarógrafo.
  No confiar en palabras de Whisper sin voz real (inventó un «la» sobre ruido).
- **Guion:** revisar que cada frase quede completa y con sus conectores («con», «yo me siento muy»…).
- **Zooms: solo hay dos** (nombres de Jose, 22 dic 2026; vigentes por ahora, reemplazan a cúspide, impacto y respira). Siempre anclados a la cara:
  **zoom fuerte** = de plano general a cercano (1,43x) en 3,6 s, curva cine (arranca y frena suave), solo en las frases con más peso;
  **zoom suave** = toda la toma se acerca o se aleja muy lento, 4 a 6 % de principio a fin, casi sin notarse. Nada de golpes ni saltos.
- **Sonido:** música suave con entrada suave, también en los reels del podcast (`--musica`). Sin efectos sintéticos.
- **Nunca recortar a nadie:** cabeza completa y rostro centrado, contando franjas negras y zoom; si hay dos personas, entran las dos.
  En vertical, poco aire encima del pelo; si la persona se mueve, el encuadre la acompaña despacio (`vista.encuadrar`, `vista.vertical`).
- **Efectos:** solo hechos con sonido real grabado en las tomas (`hofman/sonido/foley.py`, golpes en `foley` de `piezas.json`),
  uno por elemento animado y por debajo de la voz. Graves suaves: el grave exagerado suena a novato.
- **Nunca una palabra a medias:** Whisper da por terminada una palabra hasta 0,3 s antes de que acabe de sonar. En cada frase del
  tráiler, poner `oir: [inicio, fin]` según el sonido real (energía o espectrograma), leer el aviso de `trailer.palabras_cortadas`
  y transcribir la mezcla final antes de mandarla. Que una medición «cuadre» no prueba que las palabras estén completas.
- **Nunca silencio mientras hablan en el tráiler:** la música grave no se oye en un celular; en las pausas debe quedar algo
  entre 250 y 5000 Hz (`trailer.cama`). `trailer.huecos` avisa si una frase se queda muda.
- **Sin desenfoque de fondo** (Jose graba en modo cine cuando lo quiera).
- **Antes de entregar:** leer el «Control» que imprimen `reel cortes` y `reel render` (hofman/reels/control.py)
  y resolverlo; pruebas cortas (5-15 s) del momento en revisión; mandar cada archivo apenas esté listo.

## Correcciones de Jose: valen para TODO Hofman (reels, podcast, tráiler, piezas), siempre
Pedido de Jose (21 dic 2026): cada corrección suya se anota aquí el mismo día y se aplica en los dos módulos, con aviso automático y prueba
cuando se pueda. Solo lo propio de una marca (letra, colores, símbolos) vive en `proyectos/<marca>/`.
**Voz y cortes**
- Ni gagueos ni muletillas («en… en… en», «o sea», «eh»). El texto NO los muestra todos: Whisper junta tres «en» en uno largo o se los salta.
  Leer el aviso de `control.gagueos` (sale en `reel cortes` y al final de `lectura.txt` del podcast) y comprobar con espectrograma.
- Fondo parejo: si una toma trae más ruido, se limpia esa (`sonido/limpieza.py`, automático en reels). Limpiador fijo, nunca `tn=1`: con él el
  comienzo suena sucio y después se limpia.
- **Micrófonos invertidos:** a veces los dos canales llegan al revés y al sumarlos la voz se cancela y suena delgada. `aislar.canal_solo` lo detecta
  y usa uno solo. Voz muy bajita frente al ruido: `aislar` deja el fondo en silencio y devuelve el sonido original solo en las sílabas que la
  limpieza se comió (`aislar.devolver`).
- **Una voz ya aislada no se vuelve a limpiar** (`limpieza.aislada`, automático): la segunda limpieza borraba «empecé a buscar» de la mezcla.
- **Nadie mueve los labios sin sonido.** Al terminar la última frase la imagen se congela (`quieta` en el último tramo del plan) y ahí mismo
  entra el cierre. Mirar que la boca no quede abierta.
- **Ruido de micrófono** (retumbe, roces, golpes del segundo micrófono): mirar el espectrograma de CADA canal antes de cortar. Con un micrófono por
  canal, usar solo el limpio (`--canal-voz`). Si ya vienen mezclados, `reel render --aislar` (`sonido/aislar.py`, sin conexión, también para podcast).
  Después: misma transcripción que antes y desfase de 0 ms con los labios. En un reel ya armado, `receta/voz.py` cambia solo la voz.
- Cambiar una cosa no daña otra: al tocar color o encuadre, el sonido se copia tal cual y se vuelve a comprobar (y al revés).
- Volver a transcribir la mezcla final y revisar segundo a segundo antes de mandar.
- El texto engaña en los cortes: `python -m hofman.reels.bordes VIDEO plan.json salida.png` dibuja el sonido en cada corte. Si la voz cruza la línea
  blanca, la palabra quedó a medias («difíciles», «página» se veían completas en el texto). Mirarlo SIEMPRE antes de armar.
- Las muletillas largas («aaa», «eeh») tampoco salen en el texto: se ven como rayas parejas entre dos palabras. Se cortan por los dos lados.
**Cortes y zoom**
- Corte sobre la misma toma: acercar 1,2x o más (`cerca`), o nada. Un acercamiento chiquito parece un salto. Y nunca otro zoom enseguida.
**Textos en pantalla**
- La palabra pequeña que va antes de la grande se pega encima de ella y arranca donde ella arranca; nunca sola y separada.
- Sombra suave en las palabras pequeñas: la fuerte es solo de la palabra grande, nunca dos sombras juntas.
- Título, palabra acentuada y cierre hablan con la misma letra: la de la marca.
- La palabra con fuerza se queda; un «y» o un «que» nunca se queda solo. Cada subtítulo sale cuando la palabra suena de verdad.
- Ningún texto pasa volando: menos de 0,3 s se une al de al lado (`subtitulos._sin_fugaces`).
- Una letra del título que cae sobre algo oscuro pasa al color claro (`detras_claro` en la marca).
- El arco se aclara solo sobre fondos oscuros (`tinta_clara` en `[arco]`); comprobar que se VEA en el cuadro final.
- De noche, el recorte de la persona confunde un árbol oscuro con el pelo y borra letras del título de detrás: usar palabra acentuada.
- Títulos grandes detrás de la persona: se leen completos. Probar la letra en imagen quieta antes de armar.
- **Que no parezca hecho con IA** (22 dic 2026): nada de subtítulos que saltan palabra por palabra ni cambian de color al hablar. `animacion`:
  `poema` (versos a la izquierda, el renglón anterior se apaga arriba), `tinta` o `pelicula`; la palabra importante se escribe trazo por trazo.
- Ningún renglón termina en «de», «que» o «para que»: esas palabras se van con lo que sigue (`subtitulos._sin_colgantes`).
- **La cinta nunca toca la cara, el pelo ni el cuerpo:** se abre el encuadre hasta que quepa; si no cabe, ese reel va sin cinta.
**Ningún texto tapa la cara** (corrección de Jose, 30 dic 2026; para todo reel de cualquier marca y para el podcast)
- Ni subtítulos, ni etiquetas, ni recuadros: del mentón al texto quedan 30 px o más en TODO el tiempo que dura el texto. Se mide con el
  contorno de la cara en varios cuadros por texto, nunca a ojo. Si no cabe, se sube a la persona en el cuadro; el texto no sale de la zona segura.
- **Usar toda la pantalla:** un recuadro o pantalla partida no deja media pantalla vacía. El video puede llegar hasta el borde de abajo; los textos no.
- **Los reels van también a TikTok:** a la derecha, los textos terminan en x = 960 (120 px libres para los botones).
- **Color, comparar siempre con el original al lado** antes de mandar: así se nota si la piel quedó pálida. Una pared clara se baja con la silueta
  de la persona, nunca por color (mancha la frente).

**Zona segura de Instagram** (pedido de Jose, 22 dic 2026; medidas en `reels/zona.py`, para todo reel de cualquier marca)
- Textos, cinta y títulos entre 270 y 1248 px de alto y a 65 px de los lados (14 % arriba, 35 % abajo, 6 % a los lados: lo que se pide en pauta).
  La cinta va en 270, el título de detrás bajo ella y los subtítulos centrados en 0,585. La cara no pasa de 23 % del alto (`cara_max`), para que
  la cinta quede sobre el pelo y los subtítulos bajo el mentón. Un cierre a pantalla completa puede bajar hasta 1560 (`receta/cierre_zona.py`).
- Al entrar el cierre, la cinta se va. Comprobar en foto con el recuadro dibujado antes de armar. En los reels de A Solaz, revisar además las animaciones.
**Color**
- **Siempre desde el original:** un video adjuntado desde el celular llega comprimido (720p, 8 bits, 2 Mbps) y pierde toda la definición. Mirar tamaño y
  bits ANTES de colorizar; si llegó reducido, buscar el original por su nombre (`mdfind -name`, Descargas, iCloud Drive) o pedirlo. Nunca entregar desde la copia.
  **Avisarle a Jose de una, antes de empezar** (pedido suyo, 27 dic 2026): «llegó en 720p, no en 4K», no al final ni como nota.
- Al sacar un video por pedazos en paralelo, cortar por número de cuadro (`trim=start_frame`), no por segundo, y comparar cada cuadro con el original.
- **Grano:** a Jose le gusta apenas perceptible (varias veces pidió bajarlo), aunque pida «ruido decente». Partir de una desviación de 0,003.
- **Glow:** moderado aunque pida «buen glow»; en el video del café pidió bajarlo y quedó a la mitad (`glow` 0,5, `halo` 0,07, difusión 11 %).
- **Verdes de paisaje:** vivos y frescos, nunca mostaza (Jose escogió el más intenso de tres, 27 dic 2026). Al calentar la imagen el pasto se amarilla:
  corregirlo aparte, sin tocar tejas, muro ni cielo.
- Paneo con exposición automática: medir la luz sobre los mismos puntos cuadro a cuadro y compensarla de a poco, protegiendo el cielo.
- **Etiqueta de color del archivo:** todo video final sale marcado bt709 en sus tres datos (primarios, transferencia y matriz). ffmpeg hereda los
  primarios bt2020 de la toma LOG aunque se pidan bt709: poner `setparams` al final del filtro y comprobar con ffprobe. Si no, el celular lo muestra rojizo.
- Medir la piel por zonas (frente, mejillas, mentón, cuello) y mirarla ampliada: ni verdosa, ni amarilla, ni roja, ni pálida. Cambios sutiles.
- Un ajuste fijo por persona, nunca uno distinto por plano. Intro, piezas animadas y episodio, con el mismo color (`<Img>` y filtros de Remotion
  pueden cambiarlo: comparar un cuadro antes y después).
- **Oscurecer el cielo, nunca con recorte** (corrección de Jose, 31 dic 2026: la mano dejaba el fondo blanco por donde pasaba). Un recorte se salta los
  huecos entre los dedos y el borde del brazo, y ahí queda el cielo claro. Se calcula en cada borde qué parte del píxel es cielo y se baja solo esa.
  Vale para todo ajuste por zonas (cielo, pared, fondo). Antes de entregar, ampliar 3 veces manos, dedos y pelo EN MOVIMIENTO, con y sin el ajuste: ni halo
  blanco, ni filo dentado, ni piel apagada. Las hojas de cuadros pequeños no lo muestran.
**Estabilización** (corrección de Jose, 31 dic 2026: un video suyo salió temblando más que el original; vale para todo video)
- Estabilizar es seguir el FONDO, nunca a la persona: ni su cara, ni el gorro, ni los brazos, ni lo que mueve con las manos. Se separa con la silueta
  real, no con un rectángulo alrededor de la cara. A la persona se la acompaña aparte y muy despacio, solo para que no se corte.
- Medir el temblor del fondo en el ORIGINAL y en el ARCHIVO FINAL, con la misma herramienta. Si el final se mueve más que el original, no se entrega.
  El cálculo del camino no sirve de prueba: hay que medir el video ya hecho. Un salto raro en los números se investiga, nunca se deja pasar.
- Si no se logra dejar más quieto que el original, se deja la cámara como la grabaron: el movimiento natural de la mano es mejor que uno inventado.
- Al enderezar girando, comprobar que no se asome ninguna esquina vacía.
- **Golpe a la cámara:** si el estabilizador llega a su tope en pleno golpe, frena en seco y se nota más. En ese segundo, darle más recorrido y una respuesta
  más rápida (suavizado de unos 6 cuadros), medir varias opciones y rehacer solo ese pedazo.
**Ritmo**
- Todo reel sale a 30 cuadros por segundo. Una toma a 60 o irregular se pasa a 30 ANTES del encuadre y las máscaras (`__main__._ritmo`): si no,
  sale a tirones, la cinta corre al doble y el arco llega tarde.
**Imagen y diseño**
- Transiciones: la imagen entera se transforma; nada de persona recortada y pegada sobre un papel.
- El concepto gráfico de una marca no se usa en otra. La calidad de diagramación sí es común.
- **Producto que se nombra, producto que se ve** (regla de Jose, 31 dic 2026; para todo cliente que venda algo): cada vez que en un reel se mencione
  un producto, entra su imagen real en ese momento: foto de la página del cliente o una grabación breve navegando esa página en un celular.
  Nunca fotos de banco ni inventadas. Mirar ampliado el borde de cada foto recortada, y que el precio que se vea sea el vigente.
**Sonido**
- **Los beats de Jose son solo para sus propios videos**, nunca para los de clientes (regla de Jose, 30 dic 2026). Clientes: música compuesta en Hofman
  o con licencia comercial, anotando de dónde salió.
- **Cada reel lleva su propia música**, nunca la misma: así se prueba cuál se comparte más. Piezas en `sonido/melancolia.py` (`MUNDOS`).
- Música y efectos también en los reels. Los efectos, en el tono de la música o de grabaciones reales; nunca golpes ni soplos de computador al inicio.
**Trato**
- **Toda corrección de Jose se vuelve regla de Hofman para todo** (lo reiteró el 31 dic 2026): se anota aquí el mismo día, sin que lo pida, y se aplica
  en cualquier video y cliente. Solo va aparte lo que sea exclusivo de una marca.
- **Ahorrar siempre tiempo y recursos** (regla de Jose, 22 dic 2026): antes de volver a exportar, hacer la lista de qué pedazos cambian de verdad y
  reutilizar el resto tal cual (planos, bloques, voz, música, tomas). Nunca rearmar un video completo por un cambio puntual. Trabajar por pedazos
  guardados, y decirle a Jose cuántos se rehacen y cuánto tarda.
- **Entregar siempre la versión liviana** (regla de Jose, 22 dic 2026), en todo video: HEVC de 10 bits, `libx265 -crf 24 -preset medium`, etiqueta `hvc1`,
  `+faststart` y el sonido copiado tal cual. Mismo tamaño de imagen, entre 7 y 10 veces menos peso. Comparar un cuadro ampliado con el original antes de
  mandarla. El pesado queda solo como respaldo, para volver a editar o subir a YouTube.
- Decidir los detalles, mandar cada archivo apenas esté listo, máximo 8 puntos para revisar. Si Jose oye o ve algo, es cierto: buscarlo ahí.

## Estructura
- `hofman/color/` transferencias (Apple Log, Rec.709), looks y LUT `.cube`; `proceso.py` aplica con ffmpeg.
- `hofman/audio/revisar.py` revisión técnica de pistas de micrófono.
- `hofman/reels/` transcripción (mlx-whisper en Mac, faster-whisper en otros), mapa de energía, motor de cortes y render.
- `hofman/podcast/` (en progreso) sincronización de cámaras y detección de hablantes.
- `hofman/proyecto.py` carga de proyectos. `looks/` looks globales.
- CLI: `python -m hofman --help`.

## Grabación habitual
- Podcast: 2 iPhone 17 Pro (Blackmagic Camera) + Osmo Action 4 general; DJI Mic Mini en estéreo al iPhone 1.
- 4K, 30 fps, 1/60, balance de blancos fijo en Kelvin. HEVC. LOG opcional (Apple Log / D-Log M).

## Pruebas
`pytest -q` (genera clips sintéticos en Apple Log con ffmpeg).

## Podcast completo desde una carpeta (`python -m hofman episodio`)
1. `leer --carpeta X --trabajo T` ordena cámaras y bloques. 2. `preparar` deja `T/bloque_N/lectura.txt`.
3. **Claude lee `lectura.txt` COMPLETO** y escribe `T/decisiones.json` (por bloque: leido, quitar, aceptar, dejar,
   preguntar, capitulos; global: nombres, roles, orden, intro, cierre). La detección automática no ve todo.
   A Jose solo le llegan MUY POCOS puntos marcados (máximo 8), y solo los que son de verdad suyos.
4. `armar` monta, controla y saca el video de repaso; con errores no se entrega. `--desde/--hasta` para ensayos cortos.
5. `responder 1=si 2=no` aplica lo que diga Jose; volver a `armar`. 6. `reel --desde --hasta` saca un vertical.
7. **Claves de `decisiones.json` por bloque:** `evitar` (cámara y momento en que alguien la movió), `camaras` (orden si nadie
   tiene cámara propia), `insertos` (toma de apoyo sobre la voz). **Globales:** `intro` (una pieza o lista), `antes`
   `{"3": ruta}` (pieza justo antes de ese bloque), `cierre`.
8. **Piezas animadas** (tráiler, entrada, paso de escena): guion en `T/piezas.json`, `episodio animar trailer entrada paso`.
   Mirar SIEMPRE los cuadros antes de mandar. Medir el volumen de cada una (-14 LUFS, el volumen que percibe el oído).
9. `entrega` deja subtítulos .srt, capítulos de YouTube y transcripción con nombres. `reel` sale subtitulado con la marca.
   Antes de entregar, leer la transcripción y poner lo mal oído en `correcciones` {"mal": "bien"} de `decisiones.json`.
10. **Animaciones en la palabra:** `reel … --animar pedidos.json` o `animar VIDEO --pedidos pedidos.json` (`animar --tipos`).
   Textos cortos, que no tapen la cara; los subtítulos se apartan solos. Solo donde el guion lo pide (una lista, una cifra).

## Varios testimonios seguidos
1. Transcribir, escoger frases y escribir `tramos.txt` a mano; `proyectos/<marca>/receta/a_mano.py` ajusta los bordes. 2. `reels.bordes`.
3. Encuadre, piel de esa persona y títulos en imagen quieta. 4. Lista de subtítulos. 5. Armar de a uno. 6. Revisar y mandar.

## Tomas y canciones
- `tomas leer CARPETA`, mirar la hoja de contacto, `tomas describir`, y luego `tomas buscar CARPETA "manos picando cebolla"`.
- `pista parte CANCION --dur 30`: por dónde debe entrar la canción. En los reels lo hace solo si no se pasa `--pista-desde`.

## Video de ventas hablado a cámara (VSL), desde una sola toma
- Leer TODO el guion, escoger la mejor repetición de cada idea y ordenarlo como historia: dolor, causa, quién habla, qué ofrece, invitación.
- Fuera las promesas médicas (adicciones, diagnósticos, depresión, ansiedad), aunque la persona las diga.
- Tres encuadres de la misma toma en 4K, cada uno 1,3 veces más cerca que el anterior; nunca dos iguales seguidos.
- Mirar el ÚLTIMO cuadro de cada plano: ahí es donde la persona voltea a leer sus notas o abre la boca para la frase siguiente.
- LOG a contraluz: restar el velo de luz de cada toma (su negro, en luz lineal) antes del look; después, piel, verdes y altas luces.
- Decirle a Jose qué tan bien quedó grabado, con nota por aspecto y qué cambiar la próxima vez.
- **Siempre lleva subtítulos y animaciones** (Jose, 22 dic 2026). Si algo que se espera falta en una versión, decírselo de una vez.
- Animaciones a los lados de la persona, escritas en el momento en que dice la palabra, solo con ideas que ella dice; nunca encima de ella. Mientras
  hay texto a los lados, los subtítulos descansan. El diseño se aprueba en foto antes de animar.
- Color: la persona conserva su color y el cuerpo extra va solo al fondo (hojas, pasto), con su silueta calculada plano por plano. Nunca profundidad falsa.
- Para que parezca cámara de cine: los blancos llegan a un blanco cálido (un tope los deja grises), sin sombras fuertes sobre el pasto, hojas con menos
  filo pero enfocadas, grano fino y un halo cálido mínimo. Revisar si el LOG quemó la luz: lo quemado no se recupera, y se le dice a Jose.
- Todo el color se hace desde la toma original en un solo paso. Los trabajos largos se guardan por plano: si se apaga el Mac, siguen donde iban.
- Medir la luz del fondo a lo largo de CADA toma: si la cámara iba con exposición automática, la luz sube y baja sola; compensarla cuadro por cuadro.
- **Tomas de banco (stock) con «recuerdo filmado»:** menos color, tono cálido, grano muy bajo y encuadre cercano. Las tomas propias van con su color natural.
  En tomas de un retiro, encuadrar para que no se reconozca a los participantes. Primero buscar en lo que Jose ya grabó.
- **Uniones de la misma toma: PROHIBIDO mover la imagen para disimularlas** (flujo óptico). Parece la cámara yéndose de lado; Jose lo vio tres veces.
  Con cámara en trípode, las dos partes llevan EXACTAMENTE el mismo encuadre (no recentrar la cara en cada pedazo): las hojas no se mueven y basta un
  fundido corto. Si la persona sí cambió de lugar, tapar con una toma de apoyo. Medir el fondo en TODAS las uniones (0 puntos) antes de mandar.
- Cuando Jose señala un error en un minuto, buscar la misma causa en TODO el video y corregirla en todas partes, no solo donde la vio.
  Un dibujo que cruza un corte conserva su tamaño y su lugar. Sombra del fondo fija todo el video, nunca que entre y salga con los textos.
- Antes de armar en calidad final, comprobar que estén todas las tomas, y mostrar una versión liviana completa para aprobar el ritmo.
- **Frases repetidas escondidas:** una palabra de más de 1,1 s en la transcripción puede tapar una frase dicha dos veces. Transcribir ese pedazo solo,
  mirar el espectrograma y dejar la última. Después de cada corte, leer el guion seguido: la frase debe tener sentido completo.
- **Tomas de apoyo de 6 a 7 segundos.** Tapan uniones que se notan y gestos raros (espantar un insecto). Las propias llevan el mismo grano sutil que las de banco.
- **Una toma de apoyo se escoge primero por bella y clara, nunca solo por tapar un corte.** Si no emociona ni se entiende sola, no va: mejor la persona
  hablando. En los primeros 20 segundos, casi siempre gana la persona mirando a cámara.
- Medir cada toma de apoyo cuadro a cuadro antes de usarla: el iPhone a veces pega un brinco a mitad del video. Escoger un pedazo sin brincos.
- **Luz cálida de cámara** (naranja, unos 18 cuadros, el punto más fuerte en el corte): para cortes con cambio de tamaño que no tapa una toma. Pocas veces.
- **Testimonio vertical dentro de un video horizontal:** lámina flotante sobre una toma propia, con su voz limpia al mismo volumen y subtítulos.
- Un dibujo entra solo si se entiende por qué está ahí; si hay que explicarlo, sobra. El video cierra suave a negro, sin cortar en seco.
- Pocos saltos de encuadre. No estirar la toma: el plano más cercano, nunca menos ancho que la salida en 1080p.

## Qué es de todos y qué es de cada marca
- **De todos (este archivo):** cómo se corta, se encuadra, se limpia la voz, se igualan las pieles, se mezcla, se dan los tiempos y se revisa.
- **De cada marca (`proyectos/<marca>/REGLAS.md` y `marca.toml`):** letra, colores, símbolos, concepto, cierre, música y palabras.
  Leer el `REGLAS.md` de la marca ANTES de editarle algo. Marca nueva: copiar `_plantilla` y llenarla con lo que Jose diga, no con lo de otro cliente.
- **Exclusivo de Coloreando Corazones, nunca en otra marca:** la letra Raíz, el arco con sol, el papel crema con escritura a mano, el trazo y los
  colores terracota, el solecito de la cinta, el piano con pajaritos y su cierre del retiro. (El arco no se dibuja si la marca no trae `[arco]`.)
- Las **herramientas** sí sirven a cualquiera, con la letra y los colores de su marca: palabra grande, título de detrás, cinta, sombra de abajo, ambiente, cierre en video.

## Reel de testimonio: herramientas para cualquier marca
- `animacion = "cine"` en la marca: en `acentos.txt`, `pequeño > GRANDE < pequeño abajo`. Que no quede una palabra suelta en pantalla.
- En `plan.json`, por tramo: `cerca` (1.2 o más) y `calla` (la imagen sigue, el sonido de la toma se apaga; un segundo o una lista de ratos `[desde, hasta]`).
- `--cierre-video ARCHIVO` pone un cierre ya hecho; `--acercar` quita aire de arriba. `portal.json` (`solape`, `medidas`) funde la última toma con el cierre:
  la toma entera se va en luz; nunca papel detrás de la persona recortada, porque se ve pegada.
- Cierre nuevo de un cliente: volver a medir sus formas, los tiempos de cada renglón y la duración de la música. Sus letras pequeñas deben leerse en un celular.
- `piel.cube` en la carpeta del reel corrige la piel de esa persona encima del look, medida por zonas (tono 58-61 = verdosa; pareja = 48-52).
- Título de detrás: `[tipografia] detras`, `detras_peso`, `detras_color`, `detras_ancho`, `detras_asoma`, `detras_junta`; con listas, una letra por renglón.
  Si la letra de la marca no es una fuente sino un dibujo: `detras_js` y, para la palabra acentuada, `acento_js`.
- **Cinta que pasa** (última fecha, cupos): `reels/cinta.py`, `dibujar` y `poner` encima del reel terminado, con el sonido copiado tal cual. Arriba del
  título (y = 270, zona segura), 4 px por cuadro; una «o» entre números, pequeña. La fecha debe decir lo mismo que el cierre. Probarla en borrador en Instagram.
- **Sombra de abajo** (`velo`, 0 a 1): difuminada solo desde el borde inferior, sin esquinas y sin llegar a la cara; va debajo de las letras.
- **Ambiente real** (`sonido/ambiente.py`): muy bajito (-46 dB), solo lo que va con el lugar, sin soplido ni sonidos ásperos que se repiten.
- Música: `sonido/instrumento.py` toca una partitura con el piano instalado en el Mac. Los efectos, en el acorde que suena. `sonido/escritura.py`: roce de lápiz real.
- **Criterio con el tiempo en pantalla:** la palabra con fuerza se queda; un «y», «que» o «para» nunca ocupa solo la pantalla ni cierra un renglón.
  Leer la lista de subtítulos con sus tiempos antes de armar.
- **La última palabra de la persona («gracias») se oye y se lee**, aunque haya que apagar otras voces alrededor.
- **Nunca un corte con cambio de plano y enseguida un zoom suave.**

## Color
- Cada persona se iguala consigo misma entre cámaras; nunca llevar pieles distintas al mismo tono.
- **Acabado aprobado (21 dic 2026), look `podcast-cine`:** negros abiertos, poco contraste, pieles ni amarillas ni pálidas, y encima un
  LUT de película muy sutil (`color/pelicula.py`). La sección `[final]` lo mide en la cara de cada plano (`podcast/revelado.py`).
- **Mist:** suave; en la toma general, una quinta parte (`acabado.general`), porque sus ventanas ya traen resplandor.
- `revelado.pasar` pone el acabado encima de planos ya terminados: sirve cuando los originales no están a mano.

**Palabras grandes y finales (27 dic 2026)**
- Una palabra acentuada siempre termina de escribirse y se queda quieta para leerla (0,8 s; con prisa, mínimo cerca de 0,5 s) antes de irse. Lo hace solo `acentos_completos` en `hofman/reels/subtitulos.py`; antes de entregar, mirar un cuadro de cada una justo antes de salir.
- Si una palabra grande no alcanza a leerse ni apretando los tiempos (menos de 0,45 s ya escrita), va como renglón normal (automático, 28 dic 2026).
- Sin cierre: quitar `--cierre-video`, dejar cerca de 1 s después de la última palabra y salir suave a negro con la música bajando. Nunca labios mudos.
- El cuadro en que se detiene la persona al final va con los ojos abiertos: mirarlo antes de entregar y mover `quieta` unos cuadros si hace falta.
- Los pajaritos o el ambiente suenan a ruido cuando la voz viene de una toma ruidosa: en esas, no ponerlos.
- Si se arma de nuevo la imagen, volver a empatar la voz frase por frase con la imagen nueva: los cortes pueden variar unos cuadros.

**Revisión completa ANTES de entregar CUALQUIER cosa, también una vista previa** (regla de Jose, 30 dic 2026: una clienta encontró un corte de voz malo y él quedó mal)
- **Jamás entregarle a Jose un video, ni siquiera de prueba, sin haber comprobado que no hay errores de cortes, voz, textos, guion, labios ni imagen.**
  Vale para reels, podcast, VSL y piezas, y para cada versión nueva. Orden: 1) leer el guion final seguido, con sentido completo; 2) mirar el sonido de cada
  unión; 3) comparar cada texto con lo que se oye, tildes incluidas; 4) ver el video entero, varios cuadros por segundo; 5) medir cara, zona segura y volumen.
- Lo que no se pueda comprobar (Claude mide el sonido, no lo oye) se dice al entregar, con el segundo exacto. Nunca decir «está perfecto» sin haberlo mirado.
- Nada sube a Drive sin pasar por la revisión completa, en el archivo final y no en las partes. Si algo falla, se corrige y se revisa de nuevo desde el principio.
- **Nunca pegar pedazos de voz a mitad de frase** para borrar unas palabras: suena atropellado aunque el texto
  cuadre. Un corte de voz entra y sale en silencio real, con 0,2 s o más de pausa. Si lo que sobra está en medio de la frase, la parte que falta va escrita
  en pantalla con música, y la voz vuelve donde ella de verdad respira.
- Bajo una lámina sin voz, el ruido de la sala sigue sonando: si se apaga del todo, se siente un hueco.
- El texto de una lámina se va antes de que la lámina se levante: si no, cruza la cara.
- Que la transcripción diga la frase correcta NO prueba que suene bien. Mirar pausas, espectrograma de cada unión y cuadros de cada salida de texto.
- Si Claude ve algo raro o dudoso mientras arma, no lo da por bueno: lo arregla o se lo dice a Jose antes de entregar.
