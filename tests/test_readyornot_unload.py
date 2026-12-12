#
# This file is part of Tacspeak.
# Licensed under the AGPL-3.0; see LICENSE.txt file.
#

from conftest import load_readyornot


def test_unload_releases_grammars():
    # A fresh copy, because unload() clears module state.
    module = load_readyornot()
    grammar = module.grammar
    grammar_priority = module.grammar_priority
    assert grammar.loaded and grammar_priority.loaded

    module.unload()

    assert not grammar.loaded
    assert not grammar_priority.loaded
    assert module.grammar is None
    assert module.grammar_priority is None
    assert module.freeze_recob is None
