/** L'écran des motions : ce qui est dit pendant chaque motion, et où en est son rendu. */
import type { MotionState } from "../montage/types";

/**
 * Ce qui est dit pendant un motion (backend storyboard.motion_words) : ses mots [début, fin, texte] en temps de la
 * timeline, et sa phrase d'ancrage en trois morceaux (le contexte s'arrête aux fins de phrase). `inserted` : il passe
 * sur un clip d'un autre média (prise refaite, extrait), dont les mots ne sont pas transcrits.
 */
export interface MotionWords { words: [number, number, string][]; before: string; during: string; after: string; inserted: boolean }

/** none : composition pas encore écrite ; pending : rendu en file ou en attente. */
export type RenderKey = "ready" | "rendering" | "pending" | "error" | "none";

export function renderOf(st: MotionState | undefined): { key: RenderKey; pct: number } {
  const r = st?.render ?? "none";
  const key: RenderKey = r === "ready" || r === "error" || r === "none" ? r : ["running", "rendering"].includes(r) ? "rendering" : "pending";
  return { key, pct: Math.round((st?.progress ?? 0) * 100) };
}

/** Avant et après le motion, ce qu'on rejoue autour de lui (s). */
export const LEAD_IN = 1.5;
export const LEAD_OUT = 1.0;
