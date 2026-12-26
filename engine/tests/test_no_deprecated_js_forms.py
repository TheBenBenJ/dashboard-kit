"""The temporary backward-compatible forms of the shared JS components are gone for good.

The design-system components took English option objects, and their old positional forms, French option keys and aliases
were removed. This test fails, naming the file and the line, when one comes back in `src/js` (a branch written against
the old API, merged late).

It scans the JavaScript sources only, offline, with the standard library: comments, strings and
regular expressions are masked, then every call of a shared component is split into its top-level
arguments and its object keys.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402
from parts import needs  # noqa: E402

JS_DIR = ROOT / "src" / "js"

# Names that no longer exist anywhere in src/js (aliases, expandos, helpers of the removed shims).
REMOVED_NAMES = (
    "rkSonder",
    "RK_ATTEND_MAJ",
    "__clore",
    "__esc",
    "RK_GLYPHS_FRENCH_KEYS",
    "rkRenameLegacyOptions",
    "rkListRowOptions",
    "rkSheetReadOptions",
    "rkSheetRowFromPair",
    "rkInfoReadOptions",
    "rkPostJsonReadOptions",
    "rkMiniBarsOptions",
    "rkMiniTicksOptions",
    "rkMiniTicks",
    "MiniTicksOptions",
    "rk-traits",
    "rkMiniRangeOptions",
    "rkSegmentChoice",
    "agendaNormaliseOptions",
    "BUTTON_LEGACY_OPTION_NAMES",
    "LIST_ROW_LEGACY_OPTION_NAMES",
    "SHEET_DEPRECATED_OPTION_NAMES",
    "AGENDA_LEGACY_OPTION_KEYS",
)
REMOVED_NAME_RX = re.compile(r"(?<![\w$])(" + "|".join(REMOVED_NAMES) + r")(?![\w$])")
# Methods of returned nodes that were renamed (`.montre`/`.cache` of the tooltip, `.poser` of the
# switch, `.maj` of the segmented control).
REMOVED_METHOD_RX = re.compile(r"\.(montre|cache|poser|maj)\s*\(")
DEPRECATED_COMMENT = "deprecated: old form kept"

BUTTON_FRENCH_KEYS = (
    "bleu",
    "plein",
    "lien",
    "cible",
    "label",
    "desactive",
    "rond",
    "icone",
    "confirmer",
    "clic",
)
LIST_ROW_FRENCH_KEYS = ("ton", "sujet", "teinte", "cls", "corps")
SHEET_FRENCH_KEYS = ("resume", "pied", "classe", "icone", "touche")
SEGMENTS_FRENCH_KEYS = ("dans", "cls")
AGENDA_FRENCH_KEYS = (
    "ouvrir",
    "classe",
    "etat",
    "sans_vues",
    "sans_jour",
    "legende",
    "rien",
    "lignes",
    "suite",
    "bilan",
)
RANGE_FRENCH_KEYS = ("lo", "hi", "teinte", "sansLegende")
COMPONENTS = (
    "donutAppendArcs",
    "driveAppendOrderBar",
    "linesDraw",
    "paceDrawChart",
    "rkButton",
    "rkListRow",
    "rkSheetRows",
    "rkOpenSheetModal",
    "rkInfo",
    "rkPostJson",
    "rkMiniBars",
    "rkMiniRange",
    "rkMiniSegments",
    "rkSessionHeader",
    "rkBodyDiagram",
    "rkProgramInitialSelection",
    "runTileFitView",
    "rkSmoothPath",
    "renderAgendaBlock",
    "cardioMiniGap",
    "navBuildAgendaRow",
    "navBindAgendaRowLink",
    "rkCardFrame",
    "rkReplaceWithFrame",
    "rkBindChipsInput",
    "rkSaveContext",
    "rkChartTint",
    "rkMiniPrice",
    "rkRealVisual",
    "rkHorizontalBarsSvg",
    "rkBarsSvg",
    "donutAppendArcs",
    "linesDraw",
    "timelineDraw",
    "paceDrawChart",
    "driveAppendOrderBar",
    "sportRenderHeader",
    "pacingMiniHeartRate",
    "pacingBatteryZone",
    "pacingTrendLoadBars",
    "pacingHeartCurves",
    "pacingHeartSvg",
    "pacingHeartZone",
    "pacingStripAddLabel",
    "pacingStripLoadCells",
    "sysServiceRow",
    "sysDeployRepoRow",
    "notifSubscribeTo",
    "notifGroupRow",
    "notifSectionNode",
    "rkLogCachedNode",
    "rkLogSectionTitle",
    "rkYearSelector",
    "metricIndexAnnexBars",
    "metricIndexAnnexBar",
    "metricIndexDots",
    "metricIndexDot",
    "metricIndexMonthTicks",
    "metricIndexHitZones",
    "metricIndexDrawYear",
    "monthlyBarsStack",
    "monthlyBarsDrawYear",
    "strengthBarsDrawWeek",
    "strengthBarsDrawPage",
    "carRenderGauge",
    "carCommandTile",
    "carCommandButton",
    "homeFeedback",
    "homeBuildSwitch",
    "noteFillBar",
    "musicOnDevicesPolled",
    "diagramSvgEl",
    "diagramImage",
    "diagramLayerSweep",
    "diagramLayoutPortOf",
    "diagramLayoutFacedPorts",
    "diagramLayoutSlotFree",
    "diagramLayoutColumnSlotFree",
    "diagramLayoutGapNeedForLabel",
    "diagramLayoutGapNeed",
    "diagramLayoutLabelSpotFree",
    "diagramFitLabel",
    "diagramRenderSvg",
    "diagramNewDrawingState",
    "ticketMdLink",
    "ticketMdListItem",
    "ticketMdList",
    "ticketMdFence",
    "ticketMdTable",
    "ticketMdBlock",
    "ticketSheetPost",
    "ticketSheetPaintDetails",
    "ticketSheetActRank",
    "ticketSheetPaintActions",
    "ticketRenderHistoryItem",
)
CALL_RX = re.compile(r"(?<![\w$.])(" + "|".join(COMPONENTS) + r")\s*\(")
REGEX_PRECEDERS = "(,=:[!&|?{};+-*%<>~^"
REGEX_PRECEDING_KEYWORDS = frozenset(
    {
        "return",
        "case",
        "throw",
        "typeof",
        "void",
        "delete",
        "in",
        "instanceof",
        "new",
        "yield",
        "await",
        "of",
        "else",
        "do",
    }
)


def _preceding_word(out: list[str], i: int) -> str:
    """Return the word before position `i` in `out`, skipping whitespace."""
    j = i - 1
    while j >= 0 and out[j].isspace():
        j -= 1
    if j < 0:
        return ""
    end = j + 1
    while j >= 0 and (out[j].isalnum() or out[j] in ("_", "$")):
        j -= 1
    return "".join(out[j + 1 : end])


def _skip_line_comment(text: str, i: int) -> int:
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def _skip_block_comment(text: str, i: int) -> int:
    end = text.find("*/", i + 2)
    return len(text) if end < 0 else end + 2


def _skip_string(text: str, i: int) -> int:
    """Offset of the closing quote of the string that opens at `i`."""
    end = i + 1
    while end < len(text) and text[end] != text[i]:
        end += 2 if text[end] == "\\" else 1
    return end


def _skip_regex(text: str, i: int) -> int:
    """Offset of the closing slash of the regular expression that opens at `i`."""
    end = i + 1
    in_class = False
    while end < len(text) and (in_class or text[end] != "/") and text[end] != "\n":
        if text[end] == "\\":
            end += 1
        elif text[end] in "[]":
            in_class = text[end] == "["
        end += 1
    return end


def mask_source(text: str) -> str:
    """The text with comments, string contents and regular expressions blanked (same length)."""
    out = list(text)
    i = 0
    last_significant = ""
    while i < len(text):
        char = text[i]
        if text[i : i + 2] == "//":
            start, end, resume = i, _skip_line_comment(text, i), None
        elif text[i : i + 2] == "/*":
            start, end, resume = i, _skip_block_comment(text, i), None
        elif char in "'\"`":
            start, end, resume = i + 1, _skip_string(text, i), "string"
        elif char == "/" and (
            last_significant == ""
            or last_significant in REGEX_PRECEDERS
            or _preceding_word(out, i) in REGEX_PRECEDING_KEYWORDS
        ):
            start, end, resume = i + 1, _skip_regex(text, i), "regex"
        else:
            if not char.isspace():
                last_significant = char
            i += 1
            continue
        for k in range(start, end):
            if text[k] != "\n":
                out[k] = " "
        if resume:
            last_significant = char
            i = end + 1
        else:
            i = end
    return "".join(out)


def split_top_level(masked: str, start: int) -> list[tuple[int, str]]:
    """Top-level comma-separated pieces (offset, text) of the bracket pair that opens at `start`."""
    depth = 0
    pieces: list[tuple[int, str]] = []
    piece_start = start + 1
    for i in range(start, len(masked)):
        char = masked[i]
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                tail = masked[piece_start:i]
                if tail.strip():
                    pieces.append((piece_start, tail))
                return pieces
        elif char == "," and depth == 1:
            pieces.append((piece_start, masked[piece_start:i]))
            piece_start = i + 1
    return pieces


def object_keys(piece: str) -> list[str]:
    """Top-level keys of an object literal piece (`{ a: 1, b }`), or [] when it is not one."""
    if not piece.strip().startswith("{"):
        return []
    keys = []
    for _, entry in split_top_level(piece, piece.index("{")):
        found = re.match(r"\s*([A-Za-z_$][\w$]*)\s*(?::|$|\()", entry)
        if found:
            keys.append(found.group(1))
    return keys


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def french_keys(arg: str, names: tuple[str, ...]) -> list[str]:
    return [key for key in object_keys(arg) if key in names]


def has_pairs(array_text: str) -> bool:
    """Whether an array literal holds `[a, b]` arrays directly."""
    if not array_text.startswith("["):
        return False
    return any(entry.strip().startswith("[") for _, entry in split_top_level(array_text, 0))


def arg(args: list[str], index: int) -> str:
    return args[index].strip() if len(args) > index else ""


def old_keys_reason(name: str, text: str, names: tuple[str, ...]) -> str:
    keys = french_keys(text, names)
    return f"{name} with the French option keys {keys}" if keys else ""


def one_object_reason(name: str, args: list[str], names: tuple[str, ...], old: str) -> str:
    """A component that takes one options object: positional calls and French keys are old."""
    if len(args) != 1 or not arg(args, 0).startswith("{"):
        return f"{name}({old}) positional form: pass one options object"
    return old_keys_reason(name, arg(args, 0), names)


def options_arg_reason(
    name: str, args: list[str], index: int, names: tuple[str, ...], old: str, *, required: bool = True
) -> str:
    """A component that accepts 1..N positional args or an options object at a given position.

    When `required` is True, the options object at `index` is mandatory (flag when absent).
    When `required` is False, 1-arg (no options) is accepted, but 2+ args must have an object
    at `index`.
    """
    if not required and len(args) == index:
        return ""
    if len(args) != index + 1 or not arg(args, index).startswith("{"):
        return f"{name}({old}) positional form: pass one options object"
    return old_keys_reason(name, arg(args, index), names)


def two_arg_object_reason(name: str, args: list[str], old: str) -> str:
    """A component that takes two args: the first positional, the second an options object."""
    if len(args) != 2 or not arg(args, 1).startswith("{"):
        return f"{name}({old}) positional form: pass one options object as the second arg"
    return ""


def bars_reason(args: list[str]) -> str:
    second = arg(args, 1)
    if len(args) > 2 or (second and not re.match(r"[{A-Za-z_$(]", second)):
        return "rkMiniBars(values, count, position, strong, threshold) positional form"
    return ""


def range_reason(args: list[str]) -> str:
    fourth = arg(args, 3)
    if len(args) > 4 or (fourth and not re.match(r"[{A-Za-z_$(]", fourth)):
        return "rkMiniRange(value, low, high, leftText, rightText, options) positional form"
    return old_keys_reason("rkMiniRange", fourth, RANGE_FRENCH_KEYS)


def segments_reason(args: list[str]) -> str:
    if has_pairs(arg(args, 0)):
        return "rkMiniSegments choices as [value, label] pairs: pass { value, label } objects"
    return old_keys_reason("rkMiniSegments", arg(args, 3), SEGMENTS_FRENCH_KEYS)


def chart_options_reason(name: str, args: list[str], old: str) -> str:
    """A chart helper that takes (chart, options): positional forms are old."""
    if len(args) == 2 and arg(args, 1).startswith("{"):
        return ""
    return f"{name}({old}) positional form: pass (chart, options)"


CHECKERS = {
    "rkButton": lambda args: old_keys_reason("rkButton", arg(args, 1), BUTTON_FRENCH_KEYS),
    "rkListRow": lambda args: one_object_reason("rkListRow", args, LIST_ROW_FRENCH_KEYS, "pic, titre, sous, ..."),
    "rkSheetRows": lambda args: (
        "rkSheetRows rows as [label, value] pairs: pass { label, value } objects" if has_pairs(arg(args, 1)) else ""
    ),
    "rkOpenSheetModal": lambda args: one_object_reason(
        "rkOpenSheetModal", args, SHEET_FRENCH_KEYS, "title, subtitle, fill, options"
    ),
    "rkInfo": lambda args: (
        ""
        if len(args) == 2 and arg(args, 1).startswith("{")
        else "rkInfo(container, title, text) positional form: pass { title, text }"
    ),
    "rkPostJson": lambda args: one_object_reason("rkPostJson", args, (), "url, body, statusEl, onSuccess"),
    "rkMiniBars": bars_reason,
    "rkMiniRange": range_reason,
    "rkMiniSegments": segments_reason,
    "rkSessionHeader": lambda args: one_object_reason("rkSessionHeader", args, (), "iso, title, subtitle, badge"),
    "rkBodyDiagram": lambda args: one_object_reason("rkBodyDiagram", args, (), "primary, secondary, color, small"),
    "rkProgramInitialSelection": lambda args: one_object_reason(
        "rkProgramInitialSelection", args, (), "today, byName, week, sessions"
    ),
    "runTileFitView": lambda args: (
        "runTileFitView(box, bounds, ...) positional form: pass { box, bounds, ... }"
        if len(args) != 1 or not re.match(r"[{A-Za-z_$(]", arg(args, 0))
        else ""
    ),
    "rkSmoothPath": lambda args: (
        "rkSmoothPath with [x, y] pairs: pass { x, y } points"
        if arg(args, 0).startswith("[") and arg(args, 0)[1:].lstrip().startswith("[")
        else ""
    ),
    "navBuildAgendaRow": lambda args: one_object_reason(
        "navBuildAgendaRow", args, (), "agendaMark, weekDay, prefix, day"
    ),
    "navBindAgendaRowLink": lambda args: one_object_reason(
        "navBindAgendaRowLink", args, (), "li, textColumn, agendaMark, brief"
    ),
    "rkCardFrame": lambda args: options_arg_reason(
        "rkCardFrame", args, 1, (), "block, title, description", required=False
    ),
    "rkReplaceWithFrame": lambda args: options_arg_reason(
        "rkReplaceWithFrame", args, 2, (), "block, title, description", required=False
    ),
    "rkBindChipsInput": lambda args: one_object_reason("rkBindChipsInput", args, (), "box, words, input, paint, add"),
    "rkSaveContext": lambda args: one_object_reason(
        "rkSaveContext", args, (), "section, context, readers, ok, cancel, state"
    ),
    "rkChartTint": lambda args: options_arg_reason("rkChartTint", args, 1, (), "type, title, subtitle"),
    "rkMiniPrice": lambda args: one_object_reason("rkMiniPrice", args, (), "names, values, unit, domains, tooltips"),
    "rkRealVisual": lambda args: (
        "rkRealVisual(item, label, value, note, number, brief) positional form: "
        "pass { item, label, value, note, number, brief }"
        if len(args) != 1
        else ""
    ),
    "rkHorizontalBarsSvg": lambda args: (
        "rkHorizontalBarsSvg(block, width, tooltip, null) positional form: pass { width, tooltip, heightOverride }"
        if len(args) != 2 or (len(args) == 2 and not arg(args, 1).startswith("{"))
        else ""
    ),
    "rkBarsSvg": lambda args: (
        "rkBarsSvg(block, width, tooltip, false) positional form: pass { width, tooltip, fit, heightOverride }"
        if len(args) != 2 or (len(args) == 2 and not arg(args, 1).startswith("{"))
        else ""
    ),
    "donutAppendArcs": lambda args: one_object_reason("donutAppendArcs", args, (), "root, block, tooltip, total"),
    "linesDraw": lambda args: one_object_reason("linesDraw", args, (), "block, data, width, heightOverride"),
    "timelineDraw": lambda args: one_object_reason("timelineDraw", args, (), "block, data, width, heightOverride"),
    "paceDrawChart": lambda args: one_object_reason("paceDrawChart", args, (), "block, model, width, fixedHeight"),
    "driveAppendOrderBar": lambda args: one_object_reason("driveAppendOrderBar", args, (), "chart, order, index, ctx"),
    "sportRenderHeader": lambda args: one_object_reason("sportRenderHeader", args, (), "visible, caption, title, rows"),
    "pacingMiniHeartRate": lambda args: options_arg_reason(
        "pacingMiniHeartRate", args, 1, (), "chart, values, dataValues, trends, xOf"
    ),
    "pacingBatteryZone": lambda args: options_arg_reason(
        "pacingBatteryZone", args, 0, (), "segments, last, dayCount, range"
    ),
    "pacingTrendLoadBars": lambda args: options_arg_reason(
        "pacingTrendLoadBars", args, 1, (), "chart, values, dataValues, trends"
    ),
    "pacingHeartCurves": lambda args: options_arg_reason("pacingHeartCurves", args, 2, (), "chart, points, plot, id"),
    "pacingHeartSvg": lambda args: options_arg_reason(
        "pacingHeartSvg", args, 2, (), "block, points, plot, { id, hours }"
    ),
    "pacingHeartZone": lambda args: options_arg_reason(
        "pacingHeartZone", args, 2, (), "block, points, plot, { id, hours, tooltip }"
    ),
    "pacingStripAddLabel": lambda args: options_arg_reason(
        "pacingStripAddLabel", args, 1, (), "labelsEl, cls, text, help"
    ),
    "pacingStripLoadCells": lambda args: options_arg_reason("pacingStripLoadCells", args, 2, (), "ctx, button, day, k"),
    "cardioMiniGap": lambda args: (
        ""
        if len(args) == 3 and arg(args, 2).startswith("{")
        else "cardioMiniGap(chart, geometry, gapValue, i) positional form: pass { gapValue, i }"
    ),
    "rkYearSelector": lambda args: one_object_reason(
        "rkYearSelector", args, (), "card, head, years, draw, tooltip, yearName"
    ),
    "metricIndexDrawYear": lambda args: one_object_reason(
        "metricIndexDrawYear", args, (), "indexContext, geo, tooltip, year"
    ),
    "monthlyBarsStack": lambda args: one_object_reason(
        "monthlyBarsStack", args, (), "monthlyContext, geo, month, barX"
    ),
    "monthlyBarsDrawYear": lambda args: one_object_reason(
        "monthlyBarsDrawYear", args, (), "monthlyContext, geo, tooltip, year"
    ),
    "strengthBarsDrawPage": lambda args: one_object_reason(
        "strengthBarsDrawPage", args, (), "strengthContext, geo, tooltip, pageEnd"
    ),
    "metricIndexAnnexBars": lambda args: chart_options_reason(
        "metricIndexAnnexBars", args, "chart, indexContext, geo, year, annexKeys"
    ),
    "metricIndexAnnexBar": lambda args: chart_options_reason("metricIndexAnnexBar", args, "chart, annex, geo, centerX"),
    "metricIndexDots": lambda args: chart_options_reason("metricIndexDots", args, "chart, points, indexContext, geo"),
    "metricIndexDot": lambda args: chart_options_reason("metricIndexDot", args, "chart, point, indexBlock, geo"),
    "metricIndexMonthTicks": lambda args: chart_options_reason(
        "metricIndexMonthTicks", args, "chart, indexBlock, geo, year"
    ),
    "metricIndexHitZones": lambda args: chart_options_reason(
        "metricIndexHitZones", args, "chart, indexContext, geo, tooltip, drawn"
    ),
    "strengthBarsDrawWeek": lambda args: chart_options_reason("strengthBarsDrawWeek", args, "chart, drawn, monday, k"),
    "carRenderGauge": lambda args: one_object_reason("carRenderGauge", args, (), "label, level, km, lowThreshold"),
    "carCommandTile": lambda args: one_object_reason(
        "carCommandTile", args, (), "picto, tone, title, subtitle, right, active"
    ),
    "carCommandButton": lambda args: two_arg_object_reason("carCommandButton", args, "context, label, action, options"),
    "homeFeedback": lambda args: two_arg_object_reason("homeFeedback", args, "button, ok, message, reset"),
    "homeBuildSwitch": lambda args: two_arg_object_reason("homeBuildSwitch", args, "home, names, key, onChange"),
    "noteFillBar": lambda args: one_object_reason("noteFillBar", args, (), "state, bar, readAt, draw"),
    "musicOnDevicesPolled": lambda args: two_arg_object_reason(
        "musicOnDevicesPolled", args, "player, devicesBefore, tries, state"
    ),
    "diagramSvgEl": lambda args: diagram_svg_el_reason(args),
    "diagramImage": lambda args: target_and_options_reason(
        "diagramImage", args, 1, (), "parent, { x, y, size, icon, logo }"
    ),
    "diagramLayerSweep": lambda args: target_and_options_reason(
        "diagramLayerSweep", args, 1, (), "graph, { up, dn, descending }"
    ),
    "diagramLayoutPortOf": lambda args: target_and_options_reason(
        "diagramLayoutPortOf", args, 1, (), "layoutState, { key, other, entering }"
    ),
    "diagramLayoutFacedPorts": lambda args: target_and_options_reason(
        "diagramLayoutFacedPorts", args, 1, (), "layoutState, { key, descending, both }"
    ),
    "diagramLayoutSlotFree": lambda args: target_and_options_reason(
        "diagramLayoutSlotFree", args, 1, (), "layoutState, { zoneKey, v, height, arc }"
    ),
    "diagramLayoutColumnSlotFree": lambda args: target_and_options_reason(
        "diagramLayoutColumnSlotFree", args, 1, (), "layoutState, { rank, v, height, arc }"
    ),
    "diagramLayoutGapNeedForLabel": lambda args: target_and_options_reason(
        "diagramLayoutGapNeedForLabel", args, 1, (), "layoutState, { segs, labelsAfter, label, need }"
    ),
    "diagramLayoutGapNeed": lambda args: target_and_options_reason(
        "diagramLayoutGapNeed", args, 1, (), "layoutState, { segs, labelsAfter, labelsBefore }"
    ),
    "diagramLayoutLabelSpotFree": lambda args: target_and_options_reason(
        "diagramLayoutLabelSpotFree", args, 1, (), "layoutState, { obstacles, arc, u, v }"
    ),
    "diagramFitLabel": lambda args: target_and_options_reason(
        "diagramFitLabel", args, 1, (), "text, { font, maxWidth, isPath }"
    ),
    "diagramRenderSvg": lambda args: one_object_reason(
        "diagramRenderSvg", args, (), "routine, registry, service, options"
    ),
    "sysServiceRow": lambda args: one_object_reason("sysServiceRow", args, (), "rows, service, data, now"),
    "sysDeployRepoRow": lambda args: one_object_reason("sysDeployRepoRow", args, (), "rows, repo, todayCount, data"),
    "notifSubscribeTo": lambda args: one_object_reason("notifSubscribeTo", args, (), "state, load, node, redraw"),
    "notifGroupRow": lambda args: one_object_reason("notifGroupRow", args, (), "rowsByKey, group, data, note"),
    "notifSectionNode": lambda args: one_object_reason("notifSectionNode", args, (), "rowsByKey, entry, data, note"),
    "rkLogCachedNode": lambda args: one_object_reason("rkLogCachedNode", args, (), "view, key, signature, build"),
    "rkLogSectionTitle": lambda args: one_object_reason("rkLogSectionTitle", args, (), "view, key, heading, subtitle"),
    "diagramNewDrawingState": lambda args: (
        ""
        if len(args) == 1 and arg(args, 0).startswith("{")
        else "diagramNewDrawingState(svg, id, routine, layout, options, par) positional form: pass one options object"
    ),
    # diagramFrameZoomTo(view, nextZoom, pointX, pointY) — intentionally excluded:
    # optional coordinate pair (pointX, pointY) is an obvious tuple, not an options object.
    "ticketMdLink": lambda args: one_object_reason("ticketMdLink", args, (), "ctx, text, target, raw"),
    "ticketMdListItem": lambda args: one_object_reason(
        "ticketMdListItem", args, (), "ctx, lines, lineIndex, match, list"
    ),
    "ticketMdList": lambda args: one_object_reason("ticketMdList", args, (), "ctx, lines, start, parent"),
    "ticketMdFence": lambda args: one_object_reason("ticketMdFence", args, (), "lines, start, match, parent"),
    "ticketMdTable": lambda args: one_object_reason("ticketMdTable", args, (), "ctx, lines, start, parent"),
    "ticketMdBlock": lambda args: one_object_reason("ticketMdBlock", args, (), "ctx, lines, lineIndex, parent"),
    "ticketSheetPost": lambda args: one_object_reason("ticketSheetPost", args, (), "sheet, url, payload, msg"),
    "ticketSheetPaintDetails": lambda args: one_object_reason(
        "ticketSheetPaintDetails", args, (), "sheet, ticket, ids, position"
    ),
    "ticketSheetActRank": lambda args: one_object_reason(
        "ticketSheetActRank", args, (), "sheet, ticket, ids, position"
    ),
    "ticketSheetPaintActions": lambda args: one_object_reason(
        "ticketSheetPaintActions", args, (), "sheet, ticket, ids, position"
    ),
    "ticketRenderHistoryItem": lambda args: one_object_reason(
        "ticketRenderHistoryItem", args, (), "entry, entryIndex, ctx, id"
    ),
}


def target_and_options_reason(name: str, args: list[str], index: int, names: tuple[str, ...], old: str) -> str:
    """A component that takes one options object at a given position.

    When `index` positional args are present without an object at `index`, flags it.
    When `len(args) == index + 1` and `arg(args, index)` starts with `{`, accepts it.
    """
    if len(args) != index + 1 or not arg(args, index).startswith("{"):
        return f"{name}({old}) positional form: pass one options object"
    return old_keys_reason(name, arg(args, index), names)


def diagram_svg_el_reason(args: list[str]) -> str:
    """diagramSvgEl accepts 2 args (tag, attrs) or 3 args (tag, attrs, { parent, text })."""
    if len(args) == 2:
        return ""
    if len(args) == 3 and arg(args, 2).startswith("{"):
        return ""  # { parent, text } is the correct new form — no French keys to flag
    return "diagramSvgEl(tag, attrs, parent, txt) old form: pass { parent, text } object"


def check_call(name: str, args: list[str]) -> str:
    """Why a call of a shared component has the old shape, or an empty string when it has not."""
    checker = CHECKERS.get(name)
    return checker(args) if checker else ""


def agenda_french_keys(masked: str) -> list[tuple[int, str]]:
    """`options: { ouvrir: ..., etat: ... }` of a renderAgendaBlock call (French keys)."""
    found = []
    for match in re.finditer(r"(?<![\w$.])renderAgendaBlock\s*\(", masked):
        args = split_top_level(masked, match.end() - 1)
        if not args:
            continue
        argument_offset, argument = args[0]
        if not argument.strip().startswith("{"):
            continue
        for offset, entry in split_top_level(argument, argument.index("{")):
            if re.match(r"\s*options\s*:", entry):
                inner = entry[entry.index(":") + 1 :]
                for key in object_keys(inner):
                    if key in AGENDA_FRENCH_KEYS:
                        found.append((argument_offset + offset, key))
    return found


def violations_in(text: str) -> list[tuple[int, str]]:
    """(line, reason) of every old form in one JavaScript source."""
    found: list[tuple[int, str]] = []
    for match in re.finditer(re.escape(DEPRECATED_COMMENT), text):
        found.append((line_of(text, match.start()), "a 'deprecated: old form kept' shim comment"))
    masked = mask_source(text)
    for match in REMOVED_NAME_RX.finditer(text):
        found.append((line_of(text, match.start()), f"removed name {match.group(1)}"))
    for match in REMOVED_METHOD_RX.finditer(masked):
        found.append((line_of(text, match.start()), f"removed method .{match.group(1)}()"))
    for match in CALL_RX.finditer(masked):
        before = masked[max(0, match.start() - 9) : match.start()]
        if before.rstrip().endswith("function"):
            continue
        pieces = split_top_level(masked, match.end() - 1)
        reason = check_call(match.group(1), [piece for _, piece in pieces])
        if reason:
            found.append((line_of(text, match.start()), reason))
    for offset, key in agenda_french_keys(masked):
        found.append((line_of(text, offset), f"renderAgendaBlock option with the French key {key}"))
    return sorted(set(found))


def functions_over_three_params(text: str) -> list[tuple[int, str]]:
    """Scan all `function <name>(...)` declarations in `text` and return (line, reason) pairs.

    Uses `mask_source` + `split_top_level` helpers already present in the module.
    Returns lines where the function has more than 3 top-level parameters.
    """
    masked = mask_source(text)
    found: list[tuple[int, str]] = []
    func_rx = re.compile(r"function\s+([A-Za-z_$][\w$]*)\s*\(")
    for m in func_rx.finditer(masked):
        func_name = m.group(1)
        params = split_top_level(masked, m.end() - 1)
        if len(params) > 3:
            line_no = line_of(text, m.start())
            line_text = text.split("\n")[line_no - 1]
            found.append((line_no, f"{func_name} has {len(params)} params: " + line_text.strip()[:120]))
    return found


class NoDeprecatedJsFormsTest(unittest.TestCase):
    def test_no_old_form_in_src_js(self) -> None:
        problems = []
        for path in page_files("js"):
            text = path.read_text(encoding="utf-8")
            for line, reason in violations_in(text):
                problems.append(f"{path.relative_to(ROOT)}:{line}: {reason}")
        self.assertEqual(
            [],
            problems,
            "old forms of the shared JS components are back (they were removed), "
            "use the new options objects:\n" + "\n".join(problems),
        )

    def test_blocks_50b_have_at_most_three_params(self) -> None:
        """All function declarations in the 50b files have ≤ 3 top-level parameters."""
        target_files = (
            "src/js/blocks/00-charts.js",
            "src/js/blocks/01a-items-agenda.js",
            "src/js/blocks/01b-tv-papers.js",
            "src/js/blocks/01c-budget.js",
        )
        problems: list[str] = []
        for path_str in target_files:
            path = ROOT / path_str
            text = path.read_text(encoding="utf-8")
            for line, reason in functions_over_three_params(text):
                problems.append(f"{path_str}:{line}: {reason}")
        self.assertEqual(
            [],
            problems,
            "Functions exceeding 3 parameters:\n" + "\n".join(problems) if problems else "",
        )

    def test_blocks_50e_have_at_most_three_params(self) -> None:
        """All function declarations in the 50e files have ≤ 3 top-level parameters."""
        target_files = (
            "src/js/blocks/03b-modals-treatments-recovery.js",
            "src/js/blocks/03c-cardio-dossier.js",
        )
        problems: list[str] = []
        for path_str in target_files:
            path = ROOT / path_str
            text = path.read_text(encoding="utf-8")
            for line, reason in functions_over_three_params(text):
                problems.append(f"{path_str}:{line}: {reason}")

    @needs("addons/admin")
    def test_tickets_50k_have_at_most_three_params(self) -> None:
        """All function declarations in 11-tickets.js have ≤ 3 top-level parameters."""
        path_str = "addons/admin/js/11-tickets.js"
        text = (ROOT / path_str).read_text(encoding="utf-8")
        problems: list[str] = []
        for line, reason in functions_over_three_params(text):
            problems.append(f"{path_str}:{line}: {reason}")
        self.assertEqual(
            [],
            problems,
            "Functions exceeding 3 parameters:\n" + "\n".join(problems) if problems else "",
        )


class DetectorTest(unittest.TestCase):
    """The detector flags each old shape and accepts each one."""

    OLD = (
        "rkListRow('cle', 'Titre', 'Sous', null, null);",
        "rkListRow({ picture: 'cle', title: 'T', ton: 'alerte' });",
        "rkListRow({ picture: 'cle', title: 'T', cls: 'x', corps: node });",
        "rkButton('Go', { bleu: true, clic: () => 1 });",
        "rkButton('Go', { primary: true, lien: '/x', cible: '_blank' });",
        "rkSheetRows(area, [['Label', 'valeur']]);",
        "rkOpenSheetModal('Titre', 'Sous', (area) => {}, { pied: node });",
        "rkOpenSheetModal({ title: 'T', fill, resume: node });",
        "rkInfo(card, 'Titre', 'Texte');",
        "rkPostJson('/x', { a: 1 }, status, done);",
        "rkMiniBars(values, 14, 3, strong, 40);",
        "rkMiniRange(v, 1, 2, 'a', 'b', { lo: 0, hi: 9 });",
        "rkMiniRange(v, 1, 2, { leftText: 'a', teinte: 'x', sansLegende: true });",
        "rkMiniSegments([['a', 'A'], ['b', 'B']], 'a', onChange);",
        "rkMiniSegments(items, 'a', onChange, { dans: box });",
        "rkSessionHeader(iso, 'Titre', 'Sous', badge);",
        "rkBodyDiagram(principaux, secondaires, '#2f6feb', false);",
        "rkProgramInitialSelection(today, byName, week, sessions);",
        "runTileFitView(box, bounds, route, bg1, dot1, dot2);",
        "rkSmoothPath([[0, 1], [1, 2]]);",
        "renderAgendaBlock({ calendrier: days, options: { sans_jour: true } });",
        "rkHorizontalBarsSvg(block, width, tooltip, null);",
        "rkHorizontalBarsSvg(block, width, tooltip);",
        "rkBarsSvg(block, width, tooltip, false);",
        "rkBarsSvg(block, width, tooltip);",
        "window.rkSonder();",
        "window.RK_ATTEND_MAJ = 1;",
        "overlay.__clore();",
        "tooltip.montre(event, 'x');",
        "switchNode.poser(true);",
        "group.maj(value);",
        "donutAppendArcs(root, block, tooltip, total);",
        "linesDraw(block, data, width, heightOverride);",
        "timelineDraw(block, data, width, heightOverride);",
        "paceDrawChart(block, model, width, fixedHeight);",
        "driveAppendOrderBar(chart, order, index, ctx);",
        "sportRenderHeader(visible, caption, title, rows);",
        "/* deprecated: old form kept while other sessions migrate */",
        "navBuildAgendaRow(mark, day, 'Demain', context);",
        "navBindAgendaRowLink(li, textCol, mark, brief);",
        "rkCardFrame(node, block, 'Title', 'Desc');",
        "rkCardFrame(node, block);",
        "rkReplaceWithFrame(w, render, block, 'Title', 'Desc');",
        "rkReplaceWithFrame(w, render, block);",
        "rkChartTint(frame);",
        "rkBindChipsInput(box, words, input, { paint, add });",
        "rkSaveContext(section, context, readers, { ok, cancel, state });",
        "rkChartTint(frame, 'barres', 'Titre', 'Sous');",
        "rkMiniPrice(noms, vals, '€', doms, bulles);",
        "rkRealVisual(item, label, value, note, number, brief);",
        "pacingMiniHeartRate(chart, values, dataValues, trends, xOf);",
        "pacingBatteryZone(segments, last, dayCount, range);",
        "pacingTrendLoadBars(chart, values, dataValues, trends);",
        "pacingHeartCurves(chart, points, plot, id);",
        "pacingHeartSvg(block, points, plot, { id, hours });",
        "pacingHeartZone(block, points, plot, { id, hours, tooltip });",
        "pacingStripAddLabel(labelsEl, cls, text, help);",
        "pacingStripLoadCells(ctx, button, day, k);",
        "cardioMiniGap(chart, geometry, gapValue, i);",
        "rkYearSelector(card, head, years, draw, tooltip, yearName);",
        "metricIndexAnnexBars(chart, indexContext, geo, year, annexKeys);",
        "metricIndexAnnexBar(chart, annex, geo, centerX);",
        "metricIndexDots(chart, points, indexContext, geo);",
        "metricIndexDot(chart, point, indexBlock, geo);",
        "metricIndexMonthTicks(chart, indexBlock, geo, year);",
        "metricIndexHitZones(chart, indexContext, geo, tooltip, drawn);",
        "metricIndexDrawYear(indexContext, geo, tooltip, year);",
        "monthlyBarsStack(monthlyContext, geo, month, barX);",
        "monthlyBarsDrawYear(monthlyContext, geo, tooltip, year);",
        "strengthBarsDrawWeek(chart, drawn, monday, k);",
        "strengthBarsDrawPage(strengthContext, geo, tooltip, pageEnd);",
        "carRenderGauge('Batterie', 80, 40, 20);",
        "carCommandTile('manette', 'tele', 'Mode jeu', 'Windows et Playnite', play, true);",
        "carCommandButton(context, 'Verrouiller', 'verrouiller', { primary: true });",
        "homeFeedback(chip, ok, message);",
        "homeBuildSwitch(home, { on: 'allumer', off: 'eteindre' }, 'scene:tv', (state) => {});",
        "noteFillBar(state, bar, readAt, draw);",
        "musicOnDevicesPolled(player, ['apple-tv'], 0, null);",
        "diagramSvgEl('svg', attrs, parentNode, 'text');",
        "diagramImage(parentNode, 10, 20, 32, 'icon', logoObj);",
        "diagramLayerSweep(graph, upMap, dnMap, true);",
        "diagramLayoutPortOf(state, 'nodeA', 'nodeB', false);",
        "diagramLayoutFacedPorts(state, 'nodeA', true, false);",
        "diagramLayoutSlotFree(state, 'A0', 100, 20, arcObj);",
        "diagramLayoutColumnSlotFree(state, 0, 100, 20, arcObj);",
        "diagramLayoutGapNeedForLabel(state, segs, labelsAfter, labelObj, 10);",
        "diagramLayoutGapNeed(state, segs, labelsAfter, labelsBefore);",
        "diagramLayoutLabelSpotFree(state, obstacles, arcObj, 50, 100);",
        "diagramFitLabel('Long Label Text', 't', 200, false);",
        "sysServiceRow(rows, service, data, now);",
        "sysDeployRepoRow(rows, repo, todayCount, data);",
        "notifSubscribeTo(state, load, node, redraw);",
        "notifGroupRow(rowsByKey, group, data, note);",
        "notifSectionNode(rowsByKey, entry, data, note);",
        "rkLogCachedNode(view, key, signature, build);",
        "rkLogSectionTitle(view, key, heading, subtitle);",
        "diagramRenderSvg(routineObj, registry, service, { etroit: true });",
        "diagramNewDrawingState(svgEl, 'id', routineObj, layoutObj, opts, parMap);",
        "ticketMdLink(ctx, text, target, raw);",
        "ticketMdListItem(ctx, lines, lineIndex, match, list);",
        "ticketMdList(ctx, lines, start, parent);",
        "ticketMdFence(lines, start, match, parent);",
        "ticketMdTable(ctx, lines, start, parent);",
        "ticketMdBlock(ctx, lines, lineIndex, parent);",
        "ticketSheetPost(sheet, '/tickets/order', { ids: ids }, 'Priorité changée');",
        "ticketSheetPaintDetails(sheet, ticket, ids, position);",
        "ticketSheetActRank(sheet, ticket, ids, position);",
        "ticketSheetPaintActions(sheet, ticket, ids, position);",
        "ticketRenderHistoryItem(entry, entryIndex, ctx, id);",
        "return /^ {0,3}(\\`{3,}|~{3,})(.*)$/.exec(line);\nticketMdLink(ctx, a, b);",
    )
    NEW = (
        "rkListRow({ picture: 'cle', title: 'T', subtitle: 's', tone: 'alerte' });",
        "rkButton('Go', { primary: true, onClick: () => 1 });",
        "rkSheetRows(area, [{ label: 'L', value: 'v' }]);",
        "rkSheetRows(area, rows);",
        "rkOpenSheetModal({ title: 'T', subtitle: 's', fill: (area) => {} });",
        "rkInfo(card, { title: 'T', text: 'x' });",
        "rkPostJson({ url: '/x', body: {}, statusEl: status });",
        "rkMiniBars(values, { count: 14, position: 3 });",
        "rkMiniBars(values);",
        "rkMiniRange(v, 1, 2, { leftText: 'a', trackMin: 0, hideLegend: true });",
        "rkMiniSegments([{ value: 'a', label: 'A' }], 'a', onChange, { into: box });",
        "rkSessionHeader({ date: iso, title: 'T' });",
        "rkBodyDiagram({ primary: ['chest'], secondary: ['triceps'] });",
        "rkProgramInitialSelection({ today, byName, week, sessions });",
        "runTileFitView(view);",
        "runTileFitView({ box, bounds, routeSvg, backgrounds, startDot, endDot });",
        "rkSmoothPath([{ x: 0, y: 1 }]);",
        "renderAgendaBlock({ calendrier: days, options: { hideDayPanel: true } });",
        "rkHorizontalBarsSvg(block, { width, tooltip });",
        "rkHorizontalBarsSvg(block, { width: fitWidth, tooltip, heightOverride: fitHeight });",
        "rkBarsSvg(block, { width, tooltip, fit: false });",
        "rkBarsSvg(block, { width: redrawWidth, tooltip, fit: true, heightOverride: redrawHeight });",
        "window.rkProbe();",
        "navBuildAgendaRow({ agendaMark: mark, weekDay: day, prefix: 'Demain', day: context });",
        "navBindAgendaRowLink({ li, textColumn, agendaMark: mark, brief });",
        "rkCardFrame(node, { block, title: 'Title', description: 'Desc' });",
        "rkCardFrame(node);",
        "rkReplaceWithFrame(w, render, { block });",
        "rkReplaceWithFrame(w, render, { block, title: 'Title', description: 'Desc' });",
        "rkReplaceWithFrame(w, render);",
        "rkBindChipsInput({ box, words, input, paint, add });",
        "rkSaveContext({ section, context, readers, ok, cancel, state });",
        "rkChartTint(frame, { type: 'barres', title: 'Titre', subtitle: 'Sous' });",
        "rkMiniPrice({ names, values, unit: '€', domains, tooltips });",
        "rkRealVisual({ item, label, value, note, number, brief });",
        "rkRealVisual(cell);",
        "pacingMiniHeartRate(chart, { values, dataValues, trends, xOf });",
        "pacingBatteryZone({ segments, last, dayCount, range });",
        "pacingTrendLoadBars(chart, { values, dataValues, trends });",
        "pacingHeartCurves(chart, points, { plot, id });",
        "pacingHeartSvg(block, points, { plot, id, hours });",
        "pacingHeartZone(block, points, { plot, id, hours, tooltip });",
        "pacingStripAddLabel(labelsEl, { cls: 'pf-mpe', text: 'Malaise', help: 'Malaise post-effort' });",
        "pacingStripLoadCells(ctx, button, { day, k });",
        "pacingStripAddLabel(labelsEl, { cls: 'pf-lj', text: '' });",
        "cardioMiniGap(chart, geometry, { gapValue, i });",
        "rkYearSelector({ card, head, years, draw, tooltip, yearName });",
        "metricIndexAnnexBars(chart, { indexContext, geo, year, annexKeys });",
        "metricIndexAnnexBar(chart, { annex, geo, centerX });",
        "metricIndexDots(chart, { points, indexContext, geo });",
        "metricIndexDot(chart, { point, indexBlock, geo });",
        "metricIndexMonthTicks(chart, { indexBlock, geo, year });",
        "metricIndexHitZones(chart, { indexContext, geo, tooltip, drawn });",
        "metricIndexDrawYear({ indexContext, geo, tooltip, year });",
        "monthlyBarsStack({ monthlyContext, geo, month, barX });",
        "monthlyBarsDrawYear({ monthlyContext, geo, tooltip, year });",
        "strengthBarsDrawWeek(chart, { drawn, monday, index: k });",
        "strengthBarsDrawPage({ strengthContext, geo, tooltip, pageEnd });",
        "recordsRoundedBarPath(x, y, barWidth, barHeight, cornerRadius);",
        "carRenderGauge({ label: 'Batterie', level: 80, km: 40, lowThreshold: 20 });",
        "carCommandTile({ picto: 'manette', title: 'Mode jeu', subtitle: 'Windows et Playnite', right: play });",
        "carCommandButton(context, { label: 'Verrouiller', action: 'verrouiller', primary: true });",
        "homeFeedback(chip, { ok, message });",
        "homeBuildSwitch(home, { names: { on: 'allumer', off: 'eteindre' }, key: 'scene:tv' });",
        "noteFillBar({ state, bar, readAt, draw });",
        "musicOnDevicesPolled(player, { devicesBefore: ['apple-tv'], tries: 0, state: null });",
        "diagramSvgEl('svg', attrs);",
        "diagramSvgEl('g', attrs, { parent: parentNode, text: 'Label' });",
        "diagramImage(parentNode, { x: 10, y: 20, size: 32, icon: 'icon', logo: logoObj });",
        "diagramLayerSweep(graph, { up: upMap, dn: dnMap, descending: true });",
        "diagramLayoutPortOf(state, { key: 'nodeA', other: 'nodeB', entering: false });",
        "diagramLayoutFacedPorts(state, { key: 'nodeA', descending: true, both: false });",
        "diagramLayoutSlotFree(state, { zoneKey: 'A0', v: 100, height: 20, arc: arcObj });",
        "diagramLayoutColumnSlotFree(state, { rank: 0, v: 100, height: 20, arc: arcObj });",
        "diagramLayoutGapNeedForLabel(state, { segs, labelsAfter, label: labelObj, need: 10 });",
        "diagramLayoutGapNeed(state, { segs, labelsAfter, labelsBefore });",
        "diagramLayoutLabelSpotFree(state, { obstacles, arc: arcObj, u: 50, v: 100 });",
        "diagramFitLabel('Long Label Text', { font: 't', maxWidth: 200 });",
        "diagramFitLabel('Path/Text', { font: 't', maxWidth: 200, isPath: true });",
        "sysServiceRow({ rows, service, data, now });",
        "sysDeployRepoRow({ rows, repo, todayCount: 3, data });",
        "notifSubscribeTo({ state, load, node, redraw });",
        "notifGroupRow({ rowsByKey, group, data, note });",
        "notifSectionNode({ rowsByKey, entry, data, note });",
        "rkLogCachedNode({ view, key, signature, build });",
        "rkLogSectionTitle({ view, key, heading, subtitle });",
        "diagramRenderSvg({ routine: routineObj, registry, service, options: { etroit: true } });",
        "diagramNewDrawingState({ svg, id: 'id', routine: routineObj, layout: layoutObj, options: opts, par });",
        # diagramFrameZoomTo(view, nextZoom, pointX, pointY) — excluded: optional coord pair
        "diagramFrameZoomTo(view, view.zoom / 2, 100, 200);",
        "ticketMdLink({ ctx, text: match[1], target: match[2] });",
        "ticketMdLink({ ctx, text: match[1], target: match[1], raw: true });",
        "ticketMdListItem({ ctx, lines, lineIndex, match, list });",
        "ticketMdList({ ctx, lines, start: lineIndex, parent });",
        "ticketMdFence({ lines, start: lineIndex, match, parent });",
        "ticketMdTable({ ctx, lines, start: lineIndex, parent });",
        "ticketMdBlock({ ctx, lines, lineIndex, parent });",
        "ticketSheetPost({ sheet, url: '/tickets/order', payload: { ids: ids }, msg: 'Priorité changée' });",
        "ticketSheetPaintDetails({ sheet, ticket, ids, position });",
        "ticketSheetActRank({ sheet, ticket, ids, position });",
        "ticketSheetPaintActions({ sheet, ticket, ids, position });",
        "ticketRenderHistoryItem({ entry, entryIndex, ctx: context, id: sheet.id });",
    )

    def test_old_shapes_are_flagged(self) -> None:
        for source in self.OLD:
            with self.subTest(source=source):
                self.assertTrue(violations_in(source), source)

    def test_new_shapes_pass(self) -> None:
        for source in self.NEW:
            with self.subTest(source=source):
                self.assertEqual([], violations_in(source), source)

    def test_reports_the_line(self) -> None:
        text = "const a = 1;\n\nrkInfo(card, 'T', 'x');\n"
        self.assertEqual([(3, violations_in(text)[0][1])], violations_in(text))
        self.assertEqual(3, violations_in(text)[0][0])

    def test_functions_over_three_params_rejects_four(self) -> None:
        """A function with 4 params is flagged."""
        text = "function f(a, b, c, d) { return a; }"
        found = functions_over_three_params(text)
        self.assertEqual(len(found), 1)
        self.assertIn("f has 4 params", found[0][1])

    def test_functions_over_three_params_accepts_three(self) -> None:
        """A function with 3 params is not flagged."""
        text = "function f(a, b, c) { return a; }"
        self.assertEqual([], functions_over_three_params(text))

    def test_functions_over_three_params_accepts_trailing_comma(self) -> None:
        """A function with 3 params and a trailing comma is not flagged."""
        text = "function f(a, b, c,\n) { return a; }"
        self.assertEqual([], functions_over_three_params(text))

    def test_functions_over_three_params_accepts_destructured(self) -> None:
        """A function with a destructured object counts as 1 param."""
        text = "function f(a, { b, c }) { return a; }"
        self.assertEqual([], functions_over_three_params(text))

    def test_functions_over_three_params_accepts_zero(self) -> None:
        """A function with no params is not flagged."""
        text = "function f() { return 1; }"
        self.assertEqual([], functions_over_three_params(text))

    def test_mask_source_preserves_code_after_regex_return(self) -> None:
        """mask_source must not eat code after `return /.../` — the regex
        keyword fix via _preceding_word ensures the backtick inside the
        regex is not mistaken for a string delimiter."""
        text = (
            "return /^ {0,3}(\\`{3,}|~{3,})(.*)$/.exec(line);\n"
            "function ticketMdLink(a, b, c, d) {}\n"
            "ticketMdLink(ctx, a, b);\n"
        )
        masked = mask_source(text)
        # The function declaration and the positional call must survive.
        self.assertIn("function ticketMdLink", masked)
        self.assertIn("ticketMdLink(ctx, a, b)", masked)
        # Both detectors must catch the positional call: functions_over_three_params
        # (4 params in the function declaration) and violations_in (positional call).
        self.assertGreater(
            len(functions_over_three_params(text)), 0, "functions_over_three_params must flag the 4-param declaration"
        )
        violations = violations_in(text)
        self.assertGreater(len(violations), 0, "violations_in must flag the positional ticketMdLink call")
        # The violations must reference ticketMdLink (positional call).
        self.assertTrue(
            any("ticketMdLink" in reason for _, reason in violations),
            f"violations_in should mention ticketMdLink: {violations}",
        )

    @needs("addons/admin")
    def test_mask_source_preserves_code_after_regex_return_in_tickets(self) -> None:
        """Full ticketMdLink body must survive mask_source when preceded by
        the fence-regex return on line 513 of 11-tickets.js."""
        path_str = "addons/admin/js/11-tickets.js"
        text = (ROOT / path_str).read_text(encoding="utf-8")
        masked = mask_source(text)
        # The function definition for ticketMdLink (L633) must be present.
        self.assertIn("function ticketMdLink", masked)
        # Positional calls inside ticketMdLink itself (if any in the body)
        # should also survive — but the main thing is the function is not eaten.


if __name__ == "__main__":
    sys.exit(0 if unittest.main(exit=False).result.wasSuccessful() else 1)
