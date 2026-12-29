"""Update JSON data."""

# ruff: noqa: N815, ANN401

import json
import re
from io import StringIO
from typing import Any, cast

import requests
from character_roles import ROLE_DEFS
from cw_text import process_currency_wars_data
from endgame_versions import update_endgame_versions
from pydantic import BaseModel

DIMBREATH_REPO = (
    "https://raw.githubusercontent.com/DimbreathBot/TurnBasedGameData/refs/heads/main"
)


def load_from_url(url: str) -> Any:
    """Load data from URL."""
    download = requests.get(url, timeout=10).content.decode("utf-8")
    return json.load(StringIO(download))


def get_role_character_id(
    role_id: str,
    character_ids: dict[str, int],
) -> int | None:
    """Map a Currency Wars role ID to its canonical character ID."""
    for prefix in sorted(character_ids, key=len, reverse=True):
        if role_id.startswith(prefix):
            return character_ids[prefix]
    return None


def to_snake_case(key: str) -> str:
    """Convert a PascalCase key to snake_case."""
    key = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", key)
    key = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key)
    return key.lower()


def resolve_hash_text(value: Any, text_map: dict[str, str]) -> Any:
    """Resolve a TextMap hash object to its English text."""
    if isinstance(value, dict) and "Hash" in value:
        hash_value = cast("str", value["Hash"])
        return text_map.get(str(hash_value))
    return cast("Any", value)


relic_sets: dict[str, dict[str, str]] = load_from_url(
    "https://github.com/Mar-7th/StarRailRes/raw/master/index_new/en/relic_sets.json",
)

with open("../data/relic_affixes.json") as file:
    relic_affixes: dict[str, list[str]] = json.load(file)

relics_affixes: dict[str, list[str]] = {}
for relic in relic_sets.values():
    if relic["id"][0] == "1":
        affix = relic["desc"][0]

        if len(affix) > 0 and affix[-1] == ".":
            affix = affix[:-1]

        if "Increases " in affix:
            affix = affix.replace("Increases ", "")
            affix = affix.replace("by ", "+")
        if "Reduces " in affix:
            affix = affix.replace("Reduces ", "")
            affix = affix.replace("by ", "-")

        replacements = {
            "increases by ": "+",
            "DMG ": "",
            "Max HP": "HP",
            "CRIT Rate": "CR",
            "CRIT": "CDMG",
            "Physical": "Phys",
            "Break Effect": "BE",
            "Imaginary": "Imag.",
            "Quantum": "Quan.",
            "Lightning": "Light.",
            "Outgoing Healing": "Heal",
        }
        for old, new in replacements.items():
            affix = affix.replace(old, new)

        if affix not in relics_affixes:
            relics_affixes[affix] = []
        relics_affixes[affix].append(relic["name"])

for relic in list(relics_affixes.keys()):
    if len(relics_affixes[relic]) > 1 and relic not in relic_affixes:
        if len(relic) > 12:
            print("Set name too long: " + relic)
        else:
            add_arti = input("Add " + relic + "? (y/n): ")
            if add_arti == "y":
                relic_affixes[relic] = relics_affixes[relic]
    else:
        del relics_affixes[relic]

with open("../data/relic_sets.json", "w") as out_file:
    out_file.write(json.dumps(relic_sets, indent=2))

with open("../data/relic_affixes.json", "w") as out_file:
    out_file.write(json.dumps(relic_affixes, indent=2))

download = load_from_url(
    "https://github.com/Mar-7th/StarRailRes/raw/master/index_new/en/relics.json",
)
with open("../data/relics.json", "w") as out_file:
    out_file.write(json.dumps(download, indent=2))

download = load_from_url(
    "https://github.com/Mar-7th/StarRailRes/raw/master/index_new/en/light_cones.json",
)
lc_data = {item["name"]: item for item in download.values()}

alt_lc_names = {
    "Shadowed by Night": "Shadowed By Night",
    "Sailing Towards a Second Life": "Sailing Towards A Second Life",
}
for alt_lc, alt_name in alt_lc_names.items():
    lc_data[alt_lc]["alt_name"] = alt_name

with open("../data/light_cones.json", "w") as out_file:
    out_file.write(json.dumps(lc_data, indent=2))


# Characters update


class RawCharInfo(BaseModel):
    """Character info from characters.json."""

    en: str
    rank: str
    baseType: str
    damageType: str
    release: int | None = None


PATH_MAP: dict[str, str] = {
    "Warlock": "Nihility",
    "Elation": "Elation",
    "Rogue": "Hunt",
    "Mage": "Erudition",
    "Warrior": "Destruction",
    "Shaman": "Harmony",
    "Knight": "Preservation",
    "Priest": "Abundance",
    "Memory": "Remembrance",
}

MULTI_ELEM_CHARS: dict[str, str] = {
    "{NICKNAME}": " Trailblazer",
    "March 7th": " March 7th",
}

NPC_NAME_OVERRIDES: dict[str, str] = {
    "1": "Peppy (On/Off-Field Strength)",
    "2": "Peppy (Diamond)",
    "3": "Peppy (2 Emblems)",
    "4": "Peppy (3 Emblems)",
    "5": "Peppy (Gold Coins)",
    "6": "Peppy (Advanced Equipment)",
    "7": "Peppy (3 Temp. Emblems)",
    "8": "Peppy (Asta's Hellhound)",
    "202": "Mr. Yang (Mech Support)",
    "203": "Mr. Yang (Mech Backup)",
    "204": "Mr. Yang (Big Robot)",
}

ROLE_NAME_OVERRIDES: dict[str, str] = {
    "151112": "Aeon ★ Aha (4-cost)",
    "151122": "Aeon ★ Aha (5-cost)",
    "151132": "Aeon ★ Aha (7-cost)",
    "604202": "King Pom-Pom",
}

ROLE_RARITY_OVERRIDES: dict[str, int] = {
    "151132": 7,
}

ROLES = [role_def.display_name for role_def in ROLE_DEFS.values()]

with open("../data/characters.json") as char_file:
    chars_data: dict[str, dict[str, str | int | list[str] | None]] = json.load(
        char_file,
    )

manifest: dict[str, Any] = load_from_url("https://static.nanoka.cc/manifest.json")
live_version: str = manifest["hsr"]["live"]

download = load_from_url(f"https://static.nanoka.cc/hsr/{live_version}/character.json")
raw_chars = {char_id: RawCharInfo(**item) for char_id, item in download.items()}

for char_id, char in raw_chars.items():
    char_name = char.en.replace("<unbreak>", "").replace("</unbreak>", "")
    multi_elem_char = False

    if char.damageType == "Thunder":
        char.damageType = "Lightning"

    if char_name in MULTI_ELEM_CHARS:
        multi_elem_char = True
        char_name = char.damageType.capitalize() + MULTI_ELEM_CHARS[char_name]

    if char_name not in chars_data:
        add_char = input("Add " + char_name + "? (y/n): ")
        if add_char == "y":
            char_add: dict[str, str | int | list[str] | None] = {
                "id": char_id,
                "rarity": int("".join(filter(str.isdigit, char.rank))),
                "path": PATH_MAP[char.baseType],
                "element": char.damageType,
                "availability": "4*",
                "slug": char_name.lower().replace(" ", "-"),
                "release": char.release,
            }

            if not char.release:
                print(f"⚠️  Missing release date for {char_name}")

            if char_add["rarity"] == 5:
                if "Trailblazer" in char_name:
                    char_add["rarity"] = 4
                    char_add["availability"] = "4*"
                else:
                    char_add["availability"] = "Limited 5*"

            char_roles: list[str] = []
            while True:
                role_char = int(input(f"Role? (0-{len(ROLES) - 1}): {ROLES}: "))
                if 0 <= role_char < len(ROLES):
                    char_roles.append(ROLES[role_char].lower())

                another_role = input("Another role? (y/n): ")
                if another_role != "y":
                    break

            char_add["role"] = char_roles
            chars_data[char_name] = char_add

    if multi_elem_char and char_name in chars_data:
        trailblazer_id_list: list[str] = []
        store_trailblazer_id_list = chars_data[char_name]["trailblazer_ids"]
        if isinstance(store_trailblazer_id_list, list):
            trailblazer_id_list += store_trailblazer_id_list
        if char_id not in trailblazer_id_list:
            trailblazer_id_list.append(char_id)
        chars_data[char_name]["trailblazer_ids"] = trailblazer_id_list

currency_roles = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/role.json",
)
currency_items = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/item.json",
)
currency_buffs = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/buff.json",
)
currency_augments = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/augment.json",
)
currency_spotlights = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/spotlight.json",
)
currency_traits = load_from_url(
    f"https://static.nanoka.cc/hsr/{live_version}/en/currency/trait.json",
)

character_ids: dict[str, int] = {}
for char_info in chars_data.values():
    canonical_id = int(str(char_info["id"]))
    character_ids[str(canonical_id)] = canonical_id
    trailblazer_ids = char_info.get("trailblazer_ids")
    if isinstance(trailblazer_ids, list):
        for trailblazer_id in trailblazer_ids:
            character_ids[str(trailblazer_id)] = canonical_id

currency_roles = {
    role_key: {
        "id": role["id"],
        "character_id": get_role_character_id(role_key, character_ids),
        **{key: value for key, value in role.items() if key != "id"},
    }
    for role_key, role in currency_roles.items()
}

for role_key, role_name in ROLE_NAME_OVERRIDES.items():
    if role_key in currency_roles:
        currency_roles[role_key]["name"] = role_name

for role_key, rarity in ROLE_RARITY_OVERRIDES.items():
    if role_key in currency_roles:
        currency_roles[role_key]["rarity"] = rarity

raw_npcs = load_from_url(
    f"{DIMBREATH_REPO}/ExcelOutput/GridFightNpcConfig.json",
)
with open("../data/TextMapEN.json", encoding="utf-8") as text_file:
    text_map: dict[str, str] = json.load(text_file)

currency_npcs: dict[str, dict[str, Any]] = {
    str(npc["ID"]): {
        ("icon_path" if key == "Icon" else to_snake_case(key)): (
            resolve_hash_text(value, text_map)
        )
        for key, value in npc.items()
    }
    for npc in raw_npcs
}

for npc_id, npc_name in NPC_NAME_OVERRIDES.items():
    if npc_id in currency_npcs:
        currency_npcs[npc_id]["npc_name"] = npc_name

process_currency_wars_data(
    items=currency_items,
    roles=currency_roles,
    buffs=currency_buffs,
    augments=currency_augments,
    spotlights=currency_spotlights,
    traits=currency_traits,
    npcs=currency_npcs,
)

astropolis_data = load_from_url(
    f"{DIMBREATH_REPO}/ExcelOutput/GridFightTraitAstropolis.json",
)
astropolis_layers = {
    str(entry["ThreeStarNum"]): {
        "id": None,
        "desc": None,
        "param_list": list[float](),
        "buff_name": "Astropolis Merchant Guild",
        "buff_desc": None,
        "buff_simple_desc": None,
        "buff_param_list": list[float](),
        "quality": entry.get("TraitQuality", "None"),
        "trait_member_property_list": list[object](),
    }
    for entry in astropolis_data
}
for trait in currency_traits.values():
    if (
        isinstance(trait, dict)
        and "name" in trait
        and trait["name"] == "Astropolis Merchant Guild"
    ):
        trait["layer"] = astropolis_layers

for filename, data in (
    ("item", currency_items),
    ("buff", currency_buffs),
    ("augment", currency_augments),
    ("spotlight", currency_spotlights),
    ("trait", currency_traits),
    ("role", currency_roles),
    ("npc", currency_npcs),
):
    with open(
        f"../data/currency_wars/{filename}.json",
        "w",
        encoding="utf-8",
    ) as out_file:
        out_file.write(json.dumps(data, indent=2))

with open("../data/characters.json", "w") as out_file:
    out_file.write(json.dumps(chars_data, indent=2))


save_entries: dict[str, dict[str, dict[str, str]]] = update_endgame_versions(
    live_version,
)

with open("../data/versions/endgame_versions.json", "w") as out_file:
    out_file.write(json.dumps(save_entries, indent=2))
