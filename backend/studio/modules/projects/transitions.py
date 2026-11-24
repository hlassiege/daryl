"""
La bibliothèque des transitions du montage : les transitions `xfade` de ffmpeg, rangées par famille comme
une galerie de logiciel de montage (fondus, balayages, glissements, formes, effets).

Une transition dans la timeline : {"fx": <id ci-dessous>, "dur": s}
- entre deux clips de l'A-roll (`transition` du clip entrant), centrée sur la coupe ;
- à l'entrée ou à la sortie d'un B-roll ou d'un motion (`enter` / `exit`) : depuis ou vers ce qui est
  dessous ; un plan qui suit un autre plan de la même piste sans trou s'enchaîne avec lui par son `enter`,
  centré sur la coupe (comme entre deux clips de l'A-roll).

La démo de chaque transition (galerie) est rendue par ffmpeg lui-même, donc identique au rendu final.

Hors xfade : `tvoff` (télé cathodique qui s'éteint), entre deux clips de l'A-roll seulement. L'ancien plan
s'écrase en une ligne puis en un point qui s'éteint, un temps de noir et de silence, puis coupe franche sur le
nouveau plan, à la coupe ; son son s'arrête net quand l'image tombe en ligne (render.segment_args).
"""
import subprocess
from pathlib import Path

from ...config import DATA_DIR
from ...core.system import tool

# id (= nom xfade), famille, ce qu'on voit (pour Daryl)
CATALOG: list[tuple[str, str, str]] = [
    ("fade", "fondus", "fondu enchaîné"),
    ("fadeblack", "fondus", "passage par le noir"),
    ("fadewhite", "fondus", "passage par le blanc (flash)"),
    ("fadegrays", "fondus", "fondu qui passe par le gris"),
    ("dissolve", "fondus", "dissolution en grain"),
    ("wipeleft", "balayages", "balayage net vers la gauche (le nouveau plan arrive par la droite)"),
    ("wiperight", "balayages", "balayage net vers la droite (arrive par la gauche)"),
    ("wipeup", "balayages", "balayage net vers le haut (arrive par le bas)"),
    ("wipedown", "balayages", "balayage net vers le bas (arrive par le haut)"),
    ("smoothleft", "balayages", "balayage doux vers la gauche"),
    ("smoothright", "balayages", "balayage doux vers la droite"),
    ("smoothup", "balayages", "balayage doux vers le haut"),
    ("smoothdown", "balayages", "balayage doux vers le bas"),
    ("diagtl", "balayages", "balayage en diagonale vers le coin haut gauche"),
    ("diagtr", "balayages", "balayage en diagonale vers le coin haut droit"),
    ("diagbl", "balayages", "balayage en diagonale vers le coin bas gauche"),
    ("diagbr", "balayages", "balayage en diagonale vers le coin bas droit"),
    ("wipetl", "balayages", "volet qui se replie vers le coin haut gauche"),
    ("wipetr", "balayages", "volet qui se replie vers le coin haut droit"),
    ("wipebl", "balayages", "volet qui se replie vers le coin bas gauche"),
    ("wipebr", "balayages", "volet qui se replie vers le coin bas droit"),
    ("radial", "balayages", "balayage en aiguille d'horloge"),
    ("hlslice", "balayages", "lamelles verticales vers la gauche"),
    ("hrslice", "balayages", "lamelles verticales vers la droite"),
    ("vuslice", "balayages", "lamelles horizontales vers le haut"),
    ("vdslice", "balayages", "lamelles horizontales vers le bas"),
    ("hlwind", "balayages", "coup de vent vers la gauche"),
    ("hrwind", "balayages", "coup de vent vers la droite"),
    ("vuwind", "balayages", "coup de vent vers le haut"),
    ("vdwind", "balayages", "coup de vent vers le bas"),
    ("slideleft", "glissements", "poussée vers la gauche : le nouveau plan pousse l'ancien"),
    ("slideright", "glissements", "poussée vers la droite"),
    ("slideup", "glissements", "poussée vers le haut"),
    ("slidedown", "glissements", "poussée vers le bas"),
    ("coverleft", "glissements", "le nouveau plan glisse par-dessus, depuis la droite"),
    ("coverright", "glissements", "le nouveau plan glisse par-dessus, depuis la gauche"),
    ("coverup", "glissements", "le nouveau plan glisse par-dessus, depuis le bas"),
    ("coverdown", "glissements", "le nouveau plan glisse par-dessus, depuis le haut"),
    ("revealleft", "glissements", "l'ancien plan s'en va vers la gauche et découvre le nouveau"),
    ("revealright", "glissements", "l'ancien plan s'en va vers la droite"),
    ("revealup", "glissements", "l'ancien plan s'en va vers le haut"),
    ("revealdown", "glissements", "l'ancien plan s'en va vers le bas"),
    ("circleopen", "formes", "iris qui s'ouvre depuis le centre"),
    ("circleclose", "formes", "iris qui se ferme sur le centre"),
    ("circlecrop", "formes", "iris qui se ferme au noir puis s'ouvre sur le nouveau plan"),
    ("rectcrop", "formes", "cadre qui se ferme au noir puis s'ouvre sur le nouveau plan"),
    ("vertopen", "formes", "portes qui s'ouvrent (bande verticale depuis le centre)"),
    ("vertclose", "formes", "portes qui se ferment"),
    ("horzopen", "formes", "ouverture horizontale depuis le centre"),
    ("horzclose", "formes", "fermeture horizontale"),
    ("zoomin", "effets", "zoom avant dans l'ancien plan puis fondu"),
    ("squeezeh", "effets", "l'ancien plan s'écrase verticalement"),
    ("pixelize", "effets", "pixellisation"),
    ("hblur", "effets", "flou de mouvement horizontal"),
    ("distance", "effets", "fondu par distance de couleur"),
    ("tvoff", "effets", "télé cathodique qui s'éteint : l'ancien plan s'écrase en ligne puis en point, un temps de "
                        "noir et de silence, puis coupe franche sur le nouveau plan (A-roll seulement, 1 à 1,6 s)"),
]
IDS = [c[0] for c in CATALOG]
# pas de version xfade : entre deux clips de l'A-roll seulement
AROLL_ONLY = {"tvoff"}
OVERLAY_IDS = [i for i in IDS if i not in AROLL_ONLY]
GROUPS = ["fondus", "balayages", "glissements", "formes", "effets"]
DUR = (0.2, 2.0)
DEFAULT_DUR = 0.6

DEMO_DIR = DATA_DIR / "cache" / "transitions"
DEMO_SIZE = (480, 270)
DEMO_FPS = 30
# démo : le plan A tenu, la transition, le plan B tenu
DEMO_HOLD, DEMO_DUR = 0.5, 1.0


def clean(raw, overlay: bool = False) -> dict | None:
    """
    Une transition sûre, ou None (coupe franche). Un nombre seul (ancienne timeline) est un fondu.
    `overlay` : l'entrée ou la sortie d'un B-roll ou d'un motion (sans les transitions de l'A-roll seul).
    """
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = {"fx": "fade", "dur": raw}
    if not isinstance(raw, dict):
        return None
    try:
        dur = round(float(raw.get("dur", DEFAULT_DUR)), 3)
    except (TypeError, ValueError):
        dur = DEFAULT_DUR
    if dur < DUR[0] / 2:
        return None
    fx = raw.get("fx") if raw.get("fx") in (OVERLAY_IDS if overlay else IDS) else "fade"
    return {"fx": fx, "dur": min(dur, DUR[1])}


def label(fx: str) -> str:
    return next((c[2] for c in CATALOG if c[0] == fx), fx)


def prompt_lines(overlay: bool = False) -> list[str]:
    """Le catalogue pour Daryl, famille par famille (`overlay` : sans les transitions de l'A-roll seul)."""
    return [f"- {g} : " + " ; ".join(f"`{i}` {d}" for i, grp, d in CATALOG
                                     if grp == g and not (overlay and i in AROLL_ONLY)) for g in GROUPS]


def catalog() -> list[dict]:
    return [{"fx": i, "group": g, **({"aroll_only": True} if i in AROLL_ONLY else {})} for i, g, _ in CATALOG]


# --- tvoff : la télé qui s'éteint ----------------------------------------------------------------------

# les temps, en fraction de la transition (la coupe est au milieu) : l'image s'écrase en ligne, la ligne se
# resserre en point, le point s'éteint, puis du noir jusqu'à la coupe
TVOFF_LINE, TVOFF_DOT, TVOFF_BLACK = 0.14, 0.24, 0.38
# l'épaisseur de la ligne (fraction de la hauteur), la largeur du point (en épaisseurs de ligne), le rayon du halo
TVOFF_THICK, TVOFF_DOT_W, TVOFF_GLOW = 0.01, 2.0, 0.03


def tvoff_filter(start: float, length: float) -> str:
    """
    Le filtre `geq` de l'extinction, sur le plan qui s'en va (yuv420p, plage TV) : la transition commence à
    `start` s (temps du flux) et dure `length` s. Avant, l'image passe telle quelle ; après le point, du noir.
    Dans l'image écrasée, chaque pixel lit l'image d'origine (sx, sy : la largeur et la hauteur restantes),
    blanchie à mesure qu'elle s'écrase, avec un halo autour, comme le faisceau d'un tube qui se concentre.
    """
    line, dot, black = TVOFF_LINE, TVOFF_DOT, TVOFF_BLACK
    head = (f"st(0,clip((T-{start:.6f})/{length:.6f},0,1));"
            # sy : la hauteur restante (accélère) ; sx : la largeur restante ; g : le blanc ; f : l'éclat du point
            f"st(1,1-{1 - TVOFF_THICK}*pow(clip(ld(0)/{line},0,1),2));"
            f"st(2,1-(1-{TVOFF_THICK * TVOFF_DOT_W}*H/W)*(1-pow(1-clip((ld(0)-{line})/{dot - line},0,1),2)));"
            f"st(3,pow(clip(ld(0)/{line},0,1),2));"
            f"st(4,pow(1-clip((ld(0)-{dot})/{black - dot},0,1),1.5));"
            f"st(5,(X-W/2)/ld(2));st(6,(Y-H/2)/ld(1));"
            f"st(7,lte(abs(ld(5)),W/2)*lte(abs(ld(6)),H/2));")
    sample = "p(clip(W/2+ld(5),0,W-1),clip(H/2+ld(6),0,H-1))"
    glow = (f"hypot(max(abs(X-W/2)-ld(2)*W/2,0),max(abs(Y-H/2)-ld(1)*H/2,0))/({TVOFF_GLOW}*H)")
    lum = f"{head}if(ld(7),16+({sample}*(1-ld(3))+235*ld(3)-16)*ld(4),16+150*ld(3)*ld(4)*exp(-pow({glow},2)))"
    chroma = f"{head}if(ld(7),128+({sample}-128)*(1-ld(3)),128)"
    return f"geq=lum='{lum}':cb='{chroma}':cr='{chroma}'"


def demo(fx: str) -> Path:
    """La démo de la transition (A → B), rendue une fois par ffmpeg puis gardée."""
    if fx not in IDS:
        raise ValueError(f"transition inconnue : {fx}")
    dest = DEMO_DIR / f"{fx}.mp4"
    if dest.is_file():
        return dest
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    w, h = DEMO_SIZE
    length = DEMO_HOLD * 2 + DEMO_DUR
    font = "C\\:/Windows/Fonts/arialbd.ttf" if Path("C:/Windows/Fonts/arialbd.ttf").is_file() else ""
    def plate(name: str, c0: str, c1: str) -> str:
        text = (f",drawtext=fontfile='{font}':text={name}:fontsize={h // 2}:fontcolor=white@0.92:"
                f"x=(w-tw)/2:y=(h-th)/2") if font else ""
        return (f"gradients=s={w}x{h}:r={DEMO_FPS}:d={length}:c0={c0}:c1={c1}:x0=0:y0=0:x1={w}:y1={h}:speed=0"
                f"{text},format=yuv420p,settb=1/{DEMO_FPS}")
    graph = f"{plate('A', '0x2b6cb0', '0x153e75')}[a];{plate('B', '0xdd6b20', '0x9c3d10')}[b];"
    if fx == "tvoff":
        cut = DEMO_HOLD + DEMO_DUR / 2
        graph += (f"[a]trim=end={cut},{tvoff_filter(DEMO_HOLD, DEMO_DUR)}[x];"
                  f"[b]trim=start={cut},setpts=PTS-STARTPTS[y];[x][y]concat=n=2:v=1:a=0[v]")
    else:
        graph += f"[a][b]xfade=transition={fx}:duration={DEMO_DUR}:offset={DEMO_HOLD}[v]"
    tmp = dest.with_suffix(".tmp.mp4")
    subprocess.run([tool("ffmpeg"), "-y", "-v", "error", "-filter_complex", graph, "-map", "[v]",
                    "-t", f"{length}", "-c:v", "libx264", "-crf", "26", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(tmp)], check=True, capture_output=True)
    tmp.replace(dest)
    return dest
