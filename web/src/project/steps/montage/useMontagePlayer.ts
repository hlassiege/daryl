/**
 * La lecture du montage : le proxy (useProxy, le vrai rendu image par image) là où il est prêt, l'aperçu en direct
 * (usePlaylist, qui imite le rendu dans le navigateur) ailleurs. Même interface que usePlaylist (t, playing, seek,
 * toggle, total…), plus le pas à pas image par image et le mode en cours.
 *
 * En mode exact, l'horloge est le <video> du proxy (l'instant de l'image affichée, par requestVideoFrameCallback) ;
 * en direct, celle de usePlaylist. Pendant la lecture, on passe de l'un à l'autre aux bornes des morceaux : au bout de
 * ce qui est prêt, l'aperçu en direct prend la suite (calé d'avance, caché) ; dès qu'un morceau prêt est sous la tête,
 * le proxy la reprend. À l'arrêt, le mode suit simplement ce qui est prêt sous la tête de lecture. Une modification
 * pas encore enregistrée, ou pas encore vue par le proxy, repasse en direct.
 */
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import type { Playlist } from "../derush/usePlaylist";
import { useProxy } from "./useProxy";

export type PlayMode = "exact" | "live";

export function useMontagePlayer(pid: string, live: Playlist, opts: {
  /** la version de la timeline à l'écran (MontageView.rev) */
  rev: () => string | undefined;
  /** une modification pas encore enregistrée (ou un glisser en cours) */
  dirty: () => boolean;
  /** les images par seconde de la source, tant que le proxy ne les a pas données */
  fps: () => number;
}) {
  const t = ref(0);
  const playing = ref(false);
  const mode = ref<PlayMode>("live");
  const proxy = useProxy(pid, { rev: opts.rev, focus: () => t.value });
  const fps = computed(() => proxy.fps.value ?? (opts.fps() || 25));
  /** l'image sous l'instant `time` (une miette sous une borne, à cause des arrondis au millième, compte pour la suivante) */
  const frameOf = (time: number) => Math.max(0, Math.floor(time * fps.value + 0.05));
  const frame = computed(() => frameOf(t.value));
  /** le milieu de l'image : un saut y tombe sans ambiguïté */
  const center = (time: number) => (frameOf(time) + 0.5) / fps.value;

  const exactAt = (time: number) => (opts.dirty() ? null : proxy.exactAt(time));
  const exactEnd = (time: number) => (opts.dirty() ? null : proxy.exactEnd(time));
  const pv = () => proxy.video.value;

  // en direct, la position est celle de usePlaylist ; sa fin de lecture (retour au début) est la nôtre
  let switching = false;
  watch(live.t, (v) => { if (mode.value === "live") t.value = v; }, { flush: "sync" });
  watch(live.playing, (p) => {
    if (!p && !switching && mode.value === "live" && playing.value) {
      playing.value = false;
      cancelAnimationFrame(raf);
    }
  }, { flush: "sync" });

  function livePlay(on: boolean) {
    if (live.playing.value === on) return;
    switching = true;
    live.toggle();
    switching = false;
  }

  /** Le proxy prend la main à `time`. */
  function enterExact(time: number, play: boolean) {
    const v = pv();
    if (!v) return;
    livePlay(false);
    mode.value = "exact";
    t.value = time;
    // pendant la lecture, l'instant tel quel (pas de recul d'une demi-image à chaque reprise)
    const want = play ? time : center(time);
    if (Math.abs(v.currentTime - want) > (play ? 0.05 : 0.001)) v.currentTime = want;
    shown = null;
    still = { at: -1, since: performance.now() };
    if (play) v.play().catch(() => {}); else v.pause();
  }

  /** L'aperçu en direct prend la main à `time`. */
  function enterLive(time: number, play: boolean) {
    pv()?.pause();
    mode.value = "live";
    primed = null;
    live.seek(time);
    t.value = live.t.value;
    livePlay(play);
  }

  function seek(time: number) {
    time = Math.max(0, Math.min(time, live.rawTotal.value));
    if (exactAt(time)) enterExact(time, playing.value);
    else enterLive(time, playing.value);
  }

  // --- lecture
  let raf = 0;
  /** l'instant où l'aperçu en direct attend déjà, caché, la fin de ce qui est prêt */
  let primed: number | null = null;
  /** le proxy qui n'avance plus (fin du tampon, décodeur bloqué) : depuis quand, à quel instant */
  let still = { at: -1, since: 0 };
  /** l'instant de la dernière image affichée par le proxy (requestVideoFrameCallback), null avant la première */
  let shown: number | null = null;
  /** le proxy s'est bloqué dans ce morceau : la lecture n'y revient pas (ni avant `until`), sinon elle y rebloquerait */
  let avoid: { id: string | null; until: number } | null = null;

  function tick() {
    raf = requestAnimationFrame(tick);
    if (!playing.value) return;
    if (mode.value === "exact") {
      const v = pv();
      if (!v) return enterLive(t.value, true);
      if (!v.seeking && !rvfc) t.value = v.currentTime;
      const end = exactEnd(t.value);
      if (end == null) return enterLive(t.value, true);
      const last = end >= (proxy.manifest.value?.duration ?? Infinity) - 1e-3;
      // au bout de ce qui est là : la fin de la vidéo, ou l'aperçu en direct prend la suite
      if (v.currentTime >= end - 0.5 / fps.value) {
        if (last) return stop();
        return enterLive(end, true);
      }
      // bloqué plus de 400 ms (hors saut) : tout près du bout, comme au bout ; ailleurs (décodeur bloqué, lecture
      // refusée…), l'aperçu en direct reprend là où l'image s'est arrêtée
      const now = performance.now();
      if (v.currentTime !== still.at) still = { at: v.currentTime, since: now };
      if (!v.seeking && now - still.since > 400) {
        if (end - v.currentTime < 3 / fps.value) {
          if (last) return stop();
          return enterLive(end, true);
        }
        avoid = { id: exactAt(v.currentTime)?.id ?? null, until: now + 2000 };
        return enterLive(v.currentTime, true);
      }
      // l'aperçu en direct se cale d'avance sur la suite (caché, à l'arrêt) : la reprise est plus rapide
      if (!last && end - t.value < 1.5 && primed !== end) {
        primed = end;
        live.seek(end);
      }
    } else {
      // un morceau prêt sous la tête (avec un peu d'avance devant) : le proxy reprend
      const end = exactEnd(t.value);
      if (avoid && performance.now() > avoid.until && exactAt(t.value)?.id !== avoid.id) avoid = null;
      if (end != null && end - t.value > 0.4 && live.playing.value && !avoid) enterExact(t.value, true);
    }
  }

  // l'horloge exacte : l'instant de l'image que le proxy vient d'afficher
  let rvfc = false;
  function onFrame(_: number, meta: VideoFrameCallbackMetadata) {
    const v = pv();
    if (!v) return;
    v.requestVideoFrameCallback(onFrame);
    if (mode.value !== "exact" || v.seeking) return;
    shown = meta.mediaTime;
    if (playing.value) t.value = meta.mediaTime;
  }
  watch(() => proxy.video.value, (v) => {
    rvfc = !!v && "requestVideoFrameCallback" in v;
    if (v && rvfc) v.requestVideoFrameCallback(onFrame);
  });

  function play() {
    // au bout : on repart du début, comme usePlaylist
    if (t.value >= live.rawTotal.value - 0.5 / fps.value) t.value = 0;
    playing.value = true;
    still = { at: -1, since: 0 };
    avoid = null;
    if (exactAt(t.value)) enterExact(t.value, true);
    else enterLive(t.value, true);
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(tick);
  }

  function pause() {
    playing.value = false;
    cancelAnimationFrame(raf);
    if (mode.value === "exact") {
      const v = pv();
      if (!v) return;
      v.pause();
      // on reste sur l'image affichée : celle que le proxy vient de montrer (son instant exact), sinon celle sous
      // currentTime (sans l'avance de frameOf, qui la ferait passer à la suivante dans ses derniers 5 %) ; t au début de
      // l'image, le proxy en son milieu (l'image à l'écran est alors sans ambiguïté celle de t)
      const f = Math.max(0, shown != null ? Math.round(shown * fps.value) : Math.floor(v.currentTime * fps.value));
      t.value = f / fps.value;
      v.currentTime = (f + 0.5) / fps.value;
    } else livePlay(false);
  }

  /** Fin de la vidéo : retour au début, comme dans un lecteur. */
  function stop() {
    pause();
    seek(0);
  }

  const toggle = () => (playing.value ? pause() : play());
  const restart = () => seek(0);
  /** `n` images plus loin (ou plus tôt), à l'arrêt. */
  function stepFrame(n: number) {
    if (playing.value) pause();
    seek(Math.max(0, frameOf(t.value) + n) / fps.value);
  }

  // à l'arrêt, le mode suit ce qui est prêt sous la tête de lecture (morceau fini, tampon rempli, retouche…)
  watch(() => exactAt(t.value)?.id ?? null, (id) => {
    if (playing.value) return;
    if (id && mode.value === "live") enterExact(t.value, false);
    else if (!id && mode.value === "exact") enterLive(t.value, false);
  });

  // barre d'espace : lecture / pause, sauf pendant une saisie (usePlaylist ne l'écoute pas ici)
  function onKey(e: KeyboardEvent) {
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
    const el = e.target as HTMLElement | null;
    if (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName))) return;
    e.preventDefault();
    // sinon le bouton qui a le focus serait aussi cliqué au relâchement
    if (el?.tagName === "BUTTON") el.blur();
    toggle();
  }
  onMounted(() => window.addEventListener("keydown", onKey));
  onUnmounted(() => {
    window.removeEventListener("keydown", onKey);
    cancelAnimationFrame(raf);
  });

  /** Ce que l'aperçu et la timeline montrent du proxy. */
  const exact = {
    mode, proxy, fps, frame, stepFrame,
    video: proxy.video,
    /** la part du proxy prête (0..1), et son calcul en cours */
    ready: computed(() => proxy.manifest.value?.ready ?? 0),
    computing: computed(() => ["queued", "running"].includes(proxy.manifest.value?.job?.status ?? "")
      || !!proxy.manifest.value?.pieces.some((p) => p.state === "todo")),
    /** les morceaux ne sont plus ceux de la timeline à l'écran (modifiée depuis) */
    stale: computed(() => opts.dirty() || !proxy.current.value),
  };

  return {
    video: live.video, t, playing, index: live.index, elapsed: live.elapsed, total: live.total, rawTotal: live.rawTotal,
    toggle, seek, restart, stepFrame, exact,
  };
}

export type MontagePlayer = ReturnType<typeof useMontagePlayer>;
export type ExactView = MontagePlayer["exact"];
