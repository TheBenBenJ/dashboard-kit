"""Typed wire shapes of the health builders: post-run reading, recovery grid, morning check, index, conclusion.

Wire keys stay French because `src/js` reads them (Forme, Santé and Pacing screens); the attributes are English.
Each `to_dict()` writes the keys in the order the former hand-built dicts did, and a field left at `OMITTED` is not
written at all, so `brief-data.json` stays byte for byte the same. The JavaScript side describes these shapes by
hand in `src/js/core/00-types.js` (only the dataclasses of `core/*models.py` are generated there).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set

# Keys of the day index (`DayIndex.to_dict()`) repeated at the top of the recovery index block.
INDEX_SUMMARY_KEYS = (
    "valeur",
    "brut",
    "nuit",
    "n",
    "notes",
    "etat",
    "nom",
    "conclusion",
    "plafond",
    "fenetre",
    "journal",
    "signaux",
    "zones",
)


@dataclass(slots=True)
class GarminReadingPoint:
    """A reading point that writes its value before its subtitle, with an optional brand and detail flag.

    Wire keys in order: ton, titre, marque, valeur, detail, sous, texte (`marque` and `detail` only when set). The
    value is always written, None included. `core.models.AnalysisPoint` writes `marque` after `sous`, hence this type.
    """

    tone: str
    title: str
    value: Any
    subtitle: str
    text: str
    brand: Any = OMITTED
    detail: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the brand and detail flag when they were never set."""
        out: dict[str, Any] = {"ton": self.tone, "titre": self.title}
        add_set(out, ("marque", self.brand))
        out["valeur"] = self.value
        add_set(out, ("detail", self.detail))
        out.update({"sous": self.subtitle, "texte": self.text})
        return out


@dataclass(slots=True)
class RunReadingPoint:
    """A post-run reading point whose keys do not fit `core.models.AnalysisPoint`.

    Wire keys in order: ton, titre, valeur, sous, texte, detail (`valeur`, `texte` and `detail` only when set). The
    pace point of a run too short to judge has no text yet (its caller copies the subtitle into it), and the
    no-drift heart point writes `detail` after its text, where `AnalysisPoint` writes it before.
    """

    tone: str
    title: str
    subtitle: str
    value: Any = OMITTED
    text: Any = OMITTED
    detail: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys never set."""
        out: dict[str, Any] = {"ton": self.tone, "titre": self.title}
        add_set(out, ("valeur", self.value))
        out["sous"] = self.subtitle
        add_set(out, ("texte", self.text), ("detail", self.detail))
        return out


@dataclass(slots=True)
class RunReadingBlock:
    """The 'Lecture de ta sortie' block of the Forme screen (`type: "sortie_lecture"`).

    Wire keys in order: type, sur_titre, titre, points (the points are plain reading-point dicts).
    """

    title: str
    points: list[dict[str, Any]]
    eyebrow: str = "Lecture de ta sortie"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict; the points list is shared, not copied."""
        return {"type": "sortie_lecture", "sur_titre": self.eyebrow, "titre": self.title, "points": self.points}


@dataclass(slots=True)
class RecoveryCell:
    """One cell of the post-run recovery grid: the shown value and whether it is fine (None: no reading).

    Wire keys in order: v, ok, aide, niv, ton (the last three only when set).
    """

    value: Any
    ok: bool | None
    help: Any = OMITTED
    level: Any = OMITTED
    tone: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the optional keys that were never set."""
        out: dict[str, Any] = {"v": self.value, "ok": self.ok}
        add_set(out, ("aide", self.help), ("niv", self.level), ("ton", self.tone))
        return out


EMPTY_RECOVERY_CELL = RecoveryCell(None, None)


@dataclass(slots=True)
class RecoveryGridDay:
    """A column header of the recovery grid. Wire keys in order: date, lib, court, auj."""

    date: str
    label: str
    short_label: str
    is_today: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"date": self.date, "lib": self.label, "court": self.short_label, "auj": self.is_today}


@dataclass(slots=True)
class RecoveryRow:
    """A row of the recovery grid (one marker over the days after the run).

    Wire keys in order: cle, nom, ico, repere, cases, serie, seuil (`serie` and `seuil` only for the measured rows).
    """

    key: str
    name: str
    icon: str
    guide: str
    cells: list[dict[str, Any]]
    series: Any = OMITTED
    threshold: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict; the cells list is shared, not copied."""
        out: dict[str, Any] = {"cle": self.key, "nom": self.name, "ico": self.icon, "repere": self.guide}
        out["cases"] = self.cells
        add_set(out, ("serie", self.series), ("seuil", self.threshold))
        return out


@dataclass(slots=True)
class IndexSeriesPoint:
    """One day of the recovery index series drawn in the recovery grid. Wire keys: v, etat, nuit, plafond."""

    value: int | None
    state: str
    night_state: str
    cap_reason: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"v": self.value, "etat": self.state, "nuit": self.night_state, "plafond": self.cap_reason}


@dataclass(slots=True)
class RecoveryBlock:
    """The 'Ta récupération après cette sortie' block (`type: "pacing_recup"`), one per recent run.

    Wire keys in order: type, titre, etat, verdict, texte, jours, j_auj, fin, fenetre_jours, indice, lignes,
    guetter_items, guetter, journal, note.
    """

    state: str
    verdict: str
    text: str
    days: list[dict[str, Any]]
    today_column: int
    end_label: str
    window_days: int
    index_series: list[dict[str, Any] | None]
    rows: list[dict[str, Any]]
    watch_items: list[list[str]]
    watch_text: str
    asks_journal: bool
    note: str
    title: str = "Ta récupération après cette sortie"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "pacing_recup",
            "titre": self.title,
            "etat": self.state,
            "verdict": self.verdict,
            "texte": self.text,
            "jours": self.days,
            "j_auj": self.today_column,
            "fin": self.end_label,
            "fenetre_jours": self.window_days,
            "indice": self.index_series,
            "lignes": self.rows,
            "guetter_items": self.watch_items,
            "guetter": self.watch_text,
            "journal": self.asks_journal,
            "note": self.note,
        }


@dataclass(slots=True)
class CheckMarkerRow:
    """One marker row of the morning check (five night markers, then two complementary ones).

    Wire keys in order: cle, nom, ico, teinte, valeur, base, note, zone, complement.
    """

    key: str
    name: str
    icon: str | None
    tint: str | None
    value: Any
    base: Any
    note: Any
    zone: str
    is_complement: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "cle": self.key,
            "nom": self.name,
            "ico": self.icon,
            "teinte": self.tint,
            "valeur": self.value,
            "base": self.base,
            "note": self.note,
            "zone": self.zone,
            "complement": self.is_complement,
        }


@dataclass(slots=True)
class MorningCheck:
    """The morning check: state of the night, verdict, reasons and marker rows.

    Wire keys in order: etat, nuit, verdict, texte, raisons, signaux, entre, attente, manquent, long, reperes, nuits.
    """

    state: str
    night_state: str
    verdict: str
    text: str
    reasons: list[str]
    signals: list[str]
    between: list[str]
    waiting: list[str]
    missing: list[str]
    long_sleep: bool
    markers: list[CheckMarkerRow]
    nights: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "etat": self.state,
            "nuit": self.night_state,
            "verdict": self.verdict,
            "texte": self.text,
            "raisons": self.reasons,
            "signaux": self.signals,
            "entre": self.between,
            "attente": self.waiting,
            "manquent": self.missing,
            "long": self.long_sleep,
            "reperes": [row.to_dict() for row in self.markers],
            "nuits": self.nights,
        }


@dataclass(slots=True)
class IndexHistoryPoint:
    """One day of the 14-day recovery index history. Wire keys in order: v, brut, etat, plafond."""

    value: int | None
    raw_score: int | None
    state: str
    cap_reason: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"v": self.value, "brut": self.raw_score, "etat": self.state, "plafond": self.cap_reason}


@dataclass(slots=True)
class RecoveryIndex:
    """Today's recovery index with its 14-day history and the series of each marker.

    Wire keys in order: the `INDEX_SUMMARY_KEYS` of today's day index, then dates, nuits, bornes, bases,
    historique, series.
    """

    today: dict[str, Any]
    dates: list[str]
    nights: list[str]
    bounds: dict[str, str]
    baselines: dict[str, Any]
    history: list[IndexHistoryPoint]
    series: dict[str, list[list[Any]]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            **{key: self.today[key] for key in INDEX_SUMMARY_KEYS},
            "dates": self.dates,
            "nuits": self.nights,
            "bornes": self.bounds,
            "bases": self.baselines,
            "historique": [point.to_dict() for point in self.history],
            "series": self.series,
        }


@dataclass(slots=True)
class DayConclusion:
    """Today's recovery conclusion: tone, title, what to do instead of the planned run, and why.

    With a recovery index the wire keys are, in order: ton, etat, titre, pourquoi, course, raison, texte. Without
    one (`check_first`), the morning check leads: etat, pourquoi, ton, titre, course, raison, texte. `etat` and
    `pourquoi` are written only when set.
    """

    tone: str
    title: str
    run_mode: str | None
    reason: str
    text: str
    state: Any = OMITTED
    why: Any = OMITTED
    check_first: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict in the order of the branch that built the conclusion."""
        out: dict[str, Any] = {}
        if self.check_first:
            add_set(out, ("etat", self.state), ("pourquoi", self.why))
            out.update({"ton": self.tone, "titre": self.title})
        else:
            out["ton"] = self.tone
            add_set(out, ("etat", self.state))
            out["titre"] = self.title
            add_set(out, ("pourquoi", self.why))
        out.update({"course": self.run_mode, "raison": self.reason, "texte": self.text})
        return out


@dataclass(slots=True)
class EasyPaceHeart:
    """Heart rate of a run brought back to the easy pace (6:30/km), or the reason it has none.

    Wire keys: `raison` alone when the run cannot be measured (courte, sans cœur, rapide, lente), else estime,
    methode, minutes. The keys are merged into each run row of the easy-pace heart block.
    """

    reason: str | None = None
    estimate: int | None = None
    method: str | None = None
    minutes: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict: the reason alone, or the estimate with its method and minutes."""
        if self.reason is not None:
            return {"raison": self.reason}
        return {"estime": self.estimate, "methode": self.method, "minutes": self.minutes}


@dataclass(slots=True)
class RecoveryRule:
    """One line of the easy-pace heart rule (green, amber or red). Wire keys in order: ton, seuil, dit."""

    tone: str
    threshold: str
    says: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"ton": self.tone, "seuil": self.threshold, "dit": self.says}


@dataclass(slots=True)
class EasyHeartBlock:
    """The 'Ta récupération' block of the Forme screen (`type: "coeur_facile"`).

    Wire keys in order: type, titre, note_indice, then matin, conclusion, indice when the morning check exists;
    with an easy-pace heart state, its own keys follow (merged as they are), then regle_intro, regle, note.
    """

    index_note: str
    morning: Any = OMITTED
    conclusion: Any = OMITTED
    index: Any = OMITTED
    effort: dict[str, Any] | None = None
    rule_intro: str = ""
    rules: list[RecoveryRule] | None = None
    note: str = ""
    title: str = "Ta récupération"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict; without an easy-pace heart state only the header keys are written."""
        header: dict[str, Any] = {"type": "coeur_facile", "titre": self.title, "note_indice": self.index_note}
        add_set(header, ("matin", self.morning), ("conclusion", self.conclusion), ("indice", self.index))
        if not self.effort:
            return header
        return {
            **header,
            **self.effort,
            "regle_intro": self.rule_intro,
            "regle": [rule.to_dict() for rule in self.rules or []],
            "note": self.note,
        }


@dataclass(slots=True)
class DayAdaptation:
    """How today's planned run is shown once adapted to the conclusion (walk, careful test or shortened run).

    Wire keys in order: ton, forme, texte, raison, valeur, etat, sous.
    """

    tone: str
    mode: str
    text: str
    reason: str
    value: str
    state: str
    subtitle: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "ton": self.tone,
            "forme": self.mode,
            "texte": self.text,
            "raison": self.reason,
            "valeur": self.value,
            "etat": self.state,
            "sous": self.subtitle,
        }


@dataclass(slots=True)
class FitnessKpi:
    """A physical-fitness KPI of the Forme tab; a key left at OMITTED is not written."""

    label: str
    value: str
    note: str
    tint: Any = OMITTED
    series: Any = OMITTED
    details: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        out: dict[str, Any] = {}
        out["libelle"] = self.label
        out["valeur"] = self.value
        out["note"] = self.note
        add_set(out, ("teinte", self.tint))
        add_set(out, ("serie", self.series))
        add_set(out, ("detail", self.details))
        return out


@dataclass(slots=True)
class SleepStagesChart:
    """The stacked chart of the sleep stages (type: barres, its own key order)."""

    block_type: str
    title: str
    subtitle: str
    unit: str
    stacked: bool
    missing: list[int]
    categories: list[str]
    series: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "type": self.block_type,
            "titre": self.title,
            "sous_titre": self.subtitle,
            "unite": self.unit,
            "empile": self.stacked,
            "manquants": self.missing,
            "categories": self.categories,
            "series": self.series,
        }
