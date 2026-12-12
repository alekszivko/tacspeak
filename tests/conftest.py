#
# This file is part of Tacspeak.
# Licensed under the AGPL-3.0; see LICENSE.txt file.
#

"""
Test fixtures for Tacspeak.

The Ready or Not grammar module imports Dragonfly and Kaldi Active Grammar,
and builds and loads its grammars at import time. Neither package is needed
to check which keys a command function produces, so the fixtures below load
the module against small stand-ins:

- ``Key`` and ``Mouse`` record the spec string they were created with.
- ``ActionBase`` and ``ActionSeries`` copy Dragonfly's ``+``/``+=`` rules:
  on a single action ``+=`` returns a new series, on a series it appends in
  place.
- Rule, grammar and element classes accept their arguments and do nothing.

No key is ever pressed; nothing needs Windows, the game, a microphone or
the Kaldi model.
"""

import os
import sys
import types

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
READYORNOT_PATH = os.path.join(REPO_ROOT, "tacspeak", "grammar", "_readyornot.py")

# ---------------------------------------------------------------------------
# Stand-in actions


class FakeActionBase(object):
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def __add__(self, other):
        return FakeActionSeries(self, other)

    def __iadd__(self, other):
        return FakeActionSeries(self, other)

    def execute(self, data=None):
        raise AssertionError("tests must not execute actions")


class FakeActionSeries(FakeActionBase):
    def __init__(self, *actions):
        FakeActionBase.__init__(self)
        self._actions = list(actions)

    def flat_action_list(self):
        result = []
        for action in self._actions:
            if isinstance(action, FakeActionSeries):
                result.extend(action.flat_action_list())
            else:
                result.append(action)
        return result

    def __iadd__(self, other):
        self._actions.append(other)
        return self


class FakeKey(FakeActionBase):
    def __init__(self, spec):
        FakeActionBase.__init__(self, spec)
        self.spec = spec


class FakeMouse(FakeActionBase):
    def __init__(self, spec):
        FakeActionBase.__init__(self, spec)
        self.spec = spec


class FakeFunction(FakeActionBase):
    def __init__(self, function, **defaults):
        FakeActionBase.__init__(self, function, **defaults)
        self.function = function
        self.defaults = defaults


# ---------------------------------------------------------------------------
# Stand-in grammar objects


class FakeGrammar(object):
    def __init__(self, name, context=None, **kwargs):
        self.name = name
        self.context = context
        self.rules = []
        self.loaded = False

    def add_rule(self, rule):
        self.rules.append(rule)

    def load(self):
        self.loaded = True

    def unload(self):
        self.loaded = False


class FakeRule(object):
    def __init__(self, *args, **kwargs):
        pass


class FakeElement(object):
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


class FakeRecognitionObserver(object):
    def __init__(self, *args, **kwargs):
        pass

    def register(self):
        pass

    def unregister(self):
        pass


class FakeKaldiRule(object):
    pass


def _make_stub_modules(menu_layout):
    dragonfly = types.ModuleType("dragonfly")
    for name in ("BasicRule", "CompoundRule", "MappingRule"):
        setattr(dragonfly, name, type(name, (FakeRule,), {}))
    for name in ("RuleRef", "Repetition", "Choice", "IntegerRef", "Alternative",
                 "Literal", "Text", "Optional", "AppContext", "Dictation"):
        setattr(dragonfly, name, type(name, (FakeElement,), {}))
    dragonfly.Grammar = FakeGrammar
    dragonfly.RecognitionObserver = FakeRecognitionObserver
    dragonfly.Function = FakeFunction

    actions = types.ModuleType("dragonfly.actions")
    actions.Key = FakeKey
    actions.Mouse = FakeMouse
    actions.ActionBase = FakeActionBase
    dragonfly.actions = actions

    kaldi_active_grammar = types.ModuleType("kaldi_active_grammar")
    kaldi_active_grammar.KaldiRule = FakeKaldiRule

    # The grammar module reads its flags from sys.modules["user_settings"].
    # Pin them so the real (non-debug) key bindings are built and no debug
    # file is written.
    user_settings = types.ModuleType("user_settings")
    user_settings.DEBUG_MODE = False
    user_settings.DEBUG_HEAVY_DUMP_GRAMMAR = False
    user_settings.USE_NOISE_SINK = False
    user_settings.MENU_LAYOUT = menu_layout

    return {
        "dragonfly": dragonfly,
        "dragonfly.actions": actions,
        "kaldi_active_grammar": kaldi_active_grammar,
        "user_settings": user_settings,
    }


def load_readyornot(menu_layout="default"):
    """A fresh copy of the Ready or Not grammar module, loaded against stand-in packages."""
    stubs = _make_stub_modules(menu_layout)
    saved = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    try:
        # Compile from source every time: no bytecode is read or written, so
        # a stale .pyc can never stand in for the current grammar file.
        module = types.ModuleType("_readyornot")
        module.__file__ = READYORNOT_PATH
        with open(READYORNOT_PATH, encoding="utf-8") as f:
            source = f.read()
        exec(compile(source, READYORNOT_PATH, "exec"), module.__dict__)
    finally:
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return module


MENU_LAYOUTS = ["default", "swat_unleashed"]


@pytest.fixture(scope="session", params=MENU_LAYOUTS)
def readyornot(request):
    """The Ready or Not grammar module, once per menu layout, shared by tests that only read it."""
    return load_readyornot(request.param)


def flatten(action):
    """Flat list of the leaf actions in ``action``, in execution order."""
    if isinstance(action, FakeActionSeries):
        return action.flat_action_list()
    return [action]
