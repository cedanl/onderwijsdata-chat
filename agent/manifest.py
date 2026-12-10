"""Manifest per antwoord en rapport (#345): herkomst, geen inhoud.

Een antwoord of rapport droeg geen model-, prompt- of dataversie, en `drop_params`
liet een provider die `seed` niet kent hem stil vallen: of een run herhaalbaar was,
was niet te zien. CBS herziet cijfers en DUO muteert cellen, dus hetzelfde rapport
is morgen een ander getal. Het manifest legt per antwoord en rapport vast met welk
model (en welke providerversie), welke prompt- en catalogusversie, welke appversie (en build-commit, #1123)
en welke dataversie het is gemaakt, en of seed en temperature daadwerkelijk zijn
toegepast.

Alleen herkomst: er staat geen vraag- of antwoordtekst en geen gebruikersveld in
(privacy-criterium van #345). `seed_toegepast` volgt het contract van de provider
(LiteLLM's capability-lijst, dezelfde die `drop_params` gebruikt); of een provider
een geaccepteerde seed ook echt honoreert, is van buiten niet vast te stellen —
een mislukte lookup is daarom None (onbekend), geen gok.
"""

import hashlib
import logging
from functools import lru_cache
from pathlib import Path

from litellm import get_supported_openai_params

from config import Config
from core.appversie import app_versie as versielabel
from core.config import SEED, TEMPERATURE, model_naam
from core.logging_util import foutkenmerk
from core.pakketherkomst import korte_commit
from core.tijd import vandaag_nl
from tools import herlaad, store
from tools.catalog import catalogus_digest, catalogus_laatste_update, resource_titel
from tools.inhoudshash import hash_van

logger = logging.getLogger(__name__)

_WORTEL = Path(__file__).resolve().parent.parent
_PROMPT = _WORTEL / "prompts" / "system.md"
_PERIODESTATUS = "Periodestatus"


@lru_cache(maxsize=1)
def prompt_hash() -> str:
    """Versie van de systeemprompt: hash van prompts/system.md, zoals de
    determinisme-scorekaart (#347) hem ook draagt."""
    return hashlib.sha256(_PROMPT.read_bytes()).hexdigest()[:12]


@lru_cache(maxsize=1)
def app_versie() -> str:
    """Het versielabel van /version: de release uit het chart (APP_VERSION), anders het ontwikkellabel (#1105)."""
    return versielabel(Config.APP_VERSION)


def _sampling(model: str) -> dict:
    """Of seed en temperature dit model bereiken; None als dat niet vast te stellen is."""
    try:
        ondersteund = set(get_supported_openai_params(model=model) or [])
    except Exception as e:
        # Een providerfout kan de request citeren: op WARNING type en kenmerk, de tekst op DEBUG (#502).
        logger.warning("Sampling-ondersteuning van %s niet vast te stellen: %s", model, foutkenmerk(e))
        logger.debug("Sampling-ondersteuning van %s niet vast te stellen: %r", model, e)
        ondersteund = None
    return {
        "seed": SEED,
        "seed_toegepast": None if ondersteund is None else "seed" in ondersteund,
        "temperature": TEMPERATURE,
        "temperature_toegepast": None if ondersteund is None else "temperature" in ondersteund,
    }


def _bronbestand(known: store.KeyMeta) -> dict:
    """Bij welk bestand een bronhash hoort: de resource en de bestandsnaam uit de catalogus, zoals de bronregel hem
    noemt ("bestand <naam>"). Zo kan de citeerregel per bronregel de md5 van haar eigen bestand noemen; de lijst
    `bronhash` blijft voor wie hem al las. Met de versie van dat bestand (`versie`, "versie van 10-07-2026") als DUO
    er een geeft: elk bestand van een dataset heeft zijn eigen versie (#1492)."""
    bestand: dict = {"md5": known.bronhash}
    if known.resource is not None:
        bestand["resource"] = known.resource
        if naam := resource_titel(known.dataset, known.resource):
            bestand["bestand"] = naam
    if known.peilmoment:
        bestand["versie"] = known.peilmoment
    return bestand


def _data_as_of(data_keys, username: str | None = None) -> list[dict]:
    """Per dataset wat er over haar actualiteit bekend is: de catalogusdatum (CBS), de
    CBS-Periodestatus van de geladen rijen (#180), een eventuele herlaaddatum (#472), bij een
    momentopname (UWV, ROA) de peildatum of versie (#577), bij DUO de versie en de md5 van het bestand (#717),
    met per md5 het bestand waar hij bij hoort (`bronbestanden`)
    en bij CBS en RIO de inhoudshash (#715)."""
    per_dataset: dict[tuple, dict] = {}
    for key in data_keys:
        known = store.meta(key)
        if known is None:
            continue
        entry = per_dataset.setdefault(
            (known.bron, str(known.dataset)), {"bron": known.bron, "dataset": str(known.dataset)}
        )
        if (
            known.bron == "cbs"
            and "laatste_update" not in entry
            and (update := catalogus_laatste_update(known.dataset))
        ):
            entry["laatste_update"] = update
        df = store.get(key)
        if df is not None and hasattr(df, "columns") and _PERIODESTATUS in df.columns:
            statussen = set(entry.get("periodestatus", ())) | {str(s) for s in df[_PERIODESTATUS].dropna().unique()}
            entry["periodestatus"] = sorted(statussen)
        if herladen := herlaad.herladen_op(username, key):
            entry["herladen_op"] = herladen
        if known.peilmoment:
            entry["peilmoment"] = known.peilmoment
        if inhoud := hash_van(key):
            entry["inhoudshash"] = sorted({*entry.get("inhoudshash", ()), inhoud})
        if known.bronhash:
            entry["bronhash"] = sorted({*entry.get("bronhash", ()), known.bronhash})
        if known.bron == "duo" and known.bronhash:
            bestanden = entry.setdefault("bronbestanden", [])
            if (bestand := _bronbestand(known)) not in bestanden:
                bestanden.append(bestand)
                bestanden.sort(key=lambda b: (str(b.get("resource")), b["md5"]))
    return [per_dataset[sleutel] for sleutel in sorted(per_dataset)]


@lru_cache(maxsize=1)
def _catalogus() -> str:
    # De catalogus is vastgepind per proces (uv.lock); één digest volstaat.
    return catalogus_digest()


def bouw(
    model: str,
    data_keys,
    model_versie: str | None = None,
    username: str | None = None,
    vorm: str | None = None,
) -> dict:
    """Het manifest van één antwoord of rapport.

    `model` is wat de app koos, `model_naam` hoe de gebruiker het kent; `model_versie` is wat de
    provider terugmeldde (bijv. een gedateerde modelnaam) en staat erbij zodra hij afwijkt. Of data herladen is,
    geldt voor `username` (#788). `vorm` is de rapportvorm die de gebruiker koos (kort of uitgebreid, #997): zo is te
    zien waarom een rapport kort is. Een antwoord heeft geen vorm; dan blijft de sleutel weg.
    """
    m = {
        "model": model,
        # De naam die de gebruiker leest (BEV-10); `model` blijft het id, voor herhaalbaarheid en log.
        "model_naam": model_naam(model),
        "sampling": _sampling(model),
        "prompt_hash": prompt_hash(),
        "catalogus": _catalogus(),
        "app": app_versie(),
        "data_as_of": _data_as_of(data_keys, username),
        "gemaakt_op": f"{vandaag_nl():%d-%m-%Y}",
    }
    if model_versie and model_versie != model:
        m["model_versie"] = model_versie
    if vorm:
        m["vorm"] = vorm
    # Zonder GIT_COMMIT (lokaal) blijft de sleutel weg: de leesregel zegt dan niets, geen "onbekend" (#1123).
    if commit := korte_commit(Config.GIT_COMMIT):
        m["commit"] = commit
    return m
