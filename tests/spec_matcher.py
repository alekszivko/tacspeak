#
# This file is part of Tacspeak.
# Licensed under the AGPL-3.0; see LICENSE.txt file.
#

"""
A small matcher for Dragonfly compound-rule specs, for tests.

It understands the subset the Ready or Not grammar uses: words, ``<name>``
references, ``( a | b )`` alternatives and ``[ ... ]`` optional parts. A
reference resolves to an element from the rule's ``extras``: a ``Choice``
(whose keys are specs themselves) or an ``Optional`` wrapping a ``Choice``.
Elements are the stand-ins from conftest, so their constructor arguments are
read from ``.args``.

``parses(rule, words)`` returns every way the whole phrase matches the rule,
each as the ``extras`` dict the rule would receive: the rule's defaults,
overlaid with the values that were spoken. This mirrors how Dragonfly fills
``extras``; it does not model Kaldi's choice between competing rules.
"""

import re

_TOKEN = re.compile(r"<[^>]+>|[()\[\]|]|[^\s()\[\]|<>]+")


def _tokenize(spec):
    return _TOKEN.findall(spec)


def _parse(spec):
    tokens = _tokenize(spec)
    pos = 0

    def alternatives():
        nonlocal pos
        options = [sequence()]
        while pos < len(tokens) and tokens[pos] == "|":
            pos += 1
            options.append(sequence())
        return ("alt", options) if len(options) > 1 else options[0]

    def sequence():
        nonlocal pos
        items = []
        while pos < len(tokens) and tokens[pos] not in ("|", ")", "]"):
            tok = tokens[pos]
            pos += 1
            if tok == "(":
                items.append(alternatives())
                assert tokens[pos] == ")", spec
                pos += 1
            elif tok == "[":
                items.append(("opt", alternatives()))
                assert tokens[pos] == "]", spec
                pos += 1
            elif tok.startswith("<"):
                items.append(("ref", tok[1:-1]))
            else:
                items.append(("word", tok))
        return ("seq", items)

    tree = alternatives()
    assert pos == len(tokens), f"could not parse spec: {spec!r}"
    return tree


_cache = {}


def compile_spec(spec):
    if spec not in _cache:
        _cache[spec] = _parse(spec)
    return _cache[spec]


def _element_name(element):
    # Choice(name, choices) / Optional(child, name, default)
    if type(element).__name__ == "Optional":
        return element.args[1]
    return element.args[0]


def _choice_of(element):
    if type(element).__name__ == "Optional":
        return element.args[0]
    return element


def _choice_items(choice):
    choices = choice.args[1]
    if isinstance(choices, dict):
        return list(choices.items())
    return [(c, c) for c in choices]


def _match(node, words, pos, refs):
    """Yield (end, values) for each way ``node`` matches words[pos:]."""
    kind = node[0]
    if kind == "word":
        if pos < len(words) and words[pos] == node[1]:
            yield pos + 1, {}
    elif kind == "seq":
        yield from _match_seq(node[1], 0, words, pos, refs)
    elif kind == "alt":
        for option in node[1]:
            yield from _match(option, words, pos, refs)
    elif kind == "opt":
        yield pos, {}
        yield from _match(node[1], words, pos, refs)
    elif kind == "ref":
        element = refs[node[1]]
        if type(element).__name__ == "Optional":
            # Matching nothing gives the Optional's default.
            yield pos, {node[1]: element.args[2]}
        for key, value in _choice_items(_choice_of(element)):
            for end, _ in _match(compile_spec(key), words, pos, refs):
                yield end, {node[1]: value}
    else:
        raise AssertionError(node)


def _match_seq(items, i, words, pos, refs):
    if i == len(items):
        yield pos, {}
        return
    for mid, first in _match(items[i], words, pos, refs):
        for end, rest in _match_seq(items, i + 1, words, mid, refs):
            yield end, {**first, **rest}


def parses(rule, phrase):
    """Every extras dict for which ``phrase`` matches ``rule`` completely."""
    words = phrase.split()
    refs = {_element_name(e): e for e in getattr(rule, "extras", [])}
    defaults = dict(getattr(rule, "defaults", {}) or {})
    results = []
    for end, values in _match(compile_spec(rule.spec), words, 0, refs):
        if end == len(words):
            extras = {**defaults, **values}
            if extras not in results:
                results.append(extras)
    return results


def expansions(spec):
    """Every word sequence a reference-free spec accepts, as strings."""
    def expand(node):
        kind = node[0]
        if kind == "word":
            return [[node[1]]]
        if kind == "seq":
            out = [[]]
            for item in node[1]:
                out = [a + b for a in out for b in expand(item)]
            return out
        if kind == "alt":
            return [x for option in node[1] for x in expand(option)]
        if kind == "opt":
            return [[]] + expand(node[1])
        raise AssertionError(f"expansions() does not resolve references: {spec!r}")
    return unique([" ".join(words) for words in expand(compile_spec(spec))])


def unique(values):
    return list(dict.fromkeys(values))
