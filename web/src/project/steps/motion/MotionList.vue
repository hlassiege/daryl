<script setup lang="ts">
/**
 * Les motions de la timeline, dans l'ordre : timecode, titre, genre, état du rendu et ce qui est dit pendant.
 * Un clic choisit le motion ; celui que la lecture traverse est marqué d'un trait.
 */
import { nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { tcd, type Motion, type MotionState } from "../montage/types";
import { renderOf, type MotionWords } from "./state";

const props = defineProps<{
  motions: Motion[]; states: Record<string, MotionState>; words: Record<string, MotionWords> | null;
  selected: string | null; playing: string | null;
  /** les motions sur lesquels une demande à Daryl est en file ou en cours */
  busy: Set<string>;
}>();
const emit = defineEmits<{ select: [string] }>();

const { t } = useI18n();
const list = ref<HTMLElement>();
// le motion choisi au clavier reste visible (à l'ouverture : au milieu de la liste)
let first = true;
watch(() => props.selected, async (id) => {
  await nextTick();
  const row = list.value?.querySelector(`[data-motion="${id}"]`);
  if (!row) return;
  row.scrollIntoView({ block: first ? "center" : "nearest" });
  first = false;
}, { immediate: true });
</script>

<template>
  <div ref="list" class="list">
    <button v-for="m in motions" :key="m.id" class="row" :data-motion="m.id"
      :class="{ on: m.id === selected, live: m.id === playing }" @click="emit('select', m.id)">
      <span class="tc mono">{{ tcd(m.at) }}</span>
      <span class="title">{{ m.title || m.id }}</span>
      <span class="meta">
        <span class="kind">{{ m.kind }}</span>
        <span v-if="busy.has(m.id)" class="daryl mono" :title="t('motions.darylBusy')">Daryl…</span>
        <span class="st mono" :class="renderOf(states[m.id]).key" :title="states[m.id]?.error ?? ''">
          {{ t(`motions.render.${renderOf(states[m.id]).key}`, { pct: renderOf(states[m.id]).pct }) }}
        </span>
      </span>
      <span class="says" :class="{ none: words && !words[m.id]?.during }">
        {{ words ? (words[m.id]?.during || t(words[m.id]?.inserted ? "motions.notTranscribed" : "motions.noVoice")) : "" }}
      </span>
    </button>
  </div>
</template>

<style scoped>
.list { display: flex; flex-direction: column; overflow-y: auto; min-height: 0; }
.row {
  display: grid; grid-template-columns: 62px minmax(0, 1fr); grid-template-areas: "tc title" "tc meta" "tc says";
  column-gap: 10px; row-gap: 3px; padding: 9px 12px 9px 10px; border: none; border-left: 3px solid transparent;
  background: transparent; text-align: left; cursor: pointer; font: inherit;
}
.row + .row { border-top: 1px solid var(--line-soft); }
.row:hover { background: var(--bg-softer); }
.row.on { background: var(--bg-soft); border-left-color: var(--ink); }
.row.live:not(.on) { border-left-color: var(--line-strong); }
.tc { grid-area: tc; font-size: 12px; color: var(--muted); padding-top: 1px; }
.row.on .tc { color: var(--ink); font-weight: 600; }
.title { grid-area: title; font-size: 13px; color: var(--ink); font-weight: 500; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta { grid-area: meta; display: flex; align-items: center; gap: 8px; min-width: 0; }
.kind { font-size: 11.5px; color: var(--faint); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.st { margin-left: auto; flex-shrink: 0; font-size: 10.5px; padding: 0 5px; border-radius: 3px; line-height: 16px; border: 1px solid var(--line-strong); color: var(--muted); }
.st.ready { border-color: transparent; background: #E7F3EF; color: #1F7A6C; }
.st.rendering { border-color: #CFC3F6; color: #5B3FC4; }
.st.error { border-color: transparent; background: var(--red-bg); color: var(--red-ink); }
.st.none { border-style: dashed; border-color: var(--dash); color: var(--faint); }
.daryl { flex-shrink: 0; font-size: 10.5px; color: #7C5CE0; }
.says { grid-area: says; font-size: 12px; color: var(--muted); font-style: italic; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-height: 1.3em; }
.says.none { color: var(--off); }
</style>
