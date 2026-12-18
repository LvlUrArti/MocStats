"""Data structures for Currency Wars runs."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CWRoleUse:
    """A role entry in a Currency Wars run."""

    role_id: int
    star: int
    is_trial: bool
    is_upgrade: bool
    pos: int
    equip_ids: list[int]


@dataclass
class CWDamage:
    """Damage totals grouped by target type for a Currency Wars run."""

    role: dict[int, float]
    trait: dict[int, float]
    augment: dict[int, float]


@dataclass
class CWSpotLight:
    """A plot armor assignment in a Currency Wars run."""

    spot_light_id: int
    role_id: int


@dataclass
class CWRun:
    """A single Currency Wars run."""

    uid: str
    archive_time_ts: int
    remain_hp: int
    total_coin: int
    lineup_coin: int
    front_roles: list[CWRoleUse]
    back_roles: list[CWRoleUse]
    portal_ids: list[int]
    augment_ids: list[int]
    traits: list[tuple[int, int]] | None
    trait_ids: list[int] | None
    damage: CWDamage
    spot_lights: list[CWSpotLight]


@dataclass
class CWPickleData:
    """Container for Currency Wars pickle data."""

    runs: list[CWRun]
