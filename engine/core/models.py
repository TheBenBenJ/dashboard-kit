"""Typed domain models for dashboard themes and UI blocks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from core.budget_models import BudgetOperation

_UNSET: Any = object()


def serialize(value: Any) -> Any:
    """Recursively convert model instances (with `.to_dict()`) to plain JSON-ready structures."""
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, list):
        return [serialize(item) for item in value]
    if isinstance(value, tuple):
        return [serialize(item) for item in value]
    return value


def _unset_if_none(value: Any, convert: Callable[[Any], Any] | None = None) -> Any:
    """Turn `None` into the "absent" marker so `_add_present` leaves the wire key out (`convert` runs on the rest)."""
    if value is None:
        return _UNSET
    return convert(value) if convert else value


def _true_or_unset(flag: bool) -> Any:
    """A boolean wire key that is written as `true` when set and absent otherwise."""
    return True if flag else _UNSET


def _add_present(payload: dict[str, Any], *pairs: tuple[str, Any]) -> None:
    """Write each (wire key, value) pair in order, skipping the ones whose value is the "absent" marker."""
    for key, value in pairs:
        if value is not _UNSET:
            payload[key] = value


@dataclass(slots=True)
class Theme:
    """Top-level dashboard tab/screen serialized into `brief-data.json`."""

    id: str
    title: str
    blocks: list[Any] = field(default_factory=list)
    summary: Any = _UNSET
    admin: bool = False
    questions: Any = _UNSET
    problems: Any = _UNSET
    source_ko: Any = _UNSET
    parts: list[dict[str, str]] | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"id": self.id, "titre": self.title}
        if self.summary is not _UNSET:
            payload["resume"] = self.summary
        if self.admin:
            payload["admin"] = True
        if self.questions is not _UNSET:
            payload["questions"] = self.questions
        if self.problems is not _UNSET:
            payload["problemes"] = self.problems
        if self.parts is not None:
            payload["parties"] = self.parts
        payload["blocs"] = serialize(self.blocks)
        if self.source_ko is not _UNSET:
            payload["source_ko"] = self.source_ko
        if self.extra:
            payload.update(self.extra)
        return payload


@dataclass(slots=True)
class SimpleBlock:
    """Minimal typed block (typically hydrated live on the client side)."""

    block_type: str
    title: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": self.block_type}
        if self.title is not None:
            payload["titre"] = self.title
        if self.extra:
            payload.update(serialize(self.extra))
        return payload


@dataclass(slots=True)
class NoteBlock:
    """Explanatory footnote block (`type: "note"`)."""

    text: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "note", "texte": self.text}


@dataclass(slots=True)
class TwoColumnBlock:
    """Side-by-side two-column container (`type: "deux"`); `stacked`: the first block faces the others, piled."""

    blocks: list[Any]
    stacked: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "deux", "blocs": serialize(self.blocks)}
        if self.stacked:
            payload["pile"] = True
        return payload


@dataclass(slots=True)
class KpiItem:
    """Single metric card inside a `KpiBlock`."""

    label: str
    value: str
    note: str | None = None
    icon: str | None = None
    tint: str | None = None
    brand: str | None = None
    visual: Any = None
    no_visual: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"libelle": self.label, "valeur": self.value}
        if self.note is not None:
            payload["note"] = self.note
        if self.icon is not None:
            payload["ico"] = self.icon
        if self.tint is not None:
            payload["teinte"] = self.tint
        if self.brand is not None:
            payload["marque"] = self.brand
        if self.visual is not None:
            payload["visuel"] = serialize(self.visual)
        if self.no_visual:
            payload["sans_visuel"] = True
        return payload


@dataclass(slots=True)
class KpiBlock:
    """Horizontal strip of KPI cards (`type: "kpis"`)."""

    items: list[Any]
    title: str | None = None
    hide_in_section: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "kpis"}
        if self.title is not None:
            payload["titre"] = self.title
        payload["items"] = serialize(self.items)
        if self.hide_in_section:
            payload["masque_rubrique"] = True
        return payload


@dataclass(slots=True)
class AnalysisPoint:
    """Single bullet/card inside an `AnalysisBlock` (`type: "analyse"`)."""

    tone: str
    title: str
    text: str
    value: str | None = None
    subtitle: str | None = None
    brand: str | None = None
    headline: str | None = None
    icon: str | None = None
    tint: str | None = None
    detail: bool = False
    items: list[dict[str, Any]] | None = None
    viz: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"ton": self.tone, "titre": self.title}
        if self.value is not None:
            payload["valeur"] = self.value
        if self.subtitle is not None:
            payload["sous"] = self.subtitle
        if self.brand is not None:
            payload["marque"] = self.brand
        if self.headline is not None:
            payload["tete"] = self.headline
        if self.icon is not None:
            payload["ico"] = self.icon
        if self.tint is not None:
            payload["teinte"] = self.tint
        if self.detail:
            payload["detail"] = True
        if self.items is not None:
            payload["items"] = self.items
        payload["texte"] = self.text
        if self.viz is not None:
            payload["viz"] = serialize(self.viz)
        return payload


@dataclass(slots=True)
class AnalysisBlock:
    """Editorial reading/summary block (`type: "analyse"`)."""

    eyebrow: str
    title: str
    points: list[Any] | None = None
    hide_in_section: bool = False
    part: str | None = None
    light: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "type": "analyse",
            "sur_titre": self.eyebrow,
            "titre": self.title,
        }
        if self.part is not None:
            payload["partie"] = self.part
        if self.light is not None:
            payload["feu"] = self.light
        if self.points is not None:
            payload["points"] = serialize(self.points)
        if self.hide_in_section:
            payload["masque_rubrique"] = True
        return payload


@dataclass(slots=True)
class ChartSegment:
    """Weighted slice in a `DonutBlock` or `BreakdownBlock`."""

    name: str
    value: int | float
    color: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "valeur": self.value, "couleur": self.color}


@dataclass(slots=True)
class DonutBlock:
    """Ring/donut breakdown chart (`type: "anneau"`)."""

    title: str
    segments: list[Any]
    subtitle: str | None = None
    unit: str | None = None
    total: int | float | None = None
    center: str | None = None
    center_sub: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "anneau", "titre": self.title}
        if self.subtitle is not None:
            payload["sous_titre"] = self.subtitle
        if self.unit is not None:
            payload["unite"] = self.unit
        if self.total is not None:
            payload["total"] = self.total
        if self.center is not None:
            payload["centre"] = self.center
        if self.center_sub is not None:
            payload["centre_sous"] = self.center_sub
        payload["segments"] = serialize(self.segments)
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class BreakdownBlock:
    """Stacked proportional bar breakdown (`type: "repartition"`)."""

    title: str
    segments: list[Any]
    subtitle: str | None = None
    unit: str | None = None
    decimals: int | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "repartition"}
        if self.decimals is not None:
            payload["decimales"] = self.decimals
        payload["titre"] = self.title
        if self.subtitle is not None:
            payload["sous_titre"] = self.subtitle
        if self.unit is not None:
            payload["unite"] = self.unit
        payload["segments"] = serialize(self.segments)
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class BarSeries:
    """Single named series in a multi-series `BarsBlock`."""

    name: str
    color: str
    values: list[int | float | None]
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"nom": self.name, "couleur": self.color, "valeurs": self.values}
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class BarsBlock:
    """Vertical or horizontal bar chart (`type: "barres"`)."""

    title: str
    categories: list[str]
    series: list[Any] | None = None
    values: list[int | float | None] | None = None
    subtitle: str | None = None
    unit: str | None = None
    orientation: str | None = None
    signed: bool = False
    as_numbers: bool = False
    by_vendor: bool = False
    infos: list[str] | None = None
    notes: list[str] | None = None
    note: str | None = None
    forecast_from: Any = _UNSET
    stacked: bool = False
    reference: int | float | None = None
    reference_label: str | None = None
    missing: list[int] | None = None
    missing_label: str | None = None
    estimated: list[Any] | None = None
    periods: list[Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "barres"}
        _add_present(
            payload,
            ("orientation", _unset_if_none(self.orientation)),
            ("signe", _true_or_unset(self.signed)),
            ("en_chiffres", _true_or_unset(self.as_numbers)),
            ("par_fournisseur", _true_or_unset(self.by_vendor)),
        )
        payload["titre"] = self.title
        _add_present(payload, ("sous_titre", _unset_if_none(self.subtitle)), ("unite", _unset_if_none(self.unit)))
        payload["categories"] = self.categories
        _add_present(
            payload,
            ("manquants", _unset_if_none(self.missing)),
            ("manquant_libelle", _unset_if_none(self.missing_label)),
            ("series", _unset_if_none(self.series, serialize)),
            ("valeurs", _unset_if_none(self.values)),
            ("infos", _unset_if_none(self.infos)),
            ("notes", _unset_if_none(self.notes)),
            ("previsionnel_depuis", self.forecast_from),
            ("empile", _true_or_unset(self.stacked)),
            ("repere", _unset_if_none(self.reference)),
            ("repere_libelle", _unset_if_none(self.reference_label)),
            ("estimes", _unset_if_none(self.estimated)),
            ("periodes", _unset_if_none(self.periods or None, serialize)),
            ("note", _unset_if_none(self.note)),
        )
        return payload


@dataclass(slots=True)
class LineBlock:
    """Single-series line chart (`type: "ligne"`)."""

    title: str
    points: list[list[Any]]
    subtitle: str | None = None
    unit: str | None = None
    forecast_from: Any = _UNSET
    reference: int | float | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "ligne", "titre": self.title}
        if self.subtitle is not None:
            payload["sous_titre"] = self.subtitle
        if self.unit is not None:
            payload["unite"] = self.unit
        payload["points"] = self.points
        if self.forecast_from is not _UNSET:
            payload["previsionnel_depuis"] = self.forecast_from
        if self.reference is not None:
            payload["repere"] = self.reference
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class LineSeries:
    """Named series inside a multi-line `LinesBlock`."""

    name: str
    color: str
    points: list[Any]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "couleur": self.color, "points": self.points}


@dataclass(slots=True)
class LinesBlock:
    """Multi-series comparison line chart (`type: "lignes"`)."""

    title: str
    series: list[Any]
    subtitle: str | None = None
    unit: str | None = None
    reference: int | float | None = None
    day_axis: bool = False
    note: str | None = None
    periods: list[Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "lignes", "titre": self.title}
        if self.subtitle is not None:
            payload["sous_titre"] = self.subtitle
        if self.unit is not None:
            payload["unite"] = self.unit
        if self.reference is not None:
            payload["repere"] = self.reference
        payload["series"] = serialize(self.series)
        if self.day_axis:
            payload["axe_jours"] = True
        if self.note is not None:
            payload["note"] = self.note
        if self.periods:
            payload["periodes"] = serialize(self.periods)
        return payload


@dataclass(slots=True)
class TableColumn:
    """Column header definition inside a `TableBlock`."""

    label: str
    numeric: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"libelle": self.label}
        if self.numeric:
            payload["num"] = True
        return payload


@dataclass(slots=True)
class TableBlock:
    """Structured data table (`type: "table"`)."""

    title: str
    columns: list[TableColumn | dict[str, Any]]
    rows: list[list[Any]]
    fixed: bool = False
    brands: list[str | None] | None = None
    title_rows: list[int] | None = None
    colors: dict[str, str] | None = None
    toggles: list[dict[str, Any]] | None = None
    deferrals: list[dict[str, Any]] | None = None
    merchants: bool = False
    domains: list[str | None] | None = None
    operations: list[BudgetOperation] | None = None
    cares: bool = False
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "table", "titre": self.title}
        if self.fixed:
            payload["fixe"] = True
        payload["colonnes"] = serialize(self.columns)
        payload["lignes"] = self.rows
        if self.brands is not None:
            payload["marques"] = self.brands
        if self.title_rows is not None:
            payload["titres"] = self.title_rows
        if self.colors is not None:
            payload["couleurs"] = self.colors
        if self.toggles is not None:
            payload["bascules"] = self.toggles
        if self.deferrals is not None:
            payload["reports"] = self.deferrals
        if self.merchants:
            payload["enseignes"] = True
        if self.domains is not None:
            payload["domaines"] = self.domains
        if self.operations is not None:
            payload["ops"] = serialize(self.operations)
        if self.cares:
            payload["soins"] = True
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class LinkItem:
    """External link card inside a `LinksBlock`."""

    title: str
    url: str
    summary: str | None = None
    source: str | None = None
    date: str | None = None
    bullets: list[str] | None = None
    logo: str | None = None
    image: str | None = None
    relative_url: str | None = None
    short_title: str | None = None
    sport: str | None = None
    part: str | None = None
    published_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"titre": self.title}
        if self.short_title is not None:
            payload["court"] = self.short_title
        if self.summary is not None:
            payload["resume"] = self.summary
        if self.bullets is not None:
            payload["puces"] = self.bullets
        if self.source is not None:
            payload["source"] = self.source
        if self.date is not None:
            payload["date"] = self.date
        payload["lien"] = self.url
        if self.relative_url is not None:
            payload["lien_relatif"] = self.relative_url
        if self.sport is not None:
            payload["sport"] = self.sport
        if self.part is not None:
            payload["partie"] = self.part
        if self.published_at is not None:
            payload["quand"] = self.published_at
        if self.logo is not None:
            payload["logo"] = self.logo
        if self.image is not None:
            payload["image"] = self.image
        return payload


@dataclass(slots=True)
class LinksBlock:
    """Collection of external link cards (`type: "liens"`)."""

    items: list[Any]
    style: str | None = None
    title: str | None = None
    subtitle: str | None = None
    scroll: str | None = None
    layout_format: str | None = None
    empty_text: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "liens"}
        if self.style is not None:
            payload["style"] = self.style
        if self.title is not None:
            payload["titre"] = self.title
        if self.subtitle is not None:
            payload["sous_titre"] = self.subtitle
        if self.scroll is not None:
            payload["defilement"] = self.scroll
        if self.layout_format is not None:
            payload["format"] = self.layout_format
        payload["items"] = serialize(self.items)
        if self.empty_text is not None:
            payload["vide"] = self.empty_text
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class DeadlineItem:
    """Upcoming payment or tax deadline inside a `DeadlinesBlock`."""

    label: str
    amount_text: str
    value: int | float
    days: int
    date_label: str
    date: str | None = None
    organization: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "libelle": self.label,
            "montant": self.amount_text,
            "valeur": self.value,
            "jours": self.days,
        }
        if self.date is not None:
            payload["date"] = self.date
        payload["date_libelle"] = self.date_label
        if self.organization is not None:
            payload["organisme"] = self.organization
        return payload


@dataclass(slots=True)
class DeadlinesBlock:
    """Upcoming payment horizon timeline (`type: "echeances"`)."""

    title: str
    horizon: int
    items: list[Any]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "echeances",
            "titre": self.title,
            "horizon": self.horizon,
            "items": serialize(self.items),
        }


@dataclass(slots=True)
class MilestoneItem:
    """Actionable delivery/order/reminder item inside a `MilestonesBlock`."""

    date: str
    when: str
    title: str
    detail: str
    category: str | None = None
    state: str | None = None
    url: str | None = None
    time: str | None = None
    in_text: str | None = None
    picto: str | None = None
    brand: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"date": self.date, "quand": self.when}
        if self.in_text is not None:
            payload["dans"] = self.in_text
        if self.time is not None:
            payload["heure"] = self.time
        payload["titre"] = self.title
        if self.picto is not None:
            payload["picto"] = self.picto
        if self.brand is not None:
            payload["marque"] = self.brand
        payload["detail"] = self.detail
        if self.category is not None:
            payload["cat"] = self.category
        if self.state is not None:
            payload["etat"] = self.state
        if self.category is not None or self.url is not None:
            payload["lien"] = self.url
        return payload


@dataclass(slots=True)
class MilestonesBlock:
    """Chronological list of upcoming milestones (`type: "jalons"`)."""

    title: str
    items: list[Any]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "jalons", "titre": self.title, "items": serialize(self.items)}


@dataclass(slots=True)
class AreaMarker:
    """Vertical reference marker on an `AreaBlock`."""

    index: int
    label: str
    accent: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"i": self.index, "libelle": self.label}
        if self.accent:
            payload["accent"] = True
        return payload


@dataclass(slots=True)
class AreaBlock:
    """Stacked area chart (`type: "aires"`)."""

    title: str
    subtitle: str
    unit: str
    categories: list[str]
    x_labels: list[list[Any]]
    markers: list[AreaMarker]
    series: list[BarSeries]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "aires",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "unite": self.unit,
            "categories": self.categories,
            "etiquettes_x": self.x_labels,
            "reperes": serialize(self.markers),
            "series": serialize(self.series),
        }


@dataclass(slots=True)
class FileCard:
    """Document entry inside a `FileFolder` or pinned list."""

    name: str
    title: str
    issuer: str
    date_from_name: str | None
    path_label: str
    url: str
    file_type: str
    size_label: str
    modified_iso: str
    folder: str | None = None
    brand_icon: str | None = None
    pin_label: str | None = None
    mtime: float = 0.0
    moment: str | None = None

    def as_pinned(self, label: str) -> FileCard:
        """Return a copy of this document card tagged with a pinned section `label`."""
        return replace(self, pin_label=label)

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "nom": self.name,
            "titre": self.title,
            "emetteur": self.issuer,
            "date_nom": self.date_from_name,
        }
        if self.folder is not None:
            payload["dossier"] = self.folder
        payload.update(
            {
                "chemin": self.path_label,
                "lien": self.url,
                "type": self.file_type,
            }
        )
        if self.brand_icon is not None:
            payload["marque"] = self.brand_icon
        payload["taille"] = self.size_label
        payload["modifie"] = self.modified_iso
        if self.moment is not None:
            payload["moment"] = self.moment
        if self.pin_label is not None:
            payload["libelle"] = self.pin_label
        return payload


@dataclass(slots=True)
class FileFolder:
    """Folder group inside a `FilesBlock`."""

    name: str
    recent_iso: str
    files: list[FileCard]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "nom": self.name,
            "nb": len(self.files),
            "recent": self.recent_iso,
            "fichiers": serialize(self.files),
        }


@dataclass(slots=True)
class FilesBlock:
    """Document browser block for iCloud or Google Drive (`type: "papiers"`)."""

    title: str
    pinned: list[FileCard]
    folders: list[FileFolder]
    source: str | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "papiers"}
        if self.source is not None:
            payload["source"] = self.source
        payload.update(
            {
                "titre": self.title,
                "epingles": serialize(self.pinned),
                "dossiers": serialize(self.folders),
            }
        )
        if self.note is not None:
            payload["note"] = self.note
        return payload


@dataclass(slots=True)
class TvDay:
    """One evening inside `TvBlock`: an item that starts after midnight carries its own `date`."""

    date_iso: str
    label: str
    items: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"date": self.date_iso, "libelle": self.label, "items": self.items}


@dataclass(slots=True)
class TvBlock:
    """Live sports TV schedule (`type: "tv"`), of every sport or of one."""

    title: str
    subtitle: str
    days: list[TvDay]
    note: str
    sport: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "tv",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "jours": serialize(self.days),
            "note": self.note,
            "sport": self.sport,
        }


@dataclass(slots=True)
class AgendaBlock:
    """Upcoming Apple/Google calendar agenda (`type: "agenda"`)."""

    title: str
    days: list[dict[str, Any]]
    empty_text: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "agenda",
            "titre": self.title,
            "jours": self.days,
            "vide": self.empty_text,
            "note": self.note,
        }


@dataclass(slots=True)
class ActionTile:
    """Home-screen 'Rappels' action tile."""

    theme: str
    section: str
    title: str
    reason: str
    priority: str
    ref: str | None = None
    icon: str | None = None
    auto: bool = False
    reminder_id: str | None = None
    done: bool | None = None
    url: str | None = None
    tick_key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"theme": self.theme}
        if self.ref is not None:
            payload["ref"] = self.ref
        payload["rubrique"] = self.section
        if self.reminder_id is not None:
            payload["rappel"] = self.reminder_id
        if self.done is not None:
            payload["fait"] = self.done
        if self.icon is not None:
            payload["ico"] = self.icon
        payload["titre"] = self.title
        payload["motif"] = self.reason
        payload["priorite"] = self.priority
        if self.auto:
            payload["auto"] = True
        if self.url is not None:
            payload["lien"] = self.url
        if self.tick_key is not None:
            payload["cle"] = self.tick_key
        return payload


@dataclass(slots=True)
class QuotesBlock:
    """Market quotes / savings plan table (`type: "cours"`)."""

    title: str
    items: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "cours", "titre": self.title, "items": self.items}
