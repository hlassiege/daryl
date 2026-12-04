<script setup lang="ts">
/**
 * La fiche du motion choisi : titre, genre, durée, état du rendu, transitions d'entrée et de sortie, la consigne,
 * ce qui est dit pendant : les mots du motion surlignés dans leur phrase (le mot sous la tête de lecture
 * marqué ; un clic sur un mot y amène la lecture), puis la consigne. Rien ne s'y modifie : le placement se fait au montage.
 */
import { computed, nextTick, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { fxLabel } from "../../../lib/transitions";
import { tcd, type Motion, type MotionState } from "../montage/types";
import { renderOf, type MotionWords } from "./state";

const props = defineProps<{
  motion: Motion; state: MotionState | undefined;
  /** undefined : pas encore chargés */
  words: MotionWords | undefined; wordsError: string | null; t: number;
}>();
const emit = defineEmits<{ seek: [number]; rerender: []; ask: [string] }>();

const { t: tr, locale } = useI18n();
const num = (n: number, d = 1) => n.toLocaleString(locale.value, { maximumFractionDigits: d, minimumFractionDigits: d });
const render = computed(() => renderOf(props.state));
/** la consigne en entier (sinon ses premières lignes) */
const full = ref(false);
watch(() => props.motion.id, () => { full.value = false; });
/** le mot dit sous la tête de lecture */
const spoken = computed(() => props.words?.words.findIndex(([a, b]) => props.t >= a && props.t < b) ?? -1);
// un long motion : le mot dit reste visible dans sa phrase, qui défile avec la lecture
const anchor = ref<HTMLElement>();
watch(spoken, async (i) => {
  if (i < 0) return;
  await nextTick();
  const box = anchor.value, w = box?.querySelector<HTMLElement>(".w.now");
  if (!box || !w) return;
  if (w.offsetTop < box.scrollTop || w.offsetTop + w.offsetHeight > box.scrollTop + box.clientHeight)
    box.scrollTop = w.offsetTop - box.clientHeight / 3;
});
</script>

<template>
  <div class="details">
    <div class="head">
      <span class="id mono">{{ motion.id }}</span>
      <span class="kind">{{ motion.kind }}</span>
    </div>
    <h3 class="title">{{ motion.title || motion.id }}</h3>

    <dl class="facts">
      <div>
        <dt>{{ tr("motions.duration") }}</dt>
        <dd class="mono">{{ num(motion.dur) }} s <span class="dim">· {{ tcd(motion.at) }} → {{ tcd(motion.at + motion.dur) }}</span></dd>
      </div>
      <div>
        <dt>{{ tr("motions.enter") }}</dt>
        <dd>{{ fxLabel(motion.enter) }}</dd>
      </div>
      <div>
        <dt>{{ tr("motions.exit") }}</dt>
        <dd>{{ fxLabel(motion.exit) }}</dd>
      </div>
      <div>
        <dt>{{ tr("motions.renderState") }}</dt>
        <dd class="render" :class="render.key">
          {{ tr(`motions.renderLong.${render.key}`, { pct: render.pct, error: state?.error ?? "" }) }}
          <span v-if="render.key === 'rendering'" class="bar"><i :style="{ width: `${render.pct}%` }" /></span>
        </dd>
      </div>
    </dl>
    <div v-if="render.key === 'error'" class="actions">
      <button class="btn sm" @click="emit('rerender')">{{ tr("motions.retryRender") }}</button>
      <button class="btn sm" @click="emit('ask', tr('motions.askFixRender', { id: motion.id, error: state?.error ?? '' }))">{{ tr("motions.fixRender") }}</button>
    </div>

    <section>
      <span class="label" :title="tr('motions.anchorTitle')">{{ tr("motions.anchor") }}</span>
      <p v-if="wordsError" class="none">{{ tr("motions.wordsUnavailable", { e: wordsError }) }}</p>
      <p v-else-if="!words" class="none">{{ tr("common.loading") }}</p>
      <p v-else-if="!words.words.length" class="none">{{ tr(words.inserted ? "motions.insertedNoWords" : "motions.noWords") }}</p>
      <p v-else ref="anchor" class="anchor">
        <span v-if="words.before" class="ctx">{{ `… ${words.before} ` }}</span>
        <mark><template v-for="(w, i) in words.words" :key="i"><span class="w" :class="{ now: i === spoken }" @click="emit('seek', w[0])">{{ w[2] }}</span>{{ " " }}</template></mark>
        <span v-if="words.after" class="ctx">{{ `${words.after} …` }}</span>
      </p>
    </section>

    <section v-if="motion.idea">
      <span class="label">{{ tr("motions.idea") }}</span>
      <p class="idea" :class="{ clamp: !full }">{{ motion.idea }}</p>
      <button v-if="motion.idea.length > 280" class="link-btn more" @click="full = !full">{{ tr(full ? "motions.less" : "motions.more") }}</button>
    </section>
  </div>
</template>

<style scoped>
.details { display: flex; flex-direction: column; gap: 12px; padding: 14px 16px 16px; }
.head { display: flex; align-items: center; gap: 8px; }
.id { font-size: 11px; color: var(--faint); }
.kind { font-size: 11.5px; color: #5B3FC4; background: #EEE9FC; padding: 1px 7px; border-radius: 3px; }
.title { margin: -4px 0 0; font-size: 16px; font-weight: 600; line-height: 1.35; text-wrap: pretty; }
.facts { margin: 0; display: grid; grid-template-columns: auto minmax(0, 1fr); column-gap: 14px; row-gap: 5px; font-size: 12.5px; }
.facts > div { display: contents; }
dt { color: var(--faint); }
dd { margin: 0; color: var(--ink-2); }
.dim { color: var(--faint); }
.render.ready { color: #1F7A6C; }
.render.error { color: var(--red-ink); }
.render.none { color: var(--faint); }
.bar { display: block; height: 3px; margin-top: 4px; border-radius: 2px; background: var(--line); overflow: hidden; }
.bar i { display: block; height: 100%; background: #7C5CE0; }
.actions { display: flex; gap: 6px; }
section { display: flex; flex-direction: column; }
.label { font-size: 10.5px; letter-spacing: .06em; text-transform: uppercase; color: var(--faint); margin-bottom: 4px; }
.idea { margin: 0; font-size: 13px; line-height: 1.55; color: var(--ink-2); white-space: pre-line; text-wrap: pretty; }
.idea.clamp { display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden; }
.more { align-self: flex-start; margin-top: 4px; font-size: 12px; }
.anchor { position: relative; margin: 0; font-size: 13.5px; line-height: 1.6; color: var(--ink-2); max-height: 11.2em; overflow-y: auto; }
.ctx { color: var(--faint); }
mark { background: #FFF1C7; color: var(--ink); padding: 1px 0; box-decoration-break: clone; -webkit-box-decoration-break: clone; }
.w { cursor: pointer; border-radius: 2px; }
.w:hover { text-decoration: underline; }
.w.now { background: var(--ink); color: #fff; }
.none { margin: 0; font-size: 12.5px; color: var(--faint); }
</style>
