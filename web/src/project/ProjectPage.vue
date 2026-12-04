<script setup lang="ts">
/** Une étape d'un projet : un en-tête commun (phase, titre, statut, précédent / suivant, terminé) et l'écran de l'étape. */
import { computed, defineAsyncComponent, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import NavIcon from "../components/NavIcon.vue";
import { WIDE_STEPS } from "./sidebar/collapse";
import { firstCur, stepById, STEPS } from "./steps";
import { act, open, store } from "./store";

const SCREENS: Record<string, ReturnType<typeof defineAsyncComponent>> = {
  angle: defineAsyncComponent(() => import("./steps/AngleStep.vue")),
  titre: defineAsyncComponent(() => import("./steps/TitleStep.vue")),
  vignette: defineAsyncComponent(() => import("./steps/VignetteStep.vue")),
  script: defineAsyncComponent(() => import("./steps/ScriptStep.vue")),
  roast: defineAsyncComponent(() => import("./steps/RoastStep.vue")),
  tournage: defineAsyncComponent(() => import("./steps/TournageStep.vue")),
  derush: defineAsyncComponent(() => import("./steps/DerushStep.vue")),
  transcript: defineAsyncComponent(() => import("./steps/SourceStep.vue")),
  storyboard: defineAsyncComponent(() => import("./steps/StoryboardStep.vue")),
  montage: defineAsyncComponent(() => import("./steps/MontageStep.vue")),
  motion: defineAsyncComponent(() => import("./steps/MotionStep.vue")),
  selection: defineAsyncComponent(() => import("./steps/SelectionStep.vue")),
  smontage: defineAsyncComponent(() => import("./steps/SMontageStep.vue")),
  rendu: defineAsyncComponent(() => import("./steps/RenduStep.vue")),
  description: defineAsyncComponent(() => import("./steps/DescriptionStep.vue")),
  upload: defineAsyncComponent(() => import("./steps/UploadStep.vue")),
};

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const pid = computed(() => String(route.params.pid));
const project = computed(() => (store.project?.id === pid.value ? store.project : null));
const step = computed(() => stepById(String(route.params.step ?? "")));

watch(pid, async (id) => {
  try {
    await open(id);
  } catch {
    router.replace("/");
  }
}, { immediate: true });

// /p/:id ou une étape pas encore portée : on va à l'étape en cours
watch([project, () => route.params.step], ([p]) => {
  if (p && !step.value) router.replace(`/p/${p.id}/${firstCur(p)}`);
}, { immediate: true });

watch([project, step, locale], ([p, s]) => {
  if (p && s) document.title = `${s.label} · ${p.title} · Daryl`;
}, { immediate: true });

const index = computed(() => (step.value ? STEPS.findIndex((s) => s.id === step.value!.id) : 0));
const prev = computed(() => STEPS[index.value - 1]);
const next = computed(() => STEPS[index.value + 1]);
const state = computed(() => (project.value && step.value ? project.value.status[step.value.id] ?? "todo" : "todo"));
/** On ne passe aux titres qu'avec un angle retenu. */
const blocked = computed(() => step.value?.id === "angle" && !(project.value && project.value.angle_sel != null
  && project.value.angles[project.value.angle_sel]));

/** « Préprod · étape 2 sur 5 » : la place de l'étape dans sa phase */
const where = computed(() => {
  const s = step.value;
  if (!s) return "";
  const siblings = STEPS.filter((x) => x.g === s.g);
  return t("project.stepOf", {
    phase: t(`steps.phasesShort.${s.g}`), n: siblings.findIndex((x) => x.id === s.id) + 1, total: siblings.length,
  });
});

/** les éditeurs larges gardent un en-tête plus bas, pour laisser la hauteur à la timeline */
const compact = computed(() => !!step.value && WIDE_STEPS.has(step.value.id));

function toggleDone() {
  if (step.value) act(`/steps/${step.value.id}`, { done: state.value !== "done" });
}
</script>

<template>
  <template v-if="project && step">
    <header :class="{ compact }">
      <div class="titles">
        <span class="where">{{ where }}</span>
        <div class="title-row">
          <h1>{{ step.label }}</h1>
          <span class="state-chip" :class="state">{{ t(`project.state.${state}`) }}</span>
        </div>
      </div>
      <div class="actions">
        <RouterLink v-if="prev" :to="`/p/${project.id}/${prev.id}`" class="btn md nav-btn" :title="t('project.prevStep')">
          <NavIcon name="prev" :size="14" />{{ prev.label }}
        </RouterLink>
        <button
          v-if="next" class="btn md nav-btn" :class="{ dark: state === 'done' }" :disabled="blocked"
          :title="blocked ? t('project.needAngle') : t('project.nextStep')" @click="router.push(`/p/${project.id}/${next.id}`)"
        >
          {{ next.label }}<NavIcon name="next" :size="14" />
        </button>
        <button class="btn md" :class="{ dark: state !== 'done' }" @click="toggleDone">
          {{ state === "done" ? t("project.reopen") : t("project.markDone") }}
        </button>
      </div>
    </header>
    <div class="body">
      <component :is="SCREENS[step.id]" :key="`${project.id}-${step.id}`" />
    </div>
  </template>
  <div v-else class="loading eyebrow">{{ t("common.loading") }}</div>
</template>

<style scoped>
header {
  flex-shrink: 0; display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 20px 40px; border-bottom: 1px solid var(--line); white-space: nowrap;
}
header.compact { padding: 10px 24px; }
.titles { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.where { font-size: 13px; color: var(--muted-2); }
.title-row { display: flex; align-items: center; gap: 12px; min-width: 0; }
h1 { margin: 0; font-size: 28px; line-height: 1.1; font-weight: 600; letter-spacing: -0.02em; overflow: hidden; text-overflow: ellipsis; }
.compact .where { font-size: 12px; }
.compact .titles { gap: 2px; }
.compact h1 { font-size: 20px; }
.actions { display: flex; gap: 8px; align-items: center; flex-shrink: 0; }
.nav-btn { gap: 6px; padding: 0 12px; }
.body { flex: 1; min-height: 0; overflow: auto; }
.loading { padding: 32px; }
</style>
