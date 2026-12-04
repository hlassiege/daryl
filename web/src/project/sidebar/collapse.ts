/**
 * Barre latérale dépliée ou réduite à une colonne d'icônes.
 *
 * Règle : on retient deux états, l'un pour les éditeurs larges (storyboard, montage, motion design), l'autre
 * pour tous les autres écrans. Par défaut la barre est réduite sur les éditeurs larges et dépliée ailleurs ;
 * le bouton de la barre change l'état du type d'écran affiché, et ce choix reste (localStorage). Ainsi,
 * entrer dans le montage replie la barre, en sortir la déplie, sauf si on en a décidé autrement.
 */
import { computed, reactive } from "vue";
import { useRoute } from "vue-router";

/** les étapes qui ont besoin de toute la largeur */
export const WIDE_STEPS = new Set(["storyboard", "montage", "motion"]);

const KEY = "studio.sidebar";

function load(): { normal: boolean; wide: boolean } {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return { normal: saved.normal === true, wide: saved.wide !== false };
  } catch {
    return { normal: false, wide: true };
  }
}

/** réduite (true) ou dépliée, par type d'écran */
const collapsedBy = reactive(load());

export function useSidebarCollapse() {
  const route = useRoute();
  const wide = computed(() => route.name === "step" && WIDE_STEPS.has(String(route.params.step)));
  const collapsed = computed(() => (wide.value ? collapsedBy.wide : collapsedBy.normal));
  function toggle() {
    if (wide.value) collapsedBy.wide = !collapsedBy.wide;
    else collapsedBy.normal = !collapsedBy.normal;
    localStorage.setItem(KEY, JSON.stringify(collapsedBy));
  }
  return { collapsed, wide, toggle };
}
