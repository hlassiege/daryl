"""
Le proxy du montage : la timeline passée par le vrai rendu (render.py), en petit (PROXY_SIZE) et en morceaux de
quelques secondes, pour que l'aperçu montre exactement ce qui sortira, image par image (l'aperçu en direct, lui,
imite le rendu dans le navigateur, et s'en écarte : transitions, zooms, plans qui se chargent en retard).

Chaque morceau est rendu à part et rangé sous l'empreinte de son contenu, recalé sur son début : une modification ne
refait que les morceaux qu'elle touche ; ceux d'après, simplement décalés, ont la même empreinte et sont déjà là
(comme tout ce qu'on retrouve après une annulation).

Les bornes des morceaux sont ancrées dans le contenu, pour qu'un décalage ne les déplace pas les unes par rapport
aux autres : les coupes de l'A-roll et, dans un clip, les instants de sa source multiples de ANCHOR_SECONDS. Jamais
au milieu d'un plan posé par-dessus (B-roll, motion, avec leurs transitions), d'un texte, d'un motion pas encore
rendu, ni d'une transition de l'A-roll. Un zoom, lui, se coupe : son recadrage se calcule image par image.

Un morceau, c'est le rendu complet en réduit : les morceaux de l'A-roll (render.segment_args), la passe des plans
par-dessus (render.chunk_args) s'il y en a, le mix des sons (render.mix_args) s'il y en a, recollés en MP4 fragmenté
(H.264 à images clés rapprochées + FLAC, sans décalage au début : les morceaux se suivent à l'échantillon près dans
Media Source).

  montage/.cache/proxy/pieces/<empreinte>.mp4   un morceau
  montage/.cache/proxy/media/<empreinte>.<ext>  les B-roll et motions réduits à la taille du proxy (décodés bien
                                                plus vite que les originaux en 1080p / ProRes 4444)
  montage/.cache/proxy/failed.json              les morceaux en erreur, et pourquoi (refaits si leur contenu change)
  montage/.cache/proxy/.tmp-<empreinte>/        le travail d'un morceau, effacé à la fin
"""
import hashlib
import json
import math
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

from ...core import jobs
from ...core.system import tool
from ...core.tasks import Cancelled, TaskContext
from . import facecam, montage, render, service

KIND = "project_proxy_render"
QUALITY = "proxy"
PROXY_SIZE = (960, 540)
# bornes des morceaux : tous les ANCHOR_SECONDS de la source d'un clip, au moins MIN_SECONDS entre deux
ANCHOR_SECONDS = 6.0
MIN_SECONDS = 3.0
# morceaux rendus en même temps
PARALLEL = 2
# threads de décodage par plan posé par-dessus (le rendu complet en met 2 : il en ouvre des dizaines à la fois)
DECODE_THREADS = 4
# à changer avec l'encodage ou la façon de rendre : les morceaux d'avant ne servent plus
VERSION = 9
# à changer avec la façon de réduire les médias (indépendant de VERSION : les réductions déjà faites restent bonnes)
MEDIA_VERSION = 7
# une image clé toutes les GOP images, sans images B : un saut tombe vite et juste
GOP = 15
AROLL_CODEC = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-g", str(GOP), "-bf", "0",
               "-pix_fmt", "yuv420p"]
FINAL_CODEC = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-g", str(GOP), "-bf", "0",
               "-pix_fmt", "yuv420p"]
# au-delà, les morceaux et médias qui ne servent plus à la timeline actuelle sont effacés, les plus anciens d'abord
CACHE_BYTES = {"pieces": 6 * 1024 ** 3, "media": 3 * 1024 ** 3}
# un dossier de travail sans nouvelle depuis plus longtemps : laissé par un rendu interrompu
STALE_SECONDS = 3600

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def cache_dir(pid: str) -> Path:
    return montage.root(pid) / montage.CACHE_DIR / "proxy"


def piece_file(pid: str, sig: str) -> Path:
    return cache_dir(pid) / "pieces" / f"{sig}.mp4"


def _ident(path: str | Path) -> str:
    """Un fichier tel qu'il est : son chemin, sa taille, sa date (un média remplacé change l'empreinte)."""
    try:
        st = Path(path).stat()
        return f"{Path(path).as_posix()}|{st.st_size}|{st.st_mtime_ns}"
    except OSError:
        return Path(path).as_posix()


def _canon(x):
    """Pour l'empreinte : les flottants arrondis (un recalage laisse des miettes de calcul)."""
    if isinstance(x, float):
        return round(x, 5)
    if isinstance(x, dict):
        return {k: _canon(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    return x


def _hash(x) -> str:
    return hashlib.sha1(json.dumps(_canon(x), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


# --- Le découpage ------------------------------------------------------------------------------

def layout(pid: str) -> dict:
    """
    La timeline actuelle en morceaux : {plan (render.plan, à la taille du proxy), fps, frames, pieces: [{start, end
    (images), sig, spec (le plan du morceau), waiting (un motion pas encore rendu)}]}.
    """
    p = render.plan(pid, QUALITY, size=PROXY_SIZE, missing_ok=True)
    p.update(decode_threads=DECODE_THREADS, aroll_codec=AROLL_CODEC, final_codec=FINAL_CODEC)
    timeline = montage.load(pid)
    fps = Fraction(p["fps_num"], p["fps_den"])
    segs = render.segments(p["aroll"], p["zooms"], fps, p["source"]["duration"])
    total = segs[-1]["end"] if segs else 0
    found, _ = render._motion_files(pid, timeline)
    missing = [(m["at"], m["at"] + m["dur"]) for m in timeline["motion"] if m["id"] not in found]

    # là où une borne ne peut pas tomber (strictement dedans)
    spans = [render._group_span(g) for g in render.overlay_groups(p["overlays"], fps)]
    spans += [(x["at"], x["at"] + x["dur"]) for x in p["texts"]] + missing
    busy = [(math.floor(a * fps) - 1, math.ceil(b * fps) + 1) for a, b in spans]
    busy += [(s["start"], s["end"]) for s in segs if s["fade"] is not None]
    waiting = [(math.floor(a * fps), math.ceil(b * fps)) for a, b in missing]

    anchors, cursor = set(), 0.0
    for c in p["aroll"]:
        anchors.add(render.to_frame(cursor, fps))
        k = math.floor(c["in"] / ANCHOR_SECONDS) + 1
        while k * ANCHOR_SECONDS < c["out"]:
            anchors.add(render.to_frame(cursor + k * ANCHOR_SECONDS - c["in"], fps))
            k += 1
        cursor += c["out"] - c["in"]
    least = round(MIN_SECONDS * fps)
    bounds = [0]
    for f in sorted(anchors):
        if 0 < f < total and f - bounds[-1] >= least and not any(a < f < b for a, b in busy):
            bounds.append(f)
    if len(bounds) > 1 and total - bounds[-1] < least:
        bounds.pop()
    bounds.append(total)

    pieces = []
    for a, b in zip(bounds, bounds[1:]):
        if b <= a:
            continue
        spec, key = _piece(p, segs, fps, a, b)
        pieces.append({"start": a, "end": b, "sig": _hash(key), "spec": spec,
                       "waiting": any(x < b and y > a for x, y in waiting)})
    return {"plan": p, "fps": fps, "frames": total, "pieces": pieces}


def _piece(p: dict, segs: list[dict], fps: Fraction, a: int, b: int) -> tuple[dict, dict]:
    """Le plan du morceau [a, b[ (images), tout recalé sur son début, et ce qui fait son empreinte."""
    t0, t1 = float(Fraction(a) / fps), float(Fraction(b) / fps)
    clips: list[dict] = []
    known: dict[tuple[int, bool], int] = {}

    def local(i: int, with_in: bool = False) -> int:
        """Le clip `i` dans la liste du morceau : ce que segment_args en lit (son point d'entrée seulement s'il sert)."""
        if (i, with_in) not in known:
            c = p["aroll"][i]
            known[(i, with_in)] = len(clips)
            clips.append({"path": c["path"], "colorspace": c.get("colorspace"), "audio": c.get("audio", True),
                          "gain_db": c.get("gain_db") or 0, "in": c["in"] if with_in else 0.0})
        return known[(i, with_in)]

    zooms = [{**z, "at": z["at"] - t0} for z in p["zooms"] if z["at"] < t1 and z["at"] + z["dur"] > t0]
    pieces_segs = []
    for s in segs:
        if s["end"] <= a or s["start"] >= b:
            continue
        lo, hi = max(s["start"], a), min(s["end"], b)
        if s["fade"] is not None and (lo, hi) != (s["start"], s["end"]):
            raise RuntimeError("une transition de l'A-roll coupée entre deux morceaux du proxy")
        seg = {**s, "start": lo - a, "end": hi - a, "clip": local(s["clip"])}
        if s["fade"] is None:
            seg["src"] = s["src"] + float(Fraction(lo - s["start"]) / fps)
        else:
            seg["clip_b"] = local(s["clip_b"], bool(s.get("held")) or s.get("fx") == "tvoff")
        seg["zoom"] = any(render.to_frame(z["at"], fps) < seg["end"] and render.to_frame(z["at"] + z["dur"], fps) > seg["start"]
                          for z in zooms)
        pieces_segs.append(seg)

    overlays = [{**o, "at": o["at"] - t0} for o in p["overlays"] if a <= render.to_frame(o["at"], fps) < b]
    texts = [{**x, "at": x["at"] - t0} for x in p["texts"] if a <= render.to_frame(x["at"], fps) < b]
    # les sons en échantillons, comptés comme au rendu complet (render.sound_samples) puis coupés aux bornes du morceau
    # en entiers : les mêmes échantillons qu'au rendu complet, à leur place
    lo, hi = render._samples(a, fps), render._samples(b, fps)
    sounds = []
    for s in p["sounds"]:
        delay, start, length = render.sound_samples(s)
        first, last = max(delay, lo), min(delay + length, hi)
        if last <= first:
            continue
        sounds.append({"path": s["path"], "gain_db": s["gain_db"],
                       "samples": [first - lo, start + first - delay, last - first]})
    spec = {**p, "aroll": clips, "segments": pieces_segs, "zooms": zooms, "overlays": overlays, "texts": texts,
            "sounds": sounds, "frames": b - a}
    key = {"v": VERSION, "size": PROXY_SIZE, "fps": [p["fps_num"], p["fps_den"]], "frames": b - a,
           "segments": pieces_segs, "clips": [{**c, "path": _ident(c["path"])} for c in clips], "zooms": zooms,
           "overlays": [{**o, "path": _ident(o["path"])} for o in overlays], "texts": texts,
           "font": _ident(p["font"]) if texts else None,
           "sounds": [{**s, "path": _ident(s["path"])} for s in sounds]}
    return spec, key


# --- Le rendu d'un morceau ---------------------------------------------------------------------

def _media_proxy(pid: str, o: dict, check_cancel) -> str:
    """Le plan `o` réduit à la taille du proxy (fait une fois), mêmes images aux mêmes instants."""
    w, h = PROXY_SIZE
    ext = ".mov" if o["alpha"] else ".mp4"
    dest = cache_dir(pid) / "media" / f"{_hash([_ident(o['path']), PROXY_SIZE, MEDIA_VERSION])}{ext}"
    with _lock(str(dest)):
        if dest.is_file():
            return str(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(f".{uuid.uuid4().hex[:6]}-{dest.name}")
        if o["alpha"]:
            # comme chunk_args : un motion est étiré à la taille de l'image
            enc = ["-vf", f"scale={w}:{h}:flags=bicubic", "-c:v", "prores_ks", "-profile:v", "4444",
                   "-pix_fmt", "yuva444p10le", "-qscale:v", "12"]
        else:
            # assez grand pour le recadrage de chunk_args (rempli puis rogné)
            enc = ["-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=bicubic",
                   "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-g", str(GOP), "-bf", "0",
                   "-pix_fmt", "yuv420p"]
        try:
            render._run([tool("ffmpeg"), "-y", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", o["path"],
                         "-map", "0:v:0", "-an", *enc, str(part)], lambda t: None, check_cancel)
            part.replace(dest)
        finally:
            part.unlink(missing_ok=True)
    return str(dest)


def _mask(spec: dict, check_cancel) -> None:
    """Le masque de la carte du face cam à la taille du proxy (fait une fois, comme au rendu)."""
    mask = Path(spec["facecam_mask"])
    with _lock(str(mask)):
        if mask.is_file():
            return
        mask.parent.mkdir(parents=True, exist_ok=True)
        part = mask.with_name(f".{uuid.uuid4().hex[:6]}-{mask.name}")
        try:
            render._run(facecam.mask_args(spec["width"], spec["height"], Fraction(spec["fps_num"], spec["fps_den"]),
                                          part), lambda t: None, check_cancel)
            part.replace(mask)
        finally:
            part.unlink(missing_ok=True)


def render_piece(pid: str, piece: dict, check_cancel) -> Path:
    """Rend un morceau (s'il ne l'est pas déjà) : son fichier."""
    dest = piece_file(pid, piece["sig"])
    if dest.is_file():
        return dest
    spec = dict(piece["spec"])
    tmp = cache_dir(pid) / f".tmp-{piece['sig']}-{uuid.uuid4().hex[:6]}"
    tmp.mkdir(parents=True)
    noop = lambda t: None
    try:
        spec["overlays"] = [{**o, "path": _media_proxy(pid, o, check_cancel)} for o in spec["overlays"]]
        if any(o.get("facecam") for o in spec["overlays"]):
            _mask(spec, check_cancel)
        files = []
        for i, seg in enumerate(spec["segments"]):
            file = tmp / f"{i:03d}.mov"
            render._run(render.segment_args(spec, seg, file), noop, check_cancel)
            files.append(file)
        if len(files) == 1:
            aroll = files[0]
        else:
            aroll = tmp / "aroll.mov"
            render._run([tool("ffmpeg"), "-y", "-v", "error", "-nostats", "-progress", "pipe:1", "-f", "concat",
                         "-safe", "0", "-i", str(render._listing(tmp / "aroll.txt", files)), "-c", "copy", str(aroll)],
                        noop, check_cancel)
        video = aroll
        if spec["overlays"] or spec["texts"]:
            video = tmp / "video.mov"
            render._run(render.chunk_args(spec, aroll, (0, spec["frames"]), video, tmp / "chunk.txt"), noop,
                        check_cancel)
        sound = aroll
        if spec["sounds"]:
            sound = tmp / "mix.wav"
            render._run(render.mix_args(spec, aroll, sound, tmp / "mix.txt"), noop, check_cancel)
        part = tmp / "piece.mp4"
        # chaque image numérotée depuis 0, à son instant exact (sans images B, l'ordre de décodage est celui de
        # l'affichage) : le morceau se pose tel quel à sa place dans Media Source
        num, den = spec["fps_num"], spec["fps_den"]
        # le son au compte exact des images, quoi qu'il arrive en amont : un morceau au son trop court laissait un
        # trou (et un décalage) à chaque raccord dans le lecteur
        samples = render._samples(spec["frames"], Fraction(num, den))
        render._run([tool("ffmpeg"), "-y", "-v", "error", "-nostats", "-progress", "pipe:1", "-i", str(video),
                     "-i", str(sound), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                     "-bsf:v", f"setts=ts=N:time_base={den}/{num}", "-video_track_timescale", str(num),
                     "-af", f"apad,atrim=end_sample={samples},asetpts=N/SR/TB",
                     "-c:a", "flac", "-ar", str(render.AUDIO_RATE),
                     "-movflags", "+frag_keyframe+empty_moov+default_base_moof", str(part)], noop, check_cancel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        part.replace(dest)
        return dest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# --- Les erreurs, le ménage ---------------------------------------------------------------------

_failed_lock = threading.Lock()


def _failed(pid: str) -> dict[str, str]:
    try:
        return json.loads((cache_dir(pid) / "failed.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _set_failed(pid: str, sig: str, message: str | None) -> None:
    with _failed_lock:
        failed = _failed(pid)
        if message is None:
            if failed.pop(sig, None) is None:
                return
        else:
            failed[sig] = message
        file = cache_dir(pid) / "failed.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")


def sweep(pid: str) -> None:
    """
    Efface les dossiers de travail (.tmp-*) laissés par un rendu interrompu (l'appli fermée en plein rendu). Seulement
    ceux sans nouvelle depuis STALE_SECONDS : un autre job peut être en train de rendre un morceau dans le sien.
    """
    folder = cache_dir(pid)
    if not folder.is_dir():
        return
    now = time.time()
    for tmp in folder.glob(".tmp-*"):
        try:
            if not tmp.is_dir():
                continue
            # le plus récent du dossier et de ce qu'il contient (un fichier en cours d'écriture compte)
            last = max([tmp.stat().st_mtime, *(f.stat().st_mtime for f in tmp.iterdir())])
        except OSError:
            continue
        if now - last > STALE_SECONDS:
            shutil.rmtree(tmp, ignore_errors=True)


def prune(pid: str, keep: set[str]) -> None:
    """Efface les morceaux et médias réduits qui ne servent plus, les plus anciens d'abord, au-delà de CACHE_BYTES."""
    for name, cap in CACHE_BYTES.items():
        folder = cache_dir(pid) / name
        if not folder.is_dir():
            continue
        files = [f for f in folder.iterdir() if f.is_file() and not f.name.startswith(".")]
        size = sum(f.stat().st_size for f in files)
        for f in sorted((f for f in files if f.stem not in keep), key=lambda f: f.stat().st_mtime):
            if size <= cap:
                break
            size -= f.stat().st_size
            f.unlink(missing_ok=True)


# --- Le job -------------------------------------------------------------------------------------

def _focus_key(pid: str) -> str:
    return f"proxy_focus:{pid}"


def run(ctx: TaskContext) -> None:
    """
    Rend les morceaux qui manquent, en commençant par ceux qui suivent la tête de lecture ; le découpage est refait
    après chaque fournée, pour suivre les modifications faites entre-temps.
    """
    pid = ctx.payload["project"]
    ctx.set_status("rendering")
    # chaque job retente une fois les morceaux en erreur (un fichier verrouillé, un média remis depuis)
    (cache_dir(pid) / "failed.json").unlink(missing_ok=True)
    sweep(pid)
    while True:
        ctx.check_cancel()
        lay = layout(pid)
        failed = _failed(pid)
        pieces = lay["pieces"]
        ready = [x for x in pieces if piece_file(pid, x["sig"]).is_file()]
        todo = [x for x in pieces if x not in ready and not x["waiting"] and x["sig"] not in failed]
        ctx.progress = sum(x["end"] - x["start"] for x in ready) / max(1, lay["frames"])
        ctx.state.update(pieces=len(pieces), ready=len(ready), todo=len(todo))
        ctx.save()
        if not todo:
            break
        focus = round(float(jobs.get_meta(_focus_key(pid), 0) or 0) * lay["fps"])
        # d'abord ce qui est sous la tête de lecture et après, puis ce qui est avant
        todo.sort(key=lambda x: (x["end"] <= focus, abs(max(x["start"], focus) - focus) if x["end"] > focus
                                 else focus - x["end"]))

        def one(x: dict) -> None:
            try:
                render_piece(pid, x, ctx.check_cancel)
                _set_failed(pid, x["sig"], None)
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001 - un morceau raté n'arrête pas les autres
                _set_failed(pid, x["sig"], str(e)[-400:])

        with ThreadPoolExecutor(PARALLEL) as pool:
            for f in [pool.submit(one, x) for x in todo[:PARALLEL]]:
                f.result()
    prune(pid, {x["sig"] for x in lay["pieces"]})
    ctx.state["stage"] = "terminé"


def ensure(pid: str) -> None:
    """Met le proxy à jour : un job en attente s'il n'y en a pas déjà un (celui qui tourne ne voit peut-être pas
    la dernière modification). Les jobs finis du proxy de ce projet sont effacés : un par retouche, sinon."""
    mine = [j for j in jobs.list_jobs(service.MODULE) if j.kind == KIND and j.payload.get("project") == pid]
    for j in mine:
        if j.finished:
            jobs.delete(j.id)
    if not any(j.status == "queued" for j in mine):
        jobs.create(service.MODULE, KIND, {"project": pid}, {})


# --- La vue -------------------------------------------------------------------------------------

# le type des morceaux pour Media Source, si aucun n'est encore là pour le lire (H.264 Constrained Baseline 3.1)
MIME = 'video/mp4; codecs="avc1.42C01F, flac"'


def _mime(file: Path) -> str:
    """Le type d'un morceau pour Media Source : son profil H.264 lu dans sa boîte avcC (profil, compatibilité, niveau)."""
    try:
        with file.open("rb") as f:
            head = f.read(16384)
    except OSError:
        return MIME
    i = head.find(b"avcC")
    if i < 0 or len(head) < i + 8:
        return MIME
    return f'video/mp4; codecs="avc1.{head[i + 5:i + 8].hex().upper()}, flac"'


def view(pid: str, at: float | None = None) -> dict:
    """
    Le proxy pour l'aperçu : ses morceaux, prêts ou non, avec leur adresse. `at` : la tête de lecture, rendue en
    premier.
    """
    if at is not None:
        jobs.set_meta(_focus_key(pid), max(0.0, float(at)))
    lay = layout(pid)
    fps, failed = lay["fps"], _failed(pid)
    pieces = []
    for x in lay["pieces"]:
        file = piece_file(pid, x["sig"])
        state = ("ready" if file.is_file() else "error" if x["sig"] in failed
                 else "waiting" if x["waiting"] else "todo")
        pieces.append({"id": x["sig"], "start": x["start"], "end": x["end"],
                       "t0": float(Fraction(x["start"]) / fps), "t1": float(Fraction(x["end"]) / fps),
                       "state": state, "error": failed.get(x["sig"]) if state == "error" else None,
                       "url": f"/api/projects/{pid}/montage/proxy/{x['sig']}.mp4" if state == "ready" else None})
    job = next((j for j in reversed(jobs.list_jobs(service.MODULE))
                if j.kind == KIND and j.payload.get("project") == pid), None)
    todo = any(x["state"] == "todo" for x in pieces)
    if todo and (job is None or job.finished):
        ensure(pid)
    sample = next((piece_file(pid, x["id"]) for x in pieces if x["state"] == "ready"), None)
    return {"width": PROXY_SIZE[0], "height": PROXY_SIZE[1], "fps": [lay["plan"]["fps_num"], lay["plan"]["fps_den"]],
            "frames": lay["frames"], "duration": float(Fraction(lay["frames"]) / fps),
            "mime": _mime(sample) if sample else MIME,
            "pieces": pieces,
            "ready": sum(x["end"] - x["start"] for x in pieces if x["state"] == "ready") / max(1, lay["frames"]),
            "job": {"status": job.status, "progress": job.progress, "error": job.error} if job else None}
