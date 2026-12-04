<script setup lang="ts">
/**
 * L'état d'une étape en picto : terminée (coche verte), en cours (cercle à moitié plein, ocre),
 * à faire (cercle pointillé), sautée (cercle pointillé barré, plus pâle).
 */
import { useI18n } from "vue-i18n";
import type { StepState } from "./types";

withDefaults(defineProps<{ state: StepState; size?: number }>(), { size: 15 });
const { t } = useI18n();
</script>

<template>
  <svg role="img" :aria-label="t(`project.state.${state}`)" :width="size" :height="size" viewBox="0 0 24 24" class="step-icon">
    <template v-if="state === 'done'">
      <circle cx="12" cy="12" r="9" style="fill: var(--ok)" />
      <path d="M8 12.5l2.8 2.8L16.2 9.5" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
    </template>
    <template v-else-if="state === 'cur'">
      <circle cx="12" cy="12" r="8.5" fill="none" style="stroke: var(--ocher)" stroke-width="2" />
      <path d="M12 5.5a6.5 6.5 0 0 1 0 13z" style="fill: var(--ocher)" />
    </template>
    <template v-else-if="state === 'skip'">
      <circle cx="12" cy="12" r="8.5" fill="none" style="stroke: var(--off-2)" stroke-width="1.6" stroke-dasharray="3 2.6" />
      <path d="M7 17L17 7" style="stroke: var(--off)" stroke-width="1.8" stroke-linecap="round" />
    </template>
    <circle v-else cx="12" cy="12" r="8.5" fill="none" style="stroke: var(--off)" stroke-width="1.8" stroke-dasharray="3 2.6" />
  </svg>
</template>

<style scoped>
.step-icon { flex-shrink: 0; display: block; }
</style>
