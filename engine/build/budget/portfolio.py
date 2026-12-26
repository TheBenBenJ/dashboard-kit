"""Portfolio valuation helpers for the Finances / Markets tab (the holdings typed in the settings and their P&L)."""

from __future__ import annotations

import re
from typing import Any

from build.formatters import PERCENT, euros, percent
from core.models import (
    AnalysisPoint,
    BarsBlock,
    ChartSegment,
    DonutBlock,
    TableBlock,
    TableColumn,
    TwoColumnBlock,
)
from core.owner import owner

ISO_DATE_LEN = 10
MAX_TOP_LINES_SHOWN = 3
MARKET_CLASS_COLORS = {"ETF": "cat-4", "Crypto": "serie-1", "Actions": "cat-3"}
PORTFOLIO_CURRENCY = "EUR"
CONFIG_OVERLAY_FIELDS = ("mensualite", "valeur", "plus_value", "plus_value_pct", "classe", "logo")


def quote_unit(quote: dict[str, Any]) -> str | None:
    """Return the display unit for a market benchmark (`pts` for indices, `AAA/BBB` for FX pairs)."""
    if quote.get("classe") == "Indice":
        return "pts"
    pair = re.fullmatch(r"([A-Z]{3})([A-Z]{3})=X", quote.get("symbole") or "")
    return f"{pair[1]}/{pair[2]}" if pair else quote.get("devise")


def euros_exact(amount: float, *, signed: bool = False) -> str:
    """Format a euro amount with two decimals and French grouping ('12 345,60 €', '+123,40 €')."""
    fmt = f"{amount:+,.2f} €" if signed else f"{amount:,.2f} €"
    return fmt.replace(",", " ").replace(".", ",").replace("-", "\u2212")


def french_date(iso_stamp: str) -> str:
    """Format an ISO day or minute as DD/MM/YYYY; anything else comes back unchanged."""
    raw = iso_stamp[:ISO_DATE_LEN]
    if len(raw) == ISO_DATE_LEN and raw[4] == "-" and raw[7] == "-":
        return f"{raw[8:10]}/{raw[5:7]}/{raw[0:4]}"
    return iso_stamp


def portfolio_date_label(finances_cfg: dict[str, Any]) -> str:
    """Format `finances.portefeuille_date` (ISO) as DD/MM/YYYY, or empty string when absent."""
    return french_date(str(finances_cfg.get("portefeuille_date") or ""))


def _close_on(quote: dict[str, Any], day: str) -> float | None:
    """Last daily close at or before an ISO day (markets close on weekends), None when the history starts later."""
    closes = (quote.get("historique") or {}).get("annee") or quote.get("serie") or []
    return next((price for stamp, price in reversed(closes) if stamp[:ISO_DATE_LEN] <= day), None)


def _price_ratio(quote: dict[str, Any], day: str) -> float | None:
    """Last price over the price of an ISO day, None when that day's price is unknown."""
    reference = _close_on(quote, day)
    return quote["dernier"] / reference if reference else None


def _euro_ratio(quote: dict[str, Any], by_symbol: dict[str, dict[str, Any]], day: str) -> float | None:
    """`_price_ratio` in euros: a line quoted in another currency also follows its exchange rate."""
    ratio = _price_ratio(quote, day)
    currency = quote.get("devise") or PORTFOLIO_CURRENCY
    if ratio is None or currency == PORTFOLIO_CURRENCY:
        return ratio
    exchange = by_symbol.get(f"{PORTFOLIO_CURRENCY}{currency}=X")
    exchange_ratio = _price_ratio(exchange, day) if exchange else None
    return ratio / exchange_ratio if exchange_ratio else None


def revalue_portfolio(quotes: list[dict[str, Any]], finances_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Value every held line at its last price instead of the amount read on the broker's statement.

    Why: the statement is typed from screenshots and stayed frozen until the next one. The quantity held is the
    statement's value over that day's price, so the value follows the price ratio; the cost does not move. The ratio
    is read in the split-adjusted history, which a stored quantity would not survive. A line whose price on the
    statement day is unknown keeps its statement value.
    """
    day = str(finances_cfg.get("portefeuille_date") or "")
    held = {line["symbole"]: line for line in finances_cfg["lignes"] if line.get("valeur")}
    by_symbol = {quote["symbole"]: quote for quote in quotes if "symbole" in quote}
    revalued: list[dict[str, Any]] = []
    for quote in quotes:
        line = held.get(quote.get("symbole", ""))
        ratio = _euro_ratio(quote, by_symbol, day) if line and day else None
        if line is None or ratio is None:
            revalued.append(quote)
            continue
        value = line["valeur"] * ratio
        cost = line["valeur"] - line.get("plus_value", 0.0)
        merged = {**quote, "valeur": round(value, 2), "plus_value": round(value - cost, 2)}
        merged["plus_value_pct"] = round((value / cost - 1) * PERCENT, 2) if cost > 0 else 0.0
        merged["valorise_le"] = quote.get("horodatage") or day
        revalued.append(merged)
    return revalued


def portfolio_worth(quotes: list[dict[str, Any]], finances_cfg: dict[str, Any]) -> float | None:
    """Worth of every held line at its last price, None when the configuration holds no line.

    A line whose quote is missing from the last collection counts for its statement value: a source that fails for
    one symbol must not make the net worth drop by the whole line.
    """
    held = {line["symbole"]: line["valeur"] for line in finances_cfg.get("lignes", []) if line.get("valeur")}
    if not held:
        return None
    revalued = {quote.get("symbole"): quote.get("valeur") for quote in revalue_portfolio(quotes, finances_cfg)}
    return sum(revalued.get(symbol) or value for symbol, value in held.items())


def valuation_date_label(valued_lines: list[dict[str, Any]], statement_label: str) -> str:
    """Day of the latest price used, or the statement's when no line could be revalued."""
    stamps = [line["valorise_le"] for line in valued_lines if line.get("valorise_le")]
    return french_date(max(stamps)) if stamps else statement_label


def portfolio_totals(valued_lines: list[dict[str, Any]]) -> tuple[float, float, float]:
    """Return `(total_value, total_pnl, total_pnl_pct)` across valued portfolio lines."""
    total_val = sum(float(line["valeur"]) for line in valued_lines)
    total_pnl = sum(float(line.get("plus_value", 0.0)) for line in valued_lines)
    cost = total_val - total_pnl
    total_pct = (total_pnl / cost * PERCENT) if cost > 0 else 0.0
    return total_val, total_pnl, total_pct


def enrich_market_quotes(quotes: list[dict[str, Any]], config_lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Overlay configured portfolio valuation fields onto cached market quotes by symbol."""
    by_symbol = {line["symbole"]: line for line in config_lines if "symbole" in line}
    enriched: list[dict[str, Any]] = []
    for quote in quotes:
        cfg_line = by_symbol.get(quote.get("symbole", ""))
        if not cfg_line:
            enriched.append(quote)
            continue
        merged = dict(quote)
        for key in CONFIG_OVERLAY_FIELDS:
            if key in cfg_line and key not in merged:
                merged[key] = cfg_line[key]
        enriched.append(merged)
    return enriched


def portfolio_point(valued_lines: list[dict[str, Any]], statement_label: str) -> AnalysisPoint:
    """Reading point summarizing the portfolio at the last known prices, and its unrealized P&L."""
    date_label = valuation_date_label(valued_lines, statement_label)
    total_val, total_pnl, total_pct = portfolio_totals(valued_lines)
    by_class: dict[str, tuple[float, float]] = {}
    for line in valued_lines:
        prev_val, prev_pnl = by_class.get(line["classe"], (0.0, 0.0))
        by_class[line["classe"]] = (prev_val + float(line["valeur"]), prev_pnl + float(line.get("plus_value", 0.0)))
    parts = [
        f"{cls} {euros_exact(val)} ({percent(pnl / (val - pnl) * PERCENT, 2) if val > pnl else '0 %'})"
        for cls, (val, pnl) in sorted(by_class.items(), key=lambda item: -item[1][0])
    ]
    suffix = f" Quantités du relevé{owner().banks.held_at} du {statement_label}." if statement_label else ""
    return AnalysisPoint(
        tone="bon" if total_pnl >= 0 else "mauvais",
        title=f"Portefeuille{owner().banks.held_at}.",
        brand=owner().banks.investments or None,
        value=euros_exact(total_val),
        subtitle=f"{euros_exact(total_pnl, signed=True)} ({percent(total_pct, 2)})"
        + (f" au {date_label}" if date_label else ""),
        text=", ".join(parts) + "." + suffix,
    )


def portfolio_charts_block(valued_lines: list[dict[str, Any]]) -> TwoColumnBlock:
    """Real portfolio allocation donut next to per-line unrealized performance bars."""
    bank = owner().banks.investments
    total_val, _, total_pct = portfolio_totals(valued_lines)
    by_class: dict[str, float] = {}
    for line in valued_lines:
        by_class[line["classe"]] = round(by_class.get(line["classe"], 0.0) + float(line["valeur"]), 2)
    ordered_classes = sorted(by_class.items(), key=lambda item: -item[1])
    top_lines = sorted(valued_lines, key=lambda line: -float(line["valeur"]))[:MAX_TOP_LINES_SHOWN]
    by_pnl = sorted(valued_lines, key=lambda line: -float(line.get("plus_value_pct", 0.0)))
    return TwoColumnBlock(
        [
            DonutBlock(
                title="Répartition du portefeuille",
                subtitle="Valorisation réelle par classe d'actifs" + (f" ({bank})" if bank else ""),
                unit="€",
                center=euros(total_val),
                center_sub=percent(total_pct, 2),
                segments=[
                    ChartSegment(cls, val, MARKET_CLASS_COLORS.get(cls, "serie-1")) for cls, val in ordered_classes
                ],
                note="Principales lignes : "
                + ", ".join(f"{line['nom']} {euros_exact(line['valeur'])}" for line in top_lines)
                + "…",
            ),
            BarsBlock(
                title="Plus ou moins-values par ligne",
                subtitle=f"Performance latente{f' sur {bank}' if bank else ''}, en %",
                orientation="horizontale",
                signed=True,
                unit="%",
                categories=[line["nom"] for line in by_pnl],
                values=[round(float(line.get("plus_value_pct", 0.0)), 2) for line in by_pnl],
            ),
        ]
    )


def market_lines_table(lines: list[dict[str, Any]]) -> TableBlock:
    """Detail table of every portfolio / savings-plan line with valuation, price, and variations."""
    has_values = any(line.get("valeur") for line in lines)
    ordered = sorted(lines, key=lambda line: -float(line.get("valeur", 0.0))) if has_values else lines
    columns: list[TableColumn | dict[str, Any]] = [TableColumn("Ligne"), TableColumn("Classe")]
    if has_values:
        columns += [TableColumn("Valeur", numeric=True), TableColumn("Latente", numeric=True)]
    columns += [
        TableColumn("Plan / mois", numeric=True),
        TableColumn("Cours", numeric=True),
        TableColumn("Jour", numeric=True),
        TableColumn("1 mois", numeric=True),
        TableColumn("3 mois", numeric=True),
    ]
    rows = []
    for line in ordered:
        row = [line["nom"], line["classe"]]
        if has_values:
            val_cell = euros_exact(line["valeur"]) if line.get("valeur") else "\u2014"
            pnl_cell = euros_exact(line["plus_value"], signed=True) if "plus_value" in line else "\u2014"
            row += [val_cell, pnl_cell]
        row += [
            euros(line["mensualite"]) if line.get("mensualite") else "\u2014",
            f"{line['dernier']:,.2f} {line['devise']}".replace(",", " ").replace(".", ","),
            percent(line["var_jour_pct"], 2),
            percent(line["var_1m_pct"]),
            percent(line["var_3m_pct"]),
        ]
        rows.append(row)
    return TableBlock(
        title="Détail des lignes",
        colors={line["classe"]: MARKET_CLASS_COLORS.get(line["classe"], "serie-1") for line in ordered},
        columns=columns,
        rows=rows,
    )
