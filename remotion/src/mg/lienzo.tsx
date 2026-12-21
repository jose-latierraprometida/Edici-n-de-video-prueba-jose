// Base de las animaciones que caen en la palabra: reloj en segundos reales, texto medido (nunca se desborda),
// márgenes seguros por zona, velo de lectura y los gestos de entrada y salida que comparten todas.
import React, { useEffect, useState } from "react";
import { AbsoluteFill, continueRender, delayRender, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { ArchivoFuente } from "../tipos";
import { PropsMG } from "./comun";
import { CINE, LLEGA, SALE, va } from "../piezas/comun";

export { CINE, LLEGA, SALE, va };
export const lineal = (x: number) => x;

export type Zona = "arriba" | "centro" | "abajo" | "detras";
export type PropsAnim = Omit<PropsMG, "texto"> & {
  texto?: string;
  zona?: Zona;
  lado?: "" | "izquierda" | "derecha";  // en horizontal: solo ocupa ese lado del cuadro
  golpe?: number;        // segundo de la capa en que se dice la palabra: ahí aterriza la animación
  tiempos?: number[];    // segundo de la capa en que aterriza cada elemento
  fps_real?: number;     // cadencia del video final (la composición siempre dibuja un cuadro por cuadro)
  fuente_titulos?: string;
  peso?: number;         // peso de los títulos
  superficie?: string;   // color de tarjetas y paneles
  velo?: number;         // 0 = nada, 1 = normal: baja la luz del video detrás para que se lea sobre cualquier imagen
  piso?: number;         // 0-1: hasta dónde puede bajar en vertical (encima de los subtítulos)
};
export type Punto = { titulo: string; detalle?: string };

// ---------- texto medido ----------
export const useTipos = (fuentes: ArchivoFuente[] = []) => {
  const [manija] = useState(() => delayRender("Cargando fuentes de la animación"));
  const [listo, setListo] = useState(false);
  const clave = JSON.stringify(fuentes);
  useEffect(() => {
    Promise.all((JSON.parse(clave) as ArchivoFuente[]).map(async (f) => {
      document.fonts.add(await new FontFace(f.familia, `url(${staticFile(f.archivo)})`, { weight: f.peso }).load());
    })).catch((e) => console.error("Fuente no cargada", e)).finally(() => setListo(true));
  }, [clave]);
  useEffect(() => { if (listo) continueRender(manija); }, [listo, manija]);
  return listo;
};

let lienzo: CanvasRenderingContext2D | null = null;
export type Letra = { fuente: string; peso: number; aire?: number };   // aire: espacio entre letras en em
export const medir = (texto: string, tam: number, l: Letra) => {
  lienzo = lienzo ?? document.createElement("canvas").getContext("2d")!;
  lienzo.font = `${l.peso} 200px ${l.fuente}`;
  return (lienzo.measureText(texto).width / 200 + (l.aire ?? 0) * texto.length) * tam;
};
const partir = (palabras: string[], tam: number, ancho: number, l: Letra) => {
  const out: string[] = [];
  for (const w of palabras) {
    const junto = out.length ? `${out[out.length - 1]} ${w}` : w;
    if (out.length && medir(junto, tam, l) <= ancho) out[out.length - 1] = junto;
    else out.push(w);
  }
  return out;
};
/** El tamaño más grande que cabe en `ancho` con `lineas` renglones como mucho, y los renglones parejos. */
export const ajustar = (texto: string, l: Letra, ancho: number, max: number, lineas = 2, alto = Infinity, interlinea = 1.12) => {
  const palabras = texto.trim().split(/\s+/).filter(Boolean);
  if (!palabras.length) return { tam: max, renglones: [] as string[], alto: 0, ancho: 0 };
  let tam = max;
  let r = partir(palabras, tam, ancho, l);
  const cabe = () => r.length <= lineas && r.length * tam * interlinea <= alto && r.every((x) => medir(x, tam, l) <= ancho);
  while (!cabe() && tam > 8) { tam *= 0.965; r = partir(palabras, tam, ancho, l); }
  // mismo número de renglones, lo más parejos posible (sin palabras huérfanas)
  let a = 0, b = ancho;
  for (let i = 0; i < 12; i++) {
    const m = (a + b) / 2, q = partir(palabras, tam, m, l);
    if (q.length <= r.length && q.every((x) => medir(x, tam, l) <= m)) b = m; else a = m;
  }
  r = partir(palabras, tam, b, l);
  return { tam, renglones: r, alto: r.length * tam * interlinea, ancho: Math.max(...r.map((x) => medir(x, tam, l))) };
};

// ---------- color ----------
const rgb = (hex: string) => {
  const h = hex.replace("#", "");
  const c = h.length === 3 ? h.split("").map((x) => x + x).join("") : h;
  return [0, 2, 4].map((i) => parseInt(c.slice(i, i + 2), 16) || 0);
};
export const alfa = (hex: string, a: number) => `rgba(${rgb(hex).join(",")},${a})`;
export const mezcla = (a: string, b: string, k: number) => {
  const x = rgb(a), y = rgb(b);
  return `#${x.map((v, i) => Math.round(v + (y[i] - v) * k).toString(16).padStart(2, "0")).join("")}`;
};
export const luz = (hex: string) => {
  const [r, g, b] = rgb(hex).map((v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contraste = (a: string, b: string) => (Math.max(luz(a), luz(b)) + 0.05) / (Math.min(luz(a), luz(b)) + 0.05);
/** De los colores dados, el que mejor se lee sobre `fondo`. */
export const tinta = (fondo: string, ...opciones: string[]) =>
  opciones.reduce((m, c) => (contraste(c, fondo) > contraste(m, fondo) ? c : m));

// ---------- escena ----------
export const useEscena = (p: PropsAnim) => {
  const listo = useTipos(p.fuentes);
  const f = useCurrentFrame();
  const { fps, width: W, height: H, durationInFrames } = useVideoConfig();
  const real = p.fps_real || fps;
  const t = f / real;
  const dur = durationInFrames / real;
  const vertical = H > W;
  const u = Math.min(W, H) / 1080;
  const zona: Zona = p.zona || "centro";
  const color = p.color || "#FFFFFF", acento = p.acento || "#F4D3B4", superficie = p.superficie || "#15110F";
  const cuerpo = p.fuente || "Archivo, Helvetica Neue, sans-serif";
  const titulos = p.fuente_titulos || cuerpo;
  const lado = vertical ? "" : p.lado || "";
  // márgenes seguros: en vertical, la interfaz de Instagram tapa arriba, abajo y a la derecha
  const margen = vertical ? (zona === "abajo" ? 118 : 88) * u : 0.06 * W;
  const caja = {
    x: lado === "derecha" ? W * 0.58 : margen,
    w: lado ? W * 0.42 - margen : W - 2 * margen,
    y0: vertical ? H * 0.14 : H * 0.085,
    y1: vertical ? H * (p.piso || 0.78) : H * 0.9,
  };
  const golpe = p.golpe ?? 0.3;
  const tiempos = (n: number) => Array.from({ length: n }, (_, i) => p.tiempos?.[i] ?? golpe + i * 0.7);
  // salida escalonada: 0 = quieto, 1 = ya se fue (el último cuadro queda limpio)
  const adios = (i = 0, paso = 0.045, largo = 0.42) => va(t, dur - 0.06 - largo - 0.14 + Math.min(i * paso, 0.14), dur - 0.06 - 0.14 + Math.min(i * paso, 0.14), 0, 1, SALE);
  /** y de arriba de un bloque de alto h según la zona */
  const ubicar = (h: number, z: Zona = zona) =>
    z === "arriba" || z === "detras" ? caja.y0 : z === "abajo" ? caja.y1 - h : Math.max(caja.y0, Math.min(caja.y1 - h, vertical ? H * 0.47 - h / 2 : (H - h) / 2));
  return { listo, t, dur, real, fps, W, H, u, vertical, zona, lado, caja, golpe, tiempos, adios, ubicar, color, acento, superficie, cuerpo, titulos,
    peso: p.peso || 800, velo: p.velo ?? 1, fondo: p.fondo || "" };
};
export type Escena = ReturnType<typeof useEscena>;

/** Lienzo con velo de lectura y cámara 3D que deriva muy despacio. y, h: dónde está el bloque. */
export const Marco: React.FC<{ e: Escena; y: number; h: number; x?: number; w?: number; velo?: number; quieto?: boolean; children: React.ReactNode }> =
  ({ e, y, h, x = e.caja.x, w = e.caja.w, velo = 1, quieto, children }) => {
    const k = va(e.t, 0, e.dur, -1, 1, lineal);
    const o = va(e.t, 0, e.golpe + 0.25, 0, 1, CINE) * (1 - va(e.t, e.dur - 0.5, e.dur - 0.05, 0, 1, CINE)) * e.velo * velo;
    const cx = x + w / 2, cy = y + h / 2;
    const tono = luz(e.color) > 0.35 ? "8,6,6" : "255,252,248";
    // como si bajaran la luz de la escena: una rampa de borde a borde, nunca una mancha detrás del texto
    const rampa = (hacia: string, lleno: number, fin: number, a: number) => `linear-gradient(${hacia}, ${[0, 0.15, 0.32, 0.5, 0.68, 0.85, 1]
      .map((q) => `rgba(${tono},${(a * (1 + Math.cos(Math.PI * q)) / 2).toFixed(3)}) ${(lleno + (fin - lleno) * q).toFixed(1)}px`).join(", ")})`;
    const velos = e.lado ? rampa(e.lado === "derecha" ? "to left" : "to right", e.caja.w * 0.6, e.W * 0.72, 0.74)
      : e.zona === "arriba" ? rampa("to bottom", y + h * 0.55, y + h + e.H * 0.17, 0.72)
      : e.zona === "abajo" ? rampa("to top", e.H - y - h * 0.55, e.H - y + e.H * 0.15, 0.7)
      : `rgba(${tono},${e.zona === "detras" ? 0.3 : 0.62})`;
    return (
      <AbsoluteFill style={{ background: e.fondo || undefined, overflow: "hidden" }}>
        {o > 0.004 ? <AbsoluteFill style={{ opacity: o, background: velos }} /> : null}
        <AbsoluteFill style={{ perspective: 1900 * e.u, perspectiveOrigin: `${cx}px ${cy}px` }}>
          <AbsoluteFill style={{ transformStyle: "preserve-3d", transformOrigin: `${cx}px ${cy}px`,
            transform: quieto ? undefined : `rotateY(${k * 1.7}deg) rotateX(${-k * 0.8}deg) scale(${1.0 + (k + 1) * 0.011})` }}>
            {children}
          </AbsoluteFill>
        </AbsoluteFill>
      </AbsoluteFill>
    );
  };

/** Desenfoque de movimiento en una sola dirección (px). */
export const Estela: React.FC<{ id: string; x?: number; y?: number }> = ({ id, x = 0, y = 0 }) => (
  <svg width="0" height="0" style={{ position: "absolute" }}>
    <filter id={id} x="-20%" y="-60%" width="140%" height="220%" colorInterpolationFilters="sRGB">
      <feGaussianBlur stdDeviation={`${Math.max(x, 0.001)} ${Math.max(y, 0.001)}`} />
    </filter>
  </svg>
);
export const borroso = (px: number) => (px > 0.15 ? `blur(${px.toFixed(2)}px)` : undefined);

/** Renglones que suben desde una ranura, uno tras otro. ini: segundo en que arranca. */
export const Renglones: React.FC<{ e: Escena; r: string[]; tam: number; l: Letra; ini: number; color: string; sale?: number; paso?: number; alinea?: "left" | "center" | "right"; inter?: number; sombra?: boolean; largo?: number }> =
  ({ e, r, tam, l, ini, color, sale = 0, paso = 0.07, alinea = "left", inter = 1.12, sombra = true, largo = 0.7 }) => (
    <div style={{ textAlign: alinea, minWidth: Math.max(0, ...r.map((x) => medir(x, tam, l))) }}>
      {r.map((x, i) => {
        const a = ini + i * paso;
        const k = va(e.t, a, a + largo);
        return (
          <div key={i} style={{ height: tam * inter, position: "relative" }}>
            <div style={{ position: "absolute", left: -0.3 * tam, right: -0.3 * tam, padding: `0 ${0.3 * tam}px`, top: -0.24 * tam, height: tam * (inter + 0.5), overflow: "hidden",
              WebkitMaskImage: k < 1 || sale > 0 ? "linear-gradient(#000 82%, transparent 98%)" : undefined }}>
              <div style={{ marginTop: 0.24 * tam, whiteSpace: "nowrap", fontFamily: l.fuente, fontWeight: l.peso, fontSize: tam, lineHeight: inter, letterSpacing: `${l.aire ?? 0}em`, color,
                transform: `translateY(${((1 - k) * 1.35 - sale * 0.5) * 100}%) rotate(${(1 - k) * 3}deg)`, transformOrigin: "0% 100%", opacity: Math.min(1, k * 2.2) * (1 - sale),
                filter: borroso(sale * 8 * e.u), textShadow: sombra ? `0 ${2 * e.u}px ${22 * e.u}px rgba(0,0,0,.5)` : undefined }}>{x}</div>
            </div>
          </div>
        );
      })}
    </div>
  );

/** Superficie oscura con canto de luz: la base de tarjetas y paneles. brillo 0-1: destello que la recorre. */
export const Panel: React.FC<{ e: Escena; w: number; h: number; radio?: number; tono?: string; opaco?: number; brillo?: number; estilo?: React.CSSProperties; children?: React.ReactNode }> =
  ({ e, w, h, radio = 34 * e.u, tono = e.superficie, opaco = 0.86, brillo = 0, estilo, children }) => (
    <div style={{ position: "absolute", width: w, height: h, borderRadius: radio, overflow: "hidden", ...estilo,
      background: `linear-gradient(150deg, ${alfa(mezcla(tono, "#ffffff", 0.09), opaco)} 0%, ${alfa(tono, opaco)} 46%, ${alfa(mezcla(tono, "#000000", 0.25), opaco)} 100%)`,
      boxShadow: `0 ${26 * e.u}px ${70 * e.u}px rgba(0,0,0,.42), 0 ${4 * e.u}px ${14 * e.u}px rgba(0,0,0,.3), inset 0 ${1.6 * e.u}px 0 rgba(255,255,255,.2), inset 0 0 0 ${1.2 * e.u}px rgba(255,255,255,.075)` }}>
      {children}
      {brillo > 0 && brillo < 1 ? <div style={{ position: "absolute", top: "-30%", bottom: "-30%", width: "34%", left: `${-50 + brillo * 170}%`, transform: "rotate(16deg)",
        background: "linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.26), rgba(255,255,255,0))", opacity: Math.sin(brillo * Math.PI) }} /> : null}
    </div>
  );

/** 1.250 · 12,5 — separadores en español */
export const numero = (v: number, dec = 0) => {
  const [a, b] = Math.abs(v).toFixed(dec).split(".");
  return `${v < 0 ? "-" : ""}${a.replace(/\B(?=(\d{3})+(?!\d))/g, ".")}${b ? `,${b}` : ""}`;
};
