<script setup lang="ts">
/**
 * La barre latérale : la navigation générale (projets, nouveau projet, bibliothèque), ou, dans un projet,
 * le projet et ses étapes groupées par phase. Réduite, elle ne garde qu'une colonne d'icônes (voir collapse.ts).
 * Un seul défilement pour toute la barre, pied compris (bibliothèque, réglages, worker).
 */
import { computed, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute } from "vue-router";
import NavIcon, { type NavIconName } from "../../components/NavIcon.vue";
import { api } from "../../lib/api";
import { usePolling } from "../../lib/composables";
import { stepGroups } from "../nav";
import { firstCur } from "../steps";
import StepIcon from "../StepIcon.vue";
import { loadList, store } from "../store";
import { useSidebarCollapse } from "./collapse";
import ProjectCard from "./ProjectCard.vue";

const { t } = useI18n();
const route = useRoute();
const { collapsed, toggle } = useSidebarCollapse();

const pid = computed(() => (typeof route.params.pid === "string" ? route.params.pid : null));
const project = computed(() => (pid.value && store.project?.id === pid.value ? store.project : null));

onMounted(() => loadList().catch(() => {}));

// le worker exécute tous les jobs : s'il est arrêté, rien n'avance
const workerAlive = ref<boolean | null>(null);
usePolling(async () => {
  try {
    workerAlive.value = (await api<{ worker: { alive: boolean } }>("/api/status")).worker.alive;
  } catch {
    workerAlive.value = null;
  }
  return 5000;
});
const workerTitle = computed(() => (workerAlive.value === null ? t("nav.apiUnreachable")
  : workerAlive.value ? t("nav.workerAlive") : t("nav.workerDownHint")));

interface Entry { to: string; label: string; icon: NavIconName; on: boolean }

const globalNav = computed<Entry[]>(() => [
  { to: "/", label: t("nav.projects"), icon: "projects", on: route.name === "home" },
  { to: "/nouveau", label: t("nav.newProject"), icon: "new", on: route.name === "new" },
  { to: "/bibliotheque", label: t("nav.library"), icon: "library", on: route.name === "library" },
]);

/** le pied (la bibliothèque y figure dans un projet ; hors projet, la navigation générale l'a déjà) */
const bottomNav = computed<Entry[]>(() => [
  ...(project.value ? [{ to: "/bibliotheque", label: t("nav.library"), icon: "library" as const, on: false }] : []),
  { to: "/settings", label: t("nav.settings"), icon: "settings", on: route.name === "settings" },
]);

const currentStep = computed(() => (route.name === "step" ? String(route.params.step) : null));
/** l'étape mise en avant : celle affichée, sinon (vue d'ensemble, médias) celle où reprendre le projet */
const focusStep = computed(() => currentStep.value ?? (project.value ? firstCur(project.value) : null));

/** une seule phase dépliée à la fois : celle de l'étape mise en avant, ou celle qu'on vient d'ouvrir */
const openPhase = ref<string | null>(null);

const groups = computed(() => {
  const p = project.value;
  if (!p) return [];
  return stepGroups(p).map((g) => {
    const items = g.items.map((s) => ({ ...s, on: s.id === currentStep.value }));
    const n = g.g === "short" ? p.runtime.shorts.count : 0;
    const label = t(`steps.phasesShort.${g.g}`);
    return {
      ...g,
      items,
      short: n ? `${label} · ${n}` : label,
      count: `${items.filter((s) => s.state === "done" || s.state === "skip").length}/${items.length}`,
      started: items.some((s) => s.state !== "todo"),
      on: items.some((s) => s.on),
      focus: items.some((s) => s.id === focusStep.value),
      open: openPhase.value === g.g,
    };
  });
});

watch(() => groups.value.find((g) => g.focus)?.g, (g) => {
  if (g) openPhase.value = g;
}, { immediate: true });

function togglePhase(g: string, open: boolean) {
  openPhase.value = open ? null : g;
}
</script>

<template>
  <aside class="sidebar" :class="{ collapsed }">
    <div class="top">
      <RouterLink v-if="project" to="/" class="back" :title="t('nav.allProjects')">
        <NavIcon name="back" :size="14" /><span v-if="!collapsed">{{ t("nav.projects") }}</span>
      </RouterLink>
      <RouterLink v-else to="/" class="brand" :title="collapsed ? 'daryl' : undefined">
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 22 22">
          <rect width="22" height="22" rx="6" fill="#1B1A19" />
          <rect x="5" y="7.5" width="12" height="7" rx="1.5" fill="none" stroke="#EFEDE9" stroke-width="1.6" />
        </svg>
        <span v-if="!collapsed">daryl</span>
      </RouterLink>
      <button
        class="toggle" :title="collapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')"
        :aria-label="collapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')" :aria-expanded="!collapsed" @click="toggle"
      >
        <NavIcon name="sidebar" :size="16" />
      </button>
    </div>

    <div class="middle">
      <!-- hors projet : la navigation générale -->
      <nav v-if="!project" class="list global" :aria-label="t('nav.main')">
        <RouterLink
          v-for="n in globalNav" :key="n.to" :to="n.to" class="item" :class="{ on: n.on }"
          :aria-current="n.on ? 'page' : undefined" :title="collapsed ? n.label : undefined"
        >
          <NavIcon :name="n.icon" /><span v-if="!collapsed" class="label">{{ n.label }}</span>
        </RouterLink>
      </nav>

      <!-- dans un projet : le projet, puis ses étapes par phase -->
      <template v-else>
        <ProjectCard v-if="!collapsed" :project="project" />
        <div class="list">
        <RouterLink
          :to="`/p/${project.id}`" class="item overview" :class="{ on: route.name === 'project' }"
          :aria-current="route.name === 'project' ? 'page' : undefined" :title="collapsed ? t('nav.overviewShort') : undefined"
        >
          <NavIcon name="overview" :size="15" /><span v-if="!collapsed" class="label">{{ t("nav.overviewShort") }}</span>
        </RouterLink>
        <RouterLink
          :to="`/p/${project.id}/ressources`" class="item overview" :class="{ on: route.name === 'resources' }"
          :aria-current="route.name === 'resources' ? 'page' : undefined" :title="collapsed ? t('nav.projectMedia') : undefined"
        >
          <NavIcon name="media" :size="15" /><span v-if="!collapsed" class="label">{{ t("nav.projectMedia") }}</span>
        </RouterLink>
        </div>

        <nav class="phases" :aria-label="t('nav.projectSteps')">
          <div v-for="g in groups" :key="g.g" class="phase">
            <template v-if="!collapsed">
              <button class="phase-head" :class="{ started: g.started }" :aria-expanded="g.open" @click="togglePhase(g.g, g.open)">
                <NavIcon name="chevron" :size="12" class="chev" :class="{ open: g.open }" />
                <span class="label">{{ g.short }}</span>
                <span class="count">{{ g.count }}</span>
              </button>
              <div v-if="g.open" class="steps">
                <RouterLink
                  v-for="s in g.items" :key="s.id" :to="`/p/${project.id}/${s.id}`" class="item step"
                  :class="{ on: s.on }" :aria-current="s.on ? 'page' : undefined"
                >
                  <StepIcon :state="s.state" />
                  <span class="label">{{ s.label }}</span>
                  <span v-if="s.sub" class="sub">{{ s.sub }}</span>
                </RouterLink>
                <!-- le prompteur n'est pas une étape (pas de statut) : un outil du tournage, ouvert à part (téléphone) -->
                <RouterLink v-if="g.g === 'tour'" :to="`/prompteur/${project.id}`" target="_blank" class="item step tool">
                  <NavIcon name="prompter" :size="15" />
                  <span class="label">{{ t("shoot.teleprompter") }}</span>
                </RouterLink>
              </div>
            </template>
            <!-- réduite : une icône d'état par étape -->
            <template v-else>
              <div class="rail-sep" />
              <RouterLink
                v-for="s in g.items" :key="s.id" :to="`/p/${project.id}/${s.id}`" class="item step"
                :class="{ on: s.on }" :aria-current="s.on ? 'page' : undefined" :title="`${g.short} · ${s.label}${s.sub ? ` · ${s.sub}` : ''}`"
              >
                <StepIcon :state="s.state" />
              </RouterLink>
              <RouterLink v-if="g.g === 'tour'" :to="`/prompteur/${project.id}`" target="_blank" class="item step tool" :title="t('shoot.teleprompter')">
                <NavIcon name="prompter" :size="15" />
              </RouterLink>
            </template>
          </div>
        </nav>
      </template>
    </div>

    <div class="bottom">
      <RouterLink
        v-for="n in bottomNav" :key="n.to" :to="n.to" class="item small" :class="{ on: n.on }"
        :aria-current="n.on ? 'page' : undefined" :title="collapsed ? n.label : undefined"
      >
        <NavIcon :name="n.icon" :size="15" /><span v-if="!collapsed" class="label">{{ n.label }}</span>
      </RouterLink>
      <div class="worker" :class="workerAlive === null ? 'unknown' : workerAlive ? 'ok' : 'down'" :title="workerTitle">
        <span class="wdot" />
        <span v-if="!collapsed">{{ workerAlive === false ? t("nav.workerDown") : workerAlive ? t("nav.workerAlive") : t("nav.apiUnreachable") }}</span>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.sidebar {
  width: 256px; flex-shrink: 0; height: 100%; display: flex; flex-direction: column;
  padding: 12px 10px 10px; transition: width .15s ease;
  overflow-y: auto; overflow-x: hidden; scrollbar-width: thin;
}
.sidebar > * { flex-shrink: 0; }
.sidebar.collapsed { width: 58px; padding: 12px 8px 10px; }

.top { display: flex; align-items: center; justify-content: space-between; gap: 6px; min-height: 34px; margin-bottom: 14px; }
.collapsed .top { flex-direction: column; gap: 8px; }
.back, .brand { display: inline-flex; align-items: center; text-decoration: none !important; border-radius: 7px; }
.back { gap: 6px; min-height: 32px; padding: 0 8px; color: var(--muted) !important; font-size: 13px; }
.back:hover { background: var(--side-hover); color: var(--ink) !important; }
.brand { gap: 10px; padding: 6px 8px; color: var(--ink) !important; font-weight: 600; font-size: 15px; }
.collapsed .back, .collapsed .brand { padding: 0; width: 42px; justify-content: center; min-height: 32px; }
.toggle {
  width: 30px; height: 30px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
  border: none; border-radius: 7px; background: transparent; color: var(--muted-2); cursor: pointer;
}
.toggle:hover { background: var(--side-hover); color: var(--ink); }

.middle { display: flex; flex-direction: column; gap: 14px; }
.collapsed .middle { gap: 6px; align-items: stretch; }

.list { display: flex; flex-direction: column; gap: 1px; }
.item {
  display: flex; align-items: center; gap: 10px; min-height: 34px; padding: 0 8px; border-radius: 7px;
  color: var(--muted) !important; text-decoration: none !important; font-size: 14px; flex-shrink: 0;
}
.global .item { min-height: 36px; padding: 0 10px; }
.item:hover { background: var(--side-hover); color: var(--ink) !important; }
.item.on { background: #fff; box-shadow: 0 0 0 1px var(--card-line); color: var(--ink) !important; font-weight: 600; }
.global .item.on { font-weight: 500; }
.item .label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.collapsed .item { justify-content: center; padding: 0; min-height: 34px; }
.overview { color: var(--ink) !important; }

.phases { display: flex; flex-direction: column; gap: 4px; }
.collapsed .phases { gap: 0; }
.phase { display: flex; flex-direction: column; gap: 1px; }
.phase-head {
  display: flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 8px; border: 0; border-radius: 7px;
  background: transparent; font-size: 12px; font-weight: 600; color: var(--muted-2); cursor: pointer; text-align: left;
}
.phase-head.started { color: var(--ink); }
.phase-head:hover { background: var(--side-hover); }
.chev { transition: transform .12s; }
.chev.open { transform: rotate(90deg); }
.phase-head .label { flex: 1; }
.phase-head .count { font-weight: 400; color: var(--muted-2); font-variant-numeric: tabular-nums; }
.steps { display: flex; flex-direction: column; gap: 1px; padding-bottom: 6px; }
.step { padding-left: 26px; color: var(--ink) !important; }
.step .sub {
  flex-shrink: 0; max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: 12px; font-weight: 400; color: var(--muted-2); font-variant-numeric: tabular-nums;
}
.step.tool { color: var(--muted) !important; }
.rail-sep { height: 1px; background: var(--side-line); margin: 6px 8px; }

/* le pied, poussé en bas quand la barre est courte, à la suite des étapes quand elle défile */
.bottom {
  margin-top: auto; padding-top: 14px;
  display: flex; flex-direction: column; gap: 1px;
}
.item.small { min-height: 32px; font-size: 13px; }
.item.small.on { font-weight: 500; }
.worker {
  display: flex; align-items: center; gap: 10px; min-height: 28px; padding: 0 8px 0 12px;
  font-size: 12px; color: var(--faint); cursor: default;
}
.collapsed .worker { justify-content: center; padding: 0; }
.wdot { width: 7px; height: 7px; border-radius: 50%; background: var(--dash); flex-shrink: 0; }
.worker.ok .wdot { background: #3F9B6B; }
.worker.down { color: var(--red-dark); font-weight: 500; }
.worker.down .wdot { background: var(--red); }
</style>
