"""Deterministic source citation and grounded correction of model drafts (DE-15).

The local model often states a correct value with a missing or wrong
quotation, or a value that the source contradicts. Before a draft is sent
back for repair, the compiler looks for the Input sentence about the same
field that states it:

* citation: an uncited attribute is cited by a source sentence about that
  field that passes the ordinary literal check of `review_draft`;
* correction: an unsupported value is replaced only by the value of an
  explicit source statement about that field: a numeric chain naming the
  field ("1 <= n <= 2*10^9", "1 <= a_i <= 100"), a word length bound
  ("the length of each line does not exceed 100") or "distinct" on the
  list's own line.

A sentence is about a field when it names it (n, a_i, ai, a1), names its
input line by ordinal ("the second line", "the only line"), speaks of every
line or string, or continues a sentence of the same paragraph that is about
it. Clause coverage still decides afterwards; nothing here can admit a value
that the source does not state. No problem ID, title or algorithm name is used.
"""
import json
import re

from .v4_draft_review import notation, quote_in_source, review_draft, product_bound
from .v4_clause_coverage import (_chain, _idents, _base, _NUM_FULL, _value, GROUP_SEP, _VAR_GROUP, norm,
                                 WORDS, _MARKER, _SENTENCE, _CMP_NUM, _RANGE_NUM, _AGGREGATE, norm,
                                 _ID, _numeric, linear_relation, stated, no_two, _STRINGY, REPEAT_NEG, _NOT_GUARANTEED)

_ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "sixth": 5, "seventh": 6, "eighth": 7}
_ORD = re.compile(r"\b(first|second|third|fourth|fifth|sixth|seventh|eighth|last|only|single)\s+(?:input\s+)?line\b", re.I)
_CASE = re.compile(r"\b(?:of (?:each|a|every|the) (?:test ?case|case|test|query)|in (?:each|a|the) (?:test ?case|case))\b", re.I)
_EVERY = re.compile(r"\b(?:each|every|all|both)\s+(?:of\s+(?:the|these)\s+)?(?:input\s+)?(?:lines?|strings?|words?|names?)\b", re.I)
_LENGTH = re.compile(r"\blength\b|\bcharacters?\b|\bletters? long\b", re.I)
_UNIQUE = dict(WORDS)["unique"]
_AT_LEAST = re.compile(r"\bat least\b|\bno (?:less|fewer|smaller) than\b|\bnot (?:less|fewer|smaller) than\b", re.I)
CITABLE = ("min", "max", "alphabet", "choices", "length", "rows", "cols", "ones", "allowed", "char_counts")
# R4: an order stated about one list: in words, or between neighbours "a_i >= a_{i+1}".
_PAIR_ORDER = re.compile(r"\b([A-Za-z])_?\{?i\}?\s*([≤<≥>])\s*\1_?\{?i\s*\+\s*1\}?(?![\w}])")
_PAIR_ORDER_PREV = re.compile(r"\b([A-Za-z])_?\{i\s*-\s*1\}\s*([\u2264<\u2265>])\s*\1_?\{?i\}?(?![\w{])")
_NOT_ORDER = re.compile(r"\bnot\b|n't\b|\bunsorted\b|\bneither\b|\bnor\b|\bnever\b", re.I)
_LIST_WORDS = re.compile(r"\b(?:sequence|array|list|numbers|values|elements)\b", re.I)
_ENUMERATION = re.compile(r"\b([A-Za-z][A-Za-z0-9]*?)_?\{?1\}?\s*,\s*\1_?\{?2\}?\s*,\s*(?:\\?l?dots|\\cdots|…|\.\.\.)\s*,?\s*\1_?\{?([A-Za-z])\}?(?![\w}])")
# R5: "followed by n lines of length n", "each of the next n lines contains a string of m
# characters", "the next n lines contain m integers each": a grid of N rows of M cells.
# R6: also "n lines follow, each containing m characters" / "each consisting of m characters".
_GRID_LINES = re.compile(r"\b([A-Za-z]\w{0,3})\s+lines?\b[^.;]{0,60}?\b(?:of\s+length\s+|of\s+|(?:contains?|containing|consists?\s+of|consisting\s+of)\s+(?:exactly\s+)?)"
                         r"(?:a\s+string\s+of\s+)?([A-Za-z]\w{0,3})(?:\s+(?:characters|symbols|letters|digits|integers|numbers|cells)\b|(?=\s*[,.;(]))", re.I)


def _grid_dimensions(sentences, fields):
    """{(rows field, cols field): sentence} for the grid sentences of the Input."""
    found = {}
    ints = [n for n, f in fields.items() if f.get("kind") == "int"]
    for s in sentences:
        if not s["inside"]:
            continue
        for m in _GRID_LINES.finditer(norm(s["text"])):
            rows, cols = _names(m.group(1), ints, math=True), _names(m.group(2), ints, math=True)
            if len(rows) == 1 and len(cols) == 1:
                found.setdefault((next(iter(rows)), next(iter(cols))), s["text"])
    return found


def _stated_grid(manifest, sentences, fields):
    """R5: the one matrix of the draft takes the grid sentence's dimensions
    (rows_from/cols_from) and its own line group; one grid sentence only."""
    grids = [f for f in fields.values() if f.get("kind") == "matrix"]
    dims = _grid_dimensions(sentences, fields)
    if len(grids) != 1 or len(dims) != 1:
        return []
    g, (rows, cols) = grids[0], next(iter(dims))
    order = [f["name"] for f in manifest["fields"]]
    if order.index(rows) > order.index(g["name"]) or order.index(cols) > order.index(g["name"]):
        return []
    notes = []
    if (g.get("rows_from"), g.get("cols_from")) != (rows, cols):
        for k in ("rows", "cols", "rows_from", "cols_from"):
            g.pop(k, None)
        g["rows_from"], g["cols_from"] = rows, cols
        notes.append("%s is %s rows of %s cells: the source describes the grid so" % (g["name"], rows, cols))
    lines = manifest["lines"]
    if any(g["name"] in line and len(line) > 1 for line in lines):
        split = []
        for line in lines:
            if g["name"] in line and len(line) > 1:
                at = line.index(g["name"])
                split += [x for x in (line[:at], [g["name"]], line[at + 1:]) if x]
            else:
                split.append(line)
        manifest["lines"] = split
        notes.append("%s moved to its own lines: a grid occupies its own line group" % g["name"])
    return notes


def source_sentences(statement):
    """Input-section sentences (and guarantee sentences elsewhere), in the
    typographic normal form used by quotation matching."""
    lines = [x.strip() for x in statement.split("\n")]
    try:
        a = lines.index("Input")
        b = a + 1 + lines[a + 1:].index("Output")
    except ValueError:
        return []
    out = []
    for i, line in enumerate(lines):
        if not line or i in (a, b):
            continue
        inside = a < i < b
        flat = notation(line)
        cuts = [0] + [m.end() for m in _SENTENCE.finditer(flat)] + [len(flat)]
        for x, y in zip(cuts, cuts[1:]):
            s = flat[x:y].strip()
            if s and (inside or _MARKER.search(s)):
                out.append({"text": s, "para": i, "inside": inside})
    return out


def _names(token, fields, math=False):
    """Fields a source token names: the exact name, or its indexed form (a_i, ai, a1).

    In prose "a", "A" and "I" are an article or the pronoun; a term of an
    inequality chain (`math`) is a variable ("1 <= s, a, b, c <= 10^9", R5).
    """
    if token in ("a", "A", "I") and not math:
        return set()
    out = set()
    for f in fields:
        low = f.lower()
        if token.lower() == low or (_base(token) == low and token.lower() != low):
            out.add(f)
    return out


def named_fields(text, fields):
    out = set()
    for token in _idents(text):
        out |= _names(token, fields)
    return out


def subjects(sentences, manifest):
    """For each sentence, the fields it is about (see module docstring)."""
    fields = [f["name"] for f in manifest["fields"]]
    lines = manifest["lines"]
    repeated = "repeat" in manifest
    result, last = [], {}
    for s in sentences:
        t = s["text"]
        subj = named_fields(t, fields)
        m = _ORD.search(t) if s["inside"] else None
        # With repeated cases the statement's line count includes the count
        # line; only an ordinal "of each test case" counts body lines.
        if m and (not repeated or _CASE.search(t)):
            w = m.group(1).lower()
            k = (len(lines) - 1 if w == "last" else 0 if w in ("only", "single") and len(lines) == 1
                 else _ORDINALS.get(w))
            if k is not None and k < len(lines):
                subj |= set(lines[k])
        if s["inside"] and _EVERY.search(t) and not repeated:
            subj |= set(fields)
        if not subj and s["inside"]:
            subj = set(last.get(s["para"], ()))
        if subj:
            last[s["para"]] = subj
        result.append(subj)
    return result


def _supports(statement, manifest, field, attr, quote):
    try:
        r = review_draft(statement, manifest, [{"field": field, "attribute": attr, "quote": quote}], [])
    except (ValueError, TypeError, KeyError):
        return False
    return r["checks"][0]["status"] == "literal_present_requires_semantic_review"


def _choice_blocks(statement):
    """Runs of consecutive Input lines that each start with one quoted token."""
    raw = statement.split("\n")
    lines = [x.strip() for x in raw]
    try:
        a = lines.index("Input")
        b = a + 1 + lines[a + 1:].index("Output")
    except ValueError:
        return []
    blocks, run = [], []
    for i in range(a + 1, b + 1):
        if i < b and re.match(r'"[!-~]+?"\s*\(without quotes\)', lines[i]):
            run.append(raw[i])
            continue
        if len(run) >= 2:
            blocks.append("\n".join(run))
        run = []
    return blocks


def _chains(text):
    # R6: a sign set apart from its number ("( - 10^9 <= a", "; - 5 <= b") is still that
    # number's sign; read without it, the lower bound became +10^9 and every published sample
    # was illegal. Only after an opening bracket, a comma or semicolon, or a comparison: a dash
    # that opens a line or a sentence is a bullet ("- 1 <= n <= 100"), not a sign.
    # A dash that opens a source line is a bullet even after a line ending in ";" or ",",
    # which the normal form joins: it is blanked before the lines are joined.
    text = re.sub(r"(?m)^([ \t]*)[-−–](?=[ \t]+\d)", r"\1 ", text)
    flat = re.sub(r"([(\[,;≤<≥>=]\s*)-\s+(?=\d)", r"\1-", norm(text))
    from .v4_clause_coverage import mask_groups
    masked = mask_groups(flat)
    return _chain(masked)


def _closed_chains(text, fields, lists=()):
    """[(field, low, high)] for closed numeric chains whose middle names the field."""
    out = []
    for terms, ops in _chains(text):
        if len(terms) != 3 or any(op not in ("≤", "<") for op in ops):
            continue
        (_, lo), (_, mid), (_, hi) = terms
        # R7: a bound written as exact arithmetic (10^6 - 1, 2^31 - 1) is that number (938B).
        if _numeric(lo) is None or _numeric(hi) is None:
            continue
        low, high = _value(lo), _value(hi)
        if low is None or high is None:
            continue
        low += ops[0] == "<"
        high -= ops[1] == "<"
        for member in mid.split(GROUP_SEP):
            f = _single_field(member, fields, lists)
            if f:
                out.append((f, low, high))
    return out


def _counted_noun(sentence, name):
    """The noun that `name` counts in its defining sentence ("n ... the number of cards")."""
    m = re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])[^.;]*?\bthe (?:number|count|amount|quantity) of (?:the )?([A-Za-z]{3,})", sentence, re.I)
    return m.group(1).lower() if m else None


def _mentions(text, noun):
    stem = noun[:-1] if noun.endswith("s") else noun
    return re.search(r"\b" + re.escape(stem) + r"s?\b", text, re.I) is not None


def cite_counted_length(statement, manifest, sentences, subj):
    """A list whose line describes the things an earlier integer counts has that length.

    "n (1 <= n <= 1000) - the number of cards" + "the second line contains the
    numbers on the cards": the length of the list is n, cited by n's sentence.
    """
    added = []
    for f in manifest["fields"]:
        g = f.get("length_from")
        if f.get("kind") != "ints" or type(g) is not str:
            continue
        defining = [s["text"] for s in sentences if s["inside"] and _counted_noun(s["text"], g)]
        if len(defining) != 1:
            continue
        noun = _counted_noun(defining[0], g)
        own = [s["text"] for s, about in zip(sentences, subj) if s["inside"] and f["name"] in about and s["text"] != defining[0]]
        if own and any(_mentions(t, noun) for t in own) and quote_in_source(defining[0], statement):
            added.append({"field": f["name"], "attribute": "length_from", "quote": defining[0]})
    return added


_OP_NAME = {"\u2264": "le", "<": "lt", "\u2265": "ge", ">": "gt"}
_OP_FLIP = {"le": "ge", "lt": "gt", "ge": "le", "gt": "lt"}


_INDEXED = re.compile(r"[A-Za-z]+(?:_\{?[A-Za-z0-9]{1,3}\}?|[ij]|\d{1,2})'*")


def _single_field(term, fields, lists=()):
    """The one field a whole chain term names (n, a_i, |s|), else None.

    An indexed element (w_i) that names no field is the only list of the
    sentence's line when there is exactly one (`lists`): models name lists
    descriptively ("weights") while the source writes w_i.
    """
    idents = _idents(term.strip("|() "))
    if len(idents) != 1 or _NUM_FULL.match(term):
        return None
    if not re.fullmatch(_ID, term.strip("|() ")):
        return None  # R7: n-1, 2k, n+m are expressions of a field, not the field (1081C)
    found = _names(idents[0], fields, math=True)
    if not found and len(lists) == 1 and _INDEXED.fullmatch(idents[0]) and not _names(_base(idents[0]), fields):
        return next(iter(lists))
    return next(iter(found)) if len(found) == 1 else None


_OFFSET_TERM = re.compile(r"\s*(\|?[A-Za-z][A-Za-z0-9]*(?:_\{[^{}\s]{1,12}\}|_[A-Za-z0-9]{1,6})?'*\|?)\s*(?:([+-])\s*(\d{1,18}))?\s*")


def _offset_field(term, fields, lists=()):
    """R7: (field, constant) when a chain term is exactly one field plus or minus an
    integer ("n", "n-1", "n + 2"); None for anything else ("2n", "n/2", "n·m")."""
    m = _OFFSET_TERM.fullmatch(term.strip("() "))
    if not m:
        return None
    field = _single_field(m.group(1), fields, lists)
    if not field:
        return None
    return field, (int(m.group(3)) * (-1 if m.group(2) == "-" else 1)) if m.group(2) else 0


def _line_lists(manifest, about):
    return {n for n in about for f in manifest["fields"] if f["name"] == n and f.get("kind") == "ints"}


def symbol_aliases(statement, manifest):
    """{source symbol: list field} for indexed elements (w_i, w1) that name no
    field and appear in a sentence about exactly one list's line."""
    sentences = source_sentences(statement)
    if not sentences:
        return {}
    fields = [f["name"] for f in manifest["fields"]]
    found = {}
    for s, about in zip(sentences, subjects(sentences, manifest)):
        lists = _line_lists(manifest, about)
        if not s["inside"] or len(lists) != 1:
            continue
        for token in _idents(s["text"]):
            if _INDEXED.fullmatch(token) and not _names(token, fields) and not _names(_base(token), fields):
                found.setdefault(_base(token), set()).update(lists)
    return {k: next(iter(v)) for k, v in found.items() if len(v) == 1}


def chain_links(text, fields):
    """[(left term, op, right term)] of every adjacent pair in the source chains."""
    out = []
    for terms, ops in _chains(text):
        for (_, a), op, (_, b) in zip(terms, ops, terms[1:]):
            out.append((a, op, b))
    return out


def chain_fields(text, fields, lists=()):
    """Fields named by a chain term next to a number ("2 <= n <= m <= 50": n and m)."""
    out = set()
    for a, op, b in chain_links(text, fields):
        for x, y in ((a, b), (b, a)):
            if _numeric(y) is not None:
                for member in x.split(GROUP_SEP):
                    f = _single_field(member, fields, lists)
                    if f:
                        out.add(f)
    return out


_DESCR = re.compile(r"\s[\u2014\u2013]\s|\s--?\s")
_LEN_OF = re.compile(r"^(?:the |its )?(?:length|size) of (?:the |this |given |each |a )?([A-Za-z]{3,})", re.I)
_ELLIPSIS = r"(?:\\?l?dots|\\cdots|\u2026|\.\.\.)"
_WRITTEN_ORDER = re.compile(r"\b([A-Za-z])_?\{?1\}?\s*([\u2264<\u2265>])\s*\1_?\{?2\}?\s*([\u2264<\u2265>])\s*" + _ELLIPSIS
                            + r"\s*([\u2264<\u2265>])\s*\1_?\{?[A-Za-z]\w*\}?(?![\w{])")
_OF_LENGTH = re.compile(r"\b(string|word|password|name)\b(?:\s+[A-Za-z]\w{0,3})?,?\s+of\s+length\s+(?:exactly\s+)?([A-Za-z]\w{0,3})\b", re.I)
_CONSISTING = re.compile(r"\b(string|word|password|name)\b(?:\s+[A-Za-z]\w{0,3})?,?\s+(?:that\s+)?(?:consisting|consists|composed|made up)\s+of\s+(?:exactly\s+)?"
                         r"([A-Za-z]\w{0,3})\s+(?:[\w'-]+\s+){0,4}?(?:letters|characters|symbols|digits)\b", re.I)
_WORD_NOUNS = {"string", "word", "name", "password", "text", "message"}
_LIST_NOUNS = {"array", "sequence", "list", "permutation"}


def described_lengths(sentences, manifest):
    """[(integer field, noun, sentence)] for "n (...) - the length of the string".

    Several names before the dash are paired with the descriptions after it by
    position ("n and k - the length of the string and the number of changes").
    """
    ints = [f["name"] for f in manifest["fields"] if f.get("kind") == "int"]
    out = []
    for s in sentences:
        if not s["inside"]:
            continue
        parts = _DESCR.split(s["text"], 1)
        if len(parts) != 2:
            continue
        left, right = parts
        names = []
        for token in _idents(left):
            for f in sorted(_names(token, ints)):
                if f not in names:
                    names.append(f)
        descs = [x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", right.strip().rstrip(".")) if x.strip()]
        pairs = [(names[0], right.strip())] if len(names) == 1 else list(zip(names, descs)) if len(names) == len(descs) else []
        for g, d in pairs:
            m = _LEN_OF.match(d)
            if m:
                out.append((g, m.group(1).lower(), s["text"]))
    # DE-18: "a string s, consisting of n uppercase English letters" states the length too.
    for s in sentences:
        if not s["inside"]:
            continue
        for m in list(_CONSISTING.finditer(s["text"])) + list(_OF_LENGTH.finditer(s["text"])):
            g = [f for f in sorted(_names(m.group(2), ints))]
            if len(g) == 1 and (g[0], m.group(1).lower(), s["text"]) not in out:
                out.append((g[0], m.group(1).lower(), s["text"]))
    return out


def _length_target(manifest, g, noun):
    """The one word (string-like noun) or list field whose length the noun names."""
    stem = noun[:-1] if noun.endswith("s") else noun
    # Only a noun that names a string or an array; "the length of the street" is a value.
    kind = "word" if stem in _WORD_NOUNS else "ints" if stem in _LIST_NOUNS else None
    if kind is None:
        return None
    found = [f for f in manifest["fields"] if f["name"] != g and f.get("kind") == kind
             and not any(k in f for k in ("choices", "decimal_min", "length"))]
    return found[0] if len(found) == 1 else None


def length_gaps(statement, manifest):
    """Described lengths that no field represents: they block (DE-16)."""
    gaps = []
    for g, noun, text in described_lengths(source_sentences(statement), manifest):
        target = _length_target(manifest, g, noun)
        if target is not None and target.get("length_from") != g:
            gaps.append("Not represented: \u00ab%s\u00bb (%s is the length of the %s: set length_from: %s on %s)" % (text[:200], g, noun, g, target["name"]))
    gaps.extend(positional_length_gaps(statement, manifest))
    return gaps


_POSITIONAL = r"\b(?:i|j|k)-?th\s+(?:character|letter|symbol|digit)\b|\b(?:character|letter|symbol|digit)\s+(?:at|in)\s+(?:the\s+)?position\s+(?:i|j|k)\b"
# "<g> ... the number of <nouns>", "there are <g> <nouns>", "the number of <nouns> <g>"
_COUNT_FORMS = (r"(?<![A-Za-z0-9_])%s\b[^.;\n]{0,40}?\bthe\s+(?:total\s+)?number\s+of\s+([a-z]+s)\b",
                r"\bthere\s+(?:are|were|will\s+be)\s+%s\s+([a-z]+s)\b",
                r"\bthe\s+(?:total\s+)?number\s+of\s+([a-z]+s)\s*,?\s*%s(?![A-Za-z0-9_])")
# Counts of characters, lines or values say nothing about one character per item.
_GENERIC_NOUNS = {"letters", "characters", "symbols", "digits", "lines", "integers", "numbers",
                  "words", "strings", "tokens", "queries", "operations", "test", "tests", "cases", "elements"}


def _noun_forms(noun):
    stems = {noun}
    if noun.endswith("ies"):
        stems.add(noun[:-3] + "y")
    elif noun.endswith("es"):
        stems.update({noun[:-2], noun[:-1]})
    elif noun.endswith("s"):
        stems.add(noun[:-1])
    return r"\b(?:%s)\b" % "|".join(sorted(map(re.escape, stems), key=len, reverse=True))


def _sample_lengths_agree(statement, manifest, word, count):
    """False only when a published sample shows |word| != count (then the rule does not apply)."""
    try:
        from .problem_engine_v3 import extract_samples
        from .v4_contracts import parse_stdin
        samples = extract_samples(statement)
    except Exception:
        return True
    for sample in samples or []:
        try:
            case = parse_stdin(manifest, sample["stdin"])
        except Exception:
            continue
        if type(case.get(word)) is str and type(case.get(count)) is int and len(case[word]) != case[count]:
            return False
    return True


def positional_length_gaps(statement, manifest):
    """R6 (replaces a template gate): a string whose characters stand one-to-one for counted
    items ("n - the number of stones" ... "string s represents the colors of the stones ...
    the i-th character of s ...") has length n. Without length_from the generator and parser
    would accept strings of any length, so the draft stays with review."""
    sentences = [s["text"] for s in source_sentences(statement) if s["inside"]]
    fields = manifest.get("fields", [])
    words = [f for f in fields if f.get("kind") == "word" and f.get("length_from") is None]
    all_words = [f for f in fields if f.get("kind") == "word"]
    counts = [f["name"] for f in fields if f.get("kind") == "int"]
    gaps = []
    for f in words:
        name = r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(f["name"])
        # With a single string in the input, "the string" / "this string" refers to it.
        alias = r"|\b(?:a|the|this|that|given)\s+(?:string|line)\b" if len(all_words) == 1 else ""
        about = [t for t in sentences if re.search(name + alias, t, re.I if alias else 0)]
        # "string s of length n": the length is stated outright.
        stated = None
        for g in counts:
            pattern = r"\b(?:string|word|line)\s+%s\s+(?:of|with)\s+(?:the\s+)?length\s+(?:exactly\s+)?%s(?![A-Za-z0-9_])" % (re.escape(f["name"]), re.escape(g))
            stated = next((t for t in sentences if re.search(pattern, t, re.I)), None)
            if stated:
                gaps.append("Not represented: «%s» (%s has length %s: set length_from: %s on %s)" % (stated[:200], f["name"], g, g, f["name"]))
                break
        if stated:
            continue
        indexed = r"(?<![A-Za-z0-9_])%s_\{?[ij]\}?(?![A-Za-z0-9_])" % re.escape(f["name"])
        if not any(re.search(_POSITIONAL, t, re.I) or re.search(indexed, t) for t in about):
            continue
        found = None
        for g in counts:
            for t in sentences:
                for form in _COUNT_FORMS:
                    m = re.search(form % re.escape(g), t, re.I)
                    if not m or m.group(1).lower() in _GENERIC_NOUNS:
                        continue
                    noun = _noun_forms(m.group(1).lower())
                    if any(u is not t and re.search(noun, u, re.I) for u in about) and _sample_lengths_agree(statement, manifest, f["name"], g):
                        found = (g, m.group(1).lower(), t)
                        break
                if found:
                    break
            if found:
                break
        if found:
            g, noun, t = found
            gaps.append("Not represented: «%s» (each character of %s stands for one of the %s counted by %s: set length_from: %s on %s)"
                        % (t[:200], f["name"], noun, g, g, f["name"]))
    return gaps


def chain_bounds(sentences, fields, lists_of=None):
    """{(field, min|max): {value}} from closed numeric chains naming the field."""
    found = {}
    for i, s in enumerate(sentences):
        if not s["inside"]:
            continue
        for f, low, high in _closed_chains(s["text"], fields, lists_of[i] if lists_of else ()):
            found.setdefault((f, "min"), set()).add(low)
            found.setdefault((f, "max"), set()).add(high)
    return found


def _word_length_bounds(sentences, subj, field):
    found = {}
    for s, about in zip(sentences, subj):
        t = s["text"]
        if field not in about or not s["inside"] or not _LENGTH.search(t) or _AGGREGATE.search(t):
            continue
        for m in _RANGE_NUM.finditer(t):
            found.setdefault("min", set()).add(_value(m.group(1)))
            found.setdefault("max", set()).add(_value(m.group(2)))
        for m in _CMP_NUM.finditer(t):
            found.setdefault("min" if _AT_LEAST.match(m.group(0)) else "max", set()).add(_value(m.group(1)))
    return {k: v for k, v in found.items() if None not in v}


def _list_size(field, fields):
    if type(field.get("length")) is int:
        return field["length"]
    parent = fields.get(field.get("length_from"), {})
    return parent.get("declared_max", parent.get("max")) if type(parent.get("max")) is int else None


_TOTAL = re.compile(r"\bsum of (?:the )?(?:values? (?:of )?|lengths? of )?([A-Za-z][A-Za-z0-9_]*)\b[^.;]*?\b(?:(?:over|for|in|among|across) (?:all|every|each of the)|overall) "
                    r"(?:test ?cases|sets of input data|testcases|cases|tests|queries)\b[^.;]*?"
                    r"(?:does not exceed|n't exceed|do not exceed|not exceed|is at most|is not greater than|\u2264)\s*([0-9][0-9 \u00b7^]*[0-9]|[0-9])", re.I)


_SCALAR_TOTAL = re.compile(r"\bsum of (?:the )?(?:values? (?:of )?)?([A-Za-z][A-Za-z0-9_]*)\b[^.;]*?"
                           r"(?:does not exceed|n't exceed|do not exceed|not exceed|is at most|is not greater than|\u2264)\s*([0-9][0-9 \u00b7^]*[0-9]|[0-9])", re.I)
_ONE_CASE = re.compile(r"\b(?:in|within|of) (?:one|a single|each|every) (?:test ?case|case|query)\b", re.I)
# R7: "their total length doesn't exceed 1000", "the sum of lengths of all strings is at most 10^5".
_TOTAL_LENGTH = re.compile(r"\b(?:(?:total|summary|combined|overall) length|sum of (?:the )?lengths?)\b[^.;]*?"
                           r"(?:does not exceed|n't exceed|do not exceed|not exceed|is at most|is not greater than|is not more than|≤)\s*"
                           r"([0-9][0-9 ·^]*[0-9]|[0-9])", re.I)


def _word_body_total(text, manifest):
    """R7: a repeated body of exactly one free word, and a sentence bounding the total length:
    (word, bound) for repeat.total; None otherwise."""
    body = manifest["fields"]
    if len(body) != 1 or body[0].get("kind") != "word" or "choices" in body[0] or "decimal_min" in body[0] or _ONE_CASE.search(text):
        return None
    m = _TOTAL_LENGTH.search(text)
    value = _value(m.group(1)) if m else None
    return (body[0]["name"], value) if type(value) is int and value >= 1 else None


def repeat_total(statement, manifest):
    """Set repeat.total from the one sentence that bounds a field's sum over all cases."""
    repeat = manifest.get("repeat")
    if type(repeat) is not dict or "total" in repeat:
        return []
    fields = [f["name"] for f in manifest["fields"]]
    found = set()
    scalars = {f["name"] for f in manifest["fields"] if f.get("kind") == "int"}
    for s in source_sentences(statement):
        text = norm(s["text"])
        for m in _TOTAL.finditer(text):
            named = _names(m.group(1), fields)
            value = _value(m.group(2))
            if len(named) == 1 and type(value) is int and value >= 1:
                found.add((next(iter(named)), value))
        # DE-19: in a multi-test input, the sum of a per-case integer (one value per
        # case) can only run over the cases: "the sum of values n does not exceed X".
        for m in _SCALAR_TOTAL.finditer(text):
            named = _names(m.group(1), fields) & scalars
            value = _value(m.group(2))
            if len(named) == 1 and type(value) is int and value >= 1 and not _ONE_CASE.search(text):
                found.add((next(iter(named)), value))
        word_total = _word_body_total(text, manifest)
        if word_total:
            found.add(word_total)
    if not found or len({of for of, _ in found}) != len(found) or len(found) > 4:
        return []  # nothing, or two different bounds for one field: leave it to review
    order = [f for f in fields if any(of == f for of, _ in found)]
    items = [{"of": of, "max": next(v for o, v in found if o == of)} for of in order]
    repeat["total"] = items[0] if len(items) == 1 else items
    return ["repeat.total set: the sum of %s over all test cases is at most %d (source guarantee)" % (x["of"], x["max"]) for x in items]


def _stated_orders(statement, manifest, sentences, subj, fields):
    """Order flags from an Input sentence about exactly one list (R4).

    "The given sequence is non-increasing", "sorted in non-decreasing order" or
    the neighbour form "a_i >= a_{i+1}" set descending/sorted on that list; a
    strict order also sets unique when the value range allows it. The list is
    the one list the sentence is about, else the list its indexed symbol names,
    else the only list of the draft when the sentence speaks of a sequence.
    Conflicting or negated statements change nothing.
    """
    notes, aliases = [], None
    for s, about in zip(sentences, subj):
        t = norm(s["text"])
        if not s["inside"] or _NOT_ORDER.search(t):
            continue
        words = {w for w in ("sorted", "descending") if dict(WORDS)[w].search(t)}
        if words == {"sorted", "descending"} and not re.search(r"non-?decreasing|increasing order|ascending", t, re.I):
            words = {"descending"}  # "sorted in non-increasing order"
        # R7: "a_{i-1} < a_i" states the same neighbour order as "a_i < a_{i+1}" (1851D).
        pairs = _PAIR_ORDER.findall(t) + _PAIR_ORDER_PREV.findall(t)
        flags = words | {"descending" if op in "≥>" else "sorted" for _, op in pairs}
        if len(flags) != 1:
            continue
        flag = flags.pop()
        strict = any(op in "<>" for _, op in pairs) or re.search(r"\bstrictly\b", t, re.I) is not None
        lists = _line_lists(manifest, about)
        if not lists and pairs:
            if aliases is None:
                aliases = symbol_aliases(statement, manifest)
            lists = ({aliases[x] for x, _ in pairs if x in aliases}
                     | {x for x, _ in pairs if fields.get(x, {}).get("kind") == "ints"})
        if not lists and _LIST_WORDS.search(t):
            only = [n for n, f in fields.items() if f.get("kind") == "ints"]
            lists = set(only) if len(only) == 1 else set()
        if len(lists) != 1:
            continue
        f = fields[next(iter(lists))]
        if f.get("descending" if flag == "sorted" else "sorted"):
            continue
        if not f.get(flag):
            f[flag] = True
            notes.append("%s.%s set: the source states the order of this list (%s)" % (f["name"], flag, s["text"][:80]))
        size = _list_size(f, fields)
        if (strict and not f.get("unique") and type(f.get("min")) is int and type(f.get("max")) is int
                and type(size) is int and f["max"] - f["min"] + 1 >= size):
            f["unique"] = True
            notes.append("%s.unique set: the stated order is strict" % f["name"])
    return notes


_NAMED_WORD_LENGTH = re.compile(r"\b(?:string|word)\s+([A-Za-z]\w{0,3})\s*,?\s+(?:of\s+length\s+|of\s+|consisting\s+of\s+|which\s+consists\s+of\s+)"
                                r"(?:exactly\s+)?([A-Za-z]\w{0,3})(?:\s+(?:[\w'-]+\s+){0,3}?(?:characters|letters|symbols|digits)\b|(?=\s*[.,;(]|\s+where\b))", re.I)


def _named_word_lengths(sentences, fields):
    """R5: "a string s of n characters" / "a string s of length n" names its word:
    s.length_from = n, its length bounds those of n. Several strings of one
    sentence or line each get their own (1921B shape: s and f of n characters).
    """
    notes = []
    for s in sentences:
        if not s["inside"]:
            continue
        for m in _NAMED_WORD_LENGTH.finditer(norm(s["text"])):
            words = [n for n in _names(m.group(1), list(fields), math=True) if fields[n].get("kind") == "word"]
            sizes = [n for n in _names(m.group(2), list(fields), math=True) if fields[n].get("kind") == "int"]
            if len(words) != 1 or len(sizes) != 1:
                continue
            w, g = fields[words[0]], fields[sizes[0]]
            if any(k in w for k in ("choices", "decimal_min", "length_from")) or g["min"] < 0:
                continue
            w["length_from"], w["min"], w["max"] = g["name"], g["min"], g.get("declared_max", g["max"])
            notes.append("%s.length_from set to %s: the source gives the string as %s" % (w["name"], g["name"], m.group(0)[:60]))
    return notes


def _stated_permutations(statement, manifest, sentences, subj, fields):
    """R5: "p is a permutation" about one list whose length is a field n:
    its values are exactly 1..n, each once (unique, min 1, max_from n).

    The list is the one the sentence names ("p", "p_1, ..., p_n") or the one
    list the sentence is about. "not a permutation" and lists without a
    length field change nothing.
    """
    notes, aliases = [], None
    for s, about in zip(sentences, subj):
        t = norm(s["text"])
        if not stated(dict(WORDS)["permutation"], t) or _NOT_ORDER.search(t):
            continue
        named = set()
        for token in _idents(t):
            named |= {n for n in _names(token, list(fields), math=True) if fields[n].get("kind") == "ints"}
        if not named:
            if aliases is None:
                aliases = symbol_aliases(statement, manifest)
            named = {aliases[_base(x)] for x in _idents(t) if _base(x) in aliases}
        lists = named or _line_lists(manifest, about)
        if len(lists) != 1:
            continue
        f = fields[next(iter(lists))]
        size = fields.get(f.get("length_from"), {})
        if size.get("kind") != "int" or "max_from_factor" in f or f.get("min_from"):
            continue
        if f.get("unique") and f.get("min") == 1 and f.get("max_from") == size["name"]:
            continue
        f.update(unique=True, min=1, max_from=size["name"], max=size.get("declared_max", size["max"]))
        notes.append("%s read as a permutation of 1..%s: the source says so (unique, min 1, max_from %s)" % (f["name"], size["name"], size["name"]))
    return notes


def correct(statement, manifest):
    """Replace unsupported values by explicit source values. Returns notes."""
    sentences = source_sentences(statement)
    if not sentences:
        return []
    fields = {f["name"]: f for f in manifest["fields"]}
    subj = subjects(sentences, manifest)
    notes = repeat_total(statement, manifest)
    lists_of = [_line_lists(manifest, about) for about in subj]
    chains = chain_bounds(sentences, list(fields), lists_of)
    # DE-18: a field the source calls an integer and bounds by value is an
    # integer, even when the model wrote it as a string of digits (n <= 10^14).
    for name, f in fields.items():
        if (f.get("kind") == "word" and f.get("alphabet") and set(f["alphabet"]) <= set("0123456789")
                and not any(k in f for k in ("choices", "decimal_min", "length_from", "separator", "required_groups", "exclude_repeated_token"))
                and len(chains.get((name, "min"), ())) == 1 and len(chains.get((name, "max"), ())) == 1
                and any(s["inside"] and re.search(r"\bintegers?\b[^.;]*?(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), s["text"])
                        for s in sentences)):
            low, high = next(iter(chains[(name, "min")])), next(iter(chains[(name, "max")]))
            f.clear()
            f.update(name=name, kind="int", min=low, max=high)
            notes.append("%s read as an integer %d..%d: the source calls it an integer and bounds its value" % (name, low, high))
    # DE-18: a written-out order "a_1 <= a_2 <= ... <= a_n" is the list's order flag.
    for s in sentences:
        if not s["inside"]:
            continue
        for m in _WRITTEN_ORDER.finditer(norm(s["text"])):
            f = fields.get(m.group(1))
            ops = {m.group(2), m.group(3), m.group(4)}
            if not f or f.get("kind") != "ints" or len(ops) != 1:
                continue
            op = ops.pop()
            flag = "sorted" if op in ("\u2264", "<") else "descending"
            if f.get("sorted" if flag == "descending" else "descending"):
                continue
            if not f.get(flag):
                f[flag] = True
                notes.append("%s.%s set: the source writes the order %s" % (m.group(1), flag, m.group(0)))
            if op in ("<", ">") and not f.get("unique"):
                f["unique"] = True
                notes.append("%s.unique set: the written order is strict" % m.group(1))
    notes += _stated_orders(statement, manifest, sentences, subj, fields)
    notes += _stated_permutations(statement, manifest, sentences, subj, fields)
    notes += _named_word_lengths(sentences, fields)
    notes += _stated_grid(manifest, sentences, fields)
    # R5: "k < n·m" bounds k by the product of the two declared maxima.
    for name, f in fields.items():
        if f.get("kind") != "int":
            continue
        bounds = {product_bound(s["text"], name, fields) for s in sentences if s["inside"]} - {None}
        if len(bounds) == 1 and f.get("max") != next(iter(bounds)) and next(iter(bounds)) >= f["min"]:
            notes.append("%s.max %s replaced by %d: the source bounds it by a product of two fields" % (name, f.get("max"), next(iter(bounds))))
            f["max"] = next(iter(bounds))
    # R5: a character matrix stores indices into its alphabet; its bounds follow from it.
    for f in fields.values():
        if (f.get("kind") == "matrix" and type(f.get("alphabet")) is str and f["alphabet"]
                and (f.get("min"), f.get("max")) != (0, len(f["alphabet"]) - 1)):
            notes.append("%s index bounds %s..%s replaced by 0..%d: the positions of its %d-character alphabet"
                         % (f["name"], f.get("min"), f.get("max"), len(f["alphabet"]) - 1, len(f["alphabet"])))
            f["min"], f["max"] = 0, len(f["alphabet"]) - 1
    for (name, attr), values in sorted(chains.items()):
        f = fields[name]
        if (len(values) != 1 or f.get("kind") not in ("int", "ints", "word") or "decimal_min" in f
                or "choices" in f or (attr + "_from") in f or "max_from_factor" in f):
            continue
        value = next(iter(values))
        if f.get(attr) != value and type(f.get(attr)) is int:
            notes.append("%s.%s %s replaced by %s: the source inequality naming %s" % (name, attr, f[attr], value, name))
            f[attr] = value
    for name, f in fields.items():
        if f.get("kind") != "word" or "choices" in f or "decimal_min" in f:
            continue
        for attr, values in _word_length_bounds(sentences, subj, name).items():
            if (name, attr) in chains or len(values) != 1 or type(f.get(attr)) is not int:
                continue
            value = next(iter(values))
            if f[attr] != value:
                notes.append("%s.%s %s replaced by %s: the source length bound of this line" % (name, attr, f[attr], value))
                f[attr] = value
    order = [f["name"] for f in manifest["fields"]]
    from_source = []  # R7: relations this loop took from source chains
    for s, lists in zip(sentences, lists_of):
        if not s["inside"]:
            continue
        for terms, ops in _chains(s["text"]):
            # "1 <= w_i <= n": every element is bounded by an earlier integer.
            if len(terms) == 3 and all(op == "\u2264" for op in ops) and _numeric(terms[0][1]) is not None:
                lst = _single_field(terms[1][1], order, lists)
                # R7: "w_i <= n-1" is not bounded by n itself; only a plain field name is.
                par = _single_field(terms[2][1], order) if _offset_field(terms[2][1], order) == (_single_field(terms[2][1], order), 0) else None
                if (lst and par and fields[lst].get("kind") == "ints" and fields[par].get("kind") == "int"
                        and order.index(par) < order.index(lst) and "max_from" not in fields[lst]
                        and "max_from_factor" not in fields[lst] and _value(terms[0][1]) is not None):
                    f, p = fields[lst], fields[par]
                    f["max_from"], f["min"], f["max"] = par, _value(terms[0][1]), p.get("declared_max", p["max"])
                    notes.append("%s.max_from set to %s: the source bounds every element by %s" % (lst, par, par))
            # "2 <= n <= m <= 50": a relation between two integer fields.
            # R5: a group on one side relates each member ("1 <= a, b <= n": a <= n, b <= n).
            pairs = [(x, op, y) for (_, a), op, (_, b) in zip(terms, ops, terms[1:])
                     for x in a.split(GROUP_SEP) for y in b.split(GROUP_SEP)
                     if GROUP_SEP not in a or GROUP_SEP not in b]
            for a, op, b in pairs:
                # R7: a term may be a field plus a constant ("k <= n-1"); the relation keeps it as offset.
                (left, a_off), (right, b_off) = _offset_field(a, order) or (None, 0), _offset_field(b, order) or (None, 0)
                if (not left or not right or left == right or op not in _OP_NAME
                        or fields[left].get("kind") != "int" or fields[right].get("kind") != "int"):
                    continue
                name = _OP_NAME[op]
                offset = a_off - b_off  # (left + a_off) op (right + b_off)  <=>  left + offset op right
                if order.index(left) > order.index(right):
                    left, right, name, offset = right, left, _OP_FLIP[name], -offset
                rel = manifest.get("relations") or []
                wanted = {"left": left, "op": name, "right": right, **({"offset": offset} if offset else {})}
                # One canonical form (with offset) is written; a relation of the draft with the same
                # exact normal form ("n gt k" for "k <= n-1") is the same relation and stays.
                from .v4_clause_coverage import relation_form
                if any(type(r) is dict and relation_form(r) == relation_form(wanted) for r in rel):
                    continue
                # R7: a model relation between the same two fields that the source contradicts
                # (k <= n where the source says k <= n-1) is replaced by the source's own.
                candidate = [r for r in rel if not (type(r) is dict and (r.get("left"), r.get("right")) == (left, right)
                                                    and r.get("op") != "ne" and r not in from_source)] + [wanted]
                # Only a relation the draft can still satisfy is added; otherwise
                # the clause stays unmapped and is fed back as before.
                try:
                    # R7: values the relations leave without a legal completion ("a > b" with
                    # 1 <= a, b: a = 1) are only avoided by generation (generation_bounds).
                    from .v4_domain_proof import generation_bounds
                    generation_bounds([f for f in manifest["fields"] if f.get("kind") != "edges"], candidate)
                except (ValueError, TypeError, KeyError):
                    continue
                manifest["relations"] = candidate
                from_source.append(wanted)
                notes.append("relation %s %s %s%s added: the source chain compares them" % (left, name, right, " offset %+d" % offset if offset else ""))
    for g, noun, _ in described_lengths(sentences, manifest):
        target = _length_target(manifest, g, noun)
        if target is None or "length_from" in target or fields[g].get("kind") != "int":
            continue
        target["length_from"] = g
        if target["kind"] == "word":
            target["min"], target["max"] = fields[g]["min"], fields[g].get("declared_max", fields[g]["max"])
            target.pop("declared_max", None)
        notes.append("%s.length_from set to %s: the source describes %s as the length of the %s" % (target["name"], g, g, noun))
    for (s, about) in zip(sentences, subj):
        # R7: "No two prizes are located at the same position" says the same as "distinct",
        # never "no two adjacent ..." (938B).
        two = no_two(norm(s["text"])) if s["inside"] else None
        # "the values are never repeated" states distinct values too (not under "not guaranteed").
        from .v4_clause_coverage import _INPUT_WIDE
        if (s["inside"] and _INPUT_WIDE.search(s["text"]) and not named_fields(norm(s["text"]), list(fields))
                and sum(1 for f in fields.values() if f.get("kind") == "ints") > 1):
            continue  # checker round 5: "all numbers in the input are distinct" is not one list's unique
        distinct = s["inside"] and (stated(_UNIQUE, norm(s["text"])) is not None or
                                    (REPEAT_NEG.search(norm(s["text"])) is not None and not _NOT_GUARANTEED.search(norm(s["text"]))))
        if not s["inside"] or not (distinct or two):
            continue
        # Checker R1: "no two X are equal" sets unique only on an integer list, never for text
        # items, and only on the list the sentence names when it names one.
        if not distinct and _STRINGY.search(two.group("noun")):
            continue
        lists = [n for n in about if fields[n].get("kind") == "ints" and not fields[n].get("unique")]
        if not distinct:
            named = named_fields(norm(s["text"]), list(fields))
            if named:
                lists = [n for n in lists if n in named]
        if len(lists) != 1:
            continue
        f = fields[lists[0]]
        size = _list_size(f, fields)
        if type(f.get("min")) is int and type(f.get("max")) is int and type(size) is int and f["max"] - f["min"] + 1 >= size:
            f["unique"] = True
            notes.append("%s.unique set: the source says its values are distinct" % f["name"])
    notes += _distinct_scalars(sentences, manifest, fields)
    notes += _stated_char_counts(sentences, fields)
    notes += _stated_value_sets(statement, manifest, sentences, fields)
    notes += _stated_row_relations(manifest, sentences)
    notes += _stated_record_orders(manifest, sentences)
    return notes


_ORDER_WORDS = re.compile(r"\b(?:(non-?decreasing|non-?increasing)|(?:strictly\s+)?(increasing|decreasing|ascending|descending)\s+order|"
                          r"(chronological)\s+order)\b", re.I)


_EXPR_TOKEN = re.compile(r"\s*(?:(\d+\s*·\s*10\s*\^\s*\d+|10\s*\^\s*\d+|\d+)|([A-Za-z][A-Za-z0-9_]*)|([-+*/·()]))")
_EXPR_OPS = {"≤": "le", "<": "lt", "≥": "ge", ">": "gt", "=": "eq", "≠": "ne"}


def _expression(text, scalars):
    """R7: the expression a chain term writes over integer scalars (+, -, ·/*, parentheses,
    and one top-level quotient a/b read exactly as a ratio); None for anything else."""
    tokens, pos = [], 0
    text = text.strip()
    while pos < len(text):
        m = _EXPR_TOKEN.match(text, pos)
        if not m or m.end() == pos:
            return None
        pos = m.end()
        if m.group(1):
            v = _value(m.group(1))
            if v is None:
                return None
            tokens.append(("num", v))
        elif m.group(2):
            if m.group(2) not in scalars:
                return None
            tokens.append(("ref", m.group(2)))
        else:
            tokens.append(("op", m.group(3).replace("·", "*")))
    depth, slashes = 0, []
    for i, (k, v) in enumerate(tokens):
        depth += (v == "(") - (v == ")") if k == "op" else 0
        if k == "op" and v == "/":
            if depth:
                return None
            slashes.append(i)
    if len(slashes) > 1:
        return None
    if slashes:
        a, b = _parse_sum(tokens[:slashes[0]]), _parse_sum(tokens[slashes[0] + 1:])
        return {"ratio": [a, b]} if a is not None and b is not None else None
    return _parse_sum(tokens)


def _parse_sum(tokens):
    out, rest = _parse_product(tokens)
    while out is not None and rest and rest[0] in (("op", "+"), ("op", "-")):
        op, (right, rest) = rest[0][1], _parse_product(rest[1:])
        if right is None:
            return None
        out = {"add": [out, right]} if op == "+" else {"sub": [out, right]}
    return out if out is not None and not rest else None


def _parse_product(tokens):
    out, rest = _parse_atom(tokens)
    while out is not None and rest and rest[0] == ("op", "*"):
        right, rest = _parse_atom(rest[1:])
        if right is None:
            return None, rest
        out = {"mul": [out, right]}
    return out, rest


def _parse_atom(tokens):
    if not tokens:
        return None, tokens
    k, v = tokens[0]
    if k == "num":
        return v, tokens[1:]
    if k == "ref":
        return {"ref": v}, tokens[1:]
    if (k, v) == ("op", "("):
        depth = 0
        for i, (kk, vv) in enumerate(tokens):
            depth += (vv == "(") - (vv == ")") if kk == "op" else 0
            if depth == 0:
                inner = _parse_sum(tokens[1:i])
                return inner, tokens[i + 1:]
    return None, tokens


def stated_expressions(statement, manifest, declared=(), quotes=()):
    """R7: "n + m != 0", "n/k <= 10^5", "k1 + k2 <= 10^3": a comparison in an Input sentence
    whose one side combines integer scalars of one body becomes the exact constraint it
    writes, quoted by that comparison. Totals over test cases and anything the small
    grammar cannot read exactly are left alone, and so is a comparison that a constraint of
    the draft already quotes (coverage then judges that constraint). Returns [{"predicate", "quote"}]."""
    from .v4_clause_coverage import _expression_bound, _ACROSS_CASES
    from .v4_domain_constraints import field_env
    from .v4_domain_expr import compile_pred, ExprError
    scalars = {f["name"] for f in manifest["fields"] if f.get("kind") == "int"}
    found, seen = [], {json.dumps(p, sort_keys=True) for p in declared}
    quoted = [norm(q) for q in quotes if type(q) is str and q.strip()]
    for s in source_sentences(statement):
        if not s["inside"] or _AGGREGATE.search(s["text"]) or _ACROSS_CASES.search(s["text"]):
            continue
        for terms, ops in _chains(s["text"]):
            for (_, a), op, (_, b) in zip(terms, ops, terms[1:]):
                if op not in _EXPR_OPS or GROUP_SEP in a + b:
                    continue
                numeric = [x for x in (a, b) if _NUM_FULL.match(x)]
                other = b if numeric and numeric[0] == a else a
                if not (_expression_bound(op, other) if numeric else (_expression_bound(op, a) or _expression_bound(op, b))):
                    continue
                if not numeric and _offset_field(a, sorted(scalars)) and _offset_field(b, sorted(scalars)):
                    continue  # "k <= n - 1" between two fields is a relation with an offset
                left, right = _expression(a, scalars), _expression(b, scalars)
                if left is None or right is None or (type(left) is dict and "ratio" in left and type(right) is dict and "ratio" in right):
                    continue
                if any("%s %s %s" % (a, op, b) in q or (a in q and b in q and op in q) for q in quoted):
                    continue
                predicate = {_EXPR_OPS[op]: [left, right]}
                key = json.dumps(predicate, sort_keys=True)
                if key in seen:
                    continue
                try:
                    if compile_pred(predicate, field_env(manifest["fields"])).decide() == "never":
                        continue
                except (ExprError, KeyError, TypeError, ValueError):
                    continue
                seen.add(key)
                found.append({"predicate": predicate, "quote": "%s %s %s" % (a, op, b)})
    return found


def stated_record_orders(statement, manifest):
    """R7: _stated_record_orders for a draft whose record block a structural repair made."""
    sentences = source_sentences(statement)
    return (_stated_row_relations(manifest, sentences) + _stated_record_orders(manifest, sentences)) if sentences else []


def _stated_row_relations(manifest, sentences):
    """R7: a chain over the columns of one record block ("1 <= l_i <= r_i <= n").

    Two columns compared in the chain get a row relation (with its constant); a column
    followed by an earlier integer through <= / < only gets max_from (min_from for >= / >),
    which the chain implies. Only what the proof admits is added; nothing is removed.
    Checker 2: both columns must carry the same plain index (l_i, r_i); a shifted index
    ("r_i < l_{i+1}") relates two different rows and is never read as a row relation."""
    from .v4_records import validate_order
    from .v4_domain_proof import generation_bounds
    from .v4_clause_coverage import row_term
    blocks = [f for f in manifest["fields"] if f.get("kind") == "records"]
    notes = []
    order = [f["name"] for f in manifest["fields"]]
    for block in blocks:
        cols = {c["name"]: c for c in block["columns"]}
        names = list(cols)
        scalars = [n for n in order[:order.index(block["name"])] if next(f for f in manifest["fields"] if f["name"] == n).get("kind") == "int"]
        for s in sentences:
            if not s["inside"]:
                continue
            for terms, ops in _chains(s["text"]):
                if any(GROUP_SEP in t for _, t in terms):
                    continue
                sides = []
                for _, t in terms:
                    col = row_term(t, names)
                    sides.append((col[0], col[2], col[1]) if col else (lambda x: (x[0], x[1], None) if x and x[0] in scalars else None)(_offset_field(t, scalars)))
                # A column term written with anything but a plain index (l_{i+1}) stops the reading.
                if any(side is None and re.search(r"_\{?[^{}\s]*[ij]\s*[-+]", t) for side, (_, t) in zip(sides, terms)):
                    continue
                if sum(1 for x in sides if x and x[0] in cols) < 1:
                    continue
                trial = {**block, "columns": [dict(c) for c in block["columns"]], **({"relations": list(block["relations"])} if "relations" in block else {})}
                tcols = {c["name"]: c for c in trial["columns"]}
                changed = []
                for i in range(len(terms) - 1):
                    a, b, op = sides[i], sides[i + 1], ops[i]
                    if a and b and a[0] in cols and b[0] in cols and a[0] != b[0] and op in _OP_NAME and a[2] == b[2]:
                        left, right, name, off = a[0], b[0], _OP_NAME[op], a[1] - b[1]
                        if names.index(left) > names.index(right):
                            left, right, name, off = right, left, _OP_FLIP[name], -off
                        rel = {"left": left, "op": name, "right": right, **({"offset": off} if off else {})}
                        if rel not in trial.get("relations", []):
                            trial.setdefault("relations", []).append(rel)
                            changed.append("%s %s %s" % (left, name, right))
                # A column bounded by a later-written scalar through a monotone run of the chain.
                for i, a in enumerate(sides):
                    if not a or a[0] not in cols or a[1]:
                        continue
                    for j in range(len(sides)):
                        if j == i or not sides[j] or sides[j][0] not in scalars or sides[j][1]:
                            continue
                        between = ops[min(i, j):max(i, j)]
                        upward = all(o in ("≤", "<") for o in between)
                        downward = all(o in ("≥", ">") for o in between)
                        key = ("max_from" if j > i else "min_from") if upward else ("min_from" if j > i else "max_from") if downward else None
                        c = tcols[a[0]]
                        if key and key not in c:
                            p = next(f for f in manifest["fields"] if f["name"] == sides[j][0])
                            c[key] = p["name"]
                            if key == "max_from" and c["max"] > p.get("declared_max", p["max"]):
                                c["max"] = p.get("declared_max", p["max"])
                            if key == "max_from" and "declared_max" in p and c["max"] > max(c["min"], p["max"]):
                                # Like scale_to_capacity: the column follows the capped size; its source value is kept.
                                c.setdefault("source_max", c["max"])
                                c["max"] = max(c["min"], p["max"])
                            changed.append("%s.%s %s" % (a[0], key, p["name"]))
                if not changed:
                    continue
                trial["min"], trial["max"] = min(c["min"] for c in trial["columns"]), max(c["max"] for c in trial["columns"])
                try:
                    validate_order(trial)
                    generation_bounds([trial if f is block else f for f in manifest["fields"] if f.get("kind") != "edges"], manifest.get("relations") or [])
                except (ValueError, TypeError, KeyError):
                    continue
                block.clear()
                block.update(trial)
                cols = {c["name"]: c for c in block["columns"]}
                notes.append("%s: %s from the source chain %s" % (block["name"], ", ".join(changed), s["text"][:80]))
    return notes


def prune_unstated(statement, manifest):
    """R7: remove optional guarantees a draft declares but no source sentence states.

    A small model copies the examples of its instructions ("a_i is either zero or odd")
    into unrelated drafts; such a guarantee makes the domain narrower than the statement.
    It is kept only when an Input (or guarantee) sentence states it in the words its
    literal check accepts; the source rules below add it back where the statement says it.
    Returns notes."""
    from .v4_draft_review import allowed_stated, counts_stated
    sentences = [s["text"] for s in source_sentences(statement)]
    text = " ".join(norm(s) for s in sentences)
    notes = []
    def drop(holder, key, what):
        holder.pop(key, None)
        notes.append("%s removed: no source sentence states it" % what)
    for f in manifest.get("fields", []):
        if type(f) is not dict:
            continue
        if "allowed" in f and not any(allowed_stated(f["allowed"], s) for s in sentences):
            drop(f, "allowed", f.get("name", "?") + ".allowed")
        if "char_counts" in f and not any(counts_stated(f["char_counts"], s) for s in sentences):
            drop(f, "char_counts", f.get("name", "?") + ".char_counts")
        if "subsequence_of" in f and not re.search(r"\bsubsequence\b", text, re.I):
            drop(f, "subsequence_of", f.get("name", "?") + ".subsequence_of")
        if f.get("kind") == "records":
            # Checker 7: a written order "x_1 < x_2 < ... < x_n" states order (strict: distinct too).
            written = [m for m in _WRITTEN_ORDER.finditer(text)]
            strict_written = any(set(m.group(2, 3, 4)) <= {"<", ">"} for m in written)
            for holder in [f] + [c for c in f.get("columns") or [] if type(c) is dict]:
                for key in ("sorted", "descending"):
                    if holder.get(key) and not _ORDER_WORDS.search(text) and not dict(WORDS)[key].search(text) and not written:
                        drop(holder, key, "%s.%s" % (holder.get("name", "?"), key))
                if holder.get("unique") and not strict_written and not re.search(r"\b(?:distinct|different|unique)\b|\b(?:increasing|decreasing)\b(?<!non-increasing)(?<!non-decreasing)", text, re.I):
                    drop(holder, "unique", "%s.unique" % holder.get("name", "?"))
    rel = manifest.get("relations")
    # Checker 7: "a is not equal to b", "a != b" state ne as well.
    if type(rel) is list and any(type(r) is dict and r.get("op") == "ne" for r in rel) and not re.search(
            r"\b(?:distinct|different|differ|not\s+equal|unequal)\b|≠", text, re.I):
        manifest["relations"] = [r for r in rel if not (type(r) is dict and r.get("op") == "ne")]
        notes.append("relations ne removed: no source sentence states distinct values")
        if not manifest["relations"]:
            manifest.pop("relations")
    return notes


def _stated_record_orders(manifest, sentences):
    """R7: an order sentence about one record block, read by record_order_target: the whole rows
    when the ordered noun is the one noun that describes all columns jointly ("h and m - the
    time", "These times are given in increasing order"), one column when the sentence names it
    ("the moments t_i ...") or its own noun; otherwise nothing. "increasing"/"decreasing" (not
    "non-") are strict, so the values are distinct too."""
    from .v4_records import validate_order
    blocks = [f for f in manifest["fields"] if f.get("kind") == "records"]
    if len(blocks) != 1 or blocks[0].get("relations"):
        return []
    block, notes = blocks[0], []
    statement_sentences = sentences
    for s in sentences:
        t = norm(s["text"])
        m = _ORDER_WORDS.search(t)
        if not s["inside"] or not m or _NOT_ORDER.search(t) or m.group(3):
            continue
        word = (m.group(1) or m.group(2)).lower()
        flag = "descending" if word in ("non-increasing", "nonincreasing", "decreasing", "descending") else "sorted"
        strict = word in ("increasing", "decreasing")
        found = _order_target(statement_sentences, block, t)
        target = None if found is None else block if found is True else next(c for c in block["columns"] if c["name"] == found)
        if target is None or any(target.get(k) for k in ("sorted", "descending", "unique")):
            continue
        trial = {**block, "columns": [dict(c) for c in block["columns"]]}
        holder = trial if target is block else next(c for c in trial["columns"] if c["name"] == target["name"])
        holder[flag] = True
        if strict:
            holder["unique"] = True
        try:
            validate_order(trial)
            from .v4_domain_proof import prove_constructible
            prove_constructible([trial if f is block else f for f in manifest["fields"] if f.get("kind") != "edges"], manifest.get("relations") or [])
        except (ValueError, TypeError, KeyError):
            continue
        block.update(trial)
        notes.append("%s.%s set%s: the source states the order of %s (%s)" % (
            block["name"] if target is block else target["name"], flag, " with unique (strict)" if strict else "",
            "the rows" if target is block else "this column", s["text"][:80]))
    return notes


_HEAD_NOUN = re.compile(r"^\s*(?:the|a|an|these|those|all|its|their)\s+([a-z][\w-]*)", re.I)


def _stem(noun):
    noun = noun.lower()
    return noun[:-2] if noun.endswith("es") and noun[:-2].endswith(("ch", "sh", "x")) else noun[:-1] if noun.endswith("s") else noun


def _order_target(sentences, block, text):
    """True (whole rows), a column name, or None, for the order/distinct sentence `text`."""
    from .v4_clause_coverage import row_term
    names = [c["name"] for c in block["columns"]]
    named = {row_term(x, names)[0] for x in _idents(text) if row_term(x, names)}
    if len(named) == 1:
        return next(iter(named))
    if named:
        return None
    subject = re.match(r"^\s*(?:the|these|those|all)\s+([a-z][\w-]*)", text, re.I)
    if not subject:
        return None
    noun = _stem(subject.group(1))
    for s in sentences:
        line = norm(s["text"])
        parts = _DESCR.split(line, 1)
        if not s["inside"] or len(parts) != 2:
            continue
        mentioned = {row_term(x, names)[0] for x in _idents(parts[0]) if row_term(x, names)} | {x for x in _idents(parts[0]) if x in names}
        if set(names) != mentioned:
            continue
        descs = [x.strip() for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", parts[1].strip().rstrip(".")) if x.strip()]
        heads = [_HEAD_NOUN.match(d) for d in descs]
        if len(descs) == len(names) and all(heads):
            # One description per column: the ordered noun must be one column's own noun.
            own = [c for c, h in zip(names, heads) if _stem(h.group(1)) == noun]
            return own[0] if len(own) == 1 else None
        head = _HEAD_NOUN.match(parts[1])
        # One noun describes the columns jointly ("the time, in hours and minutes").
        if len(names) >= 2 and head and _stem(head.group(1)) == noun:
            return True
        return None
    return None


def record_order_target(statement, manifest, sentence):
    """(block, column or None) that an order/distinct sentence is about, else None (coverage)."""
    blocks = [f for f in manifest.get("fields", []) if type(f) is dict and f.get("kind") == "records"]
    if len(blocks) != 1:
        return None
    found = _order_target(source_sentences(statement), blocks[0], norm(sentence))
    return None if found is None else (blocks[0]["name"], None if found is True else found)


def _stated_value_sets(statement, manifest, sentences, fields):
    """R7: "it is guaranteed that each a_i is either zero or odd" about one integer list: its
    "allowed" value set. Checker 1: the whole disjunction must be read (v4_clause_coverage.
    element_set); conditional or descriptive sentences and range words give nothing."""
    from .v4_clause_coverage import element_set
    notes, aliases = [], None
    order = [f["name"] for f in manifest["fields"]]
    lists = [n for n, f in fields.items() if f.get("kind") == "ints"]
    for s in sentences:
        t = norm(s["text"])
        found = element_set(t) if s["inside"] or _MARKER.search(t) else None
        if not found:
            continue
        symbol, spec = found
        named = {n for n in _names(symbol, order, math=True) if fields[n].get("kind") == "ints"}
        if not named:
            if aliases is None:
                aliases = symbol_aliases(statement, manifest)
            named = {aliases[_base(symbol)]} if _base(symbol) in aliases else set(lists) if len(lists) == 1 else set()
        if len(named) != 1:
            continue
        f = fields[next(iter(named))]
        try:
            from .v4_value_sets import validate_allowed
            validate_allowed({**f, "allowed": spec})
        except (ValueError, TypeError, KeyError):
            continue
        if f.get("allowed") != spec:
            f["allowed"] = spec
            notes.append("%s.allowed set to %s: the source says so (%s)" % (f["name"], spec, s["text"][:80]))
    return notes


def _stated_char_counts(sentences, fields):
    """R7: "characters 'G' and 'T' appear in this line exactly once": the one word whose alphabet
    holds every quoted character gets char_counts. Negated, bounded ("at most") or ambiguous
    sentences change nothing."""
    from .v4_clause_coverage import stated_counts
    notes = []
    for s in sentences:
        t = norm(s["text"])
        # Checker 4: an Input sentence; each count bound to its own character phrase (stated_counts).
        counts = stated_counts(t) if s["inside"] else None
        if not counts or _NOT_ORDER.search(t) or re.search(r"\bat (?:most|least)\b", t, re.I):
            continue
        chars = set(counts)
        words = [f for f in fields.values() if f.get("kind") == "word" and type(f.get("alphabet")) is str and chars <= set(f["alphabet"])
                 and not any(k in f for k in ("choices", "separator", "required_groups", "exclude_repeated_token", "decimal_min"))]
        if len(words) != 1 or "char_counts" in words[0]:
            continue
        w = words[0]
        low = fields[w["length_from"]]["min"] if w.get("length_from") in fields else w.get("min", 0)
        high = (fields[w["length_from"]].get("declared_max", fields[w["length_from"]]["max"]) if w.get("length_from") in fields else w.get("max", 0))
        try:
            from .v4_value_sets import validate_counts
            validate_counts({**w, "char_counts": counts}, low, high)
        except (ValueError, TypeError, KeyError):
            continue
        w["char_counts"] = counts
        notes.append("%s.char_counts set to %s: the source says so (%s)" % (w["name"], counts, s["text"][:80]))
    return notes


def _distinct_scalars(sentences, manifest, fields):
    """R7: "four distinct integers a, b, c, d" about integer scalars: a ne relation for every pair.
    Negated wording ("not necessarily distinct") and groups naming anything else change nothing."""
    from .v4_clause_coverage import distinct_group
    order = [f["name"] for f in manifest["fields"]]
    notes = []
    for s in sentences:
        t = norm(s["text"])
        if not s["inside"] or _NOT_ORDER.search(t):
            continue
        names = [_names(x, order, math=True) for x in distinct_group(t)]
        if not names or any(len(x) != 1 for x in names):
            continue
        group = sorted({next(iter(x)) for x in names}, key=order.index)
        if len(group) != len(names) or any(fields[g].get("kind") != "int" for g in group):
            continue
        rel = list(manifest.get("relations") or [])
        added = [{"left": a, "op": "ne", "right": b} for i, a in enumerate(group) for b in group[i + 1:]
                 if not any(type(r) is dict and {r.get("left"), r.get("right")} == {a, b} and r.get("op") in ("ne", "lt", "gt")
                            and not r.get("offset") for r in rel)]
        if not added or len(rel) + len(added) > 16:
            continue
        try:
            from .v4_domain_proof import generation_bounds
            generation_bounds([f for f in manifest["fields"] if f.get("kind") != "edges"], rel + added)
        except (ValueError, TypeError, KeyError):
            continue
        manifest["relations"] = rel + added
        notes.append("relations ne between %s: the source says these integers are distinct" % ", ".join(group))
    return notes


def _borrowed(text, field, value, fields):
    """True when `value` appears in the sentence only as another field's chain bound."""
    if type(value) is not int:
        return False
    own, others = set(), set()
    # A field compared with another in a chain ("0 <= k <= n") takes its bound from it.
    linked = {field}
    for a, op, b in chain_links(text, fields):
        fa, fb = _single_field(a, fields), _single_field(b, fields)
        if field in (fa, fb) and fa and fb:
            linked |= {fa, fb}
    for f, low, high in _closed_chains(text, fields):
        (own if f in linked else others).update((low, high))
    for a, op, b in chain_links(text, fields):
        for x, y in ((a, b), (b, a)):
            if _numeric(y) is not None:
                for member in x.split(GROUP_SEP):
                    f = _single_field(member, fields)
                    if f:
                        (own if f in linked else others).add(_value(y))
    return value in others and value not in own


def cite(statement, manifest, evidence):
    """Evidence entries for uncited attributes, from sentences about the field."""
    from .v4_records import has_records, analysis_view
    if has_records(manifest):
        # R6: columns are cited like lists on the block's line; the block's own
        # count is cited by its Input sentence (cite_edge_counts, offsets below).
        blocks = {f["name"] for f in manifest["fields"] if f.get("kind") == "records"}
        added, notes = cite(statement, analysis_view(manifest), [e for e in evidence if not (type(e) is dict and e.get("field") in blocks)])
        extra = _offset_citations(statement, manifest, list(evidence) + added)
        return added + extra, notes + ["source citation %s.%s «%s»" % (e["field"], e["attribute"], e["quote"][:100]) for e in extra]
    sentences = source_sentences(statement)
    if not sentences:
        return [], []
    try:
        missing = review_draft(statement, manifest, list(evidence), [])["uncited_attributes"]
    except (ValueError, TypeError, KeyError):
        return [], []
    fields = [f["name"] for f in manifest["fields"]]
    subj = subjects(sentences, manifest)
    added = []
    for item in missing:
        field, attr = item.split(".", 1)
        if attr == "length_from":
            added += [e for e in cite_counted_length(statement, manifest, sentences, subj) if e["field"] == field]
            target = next(f for f in manifest["fields"] if f["name"] == field)
            for g, noun, text in described_lengths(sentences, manifest):
                if target.get("length_from") == g and _length_target(manifest, g, noun) is target and quote_in_source(text, statement):
                    added.append({"field": field, "attribute": "length_from", "quote": text})
                    break
            else:
                # R5: "a sequence a_1, a_2, ..., a_n" states the length by its last index.
                cited = any(e["field"] == field and e["attribute"] == "length_from" for e in added)
                for s, about in ([] if cited else zip(sentences, subj)):
                    named = [x for x in _NAMED_WORD_LENGTH.finditer(norm(s["text"]))
                             if field in _names(x.group(1), fields, math=True) and x.group(2) == target.get("length_from")]
                    if named and s["inside"] and quote_in_source(s["text"], statement):
                        added.append({"field": field, "attribute": "length_from", "quote": s["text"]})
                        break
                    m = _ENUMERATION.search(norm(s["text"]))
                    if (m and s["inside"] and m.group(2) == target.get("length_from") and quote_in_source(s["text"], statement)
                            and (field in _names(m.group(1), fields, math=True) or _line_lists(manifest, about) == {field}
                                 or [f["name"] for f in manifest["fields"] if f.get("kind") == "ints" and f.get("length_from") == m.group(2)] == [field])):
                        added.append({"field": field, "attribute": "length_from", "quote": s["text"]})
                        break
            continue
        if attr in ("rows_from", "cols_from"):
            target = next(f for f in manifest["fields"] if f["name"] == field)
            by = {f["name"]: f for f in manifest["fields"]}
            for (rows, cols), text in _grid_dimensions(sentences, by).items():
                if (target.get("rows_from"), target.get("cols_from")) == (rows, cols) and quote_in_source(text, statement):
                    added.append({"field": field, "attribute": attr, "quote": text})
                    break
            continue
        if attr not in CITABLE:
            continue
        candidates = [s["text"] for s, about in zip(sentences, subj) if field in about]
        if attr == "choices":
            candidates = _choice_blocks(statement) + candidates
        if attr in ("allowed", "char_counts"):
            # R7: the guarantee sentence rarely names the field; the literal check is specific.
            candidates += [s["text"] for s in sentences if s["text"] not in candidates]
        value = next((f.get(attr) for f in manifest["fields"] if f["name"] == field), None)
        own = next(f for f in manifest["fields"] if f["name"] == field)
        if (attr == "alphabet" and own.get("kind") == "word"
                and [f["name"] for f in manifest["fields"] if f.get("kind") in ("word", "matrix") and "alphabet" in f] == [field]):
            # R7: with one string in the input, an Input sentence that states an alphabet
            # ("each character is either "X", or "O"") is about it, though it names no field (400A).
            candidates += [s["text"] for s in sentences if s["inside"] and s["text"] not in candidates]
        if attr == "alphabet" and own.get("kind") == "matrix":
            # R5: a grid's alphabet is stated in the grid sentences, which rarely name the field.
            candidates += [s["text"] for s in sentences if s["inside"] and s["text"] not in candidates]
        if attr in ("length", "rows", "cols") and sum(1 for f in manifest["fields"] if f.get(attr) == value) == 1:
            # R4: "Then n lines contain three integers each" sizes the repeated line,
            # though it names only the count n; the size must be unique to this field.
            candidates += [s["text"] for s in sentences if s["inside"] and s["text"] not in candidates
                           and re.search(r"\blines?\b|\brows?\b", s["text"], re.I)]
        order = sorted(range(len(candidates)), key=lambda i: (field not in named_fields(candidates[i], fields), i))
        for i in order:
            if attr in ("min", "max") and _borrowed(candidates[i], field, value, fields):
                continue
            if quote_in_source(candidates[i], statement) and _supports(statement, manifest, field, attr, candidates[i]):
                added.append({"field": field, "attribute": attr, "quote": candidates[i]})
                break
    # A field named in a source inequality is cited by that inequality's sentence,
    # so the clause maps even when the model quoted only a bare number.
    have = {(e.get("field"), e.get("attribute"), e.get("quote")) for e in list(evidence) + added if type(e) is dict}
    by_name = {f["name"]: f for f in manifest["fields"]}
    for s, about in zip(sentences, subj):
        if not s["inside"]:
            continue
        lists = _line_lists(manifest, about)
        for field in sorted({f for f, _, _ in _closed_chains(s["text"], fields, lists)} | chain_fields(s["text"], fields, lists)):
            for attr in ("min", "max"):
                if (field, attr, s["text"]) in have or attr not in by_name[field] or _borrowed(s["text"], field, by_name[field].get(attr), fields):
                    continue
                if _supports(statement, manifest, field, attr, s["text"]):
                    added.append({"field": field, "attribute": attr, "quote": s["text"]})
                    have.add((field, attr, s["text"]))
    added += _offset_citations(statement, manifest, list(evidence) + added)
    notes = ["source citation %s.%s «%s»" % (e["field"], e["attribute"], e["quote"][:100]) for e in added]
    return added, notes


def _offset_citations(statement, manifest, evidence):
    """R6: an uncited length_offset/count_offset is cited by the Input sentence stating that size."""
    # R7: a citation counts only if it passes the literal check: the model's bare "-1" cites
    # nothing, and the sentence "n - 1 positive number a_i" is then cited (1851D).
    have = {(e.get("field"), e.get("attribute")) for e in evidence if type(e) is dict
            and (e.get("attribute") not in ("length_offset", "count_offset") or
                 (type(e.get("quote")) is str and _supports(statement, manifest, e.get("field"), e.get("attribute"), e["quote"])))}
    added = []
    for f in manifest["fields"]:
        for attr in ("length_offset", "count_offset"):
            if attr not in f or (f["name"], attr) in have:
                continue
            for s in source_sentences(statement):
                if s["inside"] and quote_in_source(s["text"], statement) and _supports(statement, manifest, f["name"], attr, s["text"]):
                    added.append({"field": f["name"], "attribute": attr, "quote": s["text"]})
                    break
    return added


def prune(statement, manifest, evidence, limit=48):
    """Drop quotations that verify nothing when the list would exceed the limit."""
    if len(evidence) <= limit:
        return evidence
    kept = []
    for e in evidence:
        try:
            ok = _supports(statement, manifest, e["field"], e["attribute"], e["quote"])
        except (KeyError, TypeError):
            ok = False
        if ok:
            kept.append(e)
    return kept[:limit]
