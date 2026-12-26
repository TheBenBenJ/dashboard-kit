#!/usr/bin/env python3
"""Generate signed Apple Shortcuts for HomeKit scenes and controllable accessories.

Reads the local macOS HomeKit SQLite store (`~/Library/HomeKit/core.sqlite`) in read-only mode
from a temporary copy, derives HomeKit client UUIDs using the salt in Apple Home's cache
(`kIdentifierSaltKey`), signs `.shortcut` files with `shortcuts sign`, and writes `maison-index.json`
for the Dashboard's Home remote control tab (`GET /maison`).

Usage:
  python3 tools/home_shortcuts.py                  # generate missing signed shortcuts in raccourcis-maison/
  python3 tools/home_shortcuts.py --ouvrir         # also open each generated file in Shortcuts.app
  python3 tools/home_shortcuts.py --tout           # regenerate even shortcuts already present in Shortcuts
  python3 tools/home_shortcuts.py --fichiers       # open existing signed files missing from Shortcuts (no HomeKit read)
  python3 tools/home_shortcuts.py --sans-scenes | --sans-accessoires | --verifier
"""

from __future__ import annotations

import hashlib
import json
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.home_order import HomeOrder  # noqa: E402
from core.paths import cache_path, config_path, store_path  # noqa: E402

OUTPUT_DIR = cache_path("raccourcis-maison", ensure=True)
HOMEKIT_DIR = Path.home() / "Library" / "HomeKit"
HOME_CACHE_DIR = (
    Path.home()
    / "Library/Containers/com.apple.Home/Data/Library/Caches/com.apple.HomeKit"
    / "com.apple.Home/com.apple.HomeKit.configurations"
)
DEFAULT_GLYPH = 59511
DEFAULT_BLUE = 946986751  # 0xRRGGBBAA, the Home app's blue
HAP_SHORT_TYPE_HEX_CHARS = 8  # a HAP type UUID starts with its 32-bit short form
OPACK_SMALL_INT_FIRST = 8  # OPACK stores the integers 0 to 39 in one byte, from 0x08
OPACK_SMALL_INT_LAST = 0x2F
CLIENT_UUID_BYTES = 16
CLIENT_UUID_VERSION = 5
PB_FIELD_NUMBER_SHIFT = 3  # a protobuf key is (field number << 3) | wire type
PB_WIRE_LENGTH_DELIMITED = 2
PB_VARINT_PAYLOAD_BITS = 7
PB_VARINT_PAYLOAD_MASK = 0x7F
PB_VARINT_CONTINUATION_BIT = 0x80
# Fields of HomeKit's serialized action set (HMPB), as the Home app writes them.
ACTION_SET_ACTION_FIELD = 2  # one per action: a characteristic write, then optionally a light profile
ACTION_SET_TYPE_FIELD = 3
ACTION_SET_UUID_FIELD = 4  # the scene's UUID, or a fresh one for an ad-hoc set
ACTION_SET_HOME_FIELD = 5
WRITE_ACTION_VALUE_FIELD = 5  # the archived NSNumber to write
WRITE_ACTION_CHARACTERISTIC_FIELD = 6  # the reference to the characteristic
ACTION_KIND_WRITE = 1
ACTION_KIND_LIGHT_PROFILE = 3
LIGHT_PROFILE_BODY_FIELD = 4
LIGHT_PROFILE_ID_FIELD = 3
ARCHIVER_VERSION = 100000  # NSKeyedArchiver's format version
MINIMUM_CLIENT_VERSION = 900
SOUNDBAR_RESTART_DELAY_SECONDS = 10  # the page waits this long between off and on (clamped 1 to 60 by the JS)
SIGN_ERROR_MAX_CHARS = 120
BYTE_MASK = 255
RED_SHIFT = 24  # a colour is 0xRRGGBBAA
GREEN_SHIFT = 16
BLUE_SHIFT = 8
IMPORT_TIMEOUT_SECONDS = 90

# Glyph codepoints present in WorkflowGlyphs.ttf (VoiceShortcutClient.framework).
GLYPHS = {
    "ampoule": 59433,
    "tele": 59840,
    "enceinte": 59816,
    "manette": 59444,
    "lune": 59786,
    "maison": 59732,
    "main": 59724,
    "sortie": 59461,
    "camera": 59866,
    "eclat": 59756,
    "thermometre": 59846,
    "grille": 59700,
    "prise": 59749,
    "horloge": 59582,
    "eclair": 59749,
}

# Apple Shortcuts RGBA palette integers.
COLORS = {
    "rouge": 4282601983,
    "orange_fonce": 4251333119,
    "orange": 4271458815,
    "jaune": 4274264319,
    "vert": 431817727,
    "sarcelle": 463140863,
    "bleu_clair": 1440408063,
    "bleu": 946986751,
    "marine": 2071128575,
    "violet": 3679049983,
    "pourpre": 3980825855,
}

SCENE_STYLES = {
    "bonne nuit": ("lune", "marine"),
    "couché": ("lune", "violet"),
    "bonjour": ("main", "jaune"),
    "journée": ("eclat", "orange"),
    "sortie de la maison": ("sortie", "sarcelle"),
    "feu de cheminée": ("thermometre", "orange_fonce"),
    "cinéma": ("camera", "bleu"),
    "gaming": ("manette", "bleu_clair"),
    "relaxation": ("eclat", "bleu_clair"),
}

ACTION_SET_TYPE_STYLES = {
    "HMActionSetTypeSleep": ("lune", "marine"),
    "HMActionSetTypeWakeUp": ("main", "jaune"),
    "HMActionSetTypeHomeDeparture": ("sortie", "sarcelle"),
    "HMActionSetTypeHomeArrival": ("maison", "vert"),
}

CATEGORY_GLYPHS = {
    "lampe": "ampoule",
    "prise": "prise",
    "interrupteur": "eclair",
    "télé": "tele",
    "ventilateur": "eclat",
}

INDEX_PATH = store_path("maison-index.json", ensure=True)
DAY_PERIODS = [("journee", "Journée"), ("soiree", "Soirée"), ("nuit", "Nuit")]
SCENE_TOGGLE_RE = re.compile(r"^(allumer|éteindre|eteindre|activer|désactiver|desactiver)\s+(.+)$", re.I)

SCENE_PICTOS = {
    "lune": "lune",
    "main": "sun",
    "eclat": "sun",
    "sortie": "accueil",
    "thermometre": "flamme",
    "camera": "tv",
    "manette": "jeu",
    "grille": "tv",
    "maison": "accueil",
}

CATEGORY_PICTOS = {
    "lampe": "maison",
    "prise": "prise",
    "interrupteur": "prise",
    "télé": "tv",
    "ventilateur": "sun",
    "serrure": "vt-cadenas",
}

# Controllable HAP service short hex types -> writable power/active characteristic short hex.
CONTROLLABLE_HAP = {
    "43": "25",  # lightbulb -> on
    "47": "25",  # outlet -> on
    "49": "25",  # switch -> on
    "D8": "B0",  # television -> active
    "B7": "B0",  # fan v2 -> active
    "40": "25",  # fan -> on
    "45": "1E",  # lock mechanism -> lock target state (1 secured: « on » means locked)
}

HOMEKIT_CATEGORIES = {
    5: "lampe",
    7: "prise",
    8: "interrupteur",
    31: "télé",
    3: "ventilateur",
    29: "ventilateur",
    6: "serrure",
}

SERVICE_CATEGORIES = {
    "43": "lampe",
    "47": "prise",
    "49": "interrupteur",
    "D8": "télé",
    "B7": "ventilateur",
    "40": "ventilateur",
    "45": "serrure",
}
# The verbs of an accessory's two shortcuts, by category: (turn on, turn off).
SHORTCUT_VERBS = {"serrure": ("Verrouiller", "Déverrouiller")}
DEFAULT_SHORTCUT_VERBS = ("Allumer", "Éteindre")


def say(text: str, *, flush: bool = False) -> None:
    """Write one status line to stdout."""
    sys.stdout.write(text + "\n")
    if flush:
        sys.stdout.flush()


class AccessDeniedError(Exception):
    """Raised when macOS Full Disk Access blocks reading ~/Library/HomeKit."""


def short_hap_type(blob: bytes) -> str:
    """Extract the short uppercase HAP hex prefix from a 16-byte service/characteristic UUID."""
    return (blob.hex()[:HAP_SHORT_TYPE_HEX_CHARS].lstrip("0") or "0").upper()


def decode_opack_bool(raw: bytes | None) -> bool | None:
    """Decode single-byte Apple OPACK target value into True (on), False (off), or None."""
    if not raw or len(raw) != 1:
        return None
    if raw[0] in (1, 2):
        return raw[0] == 1
    return raw[0] != OPACK_SMALL_INT_FIRST if OPACK_SMALL_INT_FIRST <= raw[0] <= OPACK_SMALL_INT_LAST else None


def _read_home_metadata(conn: sqlite3.Connection) -> dict[str, Any]:
    """Read the HomeKit home name and UUID from the copied database."""
    home_name, home_id = conn.execute("select ZNAME, ZMODELID from ZMKFHOME").fetchone()
    return {"nom": home_name, "uuid": uuid.UUID(bytes=home_id)}


def _read_scenes(conn: sqlite3.Connection) -> list[tuple[str, str, uuid.UUID]]:
    """Keep only named HomeKit scenes that contain at least one action."""
    return [
        (name, kind, uuid.UUID(bytes=model_id))
        for name, kind, model_id in conn.execute(
            "select s.ZNAME, s.ZTYPE, s.ZMODELID from ZMKFACTIONSET s "
            "where s.ZNAME is not null and exists (select 1 from ZMKFACTION a where a.ZACTIONSET = s.Z_PK) "
            "order by s.Z_PK"
        )
    ]


def _read_rooms(conn: sqlite3.Connection) -> dict[int, str]:
    """Map HomeKit room keys to their display names for accessory records."""
    return {pk: name for pk, name in conn.execute("select Z_PK, ZNAME from ZMKFROOM order by Z_PK")}


def _read_light_profiles(conn: sqlite3.Connection) -> dict[int, uuid.UUID]:
    """Read optional light profiles that must be reset when a light turns off."""
    return {
        acc_pk: uuid.UUID(bytes=prof_bytes)
        for acc_pk, prof_bytes in conn.execute(
            "select distinct ZACCESSORY2, ZLIGHTPROFILEUUID from ZMKFACTION "
            "where ZLIGHTPROFILEUUID is not null and ZACCESSORY2 is not null"
        )
    }


def _read_accessory_services(conn: sqlite3.Connection, accessory_pk: int) -> list[dict[str, Any]]:
    """Read writable accessory services, their target characteristic, and scene values."""
    services = []
    for service_pk, instance_id, service_type, service_name in conn.execute(
        "select Z_PK, ZINSTANCEID, ZSERVICETYPE, ZNAME from ZMKFSERVICE where ZACCESSORY=? order by ZINSTANCEID",
        (accessory_pk,),
    ):
        short_type = short_hap_type(service_type)
        target_type = CONTROLLABLE_HAP.get(short_type)
        if not target_type:
            continue
        characteristic = conn.execute(
            "select ZINSTANCEID, ZFORMAT from ZMKFCHARACTERISTIC where ZSERVICE=? and hex(ZTYPE) like ?",
            (service_pk, f"{target_type.zfill(HAP_SHORT_TYPE_HEX_CHARS).lower()}%"),
        ).fetchone()
        if not characteristic:
            continue
        scene_values = {
            scene_name: state
            for scene_name, state in (
                (scene_name, decode_opack_bool(raw_value))
                for scene_name, raw_value in conn.execute(
                    "select s.ZNAME, a.ZTARGETVALUE from ZMKFACTION a "
                    "join ZMKFACTIONSET s on s.Z_PK = a.ZACTIONSET "
                    "where a.ZSERVICE=? and a.ZCHARACTERISTICID=?",
                    (service_pk, characteristic[0]),
                )
            )
            if scene_name and state is not None
        }
        services.append(
            {
                "iid": instance_id,
                "type": short_type,
                "nom": service_name,
                "car_iid": characteristic[0],
                "format": characteristic[1],
                "scenes": scene_values,
            }
        )
    return services


def _read_accessories(
    conn: sqlite3.Connection, rooms: dict[int, str], light_profiles: dict[int, uuid.UUID]
) -> list[dict[str, Any]]:
    """Assemble HomeKit accessory records with their controllable services, rooms and categories."""
    accessories: list[dict[str, Any]] = []
    for pk, name, model_id, room_pk, category_id in conn.execute(
        "select Z_PK, coalesce(ZCONFIGUREDNAME, ZPROVIDEDNAME), ZMODELID, ZROOM, ZACCESSORYCATEGORY "
        "from ZMKFACCESSORY order by Z_PK"
    ):
        services = _read_accessory_services(conn, pk)
        if services and services[0]["type"] == "D8" and services[0]["nom"]:
            name = services[0]["nom"]
        accessories.append(
            {
                "pk": pk,
                "nom": name,
                "uuid": uuid.UUID(bytes=model_id),
                "piece": rooms.get(room_pk),
                "categorie": SERVICE_CATEGORIES.get(services[0]["type"])
                if services
                else HOMEKIT_CATEGORIES.get(category_id, str(category_id)),
                "profil_lumiere": light_profiles.get(pk),
                "services": services,
            }
        )
    return accessories


def read_homekit_db() -> tuple[dict[str, Any], list[tuple[str, str, uuid.UUID]], list[dict[str, Any]]]:
    """Read home metadata, non-empty scenes, and accessories from a temporary copy of core.sqlite."""
    tmp = Path(tempfile.mkdtemp(prefix="hk-"))
    for path in HOMEKIT_DIR.glob("core.sqlite*"):
        shutil.copy2(path, tmp / path.name)
    if not (tmp / "core.sqlite").exists():
        shutil.rmtree(tmp, ignore_errors=True)
        raise AccessDeniedError(
            f"{HOMEKIT_DIR}/core.sqlite missing or unreadable: grant Full Disk Access to the terminal app, "
            "or re-run with --fichiers to open already-signed shortcut files."
        )

    conn = sqlite3.connect(str(tmp / "core.sqlite"))
    home = _read_home_metadata(conn)
    scenes = _read_scenes(conn)
    rooms = _read_rooms(conn)
    light_profiles = _read_light_profiles(conn)
    accessories = _read_accessories(conn, rooms, light_profiles)
    conn.close()
    shutil.rmtree(tmp, ignore_errors=True)
    home["pieces"] = [r for r in rooms.values() if r]
    return home, scenes, accessories


def read_identifier_salt() -> bytes | None:
    """Read the 20-byte HomeKit client UUID salt (`kIdentifierSaltKey`) from Apple Home's cache."""
    for path in sorted(HOME_CACHE_DIR.glob("homeData.*.config"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(path, "rb") as fh:
                plist = plistlib.load(fh)
        except (OSError, plistlib.InvalidFileException, ValueError, TypeError):
            continue
        objects = plist.get("$objects") or []
        for obj in objects:
            if isinstance(obj, dict) and "NS.keys" in obj:
                for key_uid, val_uid in zip(obj["NS.keys"], obj["NS.objects"]):
                    if objects[key_uid.data] == "kIdentifierSaltKey" and isinstance(objects[val_uid.data], bytes):
                        return objects[val_uid.data]
    return None


def derive_client_uuid(namespace: uuid.UUID, salt: bytes, data: bytes = b"") -> uuid.UUID:
    """Derive a HomeKit client UUID v5 via SHA-1(namespace + data + salt)."""
    return uuid.UUID(
        bytes=hashlib.sha1(namespace.bytes + data + salt).digest()[:CLIENT_UUID_BYTES], version=CLIENT_UUID_VERSION
    )


def pb_varint(value: int) -> bytes:
    """Protobuf varint encoding of a non-negative integer."""
    out = bytearray()
    while True:
        byte, value = value & PB_VARINT_PAYLOAD_MASK, value >> PB_VARINT_PAYLOAD_BITS
        if value:
            out.append(byte | PB_VARINT_CONTINUATION_BIT)
        else:
            out.append(byte)
            return bytes(out)


def pb_int(field_num: int, value: int) -> bytes:
    """Protobuf field holding an integer."""
    return pb_varint(field_num << PB_FIELD_NUMBER_SHIFT) + pb_varint(value)


def pb_bytes(field_num: int, payload: bytes) -> bytes:
    """Protobuf length-delimited field."""
    return (
        pb_varint((field_num << PB_FIELD_NUMBER_SHIFT) | PB_WIRE_LENGTH_DELIMITED) + pb_varint(len(payload)) + payload
    )


def archive_nsnumber(value: int) -> bytes:
    """Encode a target value (0=off, 1=on) as a binary NSKeyedArchiver plist."""
    return plistlib.dumps(
        {
            "$version": ARCHIVER_VERSION,
            "$archiver": "NSKeyedArchiver",
            "$top": {"root": plistlib.UID(1)},
            "$objects": ["$null", value],
        },
        fmt=plistlib.FMT_BINARY,
    )


def build_scene_proto(scene_uuid: uuid.UUID, home_uuid: uuid.UUID) -> bytes:
    """The HomeKit action-set payload that runs a scene."""
    return pb_bytes(ACTION_SET_UUID_FIELD, scene_uuid.bytes) + pb_bytes(ACTION_SET_HOME_FIELD, home_uuid.bytes)


def build_service_references(
    home: dict[str, Any], salt: bytes, accessory: dict[str, Any], service: dict[str, Any]
) -> tuple[bytes, bytes]:
    """Return `(HMPBServiceReference, HMPBCharacteristicReference)` using client UUIDs."""
    home_client = derive_client_uuid(home["uuid"], salt)
    acc_client = derive_client_uuid(accessory["uuid"], salt)
    svc_client = derive_client_uuid(acc_client, salt, str(service["iid"]).encode())
    char_client = derive_client_uuid(svc_client, salt, str(service["car_iid"]).encode())
    ref_service = pb_bytes(1, pb_bytes(1, pb_bytes(1, home_client.bytes)) + pb_bytes(2, acc_client.bytes)) + pb_bytes(
        2, svc_client.bytes
    )
    return ref_service, pb_bytes(1, ref_service) + pb_bytes(2, char_client.bytes)


def build_accessory_proto(
    home: dict[str, Any], salt: bytes, accessory: dict[str, Any], service: dict[str, Any], value: int
) -> bytes:
    """Build an ad-hoc HomeKit action-set protobuf toggling a single accessory on or off."""
    char_ref = pb_bytes(WRITE_ACTION_CHARACTERISTIC_FIELD, build_service_references(home, salt, accessory, service)[1])
    write_action = pb_bytes(
        ACTION_SET_ACTION_FIELD,
        pb_int(1, ACTION_KIND_WRITE)
        + pb_bytes(
            2, pb_bytes(1, uuid.uuid4().bytes) + pb_bytes(WRITE_ACTION_VALUE_FIELD, archive_nsnumber(value)) + char_ref
        ),
    )
    actions = write_action
    if value == 0 and accessory.get("profil_lumiere"):
        actions += pb_bytes(
            ACTION_SET_ACTION_FIELD,
            pb_int(1, ACTION_KIND_LIGHT_PROFILE)
            + pb_bytes(
                LIGHT_PROFILE_BODY_FIELD,
                pb_bytes(1, uuid.uuid4().bytes)
                + pb_int(2, 0)
                + pb_bytes(LIGHT_PROFILE_ID_FIELD, accessory["profil_lumiere"].bytes),
            ),
        )
    return (
        pb_bytes(1, str(uuid.uuid4()).upper().encode())
        + actions
        + pb_bytes(ACTION_SET_TYPE_FIELD, b"HMActionSetTypeShortcutsComponent")
        + pb_bytes(ACTION_SET_UUID_FIELD, uuid.uuid4().bytes)
        + pb_bytes(ACTION_SET_HOME_FIELD, home["uuid"].bytes)
    )


def build_control_action(proto: bytes, home_uuid: uuid.UUID) -> dict[str, Any]:
    """The Shortcuts action that runs a HomeKit payload in `home_uuid`."""
    return {
        "WFWorkflowActionIdentifier": "is.workflow.actions.homeaccessory",
        "WFWorkflowActionParameters": {
            "UUID": str(uuid.uuid4()).upper(),
            "WFHomeTriggerActionSets": {
                "WFHFTriggerActionSetsBuilderParameterStateHome": str(home_uuid).upper(),
                "WFHFTriggerActionSetsBuilderParameterStateActionSets": [
                    {
                        "HMActionSetSerializedDictionaryProtocol": "ProtoBuf",
                        "HMActionSetSerializedDictionaryVersion": "1.0",
                        "HMActionSetSerializedData": proto,
                    }
                ],
            },
        },
    }


def build_state_actions(
    home: dict[str, Any], salt: bytes, accessory: dict[str, Any], service: dict[str, Any]
) -> list[dict[str, Any]]:
    """Build a 2-action Shortcut reading an accessory's power state and returning it as text."""
    ref_service, ref_char = build_service_references(home, salt, accessory, service)
    home_id, read_uuid = str(home["uuid"]).upper(), str(uuid.uuid4()).upper()
    header = {"HMShortcutsSerializedDictionaryVersion": "1.0", "HMShortcutsSerializedDictionaryProtocol": "ProtoBuf"}
    return [
        {
            "WFWorkflowActionIdentifier": "is.workflow.actions.gethomeaccessorystate",
            "WFWorkflowActionParameters": {
                "UUID": read_uuid,
                "WFHMService": {
                    "HomeIdentifier": home_id,
                    "HomeService": {**header, "HMServiceSerializedDataKey": ref_service},
                },
                "WFHMCharacteristic": {
                    "HomeIdentifier": home_id,
                    "HomeCharacteristic": {**header, "HMCharacteristicSerializedDataKey": ref_char},
                },
            },
        },
        {
            "WFWorkflowActionIdentifier": "is.workflow.actions.output",
            "WFWorkflowActionParameters": {
                "UUID": str(uuid.uuid4()).upper(),
                "WFNoOutputSurfaceBehavior": "Do Nothing",
                "WFOutput": {
                    "WFSerializationType": "WFTextTokenString",
                    "Value": {
                        "string": "\ufffc",
                        "attachmentsByRange": {
                            "{0, 1}": {
                                "Type": "ActionOutput",
                                "OutputUUID": read_uuid,
                                "OutputName": "État de l’accessoire",
                            }
                        },
                    },
                },
            },
        },
    ]


def build_shortcut_plist(
    name: str, actions: list[dict[str, Any]], glyph: int, color: int = DEFAULT_BLUE
) -> dict[str, Any]:
    """The property list of a shortcut: its actions, glyph and colour."""
    return {
        "WFWorkflowClientVersion": "2607.0.4",
        "WFWorkflowClientRelease": "7.0",
        "WFWorkflowMinimumClientVersion": MINIMUM_CLIENT_VERSION,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": color, "WFWorkflowIconGlyphNumber": glyph},
        "WFWorkflowImportQuestions": [],
        "WFWorkflowTypes": ["NCWidget", "WatchKit"],
        "WFWorkflowInputContentItemClasses": [
            "WFAppStoreAppContentItem",
            "WFArticleContentItem",
            "WFContactContentItem",
            "WFDateContentItem",
            "WFEmailAddressContentItem",
            "WFGenericFileContentItem",
            "WFImageContentItem",
            "WFiTunesProductContentItem",
            "WFLocationContentItem",
            "WFDCMapsLinkContentItem",
            "WFAvableContentItem",
            "WFPDFContentItem",
            "WFPhoneNumberContentItem",
            "WFRichTextContentItem",
            "WFSafariWebPageContentItem",
            "WFStringContentItem",
            "WFURLContentItem",
        ],
        "WFWorkflowActions": actions,
        "WFWorkflowHasShortcutInputVariables": False,
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowName": name,
    }


def scene_style(name: str, action_type: str) -> tuple[int, int]:
    """Glyph and colour of a scene, from keywords of its name, else from its action-set type."""
    lower = unicodedata.normalize("NFC", name).lower()
    for keyword, (glyph_key, color_key) in SCENE_STYLES.items():
        if keyword in lower:
            return GLYPHS[glyph_key], COLORS[color_key]
    glyph_key, color_key = ACTION_SET_TYPE_STYLES.get(action_type, ("maison", "bleu"))
    return GLYPHS[glyph_key], COLORS[color_key]


def accessory_style(accessory: dict[str, Any], turn_on: bool) -> tuple[int, int]:
    """Glyph and colour of an accessory shortcut (green to turn on, red to turn off)."""
    glyph = GLYPHS[CATEGORY_GLYPHS.get(accessory["categorie"], "maison")]
    if accessory["nom"].lower().startswith("barre de son"):
        glyph = GLYPHS["enceinte"]
    return glyph, COLORS["vert" if turn_on else "rouge"]


def scene_shortcut_name(name: str) -> str:
    """Name of the shortcut that runs a scene."""
    return "Scène " + name


def scene_period(name: str, action_type: str) -> str:
    """Period of the day a scene belongs to: nuit, soiree or journee."""
    lower = unicodedata.normalize("NFC", name).lower()
    if action_type == "HMActionSetTypeSleep" or any(w in lower for w in ("nuit", "couch", "dodo", "sommeil")):
        return "nuit"
    if any(
        w in lower
        for w in ("tv", "télé", "cinéma", "cinema", "film", "gaming", "jeu", "feu", "cheminée", "soir", "relax")
    ):
        return "soiree"
    return "journee"


def accessory_label(accessory: dict[str, Any]) -> str:
    """The name the Home app shows inside its room: the accessory name without the room's."""
    return accessory["nom"].replace(accessory["piece"] or "", "").strip() or accessory["nom"]


def include_in_dashboard(accessory: dict[str, Any], order: HomeOrder | None = None) -> bool:
    """Whether an accessory gets on/off shortcuts shown by the Dashboard.

    The lamps and a few named devices always; then every accessory the Home app's order (`maison.ordre`) names in its
    room, so that adding one to the remote is one line of `routine-config.json`: Apple TV, the Ambilight modes and the
    Garage).
    """
    if accessory["categorie"] == "lampe" or accessory["nom"] in (
        "Barre de son",
        "TV Séjour",
        "TV Chambre",
        "Chromecast Chambre",
    ):
        return True
    return bool(order and order.names(accessory["piece"], accessory_label(accessory), accessory["nom"]))


def read_home_order() -> HomeOrder:
    """The Home app's order written in `routine-config.json` (`maison.ordre`); empty if the file cannot be read."""
    try:
        config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        say(f"routine-config.json unreadable ({type(error).__name__}): only the default accessories are shown")
        return HomeOrder()
    return HomeOrder.from_config((config.get("maison") or {}).get("ordre"))


def accessory_shortcut_name(accessory: dict[str, Any], turn_on: bool) -> str:
    """Name of the shortcut that turns an accessory on or off (locks it or unlocks it, for a lock)."""
    verb_on, verb_off = SHORTCUT_VERBS.get(accessory["categorie"], DEFAULT_SHORTCUT_VERBS)
    return (verb_on if turn_on else verb_off) + " " + accessory["nom"]


def state_shortcut_name(accessory: dict[str, Any]) -> str:
    """Name of the shortcut that reads an accessory's state."""
    return "État " + accessory["nom"]


def _scene_index_entries(
    scenes: list[tuple[str, str, uuid.UUID]], controllable: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Map HomeKit scenes to Dashboard shortcuts and pair matching on/off scenes into one group."""
    entries: dict[str, dict[str, Any]] = {}
    toggle_pairs: dict[str, list[str]] = {}
    for name, _, _ in scenes:
        match = SCENE_TOGGLE_RE.match(unicodedata.normalize("NFC", name))
        if match:
            toggle_pairs.setdefault(match.group(2).strip().lower(), []).append(match.group(1).lower())

    for name, action_type, _ in scenes:
        glyph, _ = scene_style(name, action_type)
        glyph_name = next((k for k, v in GLYPHS.items() if v == glyph), "maison")
        entry: dict[str, Any] = {
            "genre": "scene",
            "libelle": name,
            "theme": scene_period(name, action_type),
            "type": action_type.replace("HMActionSetType", ""),
            "picto": "rk-coeur" if "relax" in name.lower() else SCENE_PICTOS.get(glyph_name, "accueil"),
        }
        match = SCENE_TOGGLE_RE.match(unicodedata.normalize("NFC", name))
        if match and len(toggle_pairs.get(match.group(2).strip().lower(), [])) >= 2:
            rest = match.group(2).strip()
            entry.update(
                {
                    "groupe": rest[:1].upper() + rest[1:],
                    "etat": "on" if match.group(1).lower() in ("allumer", "activer") else "off",
                }
            )
            tracks = {
                acc["nom"]: ("on" if acc["services"][0]["scenes"][name] else "off")
                for acc in controllable
                if name in acc["services"][0].get("scenes", {})
            }
            if tracks:
                entry["suit"] = tracks
        entries[scene_shortcut_name(name)] = entry
    return entries


def _accessory_index_entries(controllable: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Create on/off and state-reader entries for each accessory the Dashboard can control."""
    entries: dict[str, dict[str, Any]] = {}
    for acc in controllable:
        is_soundbar = acc["nom"].lower().startswith("barre de son")
        picto = "enceinte" if is_soundbar else CATEGORY_PICTOS.get(acc["categorie"], "maison")
        label = accessory_label(acc)
        for turn_on in (True, False):
            sc_name = accessory_shortcut_name(acc, turn_on)
            entries[sc_name] = {
                "genre": "accessoire",
                "libelle": label,
                "accessoire": acc["nom"],
                "piece": acc["piece"] or "Sans pièce",
                "categorie": acc["categorie"],
                "etat": "on" if turn_on else "off",
                "picto": picto,
            }
            if is_soundbar:
                entries[sc_name]["redemarrage"] = SOUNDBAR_RESTART_DELAY_SECONDS
        entries[state_shortcut_name(acc)] = {
            "genre": "etat",
            "libelle": acc["nom"],
            "accessoire": acc["nom"],
            "piece": acc["piece"] or "Sans pièce",
            "categorie": acc["categorie"],
            "picto": picto,
        }
    return entries


def write_home_index(
    home: dict[str, Any],
    scenes: list[tuple[str, str, uuid.UUID]],
    controllable: list[dict[str, Any]],
    rooms: list[str],
) -> int:
    """Write `maison-index.json` consumed by `GET /maison`."""
    entries = _scene_index_entries(scenes, controllable)
    entries.update(_accessory_index_entries(controllable))

    INDEX_PATH.write_text(
        json.dumps(
            {
                "releve_a": time.strftime("%Y-%m-%dT%H:%M"),
                "maison": home["nom"],
                "pieces": rooms,
                "themes": DAY_PERIODS,
                "raccourcis": entries,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    return len(entries)


def installed_shortcuts() -> set[str]:
    """Names of the shortcuts installed on this Mac, NFC-normalised."""
    return {
        unicodedata.normalize("NFC", line)
        for line in subprocess.run(["shortcuts", "list"], capture_output=True, text=True).stdout.splitlines()
    }


def open_in_shortcuts(files: list[Path], timeout_s: int = IMPORT_TIMEOUT_SECONDS) -> None:
    """Open signed `.shortcut` files one by one, waiting until each appears in `shortcuts list`."""
    added = 0
    for idx, path in enumerate(files, 1):
        name = unicodedata.normalize("NFC", path.stem)
        say(f"  [{idx}/{len(files)}] {name}: opened, waiting for import confirmation...", flush=True)
        subprocess.run(["open", str(path)])
        started = time.time()
        while time.time() - started < timeout_s:
            time.sleep(2)
            if name in installed_shortcuts():
                added += 1
                say("        imported.", flush=True)
                break
        else:
            say(f"        not imported after {timeout_s}s, moving to next file.", flush=True)
    say(f"{len(files)} file(s) opened, {added} imported into Shortcuts.")


def open_existing_files() -> int:
    """Open the signed shortcut files that are not installed yet; returns the exit code."""
    existing = installed_shortcuts()
    files = sorted(OUTPUT_DIR.glob("*.shortcut"))
    missing = [f for f in files if unicodedata.normalize("NFC", f.stem) not in existing]
    say(f"{len(files)} file(s) in {OUTPUT_DIR}, {len(files) - len(missing)} already in Shortcuts")
    if missing:
        open_in_shortcuts(missing)
    else:
        say("nothing to open: all shortcuts are already installed.")
    return 0


def _desired_shortcuts(
    home: dict[str, Any],
    salt: bytes | None,
    scenes: list[tuple[str, str, uuid.UUID]],
    controllable: list[dict[str, Any]],
    args: list[str],
) -> list[tuple[str, list[dict[str, Any]], int, int, str]]:
    """Build the signed shortcut payloads selected by the command-line options."""
    desired: list[tuple[str, list[dict[str, Any]], int, int, str]] = []
    if "--sans-scenes" not in args:
        for name, action_type, scene_uuid in scenes:
            glyph, color = scene_style(name, action_type)
            desired.append(
                (
                    scene_shortcut_name(name),
                    [build_control_action(build_scene_proto(scene_uuid, home["uuid"]), home["uuid"])],
                    glyph,
                    color,
                    f"scene {action_type.replace('HMActionSetType', '')}",
                )
            )
    if salt and "--sans-accessoires" not in args:
        for acc in controllable:
            svc = acc["services"][0]
            for turn_on in (True, False):
                glyph, color = accessory_style(acc, turn_on)
                desired.append(
                    (
                        accessory_shortcut_name(acc, turn_on),
                        [
                            build_control_action(
                                build_accessory_proto(home, salt, acc, svc, 1 if turn_on else 0), home["uuid"]
                            )
                        ],
                        glyph,
                        color,
                        f"{acc['categorie']} · {acc['piece']}",
                    )
                )
            desired.append(
                (
                    state_shortcut_name(acc),
                    build_state_actions(home, salt, acc, svc),
                    accessory_style(acc, True)[0],
                    COLORS["bleu"],
                    f"state reader · {acc['categorie']} · {acc['piece']}",
                )
            )
    return desired


def _remove_stale_shortcuts(
    desired: list[tuple[str, list[dict[str, Any]], int, int, str]], salt: bytes | None, args: list[str]
) -> None:
    """Remove outdated scene shortcuts when the complete scene set is available."""
    desired_names = {unicodedata.normalize("NFC", item[0]) for item in desired}
    if "--sans-scenes" not in args and (salt or "--sans-accessoires" in args):
        for old in OUTPUT_DIR.glob("*.shortcut"):
            if unicodedata.normalize("NFC", old.stem) not in desired_names:
                old.unlink()
                say(f"  - {old.stem}: removed stale file")


def _print_client_identifiers(home: dict[str, Any], salt: bytes, controllable: list[dict[str, Any]]) -> None:
    """Print HomeKit client UUIDs for the selected accessories and services."""
    say(f"  client home: {str(derive_client_uuid(home['uuid'], salt)).upper()}")
    for acc in controllable:
        acc_client = derive_client_uuid(acc["uuid"], salt)
        for svc in acc["services"]:
            svc_client = derive_client_uuid(acc_client, salt, str(svc["iid"]).encode())
            char_client = derive_client_uuid(svc_client, salt, str(svc["car_iid"]).encode())
            say(
                f"  {acc['nom']} ({acc['categorie']}, {acc['piece']}) acc={str(acc_client).upper()} "
                f"svc {svc['iid']}={str(svc_client).upper()} char {svc['car_iid']}={str(char_client).upper()}"
                + (f" light_profile={acc['profil_lumiere']}" if acc.get("profil_lumiere") else "")
            )


def _sign_shortcuts(
    desired: list[tuple[str, list[dict[str, Any]], int, int, str]], existing: set[str], args: list[str]
) -> list[Path]:
    """Build and sign each shortcut not already installed (all of them with --tout); returns the signed files."""
    generated: list[Path] = []
    for name, actions, glyph, color, kind in desired:
        raw_path, signed_path = OUTPUT_DIR / f"{name}.brut.shortcut", OUTPUT_DIR / f"{name}.shortcut"
        if unicodedata.normalize("NFC", name) in existing and "--tout" not in args:
            say(f"  - {name} ({kind}): already in Shortcuts")
            continue
        raw_path.write_bytes(plistlib.dumps(build_shortcut_plist(name, actions, glyph, color), fmt=plistlib.FMT_BINARY))
        proc = subprocess.run(
            ["shortcuts", "sign", "--mode", "anyone", "--input", str(raw_path), "--output", str(signed_path)],
            capture_output=True,
            text=True,
        )
        raw_path.unlink(missing_ok=True)
        ok = proc.returncode == 0 and signed_path.exists()
        rgb_hex = "#" + "".join(f"{color >> shift & BYTE_MASK:02X}" for shift in (RED_SHIFT, GREEN_SHIFT, BLUE_SHIFT))
        say(
            f"  - {name} ({kind}, glyph {glyph}, color {rgb_hex}): "
            + ("signed" if ok else "sign failed: " + proc.stderr.strip()[:SIGN_ERROR_MAX_CHARS])
        )
        if ok:
            generated.append(signed_path)
    return generated


def main() -> int:
    """Generate the HomeKit shortcuts of the Dashboard; returns the exit code."""
    args = sys.argv[1:]
    if "--fichiers" in args:
        return open_existing_files()
    try:
        home, scenes, accessories = read_homekit_db()
    except AccessDeniedError as exc:
        say(f"HomeKit unreadable: {exc}")
        if "--ouvrir" in args and any(OUTPUT_DIR.glob("*.shortcut")):
            say("Fallback: opening existing signed files missing from Shortcuts.")
            return open_existing_files()
        return 1

    salt = read_identifier_salt()
    order = read_home_order()
    controllable = [acc for acc in accessories if acc["services"] and include_in_dashboard(acc, order)]
    say(
        f"home '{home['nom']}' ({home['uuid']}): {len(scenes)} scenes, {len(controllable)} controllable accessory(ies) "
        f"out of {len(accessories)}" + ("" if salt else "; identifier salt missing in Apple Home cache: scenes only")
    )
    index_count = write_home_index(home, scenes, controllable if salt else [], home["pieces"])
    say(f"  dashboard index: {index_count} shortcuts in {INDEX_PATH.name}")

    if "--verifier" in args:
        if salt:
            _print_client_identifiers(home, salt, controllable)
        return 0

    desired = _desired_shortcuts(home, salt, scenes, controllable, args)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _remove_stale_shortcuts(desired, salt, args)

    generated = _sign_shortcuts(desired, installed_shortcuts(), args)

    if "--ouvrir" in args:
        open_in_shortcuts(generated)
    else:
        say(f"{len(generated)} file(s) signed in {OUTPUT_DIR}; re-run with --ouvrir to import into Shortcuts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
