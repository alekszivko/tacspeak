#
# This file is part of Tacspeak.
# Licensed under the AGPL-3.0; see LICENSE.txt file.
#

"""
Snapshot tests: which keys each cmd_* function in the Ready or Not grammar
sends.

The table in tests/snapshots/readyornot_key_sequences.md is the recorded
behaviour. If a test fails because the table changed, check the diff. When
the change is intended (e.g. menu positions updated for a new game
version), regenerate it with:

    TACSPEAK_UPDATE_SNAPSHOTS=1 python -m pytest tests/

and commit the new table together with the grammar change.

These tests check the key sequences the functions build. They do not check
that those keys hit the intended entries in the in-game command menu.
"""

import difflib
import inspect
import os
import re

import pytest

from conftest import FakeFunction, FakeKey, FakeMouse, flatten

SNAPSHOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")
SNAPSHOT_FILES = {
    "default": "readyornot_key_sequences.md",
    "swat_unleashed": "readyornot_key_sequences_swat_unleashed.md",
}
UPDATE_SNAPSHOTS = os.environ.get("TACSPEAK_UPDATE_SNAPSHOTS") == "1"

# cmd_* functions whose rules are not added to the grammar (commented out in
# the module), so no spoken command reaches them today.
NOT_ACTIVE = {
    "cmd_select_team_member": "rule not added to grammar",
    "cmd_team_member_options": "rule not added to grammar",
    "cmd_yell": "rule not added to grammar",
}

NOT_MAPPED = "NOT MAPPED"


def is_swat(m):
    return m.MENU_LAYOUT == "swat_unleashed"

# ---------------------------------------------------------------------------
# Helpers


def key_tokens(module, action):
    """
    The keys ``action`` sends, as short tokens.

    A press-and-release spec built from map_ingame_key_bindings
    (``"<k>:down/<min_delay>, <k>:up"``) becomes ``<k>``, with ``mouse:``
    in front for mouse buttons. Any other spec is kept as written, e.g.
    ``shift:down``. NULL_ACTION sends no key and is left out. A command
    that is not mapped for the menu layout becomes ``NOT MAPPED``.
    """
    tokens = []
    for leaf in flatten(action):
        if isinstance(leaf, (FakeKey, FakeMouse)):
            spec = leaf.spec
            prefix = "mouse:" if isinstance(leaf, FakeMouse) else ""
            name = spec.split(":", 1)[0]
            combo = re.fullmatch(r"(\w+):down/[\d.]+, (\w+):down/[\d.]+, \2:up/[\d.]+, \1:up/[\d.]+", spec)
            if spec == f"{name}:down/{module.min_delay}, {name}:up" or re.fullmatch(
                    re.escape(f"{name}:down/{module.min_delay}, {name}:up/") + r"[\d.]+", spec):
                tokens.append(prefix + name)
            elif combo:
                tokens.append(prefix + combo.group(1) + "+" + combo.group(2))
            else:
                tokens.append(prefix + spec)
        elif leaf is module.NULL_ACTION:
            continue
        elif isinstance(leaf, FakeFunction) and leaf.function is module.print_not_mapped:
            tokens.append(NOT_MAPPED)
        else:
            raise AssertionError(f"unexpected action in sequence: {leaf!r}")
    return tokens


def unique(values):
    """Values in first-seen order, without duplicates."""
    return list(dict.fromkeys(values))


def build_cases(m):
    """
    (function name, kwargs) for every cmd_* function, with every value the
    module's maps can pass to it. Team colour and hold are fixed to their
    defaults here; they are covered by separate tests below.
    """
    colors = unique(m.map_colors.values())
    trapped = [m.DoorOptions.defaults["trapped"]] + unique(m.map_door_trapped.values())
    grenades = [m.BreachAndClear.defaults["grenade"]] + unique(m.map_door_grenades.values())
    team_member_additional = {
        "move": unique(m.map_team_member_move.values()),
        "focus": unique(m.map_team_member_focus.values()),
        "swap": unique(m.map_team_members.values()),
        "temporary cover": unique(m.map_team_member_focus.values()),
    }
    base = {"color": "current", "hold": "go"}

    cases = []

    def add(name, **kwargs):
        cases.append((name, kwargs))

    for color in ["current"] + colors:
        add("cmd_select_team", color=color)
    for value in unique(m.map_execute_or_cancels.values()):
        add("cmd_execute_or_cancel_held_order", color="current", execute_or_cancel=value)
    for option in unique((m.map_door_options | m.map_door_scan).values()):
        for t in trapped:
            add("cmd_door_options", **base, door_option=option, trapped=t)
    stances = [{"stance": v} for v in unique(m.map_stack_stances.values())] if is_swat(m) else [{}]
    styles = [{"style": v} for v in unique(m.map_clear_styles.values())] if is_swat(m) else [{}]
    for side in unique(m.map_door_stack_sides.values()):
        for stance in stances:
            add("cmd_stack_up", **base, side=side, **stance)
    for tool in unique(m.map_door_breach_tools.values()):
        for grenade in grenades:
            for style in styles:
                add("cmd_breach_and_clear", **base, tool=tool, grenade=grenade, **style)
    if is_swat(m):
        for choice in unique(m.map_door_choices.values()):
            add("cmd_door_options", **base, door_option="close", trapped="not trapped", door_choice=choice)
            add("cmd_stack_up", **base, side="left", door_choice=choice)
            add("cmd_breach_and_clear", **base, tool="kick", grenade="flashbang", door_choice=choice)
        for throw in [t for t in unique(m.map_throw_positions.values()) if t != "center"]:  # center is the default
            add("cmd_breach_and_clear", **base, tool="open", grenade="flashbang", style="deliberate", throw=throw)
        add("cmd_breach_and_clear", **base, tool="open", grenade="flashbang", depth="deep")
        add("cmd_breach_and_clear", **base, tool="open", grenade="flashbang", depth="deep", throw="left")
    add("cmd_pick_lock", **base)
    for option in unique(m.map_ground_options.values()):
        add("cmd_ground_options", **base, ground_option=option)
    for formation in unique(m.map_ground_fallin_formations.values()):
        add("cmd_fallin", **base, formation=formation)
    for deployable in unique(m.map_ground_deployables.values()):
        add("cmd_use_deployable", **base, deployable=deployable)
    for interaction in unique(m.map_npc_player_interacts.values()):
        add("cmd_npc_player_interact", interaction=interaction)
    add("cmd_npc_team_restrain", color="current")
    for deployable in unique(m.map_npc_team_deployables.values()):
        add("cmd_npc_team_deploy", color="current", deployable=deployable)
    for member in unique(m.map_team_members.values()):
        add("cmd_select_team_member", team_member=member)
    for option in unique(m.map_team_member_options.values()):
        # "" is what the rule passes when nothing follows the option.
        for additional in [""] + team_member_additional.get(option, []):
            add("cmd_team_member_options", team_member="alpha",
                option=option, additional_option=additional)
    add("cmd_yell")
    return cases


def run_case(m, name, kwargs):
    return key_tokens(m, getattr(m, name)(**kwargs))


def format_args(kwargs):
    return ", ".join(f"{k}={v!r}" for k, v in kwargs.items())


def assumption_note(m, name, kwargs):
    """Steps not seen in a photo, taken to work like the ones that were."""
    if not is_swat(m):
        return None
    if name == "cmd_stack_up" and kwargs["side"] in ("right", "auto"):
        return "stance step assumed (photographed for split and left only)"
    if name == "cmd_pick_lock":
        return "Pick Lock position taken from the game without mods (not photographed)"
    if name == "cmd_use_deployable":
        return "Deploy sub-menu taken from the game without mods (not photographed)"
    if name == "cmd_breach_and_clear" and kwargs["tool"] not in ("open", "kick"):
        return "grenade, throw and style steps assumed (photographed for kick only)"
    if name == "cmd_breach_and_clear" and kwargs["grenade"] != "none" and (
            kwargs["tool"] != "open" or kwargs["grenade"] != "flashbang"):
        return "throw position step assumed (photographed for open with flashbang only)"
    return None


def render_table(m):
    rows = [(name, kwargs, run_case(m, name, kwargs)) for name, kwargs in build_cases(m)]

    # Point out cases inside one function that send the same keys, so they
    # get a look during the manual in-game check.
    # Only the arguments that differ are shown.
    same = {}
    for name, kwargs, keys in rows:
        same.setdefault((name, tuple(keys)), []).append(kwargs)

    lines = [
        "# Ready or Not: command function → key sequence",
        "",
        "Generated by `tests/test_readyornot_keys.py` from",
        "`tacspeak/grammar/_readyornot.py`. Do not edit by hand; regenerate with",
        "`TACSPEAK_UPDATE_SNAPSHOTS=1 python -m pytest tests/`.",
        "",
        "Keys are listed in the order they are sent. `mouse:middle` opens the",
        "command menu; a bare key is pressed and released with `min_delay`",
        f"({m.min_delay}) between down and up. `color='current'` sends no team key",
        "and `hold='go'` sends no hold key; both are covered by separate tests.",
        "",
        "This records what the code sends. It does not show whether those keys",
        "reach the intended menu entries in the game.",
        "",
    ]
    if is_swat(m):
        lines += [
            "Menu layout: `swat_unleashed` (Ready or Not 1.6 with the SWAT Unleashed mod),",
            "from `docs/menus/1.6-swat-unleashed/`. `NOT MAPPED` means the command sends",
            "no keys in this layout, because its menu position is not recorded yet.",
            "",
        ]
    lines += [
        "| function | arguments | keys | note |",
        "|---|---|---|---|",
    ]
    for name, kwargs, keys in rows:
        notes = []
        if name in NOT_ACTIVE and not (is_swat(m) and name in ("cmd_select_team_member", "cmd_team_member_options")):
            notes.append(NOT_ACTIVE[name])
        assumption = assumption_note(m, name, kwargs)
        if assumption:
            notes.append(assumption)
        others = [{k: v for k, v in other.items() if kwargs.get(k) != v}
                  for other in same[(name, tuple(keys))] if other != kwargs]
        if others and keys != [NOT_MAPPED]:
            notes.append("same keys as " + "; ".join(format_args(o) for o in others))
        keys_text = " ".join(keys) if keys else "(no keys)"
        lines.append(f"| `{name}` | {format_args(kwargs)} | {keys_text} | {' / '.join(notes)} |")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tests


def test_every_cmd_function_has_cases(readyornot):
    cmd_functions = {name for name, obj in vars(readyornot).items()
                     if name.startswith("cmd_") and inspect.isfunction(obj)}
    covered = {name for name, _ in build_cases(readyornot)}
    assert cmd_functions == covered


def test_key_sequences_match_snapshot(readyornot):
    SNAPSHOT_PATH = os.path.join(SNAPSHOT_DIR, SNAPSHOT_FILES[readyornot.MENU_LAYOUT])
    actual = render_table(readyornot)
    if UPDATE_SNAPSHOTS:
        os.makedirs(SNAPSHOT_DIR, exist_ok=True)
        with open(SNAPSHOT_PATH, "w", encoding="utf-8", newline="\n") as f:
            f.write(actual)
    if not os.path.exists(SNAPSHOT_PATH):
        pytest.fail(f"snapshot missing: {SNAPSHOT_PATH}; "
                    "run with TACSPEAK_UPDATE_SNAPSHOTS=1 to create it")
    with open(SNAPSHOT_PATH, encoding="utf-8") as f:
        expected = f.read()
    if actual != expected:
        diff = "".join(difflib.unified_diff(
            expected.splitlines(keepends=True), actual.splitlines(keepends=True),
            "snapshot", "current"))
        pytest.fail("key sequences changed; if intended, regenerate the snapshot "
                    "with TACSPEAK_UPDATE_SNAPSHOTS=1\n" + diff)


def test_results_do_not_depend_on_call_order(readyornot):
    """The cmd_* functions build on shared action objects; calling them must not change those."""
    cases = build_cases(readyornot)
    first = [run_case(readyornot, name, kwargs) for name, kwargs in cases]
    second = [run_case(readyornot, name, kwargs) for name, kwargs in reversed(cases)]
    assert first == list(reversed(second))
    for key, action in readyornot.map_ingame_key_bindings.items():
        assert len(flatten(action)) == 1, key
    assert len(flatten(readyornot.NULL_ACTION)) == 1


def _cases_with_param(m, param):
    return [(name, kwargs) for name, kwargs in build_cases(m)
            if param in inspect.signature(getattr(m, name)).parameters]


@pytest.mark.parametrize("param", ["color", "hold"])
def test_param_is_used(readyornot, param):
    assert _cases_with_param(readyornot, param)


def test_team_color_only_adds_team_key_first(readyornot):
    m = readyornot
    for name, kwargs in _cases_with_param(m, "color"):
        if kwargs["color"] != "current":
            continue
        base = run_case(m, name, kwargs)
        for color in unique(m.map_colors.values()):
            team_key = key_tokens(m, m.map_ingame_key_bindings[color])
            colored = run_case(m, name, {**kwargs, "color": color})
            if base == [NOT_MAPPED]:
                assert colored == [NOT_MAPPED], (name, kwargs, color)
            else:
                assert colored == team_key + base, (name, kwargs, color)


def test_hold_wraps_menu_keys_in_hold_key(readyornot):
    m = readyornot
    hold_key = m.ingame_key_bindings["cmd_hold"]
    for name, kwargs in _cases_with_param(m, "hold"):
        base = run_case(m, name, kwargs)
        if base == [NOT_MAPPED]:
            assert run_case(m, name, {**kwargs, "hold": "hold"}) == [NOT_MAPPED], (name, kwargs)
            continue
        for hold in unique(m.map_hold.values()):
            held = run_case(m, name, {**kwargs, "hold": hold})
            assert held == [f"{hold_key}:down"] + base + [f"{hold_key}:up"], (name, kwargs)
        for color in unique(m.map_colors.values()):
            team_key = key_tokens(m, m.map_ingame_key_bindings[color])
            held = run_case(m, name, {**kwargs, "color": color, "hold": "hold"})
            assert held == team_key + [f"{hold_key}:down"] + base + [f"{hold_key}:up"], (name, kwargs, color)


def test_team_member_only_changes_first_key(readyornot):
    m = readyornot
    for name, kwargs in build_cases(m):
        if name != "cmd_team_member_options":
            continue
        base = run_case(m, name, kwargs)
        if base == [NOT_MAPPED]:
            continue
        for member in unique(m.map_team_members.values()):
            member_key = key_tokens(m, m.map_ingame_key_bindings[member])
            result = run_case(m, name, {**kwargs, "team_member": member})
            assert result == member_key + base[1:], (kwargs, member)


def test_no_debug_actions_in_key_bindings(readyornot):
    """With DEBUG_MODE off, bindings must be real key/mouse actions, not print functions."""
    for key, action in readyornot.map_ingame_key_bindings.items():
        assert isinstance(action, (FakeKey, FakeMouse)), key
        assert not isinstance(action, FakeFunction), key


def _extra_names(rule_class):
    """Names of a rule's extras: Choice(name, ...) or Optional(child, name, ...)."""
    names = set()
    for extra in getattr(rule_class, "extras", []):
        if type(extra).__name__ == "Optional":
            names.add(extra.args[1])
        else:
            names.add(extra.args[0])
    return names


def test_every_spec_reference_has_an_extra(readyornot):
    """A <name> in a spec without a matching extra only fails when the grammar loads on Windows."""
    rule_classes = [obj for obj in vars(readyornot).values()
                    if isinstance(obj, type) and isinstance(getattr(obj, "spec", None), str)]
    assert rule_classes
    for rule_class in rule_classes:
        referenced = set(re.findall(r"<(\w+)>", rule_class.spec))
        assert referenced <= _extra_names(rule_class), (rule_class.__name__, referenced)


def test_every_spec_extra_has_a_default_or_is_required(readyornot):
    """Extras read with extras[...] in _process_recognition must be spoken or have a default."""
    for name in ("StackUp", "BreachAndClear"):
        rule_class = getattr(readyornot, name)
        for key in ("stance",) if name == "StackUp" else ("style", "throw", "depth"):
            assert key in rule_class.defaults, (name, key)
    for name in ("DoorOptions", "WedgeIt", "RemoveTheWedge", "UseTheWand", "StackUp", "BreachAndClear"):
        assert "door_choice" in getattr(readyornot, name).defaults, name
