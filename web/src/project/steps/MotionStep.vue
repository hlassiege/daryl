<script setup lang="ts">
/**
 * Motion design de la vidéo longue : on revoit chaque motion dans son contexte, par-dessus le face cam et avec le
 * son, et on le fait retoucher par Daryl. Le placement et le minutage ne se règlent pas ici (ils passent au montage).
 *
 * À gauche les motions de la timeline, au centre l'aperçu du montage (le proxy là où il est prêt), qui rejoue en
 * boucle le passage autour du motion choisi, à droite sa fiche (consigne, ce qui est dit pendant) et le chat avec
 * Daryl, qui reçoit la demande sur ce motion comme au montage. Raccourcis : ↑/↓ motion précédent / suivant,
 * Espace lecture, R rejouer, B boucle.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { api } from "../../lib/api";
import { store } from "../store";
import { usePlaylist, type Piece } from "./derush/usePlaylist";
import MonteurChat from "./montage/MonteurChat.vue";
import Preview from "./montage/Preview.vue";
import TaskQueue from "./montage/TaskQueue.vue";
import { fxSpan, spanOf, tcd, trackLabel, type MontageTask, type Selection, type Shot } from "./montage/types";
import { useMontage } from "./montage/useMontage";
import { useMontagePlayer } from "./montage/useMontagePlayer";
import MotionDetails from "./motion/MotionDetails.vue";
import MotionList from "./motion/MotionList.vue";
import { LEAD_IN, LEAD_OUT, renderOf, type MotionWords } from "./motion/state";

const { t: tr, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const project = computed(() => store.project!);
const M = useMontage(project.value.id);
const view = M.view;
const tl = M.tl;

// --- lecture : comme au montage, le proxy là où il est prêt, l'aperçu en direct ailleurs
const mediaUrl = (src: string) => view.value?.media[src]?.url ?? "";
const pieces = computed<Piece[]>(() => (view.value?.source && tl.value
  ? tl.value.aroll.map((c) => ({ src: c.src ? mediaUrl(c.src) : view.value!.source!.url, start: c.in, end: c.out, on: true }))
  : []));
const player = useMontagePlayer(project.value.id, usePlaylist(pieces, { space: false }), {
  rev: () => view.value?.rev, dirty: () => M.dirty.value || M.holding.value, fps: () => view.value?.source?.fps || 25,
});
const t = computed(() => player.t.value);
const seek = (s: number) => player.seek(Math.max(0, Math.min(s, M.total.value)));
const preview = ref<InstanceType<typeof Preview>>();
const chat = ref<InstanceType<typeof MonteurChat>>();

// --- les motions, dans l'ordre de la timeline
const motions = computed(() => [...(tl.value?.motion ?? [])].sort((a, b) => a.at - b.at));
const selected = ref<string | null>(null);
const motion = computed(() => motions.value.find((m) => m.id === selected.value) ?? null);
/** le motion que la lecture traverse */
const playing = computed(() => motions.value.find((m) => t.value >= m.at && t.value < m.at + m.dur)?.id ?? null);
const readyCount = computed(() => motions.value.filter((m) => renderOf(view.value?.motions[m.id]).key === "ready").length);

/** le passage rejoué autour du motion choisi */
const win = computed<[number, number] | null>(() => {
  const m = motion.value;
  if (!m) return null;
  // jamais jusqu'au bout de la vidéo : la lecture y reviendrait au début
  return [Math.max(0, m.at - LEAD_IN), Math.min(Math.max(0, M.total.value - 0.1), m.at + m.dur + LEAD_OUT)];
});
const loop = ref(true);

function select(id: string) {
  const m = motions.value.find((x) => x.id === id);
  if (!m) return;
  selected.value = id;
  seek(Math.max(0, m.at - LEAD_IN));
  if (route.query.motion !== id) router.replace({ query: { ...route.query, motion: id } });
}
// à l'ouverture : le motion de l'adresse (?motion=m9), sinon le premier
watch([() => route.query.motion, () => motions.value.length], async ([id]) => {
  const want = typeof id === "string" && motions.value.some((m) => m.id === id) ? id : selected.value ?? motions.value[0]?.id;
  if (!want || want === selected.value) return;
  await nextTick();
  select(want);
}, { immediate: true });

// la boucle : arrivée au bout du passage, la lecture repart de son début (pas après un saut ailleurs)
watch(t, (now, before) => {
  const w = win.value;
  if (!loop.value || !w || !player.playing.value) return;
  if (before >= w[0] - 0.25 && before < w[1] && now >= w[1]) seek(w[0]);
});
function replay() {
  if (!win.value) return;
  seek(win.value[0]);
  if (!player.playing.value) player.toggle();
}

// --- la barre du passage : le motion surligné, ses mots, la tête de lecture
const pct = (x: number) => {
  const w = win.value;
  return w && w[1] > w[0] ? `${((x - w[0]) / (w[1] - w[0])) * 100}%` : "0%";
};
function onWindow(e: MouseEvent) {
  const w = win.value;
  if (!w) return;
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
  seek(w[0] + Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (w[1] - w[0]));
}
const num = (n: number, d = 1) => n.toLocaleString(locale.value, { maximumFractionDigits: d });

// --- ce qui est dit pendant chaque motion (relu quand la timeline change)
const words = ref<Record<string, MotionWords> | null>(null);
const wordsError = ref<string | null>(null);
watch(() => view.value?.rev, async (rev) => {
  if (!rev) return;
  try {
    words.value = await api<Record<string, MotionWords>>(`/api/projects/${project.value.id}/montage/motions/words`);
    wordsError.value = null;
  } catch (e) {
    wordsError.value = (e as Error).message;
  }
}, { immediate: true });

// --- les demandes à Daryl sur le motion choisi : celle dont on voit la conversation (null : une nouvelle demande)
const selection = computed<Selection | null>(() => (selected.value ? { item: { track: "motion", id: selected.value } } : null));
const scopeOf = (x: MontageTask) => {
  const s = x.messages.find((m) => m.role === "user")?.selection;
  return s && "item" in s && s.item.track === "motion" ? s.item.id : null;
};
const motionTasks = computed(() => (view.value?.tasks ?? []).filter((x) => scopeOf(x) === selected.value));
const busy = computed(() => new Set((view.value?.tasks ?? [])
  .filter((x) => x.status === "queued" || x.status === "running").map(scopeOf).filter((id): id is string => !!id)));
const current = ref<string | null>(null);
const task = computed(() => view.value?.tasks.find((x) => x.id === current.value) ?? null);
// un autre motion : sa dernière demande
watch([selected, () => !!view.value], () => { current.value = motionTasks.value.at(-1)?.id ?? null; }, { immediate: true });

function describe(s: Selection): string {
  if ("range" in s) return tr("editing.range", { from: tcd(s.range[0]), to: tcd(s.range[1]) });
  const span = tl.value ? (s.item.fx ? fxSpan(tl.value, s.item.track, s.item.id, s.item.fx) : spanOf(tl.value, s.item.track, s.item.id)) : null;
  const what = `${trackLabel(s.item.track)} ${s.item.id}`;
  return `${s.item.fx ? tr("transitions.of", { item: what }) : what}${span ? ` · ${tcd(span[0])}` : ""}`;
}
/** la portée d'un message cliquée : un motion se choisit, le reste amène la lecture */
function pick(s: Selection) {
  if ("item" in s && s.item.track === "motion") return select(s.item.id);
  const span = "range" in s ? s.range : tl.value ? spanOf(tl.value, s.item.track, s.item.id) : null;
  if (span) seek(span[0]);
}
async function send(text: string, sel: Selection | null, shot: Shot | null) {
  if (player.playing.value) player.toggle();
  const id = await M.send(text, sel, shot, task.value?.id ?? null);
  if (id) current.value = id;
}
async function newRequest() {
  current.value = null;
  await nextTick();
}
function openTask(x: MontageTask) {
  current.value = x.id;
}
/** une demande pré-remplie (rendu raté) */
async function ask(text: string) {
  await newRequest();
  chat.value?.compose(text);
}
/** Discuter de l'image en pause : l'aperçu capturé tel qu'on le voit, dans une nouvelle demande. */
async function discussFrame() {
  const at = t.value;
  const image = await preview.value?.capture().catch(() => null) ?? null;
  await newRequest();
  chat.value?.frame({ t: at, image });
}

// --- raccourcis (Espace : le lecteur)
function onKey(e: KeyboardEvent) {
  const el = e.target as HTMLElement | null;
  if (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName))) return;
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const i = motions.value.findIndex((m) => m.id === selected.value), k = e.key.toLowerCase();
  if (e.key === "ArrowDown") { const m = motions.value[i + 1]; if (m) select(m.id); }
  else if (e.key === "ArrowUp") { const m = motions.value[i - 1]; if (m) select(m.id); }
  else if (k === "r") replay();
  else if (k === "b") loop.value = !loop.value;
  else return;
  e.preventDefault();
}
onMounted(() => window.addEventListener("keydown", onKey));
onUnmounted(() => window.removeEventListener("keydown", onKey));
</script>

<template>
  <div v-if="!view" class="pad eyebrow">{{ tr("common.loading") }}</div>
  <div v-else-if="!view.source" class="pad dashed-box">
    {{ tr("editing.needSource") }}
    <RouterLink :to="`/p/${project.id}/transcript`">{{ tr("editing.goToSource") }}</RouterLink>
  </div>
  <div v-else-if="tl && !motions.length" class="pad dashed-box">
    {{ tr("motions.empty") }}
    <RouterLink :to="`/p/${project.id}/montage`">{{ tr("motions.goToMontage") }}</RouterLink>
  </div>

  <div v-else-if="tl" class="screen">
    <aside class="panel motions">
      <div class="panel-head">
        <span class="count">{{ tr("motions.count", motions.length) }}</span>
        <span class="dim mono">{{ tr("motions.stats", { ready: readyCount, todo: motions.length - readyCount }) }}</span>
      </div>
      <MotionList :motions="motions" :states="view.motions" :words="words" :selected="selected" :playing="playing" :busy="busy"
        @select="select" />
    </aside>

    <div class="center">
      <Preview ref="preview" :player="player" :tl="tl" :view="view" @report="discussFrame" />

      <div v-if="motion && win" class="window">
        <div class="window-ctl">
          <button class="btn sm" :title="tr('motions.replayTitle')" @click="replay">↺ {{ tr("motions.replay") }}</button>
          <button class="btn sm toggle" :class="{ on: loop }" :title="tr('motions.loopTitle')" @click="loop = !loop">
            <i />{{ tr("motions.loop") }}
          </button>
          <span class="win-title">{{ motion.title }}</span>
          <span class="spacer" />
          <span class="mono dim">{{ tcd(win[0]) }} → {{ tcd(win[1]) }}</span>
        </div>
        <div class="track" :title="tr('motions.windowTitle', { lead: num(LEAD_IN), tail: num(LEAD_OUT) })" @click="onWindow">
          <span class="span" :style="{ left: pct(motion.at), width: `calc(${pct(motion.at + motion.dur)} - ${pct(motion.at)})` }">
            <span class="span-label mono">{{ motion.id }} · {{ num(motion.dur) }} s</span>
          </span>
          <span v-for="(w, i) in words?.[motion.id]?.words ?? []" :key="i" class="word"
            :style="{ left: pct(w[0]), width: `calc(${pct(w[1])} - ${pct(w[0])})` }" />
          <span v-if="t >= win[0] && t <= win[1]" class="head" :style="{ left: pct(t) }" />
        </div>
      </div>
      <p class="keys mono">{{ tr("motions.keys") }}</p>
    </div>

    <aside class="panel side">
      <MotionDetails v-if="motion" class="details" :motion="motion" :state="view.motions[motion.id]" :words="words?.[motion.id]"
        :words-error="wordsError" :t="t" @seek="seek" @rerender="M.retryRenders()" @ask="ask" />
      <div class="tabs">
        <span class="tab on" :title="tr('editing.chat.sub')">{{ tr("common.assistant") }}</span>
        <span class="spacer" />
        <button class="link-btn new" :disabled="!current" @click="newRequest">{{ tr("editing.chat.new") }}</button>
      </div>
      <TaskQueue v-if="motionTasks.length" :tasks="motionTasks" :current="current" :describe="describe"
        @open="openTask" @stop="M.stop" @close="M.close" />
      <MonteurChat ref="chat" :task="task" :usage="view.usage" :selection="selection" :describe="describe"
        :empty="tr('motions.chatEmpty')" :chips="[]" @send="send" @stop="M.stop(current!)" @pick="pick" @seek="seek" />
    </aside>
  </div>
</template>

<style scoped>
.pad { margin: 24px 32px; }
.dashed-box { display: flex; flex-direction: column; gap: 10px; align-items: center; }
.screen {
  padding: 16px 24px 24px 24px; display: grid; grid-template-columns: 300px minmax(0, 1fr) 360px; gap: 20px; align-items: start;
}
.panel {
  position: sticky; top: 0; height: calc(100vh - 150px); min-height: 520px; display: flex; flex-direction: column;
  border: 1px solid var(--line); border-radius: 6px; background: #fff; overflow: hidden;
}
.panel-head {
  display: flex; align-items: baseline; gap: 10px; padding: 0 12px; min-height: 38px; border-bottom: 1px solid var(--line);
  background: var(--bg-soft); flex-shrink: 0; line-height: 38px;
}
.count { font-size: 13px; font-weight: 600; }
.dim { color: var(--faint); font-size: 11.5px; }
.center { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.window { display: flex; flex-direction: column; gap: 8px; }
.window-ctl { display: flex; align-items: center; gap: 8px; min-width: 0; }
.toggle i { width: 8px; height: 8px; border-radius: 50%; border: 1px solid var(--faint); }
.toggle.on { border-color: var(--ink); }
.toggle.on i { background: var(--ink); border-color: var(--ink); }
.win-title { font-size: 13px; color: var(--ink-2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.track { position: relative; height: 34px; border-radius: 4px; background: var(--bg-soft); border: 1px solid var(--line); cursor: pointer; overflow: hidden; }
.span { position: absolute; top: 0; bottom: 0; background: #EEE9FC; border-left: 2px solid #7C5CE0; border-right: 2px solid #7C5CE0; }
.span-label { position: absolute; top: 3px; left: 6px; font-size: 10.5px; color: #5B3FC4; white-space: nowrap; }
.word { position: absolute; bottom: 4px; height: 6px; border-radius: 1px; background: #B9A8EE; }
.head { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px; background: var(--red); pointer-events: none; }
.keys { margin: 0; font-size: 10.5px; color: var(--off); line-height: 1.6; }
.side .details { flex-shrink: 0; max-height: 50%; overflow-y: auto; border-bottom: 1px solid var(--line); }
.tabs { display: flex; align-items: center; gap: 2px; padding: 0 10px; border-bottom: 1px solid var(--line); background: var(--bg-soft); min-height: 38px; flex-shrink: 0; }
.tab { height: 38px; padding: 0 12px; font-size: 13px; color: var(--ink); font-weight: 600; border-bottom: 2px solid var(--ink); margin-bottom: -1px; display: inline-flex; align-items: center; }
.tabs .new { font-size: 12px; }
</style>
