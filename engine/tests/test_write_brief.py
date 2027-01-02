"""Characterize pure address helpers and main orchestration of write_brief.py."""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from core import dates_fr  # noqa: E402
from write_brief_parts import context as context_module  # noqa: E402
from write_brief_parts import (  # noqa: E402
    day_data,
    generated_text,
    mail_pipeline,
    message_pipeline,
    prompts,  # noqa: E402
    sports_pipeline,
)
from write_brief_parts.context import RunContext  # noqa: E402

if TYPE_CHECKING:
    from core.local_ai import CallOptions

PARIS_WINTER = datetime.timezone(datetime.timedelta(hours=1))


def make_context(now: datetime.datetime | None = None, config: dict | None = None) -> RunContext:
    """An isolated context frozen at 2026-11-24 09:00 (Paris winter time) unless told otherwise."""
    moment = now or datetime.datetime(2026, 11, 24, 9, 0, tzinfo=PARIS_WINTER)
    return RunContext(now=moment, config=config if config is not None else {}, cache={}, previous_day={})


class WriteBriefHelpersTests(unittest.TestCase):
    """Pure helpers and the main pass of write_brief."""

    @classmethod
    def setUpClass(cls) -> None:
        from core import paths

        cls._directory = tempfile.TemporaryDirectory()
        temporary_root = Path(cls._directory.name)

        def path_factory(folder: str) -> Callable[..., Path]:
            return lambda name, **_kwargs: temporary_root / folder / name

        original_exists = Path.exists

        def safe_exists(path: Path) -> bool:
            if path == ROOT / "jour.json":
                return False
            return original_exists(path)

        spec = importlib.util.spec_from_file_location("write_brief_under_test", ROOT / "write_brief.py")
        assert spec and spec.loader
        cls.module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.module
        with (
            mock.patch.object(paths, "cache_path", path_factory("cache")),
            mock.patch.object(paths, "config_path", path_factory("config")),
            mock.patch.object(paths, "log_path", path_factory("logs")),
            mock.patch.object(paths, "store_path", path_factory("stores")),
            mock.patch.object(paths, "migrate_legacy_layout"),
            mock.patch.object(Path, "exists", safe_exists),
        ):
            spec.loader.exec_module(cls.module)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._directory.cleanup()

    def test_action_fallback_keeps_its_current_priority_and_text(self) -> None:
        self.assertEqual(
            self.module.fallback_action_summary(
                [{"priorite": "haute", "expediteur": "La Poste", "action": "Retirer le colis"}]
            ),
            {
                "type": "analyse",
                "sur_titre": "Lecture du jour",
                "titre": "1 mail demande un geste, dont 1 urgent",
                "points": [{"ton": "alerte", "titre": "La Poste.", "texte": "Retirer le colis"}],
            },
        )

    def test_football_article_selection_keeps_its_current_output(self) -> None:
        article = {
            "titre": "Le Stade Rennais gagne",
            "resume": "Rennes s'impose.",
            "lien": "https://example.test/rennes",
            "date": "2026-11-24",
            "flux": "L'Équipe",
            "image": "https://example.test/image.jpg",
        }
        club_page = article | {"titre": "Rennes", "lien": "https://example.test/football/rennes_DN-1234.html"}
        with (
            mock.patch.object(RunContext, "read_json", return_value={"flux": {"foot": [club_page, article]}}),
        ):
            self.assertEqual(
                sports_pipeline.select_football_articles(make_context(config={"foot": {"equipes": ["Stade Rennais"]}})),
                [
                    {
                        "titre": "Le Stade Rennais gagne",
                        "resume": "Rennes s'impose.",
                        "source": "L'Équipe",
                        "date": "2026-11-24",
                        "lien": "https://example.test/rennes",
                        "image": "https://example.test/image.jpg",
                    }
                ],
            )

    def test_fallback_summaries_keep_their_current_empty_output(self) -> None:
        self.assertEqual(
            self.module.fallback_action_summary([]),
            {
                "type": "analyse",
                "sur_titre": "Lecture du jour",
                "titre": "Boîte à jour : rien ne demande de geste",
                "points": [
                    {"ton": "bon", "titre": "Rien en attente.", "texte": "Aucun mail ne demande de geste aujourd'hui."}
                ],
            },
        )
        self.assertEqual(
            self.module.fallback_sports_summary({}, []),
            {
                "type": "analyse",
                "sur_titre": "Lecture du jour",
                "titre": "Le sport du jour",
                "points": [
                    {"ton": "info", "titre": "Calme.", "texte": "Pas de match de l'équipe suivie cette semaine."}
                ],
            },
        )
        self.assertEqual(
            self.module.fallback_news_summary({}),
            {
                "type": "analyse",
                "sur_titre": "Lecture du jour",
                "titre": "Ce que disent les titres du jour",
                "points": [{"ton": "info", "titre": "Calme.", "texte": "Peu de titres ce matin."}],
            },
        )

    def test_evening_match_lookup_ignores_other_dates(self) -> None:
        payload = {"date": "2026-11-23", "matchs": [{"titre": "Rennes"}]}
        with mock.patch.object(RunContext, "read_json", return_value=payload):
            self.assertEqual(sports_pipeline.evening_sports_matches(make_context()), [])

    def test_match_analysis_stays_absent_without_a_kickoff(self) -> None:
        with mock.patch.object(RunContext, "read_json", return_value={}):
            self.assertIsNone(sports_pipeline.build_match_analysis(make_context(), {}))

    def test_sports_formatters_keep_their_current_output(self) -> None:
        self.assertIsNone(self.module.format_rank(0))
        self.assertEqual(self.module.format_rank(1), "1er")
        self.assertEqual(self.module.format_rank(2), "2e")
        self.assertEqual(self.module.summarize_form("wDl"), "1 victoire, 1 nul, 1 défaite")
        self.assertIsNone(self.module.summarize_form("W?L"))

    def test_short_alert_fields_are_removed_without_other_changes(self) -> None:
        bank = {"titre": "Solde proche", "alertes": [{"titre": "Découvert", "court": "short", "ton": "alerte"}]}
        self.assertEqual(
            day_data.without_short_alert_fields(bank),
            {"titre": "Solde proche", "alertes": [{"titre": "Découvert", "ton": "alerte"}]},
        )
        self.assertIsNone(day_data.without_short_alert_fields(None))

    def test_news_category_parser_keeps_its_current_output(self) -> None:
        self.assertEqual(
            self.module.news_category_from_url("https://www.lemonde.fr/international/article.html"), "international"
        )
        self.assertEqual(self.module.news_category_from_url("https://www.lemonde.fr/"), "")

    def test_freelance_loader_reuses_only_the_current_day(self) -> None:
        ctx = make_context()
        payload = {"lu_le": "2026-11-24T08:00:00", "freelance": {"summary": "fixture"}}
        with mock.patch.object(RunContext, "read_json", return_value=payload):
            self.assertEqual(day_data.load_freelance_data(ctx), {"summary": "fixture"})
        self.assertEqual(ctx.sources, ["Google Sheets"])
        with mock.patch.object(RunContext, "read_json", return_value={"lu_le": "2026-11-23"}):
            self.assertIsNone(day_data.load_freelance_data(ctx))

    def test_weather_summary_is_empty_without_weather_data(self) -> None:
        with mock.patch.object(RunContext, "read_json", return_value={}):
            self.assertEqual(day_data.build_weather_summary(make_context()), "")

    def test_sender_brand_keeps_its_current_output(self) -> None:
        self.assertEqual(
            self.module.sender_brand({"adresse": "alert@linkedin.com", "de": "LinkedIn"}, {"expediteur": "Alix"}),
            "LinkedIn",
        )
        self.assertEqual(
            self.module.sender_brand({"adresse": "prenom.exemple@gmail.com", "de": "Alix"}, {"expediteur": "Alix"}),
            "Alix",
        )

    def test_previous_mail_handling_keeps_its_current_result(self) -> None:
        ctx = make_context(config={"mails": {}})
        if True:
            handled = {
                "cle": "done",
                "expediteur": "poste",
                "relances": False,
                "premier_mail": "",
                "dernier_mail": "2026-11-24",
            }
            self.assertTrue(mail_pipeline.was_previously_handled(ctx, handled, [{"cle": "done", "date": "2026-11-23"}]))
            unhandled = {
                "cle": "new",
                "expediteur": "poste",
                "relances": False,
                "premier_mail": "",
                "dernier_mail": "2026-11-24",
            }
            self.assertFalse(mail_pipeline.was_previously_handled(ctx, unhandled, []))

    def test_rule_fallback_keeps_its_current_classification(self) -> None:
        message = {"de": "Poste", "objet": "Votre colis", "extrait": "Suivre", "categorie": "colis"}
        self.assertEqual(
            self.module.classify_by_rules(message),
            {
                "geste": True,
                "famille": "colis",
                "priorite": "moyenne",
                "expediteur": "Poste",
                "titre": "Votre colis",
                "action": "Suivre la livraison ou retirer le colis.",
                "detail": "Suivre",
                "provisoire": True,
            },
        )
        self.assertIsNone(self.module.classify_by_rules({"categorie": "newsletter"}))

    def test_email_key_keeps_its_current_hash(self) -> None:
        message = {"adresse": "a@b.com", "quand": "2026-11-24T10:00:00", "objet": "Objet"}
        self.assertEqual(self.module.email_key(message), "228984f3dd7fd576")

    def test_date_helpers_keep_their_current_output(self) -> None:
        ctx = make_context()
        with mock.patch.object(dates_fr, "paris_today", return_value=ctx.today):
            self.assertEqual(generated_text.format_day_label(ctx.today), "Mardi 24\u00a0novembre")
            self.assertEqual(generated_text.format_french_time("17:15"), "17\u00a0h\u00a015")
            self.assertEqual(
                generated_text.format_clear_date(ctx, "2026-11-24T17:15", include_time=True),
                "aujourd'hui, 17\u00a0h\u00a015",
            )
            self.assertEqual(generated_text.relative_date(ctx, ctx.today + datetime.timedelta(days=1)), "demain")

    def test_json_reader_keeps_defaults_and_utf8_output(self) -> None:
        path = Path(self._directory.name) / "sample.json"
        path.write_text('{"city": "Rennes"}', encoding="utf-8")
        missing_path = Path(self._directory.name) / "missing.json"
        ctx = make_context()
        with mock.patch.object(
            context_module,
            "resolve_read_path",
            side_effect=lambda name: path if name == "sample.json" else missing_path,
        ):
            self.assertEqual(ctx.read_json("sample.json"), {"city": "Rennes"})
            self.assertEqual(ctx.read_json("missing.json", {"fallback": True}), {"fallback": True})

    def test_email_domain_keeps_public_suffixes(self) -> None:
        self.assertEqual(self.module.email_domain("Camille@news.example.com"), "example.com")
        self.assertEqual(self.module.email_domain("robot@service.gouv.fr"), "service.gouv.fr")
        self.assertEqual(self.module.email_domain("robot@shop.example.co.uk"), "example.co.uk")
        self.assertEqual(self.module.email_domain("robot@shop.example.com.au"), "example.com.au")

    def test_generated_text_validation_keeps_its_current_output(self) -> None:
        self.assertEqual(
            generated_text.validate_generated_text(make_context(), "Rennes bat Brest.", {"teams": ["Rennes", "Brest"]}),
            [],
        )

    def test_text_helpers_keep_their_current_output(self) -> None:
        module = self.module

        self.assertEqual(module.slugify("À lire : Stade Rennais!"), "a-lire-stade-rennais")
        self.assertEqual(module.split_words("Rennes, reçoit Paris."), ["Rennes,", "reçoit", "Paris."])
        self.assertEqual(module.format_euros(-1250.5, 2), "-1 250,50 €")
        self.assertEqual(module.numbers_in_text("Budget 4 592 € le 3"), {"4592", "3"})
        self.assertEqual(module.remove_accents("Été d'août"), "ete d'aout")
        self.assertEqual(module.missing_proper_names("Lundi, Rennes reçoit Paris.", {"match": "Rennes"}), ["Paris"])
        self.assertEqual(module.normalize_generated_text("  A — B\nC  "), "A, B C")
        self.assertEqual(module.data_fingerprint({"b": 2, "a": 1}), module.data_fingerprint({"a": 1, "b": 2}))

    def test_prompt_constants_stay_byte_identical(self) -> None:
        rules_sha = hashlib.sha256(prompts.READING_RULES.encode()).hexdigest()[:16]
        triage_sha = hashlib.sha256(prompts.TRIAGE_PROMPT.encode()).hexdigest()[:16]
        self.assertEqual(rules_sha, "9dda38ae1afa8d62")
        self.assertEqual(triage_sha, "a619f64bb3275042")

    def test_mails_to_handle_and_the_main_pass_are_characterized(self) -> None:
        module = self.module
        now = datetime.datetime(2026, 11, 24, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
        fixtures = _main_fixtures()

        def fake_read(name: str, default: object = None) -> Any:
            return json.loads(json.dumps(fixtures[name])) if name in fixtures else default

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            daily_file_path = folder / "jour.json"
            cache_file = folder / "redaction-cache.json"
            out = io.StringIO()
            if True:
                with (
                    mock.patch.object(module, "acquire_lock", return_value=object()),
                    mock.patch.object(RunContext, "read_json", side_effect=fake_read),
                    mock.patch.object(module.local_ai, "answer", side_effect=_fake_ai_answer),
                    mock.patch.object(module.local_ai, "STATS", {"appels": 3, "echecs": 0, "secondes": 1.0}),
                    mock.patch.object(module, "store_path", lambda name, ensure=False: daily_file_path),
                    mock.patch.object(module, "cache_path", lambda name, ensure=False: cache_file),
                    mock.patch.object(dates_fr, "paris_today", return_value=now.date()),
                    # no Mac relay in this pass: the messages' items stay empty whatever the machine holds
                    mock.patch.object(message_pipeline, "mac_relay_path", lambda name: folder / name),
                    contextlib.redirect_stdout(out),
                ):
                    code = module.main(main_pass_context(now))
            self.assertEqual(code, 0)
            written = json.loads(daily_file_path.read_text(encoding="utf-8"))
            digest = hashlib.sha256(
                json.dumps([out.getvalue(), written], sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()[:16]
            # the block is titled « Mails et messages »
            self.assertEqual(digest, "c4befc2397333256")


def _main_fixtures_mails_direct_json() -> dict:
    """Fixture entry `mails-direct.json` of `_main_fixtures`."""
    return {
        "releve_a": "2026-11-24T08:30:00",
        "jours": 3,
        "mails": [
            {
                "de": "HelloFresh",
                "adresse": "billing@hellofresh.fr",
                "objet": "Paiement refusé pour votre box",
                "quand": "2026-11-24T08:00:00",
                "extrait": "Le prélèvement de 49 € a échoué.",
                "categorie": "relance",
                "lien": "https://mail.test/1",
            },
            {
                "de": "Chronopost",
                "adresse": "suivi@chronopost.fr",
                "objet": "Votre colis est disponible au point de retrait",
                "quand": "2026-11-24T07:30:00",
                "extrait": "Colis en attente de retrait jusqu'au 30 novembre.",
                "categorie": "colis",
                "lien": "https://mail.test/2",
            },
            {
                "de": "Bankin'",
                "adresse": "alert@bankin.com",
                "objet": "Votre solde",
                "quand": "2026-11-24T07:00:00",
                "extrait": "Solde.",
                "categorie": "banque",
            },
            {
                "de": "Jira",
                "adresse": "jira@ateliernord.fr",
                "objet": "Ticket assigné",
                "quand": "2026-11-24T06:30:00",
                "extrait": "Atelier Nord sprint.",
                "categorie": "autre",
            },
            {
                "de": "Boutique",
                "adresse": "shop@boutique.fr",
                "objet": "Commande expédiée",
                "quand": "2026-11-23T18:00:00",
                "extrait": "Suivi de commande.",
                "categorie": "autre",
            },
        ],
    }


def _main_fixtures_agenda_json() -> dict:
    """Fixture entry `agenda.json` of `_main_fixtures`."""
    return {
        "jours": [
            {
                "date": "2026-11-24",
                "evenements": [
                    {
                        "titre": "Dentiste",
                        "heure": "14:00",
                        "fin": "14:30",
                        "lieu": "Rennes centre",
                        "calendrier": "Perso",
                    }
                ],
            }
        ]
    }


def _main_fixtures_bank_movements_json() -> dict:
    """Fixture entry `banque-mouvements.json` of `_main_fixtures`."""
    return {
        "mouvements": [
            {
                "recu": "2026-11-24T08:00",
                "date": "2026-11-24",
                "compte": "Courant",
                "banque": "Crédit Agricole de Normandie",
                "libelle": "Carrefour",
                "categorie": "Courses",
                "montant": -42.5,
            }
        ],
        "alertes": [],
    }


def _main_fixtures_football_l1_json() -> dict:
    """Fixture entry `foot-l1.json` of `_main_fixtures`."""
    return {
        "suivies": {
            "rennes": {
                "prochain": {
                    "date": "2026-11-25",
                    "heure": "21:00",
                    "domicile": {"court": "Rennes"},
                    "exterieur": {"court": "Lyon"},
                    "chaines": ["Ligue 1+"],
                },
                "dernier": {
                    "date": "2026-11-21",
                    "journee": 12,
                    "domicile": {"court": "Nantes", "score": 0},
                    "exterieur": {"court": "Rennes", "score": 2},
                },
            }
        }
    }


def _main_fixtures_web_data_json() -> dict:
    """Fixture entry `web-data.json` of `_main_fixtures`."""
    return {
        "meteo": {
            "jours": [
                {
                    "date": "2026-11-24",
                    "libelle": "couvert",
                    "tmin": 6,
                    "tmax": 12,
                    "pluie_pct": 10,
                    "heures": [],
                }
            ]
        },
        "flux": {
            "foot": [
                {
                    "titre": "Rennes prépare Lyon",
                    "resume": "Groupe au complet.",
                    "lien": "https://lequipe.test/1",
                    "date": "2026-11-24",
                }
            ],
            "actu_une": [
                {
                    "titre": "Budget voté à l'Assemblée",
                    "resume": "Discussion budgétaire.",
                    "lien": "https://www.lemonde.fr/politique/a1.html",
                    "date": "2026-11-24",
                }
            ],
            "actu_monde": [
                {
                    "titre": "Sommet européen à Bruxelles",
                    "resume": "Accord sur l'énergie.",
                    "lien": "https://www.lemonde.fr/europe/a2.html",
                    "date": "2026-11-24",
                }
            ],
        },
        "cours": [],
    }


def _main_fixtures() -> dict:
    """Data files read by the main pass, by name."""
    return {
        "mails-direct.json": _main_fixtures_mails_direct_json(),
        "agenda.json": _main_fixtures_agenda_json(),
        "banque-mouvements.json": _main_fixtures_bank_movements_json(),
        "freelance.json": {
            "lu_le": "2026-11-24T08:00:00",
            "freelance": {
                "echeances": [{"libelle": "URSSAF (mensuel)", "montant": 600, "date": "2026-11-26"}],
            },
        },
        "foot-l1.json": _main_fixtures_football_l1_json(),
        "web-data.json": _main_fixtures_web_data_json(),
        "paris.json": {"date": "2026-11-24", "matchs": []},
        "paris-lecture.json": {},
        "compos.json": {},
    }


def _fake_ai_answer(
    _prompt: str, payload: dict[str, Any], _schema: dict[str, Any], options: CallOptions
) -> dict[str, Any] | None:
    """Local model stand-in that answers the mail triage only."""
    if options.name != "tri":
        return None
    if "expédiée" in payload["objet"]:
        return {
            "geste": False,
            "famille": "achat",
            "priorite": "basse",
            "expediteur": "Boutique",
            "titre": "Commande expédiée",
            "action": "Suivre l'envoi.",
            "detail": "Commande expédiée le 23 novembre.",
        }
    return {
        "geste": True,
        "famille": "colis" if "colis" in payload["objet"].lower() else "paiement",
        "priorite": "moyenne",
        "expediteur": payload["de"],
        "titre": payload["objet"][:40],
        "action": "Traiter le mail.",
        "detail": payload["extrait"],
    }


def main_pass_context(now: datetime.datetime) -> RunContext:
    """A context for a whole pass: fixed clock and settings, the local model reported ready."""
    ctx = make_context(now, {"mails": {"plafond": 8}, "foot": {"equipes": ["Rennes"]}, "actu": {}})
    ctx.model_available, ctx.model_name = True, "qwen-9b"
    return ctx


if __name__ == "__main__":
    unittest.main()
