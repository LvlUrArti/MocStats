"""Compile Currency Wars statistics."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from json import dumps, load
from os import makedirs
from time import time
from typing import TYPE_CHECKING, cast

from char_usage import robust_round_mean
from comp_rates_config import CHARS_INFO, CW_RESULT_PATH, duo_dict_len
from csv_to_pickle import load_cw_pickle_data
from utils.demographics import count_source_uids, load_source_uids

if TYPE_CHECKING:
    from collections.abc import Sequence

    from cw_data import CWRoleUse, CWRun
    from utils.demographics import SourceUids

MIN_SAMPLE = 10
TOP_N = 10
TOP_BONDS_N = 20
# (trait ID, layer) pairs that should never appear in bond results.
HIDDEN_BOND_LAYERS = {(300302, 1)}
DATA_DIR = "../data/currency_wars"
PICKLE_PATH = "../data/pickle/data_cw.pkl"

DefinitionMap = dict[str, dict[str, object]]
CharacterMap = dict[int, tuple[str, str | None]]


@dataclass
class EquipmentStats:
    """Aggregated equipment statistics for a character."""

    presence: Counter[int] = field(default_factory=Counter[int])
    copies: Counter[int] = field(default_factory=Counter[int])
    hps: dict[int, list[float]] = field(default_factory=dict[int, list[float]])


def load_definition_file(filename: str) -> DefinitionMap:
    """Load a Currency Wars definition file."""
    with open(f"{DATA_DIR}/{filename}", encoding="utf-8") as definition_file:
        return cast("DefinitionMap", load(definition_file))


def get_name(definitions: DefinitionMap, raw_id: int) -> str | None:
    """Get an entity's display name from a definition file."""
    definition = definitions.get(str(raw_id))
    if definition is None:
        return None
    name = definition.get("name")
    return name if isinstance(name, str) else None


def get_npc_name(definitions: DefinitionMap, raw_id: int) -> str | None:
    """Get an NPC's display name from the NPC definition file."""
    definition = definitions.get(str(raw_id))
    if definition is None:
        return None
    name = definition.get("npc_name")
    return name if isinstance(name, str) else None


def build_character_map() -> CharacterMap:
    """Build character IDs mapped to names and slugs from CHARS_INFO."""
    return {
        int(character.id): (name, character.slug)
        for name, character in CHARS_INFO.items()
    }


def get_character_info(
    roles: DefinitionMap,
    characters: CharacterMap,
    role_id: int,
) -> tuple[str | None, str | None]:
    """Return a role's canonical character name and slug."""
    role = roles.get(str(role_id))
    if role is None:
        return None, None
    raw_character_id = role.get("character_id")
    if not isinstance(raw_character_id, (int, str)) or isinstance(
        raw_character_id,
        bool,
    ):
        return None, None
    return characters.get(int(raw_character_id), (None, None))


def get_trait_layers(traits: DefinitionMap) -> dict[int, list[int]]:
    """Get the sorted layer thresholds for every trait."""
    trait_layers: dict[int, list[int]] = {}
    for trait_key, trait_info in traits.items():
        raw_layers = trait_info.get("layer")
        if isinstance(raw_layers, dict):
            layers = cast("dict[str, object]", raw_layers)
            trait_layers[int(trait_key)] = sorted(int(layer) for layer in layers)
    return trait_layers


def assigned_trait_layer(layers: Sequence[int], count: int) -> int | None:
    """Return the highest qualifying trait layer for a trait count."""
    return max((layer for layer in layers if layer <= count), default=None)


def appearance_rate(uses: int, total_runs: int) -> float:
    """Return a rounded appearance rate percentage."""
    if total_runs <= 0:
        return 0.0
    return round(uses * 100 / total_runs, 2)


def average(values: list[float]) -> float:
    """Return a robust average, defaulting to zero with too few samples."""
    if len(values) < MIN_SAMPLE:
        return 0.0
    return round(robust_round_mean(values, can_trim=True), 2)


def average_copies(total_copies: int, denominator: int) -> float:
    """Return the average copies per appearance."""
    if denominator <= 0:
        return 0.0
    return round(total_copies / denominator, 2)


def group_role_uses(run: CWRun) -> dict[int, list[CWRoleUse]]:
    """Group a run's role entries by role ID."""
    grouped: dict[int, list[CWRoleUse]] = defaultdict(list)
    for role_use in (*run.front_roles, *run.back_roles):
        grouped[role_use.role_id].append(role_use)
    return grouped


def make_usage_list(
    counts: Counter[int] | dict[int, int],
    hp_lists: dict[int, list[float]],
    definitions: DefinitionMap,
    *,
    denominator: int,
    limit: int = TOP_N,
) -> list[dict[str, object]]:
    """Build a sorted usage list with app rates and average remaining HP."""
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return [
        {
            "id": str(entry_id),
            "name": get_name(definitions, entry_id),
            "app_rate": appearance_rate(count, denominator),
            "avg_remain_hp": average(hp_lists.get(entry_id, [])),
        }
        for entry_id, count in ordered
    ]


def make_character_usage_list(
    counts: Counter[int] | dict[int, int],
    hp_lists: dict[int, list[float]],
    roles: DefinitionMap,
    characters: CharacterMap,
    *,
    denominator: int,
) -> list[dict[str, object]]:
    """Build a sorted character usage list with names and slugs."""
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[
        :duo_dict_len
    ]
    usage_list: list[dict[str, object]] = []
    for entry_id, count in ordered:
        name, slug = get_character_info(roles, characters, entry_id)
        usage_list.append(
            {
                "id": str(entry_id),
                "name": name,
                "slug": slug,
                "app_rate": appearance_rate(count, denominator),
                "avg_remain_hp": average(hp_lists.get(entry_id, [])),
            },
        )
    return usage_list


def add_equipment_usage(
    role_id: int,
    role_uses: list[CWRoleUse],
    remain_hp: float,
    equipment: dict[int, EquipmentStats],
) -> None:
    """Accumulate equipment presence, copy counts, and remaining HP values."""
    stats = equipment[role_id]
    seen_equips: set[int] = set()
    for role_use in role_uses:
        for equip_id in role_use.equip_ids:
            stats.copies[equip_id] += 1
            if equip_id not in seen_equips:
                stats.presence[equip_id] += 1
                stats.hps.setdefault(equip_id, []).append(remain_hp)
                seen_equips.add(equip_id)


def make_equipment_list(
    stats: EquipmentStats,
    definitions: DefinitionMap,
    *,
    denominator: int,
) -> list[dict[str, object]]:
    """Build a sorted equipment list with app rates and average copies."""
    ordered = sorted(
        stats.presence.items(),
        key=lambda item: (
            -item[1],
            -stats.copies.get(item[0], 0),
            item[0],
        ),
    )[:TOP_N]
    return [
        {
            "id": str(entry_id),
            "name": get_name(definitions, entry_id),
            "app_rate": appearance_rate(count, denominator),
            "avg_copies": average_copies(
                stats.copies.get(entry_id, 0),
                count,
            ),
            "avg_remain_hp": average(stats.hps.get(entry_id, [])),
        }
        for entry_id, count in ordered
    ]


def build_character_results(
    runs: list[CWRun],
    roles: DefinitionMap,
    characters: CharacterMap,
    items: DefinitionMap,
    spotlights: DefinitionMap,
) -> tuple[dict[str, dict[str, object]], Counter[int]]:
    """Build per-character results."""
    total_runs = len(runs)
    presence: Counter[int] = Counter()
    front_presence: Counter[int] = Counter()
    back_presence: Counter[int] = Counter()
    owned_presence: Counter[int] = Counter()
    upgrade_presence: Counter[int] = Counter()
    remain_hps: dict[int, list[float]] = defaultdict(list)
    owned_remain_hps: dict[int, list[float]] = defaultdict(list)
    trial_remain_hps: dict[int, list[float]] = defaultdict(list)
    damages: dict[int, list[float]] = defaultdict(list)
    stars: dict[int, list[float]] = defaultdict(list)
    equipment: dict[int, EquipmentStats] = defaultdict(EquipmentStats)
    spot_counts: dict[int, Counter[int]] = defaultdict(Counter)
    spot_hps: dict[int, dict[int, list[float]]] = {}

    for run in runs:
        remain_hp = float(run.remain_hp)
        grouped_roles = group_role_uses(run)
        front_ids = {role_use.role_id for role_use in run.front_roles}
        back_ids = {role_use.role_id for role_use in run.back_roles}

        for role_id, role_uses in grouped_roles.items():
            presence[role_id] += 1
            if role_id in front_ids:
                front_presence[role_id] += 1
            if role_id in back_ids:
                back_presence[role_id] += 1
            is_owned = any(not role_use.is_trial for role_use in role_uses)
            if is_owned:
                owned_presence[role_id] += 1
                owned_remain_hps[role_id].append(remain_hp)
            else:
                trial_remain_hps[role_id].append(remain_hp)
            if any(role_use.is_upgrade for role_use in role_uses):
                upgrade_presence[role_id] += 1
            remain_hps[role_id].append(remain_hp)
            damages[role_id].append(float(run.damage.role.get(role_id, 0.0)))
            stars[role_id].append(float(role_uses[0].star))
            add_equipment_usage(
                role_id,
                role_uses,
                remain_hp,
                equipment,
            )

        seen_spots: set[tuple[int, int]] = set()
        for spot_light in run.spot_lights:
            role_id = spot_light.role_id
            spot_counts[role_id][spot_light.spot_light_id] += 1
            spot_pair = (role_id, spot_light.spot_light_id)
            if spot_pair not in seen_spots:
                spot_hps.setdefault(role_id, {}).setdefault(
                    spot_light.spot_light_id,
                    [],
                ).append(remain_hp)
                seen_spots.add(spot_pair)

    characters_out: dict[str, dict[str, object]] = {}
    ordered_roles = sorted(
        presence,
        key=lambda role_id: (-presence[role_id], role_id),
    )
    for role_id in ordered_roles:
        name, slug = get_character_info(roles, characters, role_id)
        characters_out[str(role_id)] = {
            "name": name,
            "slug": slug,
            "app_rate": appearance_rate(presence[role_id], total_runs),
            "front_app_rate": appearance_rate(
                front_presence[role_id],
                total_runs,
            ),
            "back_app_rate": appearance_rate(
                back_presence[role_id],
                total_runs,
            ),
            "ownership_rate": appearance_rate(
                owned_presence[role_id],
                presence[role_id],
            ),
            "upgrade_rate": appearance_rate(
                upgrade_presence[role_id],
                presence[role_id],
            ),
            "avg_remain_hp": average(remain_hps[role_id]),
            "avg_remain_hp_owned": average(owned_remain_hps[role_id]),
            "avg_remain_hp_trial": average(trial_remain_hps[role_id]),
            "avg_damage": average(damages[role_id]),
            "avg_star": average(stars[role_id]),
            "equipments": make_equipment_list(
                equipment[role_id],
                items,
                denominator=presence[role_id],
            ),
            "plot_armors": make_usage_list(
                spot_counts[role_id],
                spot_hps.get(role_id, {}),
                spotlights,
                denominator=presence[role_id],
            ),
        }
    return characters_out, presence


def build_npc_results(
    runs: list[CWRun],
    npcs: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build per-NPC results."""
    total_runs = len(runs)
    presence: Counter[int] = Counter()
    remain_hps: dict[int, list[float]] = defaultdict(list)
    damages: dict[int, list[float]] = defaultdict(list)

    for run in runs:
        remain_hp = float(run.remain_hp)
        for role_id in group_role_uses(run):
            if str(role_id) not in npcs:
                continue
            presence[role_id] += 1
            remain_hps[role_id].append(remain_hp)
            damages[role_id].append(float(run.damage.role.get(role_id, 0.0)))

    npcs_out: dict[str, dict[str, object]] = {}
    ordered_npcs = sorted(
        presence,
        key=lambda role_id: (-presence[role_id], role_id),
    )
    for role_id in ordered_npcs:
        npcs_out[str(role_id)] = {
            "name": get_npc_name(npcs, role_id),
            "app_rate": appearance_rate(presence[role_id], total_runs),
            "avg_remain_hp": average(remain_hps[role_id]),
            "avg_damage": average(damages[role_id]),
        }
    return npcs_out


def build_spotlight_results(
    runs: list[CWRun],
    roles: DefinitionMap,
    characters: CharacterMap,
    spotlights: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build per-spotlight aggregate results."""
    total_runs = len(runs)
    counts: Counter[int] = Counter()
    hps: dict[int, list[float]] = defaultdict(list)
    carrier_counts: dict[int, Counter[int]] = defaultdict(Counter)
    carrier_hps: dict[int, dict[int, list[float]]] = defaultdict(dict)

    for run in runs:
        remain_hp = float(run.remain_hp)
        seen_spotlights: set[int] = set()
        seen_carriers: set[tuple[int, int]] = set()
        for spot_light in run.spot_lights:
            spotlight_id = spot_light.spot_light_id
            role_id = spot_light.role_id
            if spotlight_id not in seen_spotlights:
                counts[spotlight_id] += 1
                hps[spotlight_id].append(remain_hp)
                seen_spotlights.add(spotlight_id)
            carrier = (spotlight_id, role_id)
            if carrier not in seen_carriers:
                carrier_counts[spotlight_id][role_id] += 1
                carrier_hps[spotlight_id].setdefault(
                    role_id,
                    [],
                ).append(remain_hp)
                seen_carriers.add(carrier)

    spotlights_out: dict[str, dict[str, object]] = {}
    ordered_spotlights = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0]),
    )
    for spotlight_id, count in ordered_spotlights:
        spotlights_out[str(spotlight_id)] = {
            "name": get_name(spotlights, spotlight_id),
            "app_rate": appearance_rate(count, total_runs),
            "avg_remain_hp": average(hps[spotlight_id]),
            "top_carriers": make_character_usage_list(
                carrier_counts[spotlight_id],
                carrier_hps[spotlight_id],
                roles,
                characters,
                denominator=count,
            ),
        }
    return spotlights_out


def build_duo_results(
    runs: list[CWRun],
    roles: DefinitionMap,
    characters: CharacterMap,
    role_presence: Counter[int],
    npcs: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build ordered per-character duo results."""
    total_runs = len(runs)
    duo_counts: Counter[tuple[int, int]] = Counter()
    duo_hps: dict[tuple[int, int], list[float]] = defaultdict(list)

    for run in runs:
        role_ids = [
            role_id for role_id in group_role_uses(run) if str(role_id) not in npcs
        ]
        remain_hp = float(run.remain_hp)
        for first in role_ids:
            for second in role_ids:
                if first == second:
                    continue
                duo_counts[(first, second)] += 1
                duo_hps[(first, second)].append(remain_hp)

    duos_by_first: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for (first, second), count in duo_counts.items():
        duos_by_first[first].append((second, count))

    duos_out: dict[str, dict[str, object]] = {}
    ordered_first = sorted(
        duos_by_first,
        key=lambda role_id: (-role_presence.get(role_id, 0), role_id),
    )
    for first in ordered_first:
        partners = sorted(
            duos_by_first[first],
            key=lambda item: (-item[1], item[0]),
        )[:duo_dict_len]
        first_uses = role_presence.get(first, 0)
        first_name, first_slug = get_character_info(roles, characters, first)
        partner_entries: list[dict[str, object]] = []
        for partner_id, count in partners:
            partner_name, partner_slug = get_character_info(
                roles,
                characters,
                partner_id,
            )
            partner_entries.append(
                {
                    "id": str(partner_id),
                    "name": partner_name,
                    "slug": partner_slug,
                    "app_rate": (
                        appearance_rate(count, first_uses)
                        if first_uses >= MIN_SAMPLE
                        else 0.0
                    ),
                    "uses": count,
                    "avg_remain_hp": average(duo_hps[(first, partner_id)]),
                },
            )
        duos_out[str(first)] = {
            "name": first_name,
            "slug": first_slug,
            "app_rate": appearance_rate(first_uses, total_runs),
            "partners": partner_entries,
        }
    return duos_out


def make_paired_bond_list(
    counts: Counter[tuple[int, int]] | dict[tuple[int, int], int],
    hp_lists: dict[tuple[int, int], list[float]],
    traits: DefinitionMap,
    *,
    denominator: int,
) -> list[dict[str, object]]:
    """Build a sorted list of paired bonds with app rates and remaining HP."""
    ordered = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    )[:TOP_BONDS_N]
    return [
        {
            "id": str(trait_id),
            "name": get_name(traits, trait_id),
            "layer": layer,
            "app_rate": appearance_rate(count, denominator),
            "avg_remain_hp": average(hp_lists.get((trait_id, layer), [])),
        }
        for (trait_id, layer), count in ordered
    ]


def get_assigned_bond_layers(
    run: CWRun,
    trait_layers: dict[int, list[int]],
    observed_traits: set[int],
) -> dict[int, int]:
    """Return the assigned bond layers for a run."""
    if run.traits is None:
        return {}
    assigned: dict[int, int] = {}
    for trait_id, count in run.traits:
        layers = trait_layers.get(trait_id)
        if layers is None:
            continue
        observed_traits.add(trait_id)
        layer = assigned_trait_layer(layers, count)
        if layer is not None:
            assigned[trait_id] = layer
    return assigned


@dataclass
class BondStats:
    """Accumulated statistics for every bond layer."""

    observed_traits: set[int] = field(default_factory=set[int])
    layer_counts: Counter[tuple[int, int]] = field(
        default_factory=Counter[tuple[int, int]],
    )
    layer_hps: dict[tuple[int, int], list[float]] = field(
        default_factory=lambda: defaultdict(list),
    )
    layer_damages: dict[tuple[int, int], list[float]] = field(
        default_factory=lambda: defaultdict(list),
    )
    layer_total_coins: dict[tuple[int, int], list[float]] = field(
        default_factory=lambda: defaultdict(list),
    )
    layer_lineup_coins: dict[tuple[int, int], list[float]] = field(
        default_factory=lambda: defaultdict(list),
    )
    layer_char_counts: dict[tuple[int, int], Counter[int]] = field(
        default_factory=lambda: defaultdict(Counter),
    )
    layer_char_hps: dict[
        tuple[int, int],
        dict[int, list[float]],
    ] = field(default_factory=lambda: defaultdict(dict))
    layer_pair_counts: dict[
        tuple[int, int],
        Counter[tuple[int, int]],
    ] = field(default_factory=lambda: defaultdict(Counter))
    layer_pair_hps: dict[
        tuple[int, int],
        dict[tuple[int, int], list[float]],
    ] = field(default_factory=lambda: defaultdict(dict))

    def add_run(
        self,
        run: CWRun,
        trait_layers: dict[int, list[int]],
        npcs: DefinitionMap,
    ) -> None:
        """Accumulate one run's bond statistics."""
        assigned = get_assigned_bond_layers(
            run,
            trait_layers,
            self.observed_traits,
        )
        if not assigned:
            return
        remain_hp = float(run.remain_hp)
        role_ids = [
            role_id for role_id in group_role_uses(run) if str(role_id) not in npcs
        ]
        for trait_id, layer in assigned.items():
            key = (trait_id, layer)
            self.add_layer(run, key, remain_hp, role_ids)
            self.add_pairs(key, remain_hp, assigned)

    def add_layer(
        self,
        run: CWRun,
        key: tuple[int, int],
        remain_hp: float,
        role_ids: list[int],
    ) -> None:
        """Record a run's statistics for one bond layer."""
        trait_id = key[0]
        self.layer_counts[key] += 1
        self.layer_hps[key].append(remain_hp)
        self.layer_damages[key].append(
            float(run.damage.trait.get(trait_id, 0.0)),
        )
        self.layer_total_coins[key].append(float(run.total_coin))
        self.layer_lineup_coins[key].append(float(run.lineup_coin))
        for role_id in role_ids:
            self.layer_char_counts[key][role_id] += 1
            self.layer_char_hps[key].setdefault(role_id, []).append(remain_hp)

    def add_pairs(
        self,
        key: tuple[int, int],
        remain_hp: float,
        assigned: dict[int, int],
    ) -> None:
        """Record a run's co-occurring bond layers for one bond layer."""
        for other_trait_id, other_layer in assigned.items():
            if other_trait_id == key[0]:
                continue
            other_key = (other_trait_id, other_layer)
            if other_key in HIDDEN_BOND_LAYERS:
                continue
            self.layer_pair_counts[key][other_key] += 1
            self.layer_pair_hps[key].setdefault(other_key, []).append(
                remain_hp,
            )


def build_bond_results(
    runs: list[CWRun],
    roles: DefinitionMap,
    characters: CharacterMap,
    traits: DefinitionMap,
    npcs: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build per-bond, per-layer results."""
    total_runs = len(runs)
    trait_layers = get_trait_layers(traits)
    stats = BondStats()
    for run in runs:
        stats.add_run(run, trait_layers, npcs)

    bonds_out: dict[str, dict[str, object]] = {}
    ordered_traits = sorted(
        stats.observed_traits,
        key=lambda trait_id: (
            -sum(
                stats.layer_counts.get((trait_id, layer), 0)
                for layer in trait_layers.get(trait_id, [])
                if (trait_id, layer) not in HIDDEN_BOND_LAYERS
            ),
            trait_id,
        ),
    )
    for trait_id in ordered_traits:
        layers_out: dict[str, dict[str, object]] = {}
        for layer in trait_layers.get(trait_id, []):
            if (trait_id, layer) in HIDDEN_BOND_LAYERS:
                continue
            key = (trait_id, layer)
            layers_out[str(layer)] = {
                "app_rate": appearance_rate(
                    stats.layer_counts.get(key, 0),
                    total_runs,
                ),
                "avg_remain_hp": average(stats.layer_hps.get(key, [])),
                "avg_damage": average(stats.layer_damages.get(key, [])),
                "avg_total_coin": average(
                    stats.layer_total_coins.get(key, []),
                ),
                "avg_lineup_coin": average(
                    stats.layer_lineup_coins.get(key, []),
                ),
                "characters": make_character_usage_list(
                    stats.layer_char_counts.get(key, Counter()),
                    stats.layer_char_hps.get(key, {}),
                    roles,
                    characters,
                    denominator=stats.layer_counts.get(key, 0),
                ),
                "bonds": make_paired_bond_list(
                    stats.layer_pair_counts.get(key, Counter()),
                    stats.layer_pair_hps.get(key, {}),
                    traits,
                    denominator=stats.layer_counts.get(key, 0),
                ),
            }
        bonds_out[str(trait_id)] = {
            "name": get_name(traits, trait_id),
            "layers": layers_out,
        }
    return bonds_out


def build_augment_results(
    runs: list[CWRun],
    augments: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build per-investment-strategy results."""
    total_runs = len(runs)
    counts: Counter[int] = Counter()
    hps: dict[int, list[float]] = defaultdict(list)
    damages: dict[int, list[float]] = defaultdict(list)
    for run in runs:
        remain_hp = float(run.remain_hp)
        for augment_id in set(run.augment_ids):
            counts[augment_id] += 1
            hps[augment_id].append(remain_hp)
            damages[augment_id].append(
                float(run.damage.augment.get(augment_id, 0.0)),
            )

    augments_out: dict[str, dict[str, object]] = {}
    ordered_augments = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0]),
    )
    for augment_id, count in ordered_augments:
        augments_out[str(augment_id)] = {
            "name": get_name(augments, augment_id),
            "app_rate": appearance_rate(count, total_runs),
            "avg_remain_hp": average(hps[augment_id]),
            "avg_damage": average(damages[augment_id]),
        }
    return augments_out


def build_portal_results(
    runs: list[CWRun],
    portals: DefinitionMap,
) -> dict[str, dict[str, object]]:
    """Build per-investment-environment results."""
    total_runs = len(runs)
    counts: Counter[int] = Counter()
    hps: dict[int, list[float]] = defaultdict(list)
    for run in runs:
        remain_hp = float(run.remain_hp)
        for portal_id in set(run.portal_ids):
            counts[portal_id] += 1
            hps[portal_id].append(remain_hp)

    portals_out: dict[str, dict[str, object]] = {}
    ordered_portals = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0]),
    )
    for portal_id, count in ordered_portals:
        portals_out[str(portal_id)] = {
            "name": get_name(portals, portal_id),
            "app_rate": appearance_rate(count, total_runs),
            "avg_remain_hp": average(hps[portal_id]),
        }
    return portals_out


def build_demographic_results(
    runs: list[CWRun],
    sources: SourceUids,
) -> dict[str, int | float]:
    """Build overall Currency Wars demographic statistics."""
    unique_uids = {run.uid for run in runs}
    return {
        "avg_remain_hp": average([float(run.remain_hp) for run in runs]),
        "total_runs": len(runs),
        **count_source_uids(unique_uids, sources),
    }


def write_json(filename: str, data: object) -> None:
    """Write a result JSON file."""
    with open(
        f"../{CW_RESULT_PATH}/{filename}",
        "w",
        encoding="utf-8",
    ) as out_file:
        out_file.write(dumps(data, indent=2))


def main() -> None:
    """Compile Currency Wars results."""
    start_time = time()
    print("start")

    roles = load_definition_file("role.json")
    characters = build_character_map()
    items = load_definition_file("item.json")
    traits = load_definition_file("trait.json")
    spotlights = load_definition_file("spotlight.json")
    npcs = load_definition_file("npc.json")
    portals = load_definition_file("buff.json")
    augments = load_definition_file("augment.json")

    runs = load_cw_pickle_data(PICKLE_PATH).runs
    total_runs = len(runs)
    sources = load_source_uids()

    characters_out, role_presence = build_character_results(
        runs,
        roles,
        characters,
        items,
        spotlights,
    )
    characters_out = {
        role_id: result
        for role_id, result in characters_out.items()
        if role_id not in npcs
    }
    npcs_out = build_npc_results(runs, npcs)
    spotlights_out = build_spotlight_results(
        runs,
        roles,
        characters,
        spotlights,
    )
    duos_out = build_duo_results(runs, roles, characters, role_presence, npcs)
    bonds_out = build_bond_results(
        runs,
        roles,
        characters,
        traits,
        npcs,
    )
    augments_out = build_augment_results(runs, augments)
    portals_out = build_portal_results(runs, portals)
    demographic_out = build_demographic_results(runs, sources)

    makedirs(f"../{CW_RESULT_PATH}", exist_ok=True)
    write_json("characters.json", characters_out)
    write_json("npcs.json", npcs_out)
    write_json("spotlights.json", spotlights_out)
    write_json("duos.json", duos_out)
    write_json("bonds.json", bonds_out)
    write_json("augments.json", augments_out)
    write_json("portals.json", portals_out)
    write_json("demographic.json", demographic_out)

    print(
        "done cw:",
        total_runs,
        "runs in",
        round(time() - start_time, 2),
        "s",
    )


if __name__ == "__main__":
    main()
