"""Clean Currency Wars descriptions and names."""

# ruff: noqa: ANN401, S105

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any, Final

CLICK_LAYOUT_TOKEN: Final = (
    "{LAYOUT_MOBILE#Tap}{LAYOUT_CONTROLLER#Press}{LAYOUT_KEYBOARD#Click}"
)

GRIDFIGHTINFO_TYPE_RE: Final = re.compile(r"\btype=([A-Za-z0-9_]+)")
GRIDFIGHTINFO_ID_RE: Final = re.compile(r"\bid=([^\s>]+)")
GRIDFIGHTINFO_BLOCK_RE: Final = re.compile(
    r"<gridfightinfo\b([^>]*)>((?:(?!<gridfightinfo\b).)*?)</gridfightinfo>",
    re.DOTALL,
)
GRIDFIGHTINFO_TAG_RE: Final = re.compile(r"<gridfightinfo\b([^>]*?)/?>", re.DOTALL)
NAME_OPEN_RE: Final = re.compile(r"<name\s*/?>")
NAME_CLOSE_RE: Final = re.compile(r"</name>")

# `<variable ...>` attributes can contain nested formatting tags such as
# `<unbreak>#1[i]</unbreak>`, so allow one nested tag pair inside the opening tag.
_VARIABLE_OPEN_PATTERN: Final = (
    r"<variable\b(?:[^<>]|<[^<>]+>[^<]*</[^<>]+>)*>"
)
VARIABLE_BLOCK_RE: Final = re.compile(
    _VARIABLE_OPEN_PATTERN + r".*?</variable>",
    re.DOTALL,
)
VARIABLE_TAG_RE: Final = re.compile(_VARIABLE_OPEN_PATTERN, re.DOTALL)

TEXTSWITCH_BLOCK_RE: Final = re.compile(
    r"<textswitch\b[^>]*>.*?</textswitch>",
    re.DOTALL,
)

GRIDFIGHTCOLOR_TAG_RE: Final = re.compile(r"</?gridfightcolor\b[^>]*>")
GAINOTHERROLETRAIT_TAG_RE: Final = re.compile(r"</?gainotherroletrait\b[^>]*>")
GRIDFIGHTCONTEXT_TAG_RE: Final = re.compile(r"</?gridfightcontext\b[^>]*>")
REMOVEDAFFIX_TAG_RE: Final = re.compile(r"</?removedaffix\b[^>]*>")
VARIABLEPROPERTY_TAG_RE: Final = re.compile(r"</?variableproperty\b[^>]*>")
EQUIPS_OPEN_RE: Final = re.compile(r"<equips\b[^>]*>")
EQUIPS_CLOSE_RE: Final = re.compile(r"</equips>")
VALUE_TAG_RE: Final = re.compile(r"</?value\b[^>]*>")
THRESHOLD_TAG_RE: Final = re.compile(r"</?threshold\b[^>]*>")

LAYERPARAM_RE: Final = re.compile(r"<layerparam\b[^>]*\bformat=(\d+)(%?)>")
PARAM_RE: Final = re.compile(
    r"(?<![=\w])#(\d+)(?:\[([A-Za-z0-9]+)\])?(%)?",
)

DESC_FIELDS: Final = ("desc", "simple_desc")
BUFF_DESC_FIELDS: Final = ("buff_desc", "buff_simple_desc")


def _format_numeric(value: object, fmt: str | None) -> str:
    """Format a parameter value according to its placeholder format."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return str(value)

    if fmt == "i":
        return str(round(value))

    if fmt is not None and fmt.startswith("f") and fmt[1:].isdigit():
        decimals = int(fmt[1:])
        text = f"{float(value):.{decimals}f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
        return text

    if isinstance(value, int):
        return str(value)
    if float(value).is_integer():
        return str(int(value))
    return str(value)


def _scale_percent(value: object) -> object:
    """Convert a ratio parameter to a percentage."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return float(value) * 100


class CurrencyWarsTextCleaner:
    """Apply Currency Wars markup and parameter substitutions."""

    def __init__(
        self,
        items: dict[str, Any],
        roles: dict[str, Any],
        *,
        keep_textswitch: bool = False,
    ) -> None:
        """Build lookup maps for referenced items and roles."""
        self.keep_textswitch = keep_textswitch
        self.item_names: dict[str, str] = {}
        self.role_names: dict[str, str] = {}
        self.role_names_by_character: dict[str, str] = {}

        for item_id, item in items.items():
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if isinstance(name, str):
                self.item_names[str(item_id)] = name

        for role_id, role in roles.items():
            if not isinstance(role, dict):
                continue
            name = role.get("name")
            if not isinstance(name, str):
                continue
            self.role_names[str(role_id)] = name
            character_id = role.get("character_id")
            if character_id is not None:
                self.role_names_by_character.setdefault(
                    str(character_id),
                    name,
                )

    def _resolve_gridfightinfo(self, attrs: str) -> str | None:
        """Resolve a gridfightinfo tag's referenced name."""
        type_match = GRIDFIGHTINFO_TYPE_RE.search(attrs)
        id_match = GRIDFIGHTINFO_ID_RE.search(attrs)
        if type_match is None or id_match is None:
            return None

        entity_type = type_match.group(1)
        entity_id = id_match.group(1)
        if entity_type == "item":
            return self.item_names.get(entity_id)
        if entity_type == "role":
            return self.role_names.get(entity_id) or (
                self.role_names_by_character.get(entity_id)
            )
        return None

    def _replace_gridfightinfo(self, text: str) -> str:
        """Replace gridfightinfo tags with their referenced names."""

        def replace_block(match: re.Match[str]) -> str:
            attrs = match.group(1)
            inner = match.group(2)
            name = self._resolve_gridfightinfo(attrs)
            if name is None:
                return match.group(0)
            if NAME_OPEN_RE.search(inner):
                return NAME_OPEN_RE.sub(lambda _: name, inner)
            return name

        def replace_tag(match: re.Match[str]) -> str:
            name = self._resolve_gridfightinfo(match.group(1))
            return match.group(0) if name is None else name

        text = GRIDFIGHTINFO_BLOCK_RE.sub(replace_block, text)
        return GRIDFIGHTINFO_TAG_RE.sub(replace_tag, text)

    @staticmethod
    def _max_required_parameter(text: str) -> int:
        """Return the largest referenced parameter index in a string."""
        max_index = 0
        for match in PARAM_RE.finditer(text):
            max_index = max(max_index, int(match.group(1)))
        for match in LAYERPARAM_RE.finditer(text):
            max_index = max(max_index, int(match.group(1)))
        return max_index

    @staticmethod
    def _select_parameters(
        text: str,
        local_params: list[Any] | None,
        fallback_params: list[Any] | None,
    ) -> list[Any]:
        """Choose the parameter list that can satisfy the text."""
        required = CurrencyWarsTextCleaner._max_required_parameter(text)
        if required == 0:
            return []
        if local_params is not None and len(local_params) >= required:
            return local_params
        if fallback_params is not None and len(fallback_params) >= required:
            return fallback_params
        if local_params is not None:
            return local_params
        return fallback_params or []

    @staticmethod
    def _replace_layerparam(match: re.Match[str], params: list[Any]) -> str:
        """Replace a layerparam tag using its 1-based parameter index."""
        index = int(match.group(1)) - 1
        percent = match.group(2) == "%"
        if index < 0 or index >= len(params):
            return "x%"

        value = params[index]
        if percent:
            value = _scale_percent(value)
        suffix = "%" if percent else ""
        return f"{_format_numeric(value, None)}{suffix}"

    @staticmethod
    def _replace_param(match: re.Match[str], params: list[Any]) -> str:
        """Replace a #N placeholder using its 1-based parameter index."""
        index = int(match.group(1)) - 1
        fmt = match.group(2)
        percent = match.group(3) == "%"
        if index < 0 or index >= len(params):
            return "x%" if percent else "x"

        value = params[index]
        # Only formatted percentage placeholders store ratios.
        # Plain `#1%` placeholders already contain percentage values.
        if percent and fmt is not None:
            value = _scale_percent(value)
        suffix = "%" if percent else ""
        return f"{_format_numeric(value, fmt)}{suffix}"

    def clean_text(
        self,
        text: str,
        *,
        local_params: list[Any] | None = None,
        fallback_params: list[Any] | None = None,
    ) -> str:
        """Clean and fill placeholders in one description or name string."""
        if not self.keep_textswitch:
            text = TEXTSWITCH_BLOCK_RE.sub("", text)

        text = text.replace(CLICK_LAYOUT_TOKEN, "Click")
        text = text.replace("{SPACE}", " ")

        text = self._replace_gridfightinfo(text)

        # Replace variables before ordinary parameter substitution because
        # variable attributes may contain `#N` placeholders.
        text = VARIABLE_BLOCK_RE.sub("x", text)
        text = VARIABLE_TAG_RE.sub("x", text)

        for pattern in (
            GRIDFIGHTCOLOR_TAG_RE,
            GAINOTHERROLETRAIT_TAG_RE,
            GRIDFIGHTCONTEXT_TAG_RE,
            REMOVEDAFFIX_TAG_RE,
            VARIABLEPROPERTY_TAG_RE,
        ):
            text = pattern.sub("", text)

        text = EQUIPS_OPEN_RE.sub("x", text)
        text = EQUIPS_CLOSE_RE.sub("", text)
        text = NAME_OPEN_RE.sub("x", text)
        text = NAME_CLOSE_RE.sub("", text)
        text = VALUE_TAG_RE.sub("", text)
        text = THRESHOLD_TAG_RE.sub("", text)

        params = self._select_parameters(text, local_params, fallback_params)
        text = LAYERPARAM_RE.sub(
            lambda match: self._replace_layerparam(match, params),
            text,
        )
        return PARAM_RE.sub(
            lambda match: self._replace_param(match, params),
            text,
        )

    def _process_dict_fields(
        self,
        node: dict[str, Any],
        inherited_params: list[Any] | None,
    ) -> None:
        """Process text fields directly on one JSON object."""
        local_params = node.get("param_list")
        if not isinstance(local_params, list):
            local_params = None

        for key in DESC_FIELDS:
            value = node.get(key)
            if isinstance(value, str):
                node[key] = self.clean_text(
                    value,
                    local_params=local_params,
                    fallback_params=inherited_params,
                )

        buff_params = node.get("buff_param_list")
        if not isinstance(buff_params, list):
            buff_params = None

        for key in BUFF_DESC_FIELDS:
            value = node.get(key)
            if isinstance(value, str):
                node[key] = self.clean_text(
                    value,
                    local_params=buff_params,
                    fallback_params=inherited_params,
                )

        name = node.get("name")
        if isinstance(name, str):
            node["name"] = self.clean_text(name)

        icon_path = node.get("icon_path")
        if isinstance(icon_path, str) and icon_path:
            icon_stem = PurePosixPath(icon_path).stem
            node["icon_id"] = (
                int(icon_stem) if icon_stem.isdigit() else icon_stem
            )

    def _process_node(
        self,
        node: Any,
        inherited_params: list[Any] | None,
    ) -> None:
        """Recursively process description and name fields in a JSON node."""
        if isinstance(node, dict):
            self._process_dict_fields(node, inherited_params)
            local_params = node.get("param_list")
            next_inherited = (
                local_params
                if isinstance(local_params, list) and local_params
                else inherited_params
            )
            for value in node.values():
                if isinstance(value, (dict, list)):
                    self._process_node(value, next_inherited)

        elif isinstance(node, list):
            for value in node:
                self._process_node(value, inherited_params)

    def process_data(self, data: dict[str, Any]) -> None:
        """Process all supported text fields in a definition mapping."""
        self._process_node(data, None)


def process_currency_wars_data(  # noqa: PLR0913
    *,
    items: dict[str, Any],
    roles: dict[str, Any],
    buffs: dict[str, Any],
    augments: dict[str, Any],
    spotlights: dict[str, Any],
    traits: dict[str, Any],
    npcs: dict[str, Any],
    keep_textswitch: bool = False,
) -> None:
    """Clean all Currency Wars text fields in place."""
    cleaner = CurrencyWarsTextCleaner(
        items,
        roles,
        keep_textswitch=keep_textswitch,
    )
    for data in (buffs, augments, spotlights, traits, items, roles, npcs):
        cleaner.process_data(data)
