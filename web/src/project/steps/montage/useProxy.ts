/**
 * Le proxy du montage (backend projects/proxy.py) : la timeline passée par le vrai rendu, en 960×540 et en morceaux
 * de quelques secondes, lu par Media Source dans un seul <video>. Ce qu'on y voit est ce qui sortira, image par image.
 *
 * Le manifeste (les morceaux, prêts ou non) est relu après chaque enregistrement de la timeline, et toutes les 2 s
 * tant que le proxy se calcule ; la tête de lecture lui est envoyée (rendue en premier).
 * Seule une fenêtre autour de la tête de lecture est dans le tampon (BEHIND avant, AHEAD après : le proxy entier pèse
 * plus d'1 Go). Chaque morceau est posé à sa place (timestampOffset = t0, fenêtre d'ajout [t0, t1]) ; on retient ce
 * qui est posé (empreinte, t0, t1) : un morceau qui n'est plus dans le manifeste à cette place (refait, ou décalé par
 * une modification d'avant) est retiré, puis la fenêtre est remplie de nouveau. Toutes les opérations sur le tampon
 * passent l'une après l'autre (pump), chacune attend la fin de la précédente (updateend).
 */
import { computed, onUnmounted, ref, shallowRef, watch } from "vue";
import { api } from "../../../lib/api";

export type ProxyPieceState = "ready" | "todo" | "waiting" | "error";
export interface ProxyPiece {
  id: string; start: number; end: number; t0: number; t1: number; state: ProxyPieceState; error: string | null; url: string | null;
}
export interface ProxyManifest {
  width: number; height: number; fps: [number, number]; frames: number; duration: number; mime?: string;
  /** la part prête (0..1) */
  ready: number;
  job: { status: string; progress: number; error: string | null } | null;
  pieces: ProxyPiece[];
}

/** si le serveur ne le dit pas : H.264 Constrained Baseline 3.1 + FLAC */
const FALLBACK_MIME = 'video/mp4; codecs="avc1.42C01F, flac"';
/**
 * La fenêtre gardée dans le tampon autour de la tête de lecture (s), et la marge avant d'en retirer un morceau. Le son
 * (FLAC, ~150 Ko/s) borne la fenêtre : Chrome ne garde que 12 Mo de son par tampon, au-delà il en jette de lui-même
 * (parfois sous la tête de lecture) ; 56 s au plus, c'est ~9 Mo.
 */
const BEHIND = 8;
const AHEAD = 40;
const SLACK = 4;
/** au plus petit, si le navigateur manque de place */
const MIN_AHEAD = 10;
const MIN_BEHIND = 3;
/** un morceau refusé est retenté après ce délai (ms) : un fichier verrouillé, un réseau qui hoquette */
const RETRY_BROKEN = 30_000;
/** les relances du manifeste en erreur : de plus en plus espacées (ms) */
const ERROR_DELAYS = [5000, 10_000, 20_000, 60_000];

interface Held { id: string; t0: number; t1: number }
const keyOf = (p: { id: string; t0: number }) => `${p.id}@${p.t0.toFixed(4)}`;

export function useProxy(pid: string, opts: { rev: () => string | undefined; focus: () => number }) {
  const manifest = shallowRef<ProxyManifest | null>(null);
  /** la version de la timeline d'après laquelle le manifeste a été demandé (le proxy n'est juste que pour elle) */
  const manifestRev = ref<string | null>(null);
  const error = ref<string | null>(null);
  /** le <video> du proxy (posé par l'aperçu) */
  const video = ref<HTMLVideoElement | null>(null);
  /**
   * le type des morceaux : seulement d'un manifeste qui en a de prêts (sans morceau prêt, le serveur renvoie son type
   * par défaut, qui peut différer de celui lu dans les fichiers : la source serait rebranchée pour rien)
   */
  const mime = ref(FALLBACK_MIME);
  watch(manifest, (m) => {
    if (m?.mime && m.pieces.some((x) => x.state === "ready") && m.mime !== mime.value) mime.value = m.mime;
  });
  const supported = computed(() => typeof MediaSource !== "undefined" && MediaSource.isTypeSupported(mime.value));
  /** Media Source a lâché (décodage raté) : plus de lecture exacte jusqu'à la réouverture du montage */
  const fatal = ref<string | null>(null);
  const fps = computed(() => (manifest.value ? manifest.value.fps[0] / manifest.value.fps[1] : null));
  /** la version de la timeline à l'écran est celle du proxy */
  const current = computed(() => !!manifest.value && manifestRev.value === (opts.rev() ?? null));

  // --- le manifeste ---------------------------------------------------------------------------
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let fetching = false, refetch = false;
  /** les relances ratées d'affilée */
  let errors = 0;

  async function refresh() {
    if (fetching) { refetch = true; return; }
    fetching = true;
    clearTimeout(timer);
    try {
      do {
        refetch = false;
        const rev = opts.rev() ?? null;
        try {
          const m = await api<ProxyManifest>(`/api/projects/${pid}/montage/proxy?at=${Math.max(0, opts.focus()).toFixed(3)}`);
          if (stopped) return;
          manifest.value = m;
          manifestRev.value = rev;
          error.value = null;
          errors = 0;
        } catch (e) {
          error.value = (e as Error).message;
          errors++;
        }
      } while (refetch && !stopped);
    } finally {
      fetching = false;
    }
    if (stopped) return;
    // tant que le proxy se calcule : toutes les 2 s ; un motion attendu, plus lentement ; sinon à la prochaine retouche
    const m = manifest.value;
    const active = !!m && (["queued", "running"].includes(m.job?.status ?? "") || m.pieces.some((p) => p.state === "todo"));
    const waiting = !!m && m.pieces.some((p) => p.state === "waiting");
    const delay = error.value ? ERROR_DELAYS[Math.min(errors, ERROR_DELAYS.length) - 1] : active ? 2000 : waiting ? 5000 : 0;
    if (delay) timer = setTimeout(refresh, delay);
  }
  // une retouche relance tout de suite (et remet à zéro l'espacement des relances)
  watch(() => opts.rev(), (r) => { if (r) { errors = 0; refresh(); } }, { immediate: true });

  // --- le tampon ------------------------------------------------------------------------------
  let ms: MediaSource | null = null, sb: SourceBuffer | null = null;
  /** le <video> où la source est branchée */
  let el: HTMLVideoElement | null = null;
  /** change à chaque branchement : une opération d'un branchement précédent s'arrête */
  let gen = 0;
  let abort = new AbortController();
  /** l'URL objet de la source en cours (révoquée à l'ouverture, ou au débranchement si elle n'a pas eu lieu) */
  let url = "";
  /** les morceaux posés dans le tampon */
  const held = ref<Held[]>([]);
  /** ce que le navigateur a réellement en tampon (relu après chaque opération) */
  const ranges = ref<[number, number][]>([]);
  /** la source est ouverte (sb prêt) : réactif, contrairement à sb */
  const open = ref(false);
  /**
   * les morceaux refusés (par le navigateur, ou introuvables), et depuis quand : retentés après RETRY_BROKEN ;
   * ceux qu'il a perdus sitôt posés, et ceux dont le téléchargement a raté (combien de fois)
   */
  const broken = new Map<string, number>();
  const refuse = (id: string) => { broken.set(id, Date.now()); lost.delete(id); failed.delete(id); };
  const isBroken = (id: string) => {
    const at = broken.get(id);
    if (at == null) return false;
    if (Date.now() - at < RETRY_BROKEN) return true;
    broken.delete(id);
    return false;
  };
  const lost = new Map<string, number>();
  const failed = new Map<string, number>();
  let behind = BEHIND, ahead = AHEAD;
  /** plus de place même à la fenêtre la plus petite : on attend que la tête de lecture bouge */
  let fullAt: number | null = null;

  function snapshot() {
    const b = sb;
    if (!b) { ranges.value = []; return; }
    try {
      ranges.value = Array.from({ length: b.buffered.length }, (_, i) => [b.buffered.start(i), b.buffered.end(i)] as [number, number]);
    } catch { ranges.value = []; }
  }

  function detach() {
    gen++;
    abort.abort();
    abort = new AbortController();
    const v = el, m = ms;
    el = null;
    ms = null;
    if (url) { URL.revokeObjectURL(url); url = ""; }
    if (m) {
      m.removeEventListener("sourceclose", onLost);
      m.removeEventListener("sourceended", onLost);
    }
    v?.removeEventListener("error", onLost);
    sb = null;
    held.value = [];
    ranges.value = [];
    open.value = false;
    if (v && v.src.startsWith("blob:")) {
      v.pause();
      v.removeAttribute("src");
      v.load();
    }
  }

  /**
   * La source fermée ou finie sans nous (erreur de décodage, plantage du GPU…), ou le <video> en erreur : la lecture
   * exacte s'arrête (exactAt ne répond plus, le lecteur repasse en direct) jusqu'à la réouverture du montage.
   * (Le proxy ne finit jamais la source lui-même : endOfStream n'est jamais appelé.)
   */
  function onLost(e: Event) {
    if (!ms && !el) return;
    const err = el?.error;
    fatal.value = err ? `${err.code}${err.message ? ` · ${err.message}` : ""}` : `MediaSource ${e.type}`;
    detach();
  }

  function attach(v: HTMLVideoElement) {
    const m = new MediaSource(), g = gen;
    ms = m;
    el = v;
    url = URL.createObjectURL(m);
    v.addEventListener("error", onLost);
    m.addEventListener("sourceopen", () => {
      if (g !== gen || ms !== m) return;
      if (url) { URL.revokeObjectURL(url); url = ""; }
      m.addEventListener("sourceclose", onLost);
      m.addEventListener("sourceended", onLost);
      try {
        sb = m.addSourceBuffer(mime.value);
        sb.mode = "segments";
        m.duration = manifest.value?.duration ?? 0;
        open.value = true;
      } catch (e) {
        fatal.value = (e as Error).message;
        return;
      }
      pump();
    }, { once: true });
    v.src = url;
  }

  watch([video, supported, mime, () => !!manifest.value], ([v, ok], old) => {
    // un manifeste relu ne rebranche rien ; un autre <video> ou un autre type, si
    if (old && v === old[0] && ok === old[1] && mime.value === old[2] && ms) return;
    detach();
    if (v && ok && manifest.value && !fatal.value) attach(v);
  });

  /** Une opération sur le tampon, jusqu'à sa fin (updateend) ; rejetée sur une erreur. */
  function op(fn: (b: SourceBuffer) => void): Promise<void> {
    return new Promise((resolve, reject) => {
      const b = sb;
      if (!b) { reject(new Error("closed")); return; }
      let bad = false;
      const fail = () => { bad = true; };
      const end = () => {
        b.removeEventListener("updateend", end);
        b.removeEventListener("error", fail);
        b.removeEventListener("abort", fail);
        if (bad) reject(new Error("SourceBuffer error")); else resolve();
      };
      b.addEventListener("updateend", end);
      b.addEventListener("error", fail);
      b.addEventListener("abort", fail);
      try {
        fn(b);
      } catch (e) {
        b.removeEventListener("updateend", end);
        b.removeEventListener("error", fail);
        b.removeEventListener("abort", fail);
        reject(e);
      }
    });
  }

  /** une demi-image : la tolérance des bornes (un calcul en flottants ne doit pas faire tomber une image) */
  const half = () => 0.5 / (fps.value ?? 30);

  /** Les morceaux du manifeste qui entrent dans la fenêtre autour de `f`. */
  const inWindow = (p: { t0: number; t1: number }, f: number, extra = 0) => p.t1 > f - behind - extra && p.t0 < f + ahead + extra;

  /**
   * Couvert par ce que le navigateur a en tampon : au début, à une demi-image près ; à la fin, à trois images près (le
   * tampon s'arrête là où finit la piste la plus courte : un son un peu court, une dernière image sans durée connue,
   * jusqu'à ce que le morceau suivant soit posé).
   */
  function covered(t0: number, t1: number): boolean {
    const tol = half();
    return ranges.value.some(([a, b]) => a <= t0 + tol && b >= t1 - 6 * tol);
  }

  /** Retire ce qui n'a plus sa place (morceau refait ou décalé, hors fenêtre, perdu par le navigateur), puis ajuste la durée. */
  async function reconcile(g: number) {
    const m = manifest.value;
    if (!m || !sb || !ms) return;
    const valid = new Set(m.pieces.filter((p) => p.state === "ready").map(keyOf));
    const f = opts.focus(), eps = half();
    for (const h of [...held.value]) {
      if (g !== gen) return;
      // ce que le navigateur a jeté de lui-même (manque de place) est retiré, puis reposé s'il sert encore
      if (valid.has(keyOf(h)) && inWindow(h, f, SLACK) && h.t1 <= m.duration + eps && covered(h.t0, h.t1)) continue;
      held.value = held.value.filter((x) => x !== h);
      // jusqu'à la première image clé après la fin : celle du morceau suivant, qui commence à t1 (Media Source retire
      // aussi les images qui dépendent de celles retirées, jusqu'à l'image clé suivante)
      await op((b) => b.remove(Math.max(0, h.t0 - eps), Math.max(h.t0 - eps + 0.001, h.t1 - eps)));
    }
    if (g !== gen || !sb || !ms || ms.readyState !== "open") return;
    if (Math.abs(ms.duration - m.duration) > 1e-6) {
      // plus courte : tout ce qui dépasse est retiré d'abord, même ce que buffered ne montre pas (buffered est la
      // partie commune du son et de l'image : un reste de son au-delà y est invisible, et bloquerait la durée)
      if (m.duration < ms.duration) await op((b) => b.remove(m.duration, Infinity));
      if (g !== gen || !ms || ms.readyState !== "open") return;
      try {
        ms.duration = m.duration;
      } catch (e) {
        // refusée (une image encore au-delà) : retentée au prochain passage, sans bloquer le remplissage
        console.warn("proxy duration", e);
      }
    }
    snapshot();
  }

  /** Le prochain morceau à poser : celui sous la tête de lecture, puis ceux d'après, ceux d'avant (proches) entre eux. */
  function pickNext(): ProxyPiece | null {
    const m = manifest.value;
    if (!m) return null;
    const f = opts.focus();
    if (fullAt != null && Math.abs(f - fullAt) < 5) return null;
    fullAt = null;
    const have = new Set(held.value.map(keyOf));
    const rank = (p: ProxyPiece) => (p.t1 <= f ? (f - p.t1) * 3 : Math.max(0, p.t0 - f));
    let best: ProxyPiece | null = null;
    for (const p of m.pieces) {
      if (p.state !== "ready" || !p.url || isBroken(p.id) || have.has(keyOf(p)) || !inWindow(p, f)) continue;
      if (!best || rank(p) < rank(best)) best = p;
    }
    return best;
  }

  /** Télécharge un morceau et le pose à sa place. */
  async function load(p: ProxyPiece, g: number) {
    let data: ArrayBuffer;
    try {
      const res = await fetch(p.url!, { signal: abort.signal });
      if (!res.ok) throw new Error(res.statusText);
      data = await res.arrayBuffer();
    } catch {
      if (g !== gen) return;
      // un téléchargement raté est retenté (après une pause), trois fois au plus
      const n = (failed.get(p.id) ?? 0) + 1;
      failed.set(p.id, n);
      if (n >= 3) refuse(p.id);
      await new Promise((r) => setTimeout(r, 1000));
      return;
    }
    if (g !== gen || !sb || !ms || ms.readyState === "closed") return;
    // le manifeste a pu changer pendant le téléchargement, et pendant chaque attente qui suit : revu juste avant de poser
    const still = () => !!manifest.value?.pieces.some((x) => x.state === "ready" && keyOf(x) === keyOf(p));
    if (!still()) return;
    await reconcile(g);
    if (g !== gen || !sb) return;
    const eps = half();
    for (let attempt = 0; ; attempt++) {
      try {
        if (!still() || g !== gen || !sb || !ms || ms.readyState !== "open") return;
        const b = sb;
        b.timestampOffset = p.t0;
        // la fenêtre d'ajout : élargie d'abord (start ne peut dépasser end), puis posée
        b.appendWindowStart = 0;
        b.appendWindowEnd = Infinity;
        b.appendWindowEnd = p.t1 + eps;
        b.appendWindowStart = Math.max(0, p.t0 - eps);
        await op((x) => x.appendBuffer(data));
        held.value = [...held.value, { id: p.id, t0: p.t0, t1: p.t1 }];
        snapshot();
        if (!covered(p.t0, p.t1)) {
          // pris mais pas en entier, sitôt posé : reposé deux fois au plus, puis laissé à l'aperçu en direct
          const n = (lost.get(p.id) ?? 0) + 1;
          lost.set(p.id, n);
          if (n >= 3) refuse(p.id);
        }
        // tout est passé : la fenêtre resserrée faute de place se rouvre peu à peu
        ahead = Math.min(AHEAD, ahead + 2);
        behind = Math.min(BEHIND, behind + 0.5);
        return;
      } catch (e) {
        if (g !== gen) return;
        if ((e as DOMException).name === "QuotaExceededError" && attempt < 4) {
          // plus de place : la fenêtre se resserre, ce qui en sort est retiré, et on réessaie
          ahead = Math.max(MIN_AHEAD, ahead * 0.6);
          behind = Math.max(MIN_BEHIND, behind * 0.5);
          await reconcile(g);
          if (!inWindow(p, opts.focus())) return;
          continue;
        }
        if ((e as DOMException).name === "QuotaExceededError") {
          fullAt = opts.focus();
          return;
        }
        if (ms && ms.readyState !== "open") {
          // décodage raté : Media Source est fermé, la lecture exacte s'arrête
          fatal.value = video.value?.error?.message || (e as Error).message;
          detach();
          return;
        }
        refuse(p.id);
        snapshot();
        return;
      }
    }
  }

  let pumping = false, again = false;
  /** Remplit la fenêtre, un morceau à la fois ; relancée à chaque changement (manifeste, tête de lecture). */
  async function pump() {
    if (pumping) { again = true; return; }
    pumping = true;
    const g = gen;
    try {
      do {
        again = false;
        if (g !== gen || !sb || !ms || ms.readyState !== "open") break;
        await reconcile(g);
        const next = pickNext();
        if (next) {
          await load(next, g);
          again = true;
        }
      } while (again && g === gen && !stopped);
    } catch (e) {
      // une opération refusée (Media Source refermé entre-temps) : le prochain changement relance
      if (g === gen) console.warn("proxy", e);
    } finally {
      pumping = false;
      // rebranché pendant la boucle : la nouvelle source se remplit
      if (g !== gen && sb && !stopped) pump();
    }
  }
  watch(manifest, () => pump());
  // la tête de lecture qui avance fait glisser la fenêtre (par pas de 2 s)
  watch(() => Math.floor(opts.focus() / 2), () => pump());

  onUnmounted(() => {
    stopped = true;
    clearTimeout(timer);
    detach();
  });

  // --- ce qui est lisible ---------------------------------------------------------------------
  const heldKeys = computed(() => new Set(held.value.map(keyOf)));

  /**
   * L'indice du morceau sous `time` (-1 sans morceau). Une milliseconde d'avance : l'instant d'une image donné par le
   * navigateur (à la microseconde) tombe juste sous le début exact du morceau qu'elle ouvre.
   */
  function indexAt(time: number): number {
    const ps = manifest.value?.pieces ?? [];
    time += 1e-3;
    let lo = 0, hi = ps.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (ps[mid].t0 <= time) lo = mid; else hi = mid - 1;
    }
    return hi < 0 || time >= (ps[lo]?.t1 ?? 0) ? -1 : lo;
  }
  const playable = (p: ProxyPiece) => p.state === "ready" && heldKeys.value.has(keyOf(p)) && covered(p.t0, p.t1);

  /** Le morceau sous `time`, s'il est prêt, dans le tampon, et de la version de la timeline à l'écran. */
  function exactAt(time: number): ProxyPiece | null {
    if (!current.value || fatal.value || !open.value) return null;
    const i = indexAt(time);
    const p = i >= 0 ? manifest.value!.pieces[i] : null;
    return p && playable(p) ? p : null;
  }

  /** La fin de ce qui se lit d'une traite à partir de `time` (null si `time` n'est pas lisible). */
  function exactEnd(time: number): number | null {
    if (!exactAt(time)) return null;
    const ps = manifest.value!.pieces;
    let i = indexAt(time);
    while (i + 1 < ps.length && playable(ps[i + 1])) i++;
    return ps[i].t1;
  }

  return {
    manifest, manifestRev, current, error, fatal, video, mime, supported, fps, held, ranges,
    refresh, exactAt, exactEnd, indexAt,
  };
}

export type Proxy = ReturnType<typeof useProxy>;
