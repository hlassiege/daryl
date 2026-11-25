"""
Le face cam décalé : pendant un motion qui le demande (data-facecam="right" sur son #stage), l'A-roll quitte le plein
cadre pour une carte portrait à droite, et le motion occupe le reste de l'image, sur un fond opaque de la charte.

Le motion ne dessine pas la carte : il laisse sa place libre (la classe .facecam-slot de style.css la donne, au pixel
près, pour poser un liseré ou une ombre autour). C'est le montage qui la fait, au-dessus du motion :
  - l'aperçu (web : montage/facecam.ts, à garder identique) : la vidéo passe devant le motion, transformée et
    découpée en rectangle arrondi ;
  - le rendu (render.chunk_args) : l'A-roll déformé par `perspective` (expressions ci-dessous), avec un masque arrondi
    animé (mask_args), posé sur le motion.

La chorégraphie est fixe : en IN secondes, le cadre plein écran recule, file vers sa place et se resserre en portrait
(le rétrécissement d'abord, le resserrement un peu après) ; à la fin du motion, le même chemin à l'envers, sur les IN
dernières secondes. Toutes les mesures sont en fraction de l'image (largeur W, hauteur H, en 16:9).

Ces deux trajets ne se jouent que contre le visage en plein cadre (joins) : quand un plan qui couvre l'image (un
B-roll, un motion à fond opaque, un autre face cam décalé) touche le motion juste avant ou juste après, la carte y est
déjà posée ou y reste jusqu'à la coupe. Sinon on voit le visage revenir au centre une fraction de seconde.
Le motion peut aussi le dire lui-même : data-facecam-enter="cut" / data-facecam-exit="cut" sur son #stage, la carte
est posée dès sa première image / le reste jusqu'à sa dernière, quoi qu'il y ait à côté (le plan suivant le couvre :
un motion sur canvas, une coupe voulue).
"""
import math
import re
from fractions import Fraction
from pathlib import Path

from ...core.system import tool

IN = 0.6
# la carte posée : sa hauteur (fraction de H), son format (largeur / hauteur, en pixels), sa marge à droite (fraction
# de W), son centre vertical (fraction de H), le rayon de ses coins (fraction de H)
CARD_H = 0.664
CARD_RATIO = 9 / 16
CARD_RIGHT = 0.045
CARD_CY = 0.5
RADIUS = 0.025
# le resserrement en portrait commence à cette fraction de la transition
NARROW_FROM = 0.3
SIDES = ("right",)
_ATTR = re.compile(rb'<div[^>]*\bid="stage"[^>]*>')
# deux plans se touchent à moins de deux images près (25 fps)
TOUCH = 0.08
_COVER_ATTR = re.compile(r'\bdata-cover="(true|false)"')
_OPAQUE_BG = re.compile(rb'class="(?:[^"]*\s)?(?:bg|facecam-bg)(?:\s[^"]*)?"')


def card(width: int = 1920, height: int = 1080) -> dict:
    """La carte posée, en fraction de l'image : {x, y, w, h} (coin haut gauche, taille)."""
    h = CARD_H
    w = CARD_H * height * CARD_RATIO / width
    return {"x": 1 - CARD_RIGHT - w, "y": CARD_CY - h / 2, "w": w, "h": h}


def of_composition(path: Path) -> dict | None:
    """
    Ce qu'une composition demande : {side, x, enter, exit} (x : où est le visage dans l'image, en fraction de la
    largeur ; enter / exit : la carte fait son trajet d'entrée / de sortie, sauf data-facecam-enter|exit="cut").
    """
    if not path.is_file():
        return None
    stage = _ATTR.search(path.read_bytes())
    if not stage:
        return None
    tag = stage.group(0).decode("utf-8", "replace")
    side = re.search(r'\bdata-facecam="([a-z]+)"', tag)
    if not side or side.group(1) not in SIDES:
        return None
    focus = re.search(r'\bdata-facecam-x="([0-9.]+)"', tag)
    try:
        x = min(1.0, max(0.0, float(focus.group(1)))) if focus else 0.5
    except ValueError:
        x = 0.5
    move = lambda end: re.search(rf'\sdata-facecam-{end}="cut"', tag) is None
    return {"side": side.group(1), "x": x, "enter": move("enter"), "exit": move("exit")}


# --- la géométrie, en Python (pour les tests) et en expressions ffmpeg -----------------------------------------

def covers(path: Path) -> bool:
    """
    La composition couvre-t-elle toute l'image ? data-cover="true|false" sur #stage le dit ; sinon, oui quand elle
    a un fond plein cadre (.bg ou .facecam-bg) ou décale le face cam (son fond est opaque).
    """
    if not path.is_file():
        return False
    raw = path.read_bytes()
    stage = _ATTR.search(raw)
    if stage:
        said = _COVER_ATTR.search(stage.group(0).decode("utf-8", "replace"))
        if said:
            return said.group(1) == "true"
    return bool(_OPAQUE_BG.search(raw)) or of_composition(path) is not None


def joins(items: list[dict]) -> list[dict]:
    """
    Pour chaque plan {at, dur, cover, enter?, exit?} : {enter, exit}, si la carte fait son trajet d'entrée et de
    sortie. Elle ne le fait pas quand un autre plan qui couvre l'image s'arrête à son début (entrée) ou commence à sa
    fin (sortie) : la coupe se fait directement de ce plan à la carte posée ; ni quand le plan l'interdit (enter /
    exit à False : data-facecam-enter|exit="cut").
    """
    out = []
    for i, m in enumerate(items):
        start, end = m["at"], m["at"] + m["dur"]
        others = [x for j, x in enumerate(items) if j != i and x.get("cover")]
        before = any(x["at"] < start - TOUCH and abs(x["at"] + x["dur"] - start) <= TOUCH or
                     x["at"] < start <= x["at"] + x["dur"] - TOUCH for x in others)
        after = any(x["at"] + x["dur"] > end + TOUCH and abs(x["at"] - end) <= TOUCH or
                    x["at"] + TOUCH <= end < x["at"] + x["dur"] for x in others)
        out.append({"enter": not before and m.get("enter", True), "exit": not after and m.get("exit", True)})
    return out


def _ease(p: float) -> float:
    """easeInOutCubic."""
    return 4 * p ** 3 if p < 0.5 else 1 - (2 - 2 * p) ** 3 / 2


def progress(t: float, dur: float, enter: bool = True, exit: bool = True) -> float:
    """Où en est la carte à l'instant `t` du motion : 0 plein cadre, 1 posée (joins : sans entrée / sortie)."""
    return max(0.0, min(1.0, t / IN if enter else 1.0, (dur - t) / IN if exit else 1.0))


def box(p: float, focus: float = 0.5, width: int = 1920, height: int = 1080) -> dict:
    """
    La carte à l'avancement `p` : le rectangle visible {x, y, w, h}, l'échelle de la vidéo `s` et son centre
    {vx, vy} (tout en fraction de l'image), le rayon des coins `r` (fraction de H).
    """
    c = card(width, height)
    a = _ease(p)
    b = _ease(min(1.0, max(0.0, (p - NARROW_FROM) / (1 - NARROW_FROM))))
    s = 1 + (CARD_H - 1) * a
    w = s + (c["w"] - s) * b
    h = s
    cx = 0.5 + (c["x"] + c["w"] / 2 - 0.5) * a
    cy = 0.5 + (c["y"] + c["h"] / 2 - 0.5) * a
    # le visage (focus) vient au centre de la carte, sans que la carte sorte de la vidéo
    room = (s - w) / 2
    vx = cx + max(-room, min(room, (0.5 - focus) * s * b))
    return {"x": cx - w / 2, "y": cy - h / 2, "w": w, "h": h, "s": s, "vx": vx, "vy": cy, "r": RADIUS * a}


def _num(x: float) -> str:
    return f"{x:.6f}".rstrip("0").rstrip(".") or "0"


def _expr_box(p: str, focus: float, width: int, height: int) -> dict[str, str]:
    """box() en expressions ffmpeg de `p` (une expression), en fraction de l'image."""
    c = card(width, height)
    a = f"if(lt({p},0.5),4*pow({p},3),1-pow(2-2*{p},3)/2)"
    q = f"clip(({p}-{_num(NARROW_FROM)})/{_num(1 - NARROW_FROM)},0,1)"
    b = f"if(lt({q},0.5),4*pow({q},3),1-pow(2-2*{q},3)/2)"
    s = f"(1+{_num(CARD_H - 1)}*{a})"
    w = f"({s}+({_num(c['w'])}-{s})*{b})"
    cx = f"(0.5+{_num(c['x'] + c['w'] / 2 - 0.5)}*{a})"
    cy = f"(0.5+{_num(c['y'] + c['h'] / 2 - 0.5)}*{a})"
    room = f"(({s}-{w})/2)"
    vx = f"({cx}+clip({_num(0.5 - focus)}*{s}*{b},-{room},{room}))"
    return {"a": a, "s": s, "w": w, "h": s, "cx": cx, "cy": cy, "vx": vx, "vy": cy}


def perspective(frames: int, fps: Fraction, focus: float, width: int, height: int,
                enter: bool = True, exit: bool = True) -> str:
    """
    Le filtre qui met l'A-roll (W×H) à sa place dans la carte, image par image, sur un motion de `frames` images :
    la vidéo réduite de `s` autour de son centre {vx, vy}. Le dehors de la carte est masqué ensuite. Sans entrée
    (ou sortie, joins), la carte est posée dès la première image (jusqu'à la dernière).
    """
    # `in` compte les images à partir de 1 ; à l'image j : min(j, dernière − j) / (IN × fps), comme mask_args
    j = "(in-1)"
    ends = [x for x, keep in ((j, enter), (f"{frames - 1}-{j}", exit)) if keep]
    far = "1" if not ends else ends[0] if len(ends) == 1 else f"min({ends[0]},{ends[1]})"
    # entre parenthèses : sans entrée, `far` est « dernière−(in−1) », et la division ne portait que sur (in−1) (la
    # vidéo restait posée en carte pendant que le masque de sortie s'agrandissait : des bords étirés)
    p = "1" if not ends else f"clip(({far})*{fps.denominator}/({_num(IN)}*{fps.numerator}),0,1)"
    e = _expr_box(p, focus, width, height)
    # point de l'image de sortie (X, Y) -> point de la source : (X − vx·W) / s + W/2
    x = lambda X: f"({X}-{e['vx']}*W)/{e['s']}+W/2"
    y = lambda Y: f"({Y}-{e['vy']}*H)/{e['s']}+H/2"
    corners = {"x0": x("0"), "y0": y("0"), "x1": x("W"), "y1": y("0"),
               "x2": x("0"), "y2": y("H"), "x3": x("W"), "y3": y("H")}
    return "perspective=" + ":".join(f"{k}='{v}'" for k, v in corners.items()) + ":interpolation=cubic:eval=frame"


def mask_frames(fps: Fraction) -> int:
    """Les images de la transition d'entrée, la dernière posée comprise."""
    return math.floor(IN * fps) + 1


def mask_args(width: int, height: int, fps: Fraction, dest: Path) -> list[str]:
    """
    Le masque de la carte pendant l'entrée (mask_frames images, en gris : blanc dedans, bords adoucis), fait une fois
    par taille et cadence : ffmpeg le calcule pixel par pixel (geq), trop lent pour toute la durée d'un motion. La
    sortie le rejoue à l'envers, la carte posée tient sa dernière image.
    """
    rate = f"{fps.numerator}/{fps.denominator}"
    n = mask_frames(fps)
    p = f"clip(N*{fps.denominator}/({_num(IN)}*{fps.numerator}),0,1)"
    e = _expr_box("ld(0)", 0.5, width, height)
    # st(0) : l'avancement ; 1, 2 : la demi-taille de la carte, rayon déduit (px) ; 3 : le rayon (px) ;
    # 4, 5 : la distance au rectangle intérieur (px) ; alpha = distance signée au bord, adoucie sur un pixel
    expr = (f"st(0,{p});st(3,{_num(RADIUS)}*H*{e['a']});"
            f"st(1,{e['w']}*W/2-ld(3));st(2,{e['h']}*H/2-ld(3));"
            f"st(4,abs(X+0.5-{e['cx']}*W)-ld(1));st(5,abs(Y+0.5-{e['cy']}*H)-ld(2));"
            f"255*clip(0.5-(hypot(max(ld(4),0),max(ld(5),0))+min(max(ld(4),ld(5)),0)-ld(3)),0,1)")
    return [tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi",
            "-i", f"color=c=white:s={width}x{height}:r={rate}", "-frames:v", str(n),
            "-vf", f"format=gray,geq=lum='{expr}'", "-c:v", "ffv1", "-pix_fmt", "gray", str(dest)]
