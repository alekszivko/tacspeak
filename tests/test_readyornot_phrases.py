#
# This file is part of Tacspeak.
# Licensed under the AGPL-3.0; see LICENSE.txt file.
#

"""
Phrase tests: which command a spoken phrase reaches in the Ready or Not
grammar.

Each phrase is matched against the spec of every rule in the active grammar
(see tests/spec_matcher.py), and the rule's _process_recognition is run with
the cmd_* functions replaced by recorders, so the test sees the function and
arguments the phrase leads to. The keys those calls send are covered by
test_readyornot_keys.py.

This checks the grammar as written. It does not check how well Kaldi
recognises the words, or which rule Kaldi prefers when two could match.
"""

import inspect

import pytest

from spec_matcher import expansions, parses, unique


class Recorder(object):
    def __init__(self, calls, name, signature):
        self.calls = calls
        self.name = name
        self.signature = signature

    def __call__(self, *args, **kwargs):
        bound = self.signature.bind(*args, **kwargs)
        self.calls.append((self.name, dict(bound.arguments)))
        return _NoOp()


class _NoOp(object):
    def execute(self, data=None):
        pass


@pytest.fixture
def recognise(readyornot, monkeypatch, capsys):
    """recognise(phrase) -> list of (rule name, cmd function, kwargs) it can reach."""
    m = readyornot
    calls = []
    for name, obj in list(vars(m).items()):
        if name.startswith("cmd_") and inspect.isfunction(obj):
            monkeypatch.setattr(m, name, Recorder(calls, name, inspect.signature(obj)))

    def run(phrase):
        results = []
        for rule in m.grammar.rules:
            for extras in parses(rule, phrase):
                del calls[:]
                rule._process_recognition(None, extras)
                assert len(calls) == 1, (type(rule).__name__, phrase, calls)
                name, kwargs = calls[0]
                entry = (type(rule).__name__, name, kwargs)
                if entry not in results:
                    results.append(entry)
        capsys.readouterr()  # rules print what they heard
        return results

    return run


def only(results, phrase):
    assert len(results) == 1, f"{phrase!r} reaches {len(results)} commands: {results}"
    return results[0]


# ---------------------------------------------------------------------------
# Phrase table: phrase -> (rule, function, arguments)

BASE = {"color": "current", "hold": "go"}

PHRASES = [
    # breach and clear, including the 9-Bang added for game version 1.4.1
    ("kick the door nine bang then clear it", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, tool="kick", grenade="ninebang")),
    ("gold team c two the door use nine banger then breach and clear", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, color="gold", tool="c2", grenade="ninebang")),
    ("blue on my mark shotgun the door throw nine er grenade and clear", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, color="blue", hold="hold", tool="shotgun", grenade="ninebang")),
    ("red team ram it leader will nine bang then clear it", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, color="red", tool="ram", grenade="leader")),
    ("gold on my command shotgun the door lead will gas then clear it", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, color="gold", hold="hold", tool="shotgun", grenade="leader")),
    ("breach and clear use the launcher", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, tool="open", grenade="launcher")),
    ("move in and clear it", "BreachAndClear", "cmd_breach_and_clear",
     dict(BASE, tool="open", grenade="none")),
    # deployables
    ("deploy nine bang", "UseDeployable", "cmd_use_deployable", dict(BASE, deployable="ninebang")),
    ("red team deploy nine banger", "UseDeployable", "cmd_use_deployable",
     dict(BASE, color="red", deployable="ninebang")),
    ("deploy chem light", "UseDeployable", "cmd_use_deployable", dict(BASE, deployable="chemlight")),
    ("deploy shield", "UseDeployable", "cmd_use_deployable", dict(BASE, deployable="shield")),
    # door options; "disarm" must work without saying "trapped"
    ("disarm the door", "DoorOptions", "cmd_door_options",
     dict(BASE, door_option="disarm", trapped="not trapped")),
    ("disarm the trapped door", "DoorOptions", "cmd_door_options",
     dict(BASE, door_option="disarm", trapped="trapped")),
    ("wedge the trapped door", "DoorOptions", "cmd_door_options",
     dict(BASE, door_option="wedge", trapped="trapped")),
    ("wedge it", "WedgeIt", "cmd_door_options", dict(BASE, door_option="wedge", trapped="not trapped")),
    ("remove the wedge", "RemoveTheWedge", "cmd_door_options",
     dict(BASE, door_option="wedge", trapped="not trapped")),
    ("use the wand on the door", "UseTheWand", "cmd_door_options",
     dict(BASE, door_option="mirror", trapped="not trapped")),
    ("scan the room", "DoorOptions", "cmd_door_options",
     dict(BASE, door_option="pie", trapped="not trapped")),
    # stack up, ground, fall in
    ("stack up", "StackUp", "cmd_stack_up", dict(BASE, side="split")),
    ("blue team stack left", "StackUp", "cmd_stack_up", dict(BASE, color="blue", side="left")),
    ("pick the lock", "PickLock", "cmd_pick_lock", dict(BASE)),
    ("search the room", "GroundOptions", "cmd_ground_options", dict(BASE, ground_option="search")),
    ("fall in diamond", "FallIn", "cmd_fallin", dict(BASE, formation="diamond")),
    # held orders and NPCs
    ("gold execute", "ExecuteOrCancelHeldOrder", "cmd_execute_or_cancel_held_order",
     dict(color="gold", execute_or_cancel="execute")),
    ("you get out of here", "NpcPlayerInteract", "cmd_npc_player_interact",
     dict(interaction="move to exit")),
    ("restrain him", "NpcTeamRestrain", "cmd_npc_team_restrain", dict(color="current")),
    ("tase him", "NpcTeamDeploy", "cmd_npc_team_deploy", dict(color="current", deployable="taser")),
]


@pytest.mark.parametrize("phrase,rule,function,kwargs", PHRASES, ids=[p[0] for p in PHRASES])
def test_phrase_reaches_command(recognise, phrase, rule, function, kwargs):
    assert only(recognise(phrase), phrase) == (rule, function, kwargs)


def test_disarm_sends_trapped_door_slot_either_way(readyornot):
    """Disarm only exists on trapped doors; saying "trapped" must not be required."""
    m = readyornot
    from conftest import flatten
    said = flatten(m.cmd_door_options("current", "go", "disarm", "not trapped"))
    trapped = flatten(m.cmd_door_options("current", "go", "disarm", "trapped"))
    assert said == trapped
    assert said[-1] is m.map_ingame_key_bindings["cmd_6"]


# ---------------------------------------------------------------------------
# Every phrase variant in the maps reaches its value


def _grenade_value_cases(m):
    cases = []
    for key, value in m.map_door_grenades.items():
        for words in expansions(key):
            cases.append((words, value))
    return cases


def test_every_grenade_phrase_reaches_its_value(readyornot, recognise):
    for words, value in _grenade_value_cases(readyornot):
        phrase = f"kick the door {words} then clear it"
        _, _, kwargs = only(recognise(phrase), phrase)
        assert kwargs["grenade"] == value, phrase


def test_every_deployable_phrase_reaches_its_value(readyornot, recognise):
    for key, value in readyornot.map_ground_deployables.items():
        for words in expansions(key):
            phrase = f"deploy {words}"
            _, _, kwargs = only(recognise(phrase), phrase)
            assert kwargs["deployable"] == value, phrase


def test_leader_will_accepts_every_grenade(readyornot, recognise):
    """
    Any grenade the team can be told to throw, the leader can be said to
    throw: "leader will <grenade>" must cover every grenade phrase.
    """
    for words, value in _grenade_value_cases(readyornot):
        if value == "leader" or words.startswith("the "):
            continue
        for lead in ("leader will", "wait for my"):
            phrase = f"kick the door {lead} {words} then clear it"
            results = recognise(phrase)
            assert results, f"not recognised: {phrase!r}"
            _, _, kwargs = only(results, phrase)
            assert kwargs["grenade"] == "leader", phrase


def test_grenade_and_deployable_phrases_agree(readyornot):
    """The same grenade has the same spoken forms whether breaching or deploying."""
    m = readyornot
    breach = {v: set(expansions(k)) for k, v in m.map_door_grenades.items()}
    deploy = {v: set(expansions(k)) for k, v in m.map_ground_deployables.items()}
    for value in set(breach) & set(deploy):
        assert breach[value] == deploy[value], value


def test_every_active_rule_spec_parses(readyornot):
    """Every spec uses syntax the matcher handles and only names extras the rule defines."""
    import re
    from spec_matcher import _element_name, compile_spec
    for rule in readyornot.grammar.rules:
        compile_spec(rule.spec)
        defined = {_element_name(e) for e in getattr(rule, "extras", [])}
        used = set(re.findall(r"<([^>]+)>", rule.spec))
        assert used <= defined, (type(rule).__name__, used - defined)
