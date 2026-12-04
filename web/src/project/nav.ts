/** Ce que la barre latérale et la vue d'ensemble affichent de chaque étape. */
import { locale, t } from "../i18n";
import { PHASES, STEPS, type Phase, type Step } from "./steps";
import type { Project, ProjectSummary, StepState } from "./types";

/** L'image d'un projet : la vignette de la première variante qui en a une (null : aucune). */
export function coverUrl(p: Pick<ProjectSummary, "id" | "thumb">): string | null {
  return p.thumb ? `/api/projects/${p.id}/files/${p.thumb.split("/").map(encodeURIComponent).join("/")}` : null;
}

/** Petit libellé à droite de chaque étape. */
export function stepSub(p: Project, id: string): string {
  switch (id) {
    case "titre": {
      const n = p.titles.filter((x) => x.pick).length;
      return n ? t("nav.sub.titlesKept", n) : "";
    }
    case "vignette": {
      const n = p.thumbs.filter((x) => x.pick).length;
      return n ? t("nav.sub.thumbsKept", n) : "";
    }
    case "script": return p.runtime.script_words ? t("nav.sub.words", p.runtime.script_words) : "";
    case "roast": return p.runtime.roast_score != null ? `${p.runtime.roast_score.toLocaleString(locale())}/10` : "";
    case "tournage": return p.runtime.plans.total ? t("nav.sub.shots", { done: p.runtime.plans.done, total: p.runtime.plans.total }) : "";
    case "derush": return p.rushes.length ? t("nav.sub.rushes", p.rushes.length) : "";
    case "transcript": return p.source ? (p.source.kind === "import" ? t("nav.sub.imported") : t("nav.sub.roughCut")) : "";
    case "selection": return p.runtime.shorts.count ? t("nav.sub.shorts", p.runtime.shorts.count) : "";
    case "smontage": return p.runtime.shorts.montages ? `${p.runtime.shorts.montages}/${p.runtime.shorts.count}` : "";
    default: return "";
  }
}

export interface StepItem extends Step { state: StepState; sub: string }
export interface StepGroup { g: Phase; label: string; items: StepItem[] }

/** Les étapes du projet, par phase. */
export function stepGroups(p: Project): StepGroup[] {
  const phases = [...new Set(STEPS.map((s) => s.g))];
  return phases.map((g) => ({
    g,
    label: PHASES[g],
    items: STEPS.filter((s) => s.g === g).map((s) => {
      const state = p.status[s.id] ?? "todo";
      return { ...s, state, sub: stepSub(p, s.id) };
    }),
  }));
}
