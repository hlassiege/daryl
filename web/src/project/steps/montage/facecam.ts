/**
 * Le face cam décalé (backend projects/facecam.py, à garder identique) : pendant un motion qui le demande, l'A-roll
 * quitte le plein cadre pour une carte portrait à droite, au-dessus du motion. En IN secondes, le cadre recule, file
 * vers sa place et se resserre en portrait ; à la fin du motion, le même chemin à l'envers.
 * Mesures en fraction de l'image (16:9).
 */
export const FACECAM_IN = 0.6;
const CARD_H = 0.664;
const CARD_RATIO = 9 / 16;
const CARD_RIGHT = 0.045;
const CARD_CY = 0.5;
const RADIUS = 0.025;
const NARROW_FROM = 0.3;

const clamp = (v: number, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
const ease = (p: number) => (p < 0.5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2);

/** La carte posée : coin haut gauche et taille. */
export function facecamCard() {
  const h = CARD_H, w = (CARD_H * 9 * CARD_RATIO) / 16;
  return { x: 1 - CARD_RIGHT - w, y: CARD_CY - h / 2, w, h };
}

/** Deux plans se touchent à moins de deux images près (25 fps). */
const TOUCH = 0.08;

export interface FacecamJoin { enter: boolean; exit: boolean }

/**
 * Pour chaque plan {at, dur, cover} : si la carte fait son trajet d'entrée et de sortie (facecam.joins du backend).
 * Elle ne le fait pas quand un autre plan qui couvre l'image (B-roll, motion à fond opaque, autre face cam décalé)
 * s'arrête à son début ou commence à sa fin : sinon on voit le visage revenir au centre une fraction de seconde.
 * Ni quand le plan l'interdit (`enter` / `exit` à false : data-facecam-enter|exit="cut" sur la composition).
 */
export function facecamJoins(items: { at: number; dur: number; cover: boolean; enter?: boolean; exit?: boolean }[]): FacecamJoin[] {
  return items.map((m, i) => {
    const start = m.at, end = m.at + m.dur;
    const others = items.filter((x, j) => j !== i && x.cover);
    const before = others.some((x) => (x.at < start - TOUCH && Math.abs(x.at + x.dur - start) <= TOUCH) ||
      (x.at < start && start <= x.at + x.dur - TOUCH));
    const after = others.some((x) => (x.at + x.dur > end + TOUCH && Math.abs(x.at - end) <= TOUCH) ||
      (x.at + TOUCH <= end && end < x.at + x.dur));
    return { enter: !before && m.enter !== false, exit: !after && m.exit !== false };
  });
}

/** Où en est la carte à l'instant `t` du motion : 0 plein cadre, 1 posée (`join` : sans entrée / sortie). */
export const facecamProgress = (t: number, dur: number, join: FacecamJoin = { enter: true, exit: true }) =>
  clamp(Math.min(join.enter ? t / FACECAM_IN : 1, join.exit ? (dur - t) / FACECAM_IN : 1));

/**
 * La carte à l'avancement `p` : le rectangle visible {x, y, w, h}, l'échelle de la vidéo `s` et son centre {vx, vy}
 * (fractions de l'image), le rayon des coins `r` (fraction de la hauteur). `focus` : où est le visage dans l'image.
 */
export function facecamBox(p: number, focus = 0.5) {
  const c = facecamCard();
  const a = ease(p), b = ease(clamp((p - NARROW_FROM) / (1 - NARROW_FROM)));
  const s = 1 + (CARD_H - 1) * a;
  const w = s + (c.w - s) * b, h = s;
  const cx = 0.5 + (c.x + c.w / 2 - 0.5) * a, cy = 0.5 + (c.y + c.h / 2 - 0.5) * a;
  const room = (s - w) / 2;
  const vx = cx + clamp((0.5 - focus) * s * b, -room, room);
  return { x: cx - w / 2, y: cy - h / 2, w, h, s, vx, vy: cy, r: RADIUS * a };
}
