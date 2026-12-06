"""Clause-level coverage of source guarantees (DE-12, step 3.1).

Every constraint-bearing clause of the Input section, and of each sentence
elsewhere that states a guarantee, must map to an element of the manifest:
a verified field bound, a relation, a graph or list flag, the repeat count,
or a declared constraint whose quotation contains the clause. An unmapped
clause blocks and is returned verbatim as repair feedback. Only when every
clause is mapped may a model note that quotes nothing uncovered be recorded
for the operator instead of blocking.

The mapping is literal and structural (positions of verified quotations,
declared values, field names, flags). It never proves that a predicate means
what its sentence says; the owner's semantic review is still required.
"""
from .v4_authoring import FORMULA_MARK
import json
import re

from .v4_draft_review import notation, literal_numbers

# Attributes whose literal checks are exact and narrow enough to stand for
# the meaning of the clause they quote (legacy recognizer semantics).
LEGACY_SEMANTIC = {"choices", "ones", "separator", "required_groups", "exclude_repeated_token",
                   "max_from_factor", "positive_steps_from", "flow_role", "length_from"}
GROUP_SEP = "\x00"


def _pre(text):
    t = re.sub(r"\\neq?(?![A-Za-z])|!=|\u2260", "\u2260", text)
    # TeX strict comparisons (a_i \lt a_{i+1}) are relations like < and > (AX-R2, 1613C).
    t = re.sub(r"\\lt(?![A-Za-z])", "<", t)
    t = re.sub(r"\\gt(?![A-Za-z])", ">", t)
    # A subscript is one identifier: a_{i + 1} is written like a_{i+1}.
    t = re.sub(r"_\{([^{}]{1,12})\}", lambda m: "_{" + m.group(1).replace(" ", "") + "}", t)
    # R7: a TeX fraction is a quotient: \frac{n}{k} is n/k ((a+b)/(c) when a part is not one token).
    t = re.sub(r"\\[dt]?frac\s*\{([^{}]{1,24})\}\s*\{([^{}]{1,24})\}",
               lambda m: "/".join(x.strip() if re.fullmatch(r"\s*[A-Za-z0-9_]+\s*", x) else "(" + x.strip() + ")" for x in m.groups()), t)
    t = re.sub(r"\\cdot|\\times|\u22c5|\u00d7|\u2219", "\u00b7", t)
    return t.replace("\u2212", "-")


def norm(text):
    """The typographic normal form used for quotation matching, plus != and TeX \\ne."""
    return notation(_pre(text))


def normalized_source(statement):
    """Normalized statement that keeps its line structure (empty lines dropped).

    With newlines read as spaces it is the flat normal form, so positions
    found on either agree.
    """
    lines = (norm(x) for x in statement.split("\n"))
    return "\n".join(x for x in lines if x)


_OPS = re.compile("[\u2264<\u2265>\u2260=]")
_NUM = r"[-+]?\d+\s*\u00b7\s*10\s*\^\s*\d+|[-+]?10\s*\^\s*\d+|[-+]?\d{1,3}(?: \d{3})+(?!\d)|[-+]?\d+"
_ID = r"[A-Za-z][A-Za-z0-9]*(?:_\{[^{}\s]{1,12}\}|_[A-Za-z0-9]{1,6})?'*"
_PAREN = r"\((?:[^()]|\([^()]*\))*\)"
# "2h" (implicit product) before a plain number so that it is one term.
_ATOM = r"(?:\d+%s|%s|%s(?:\s*%s)?|%s)" % (_ID, _NUM, _ID, _PAREN, _PAREN)
_EXPR = r"%s(?:\s*[-+*/\u00b7]\s*%s)*" % (_ATOM, _ATOM)
_GROUP = r"%s(?:\s*\x00\s*%s)+" % (_EXPR, _EXPR)
_TERM_END = re.compile(r"(?:%s|%s)\s*$" % (_GROUP, _EXPR))
_TERM_START = re.compile(r"^\s*(?:%s|%s)" % (_GROUP, _EXPR))
_TERM_FULL = re.compile(r"^\s*(?:%s|%s)\s*$" % (_GROUP, _EXPR))
_NUM_FULL = re.compile(r"^\s*(?:%s)\s*$" % _NUM)
# "1 <= v, u <= n": the commas of a variable group are not clause boundaries.
_VAR_GROUP = re.compile(r"((?:^|(?<=[\s(,;]))(?:%s)\s*[\u2264<\u2265>])(\s*%s(?:\s*,\s*%s)+\s*)(?=[\u2264<\u2265>])" % (_NUM, _ID, _ID))
_SPLIT = re.compile(r";|(?<!guaranteed),|:(?=\s)|(?<![0-9)])\s+(?:and|but|while|whereas)\s+(?![0-9(])")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"\u00ab(])")
_RESTATE = re.compile(r"^(?:that is|i\.\s?e\.?|in other words|more formally|formally|this (?:particularly |also )?means(?: that)?)\b", re.I)
_MARKER = re.compile(r"\bguaranteed\b|\bit is known\b|\byou may assume\b", re.I)
# "You are given a directed acyclic graph ...": a sentence outside Input that
# describes the input graph. It selects the sentence; it is not itself a guarantee.
_GIVEN = re.compile(r"\byou are given an? (?:[\w-]+,?\s+){0,5}?(?:graph|tree|forest|DAG)\b", re.I)
_MARKER_PREFIX = re.compile(r"^(?:it(?:'|\u2019| i)s (?:also )?guaranteed,? that|it is known that|you may assume that|guaranteed that)\s+", re.I)
# A guarantee about the solution, not the input format: the manifest cannot
# state it, so it is listed for the operator instead of blocking.
_ORACLE = re.compile(r"\b(?:answer|solution)s?\s+(?:always\s+)?exists?\b|\bthere (?:is|exists) (?:always )?(?:at least one |an? )?(?:valid )?(?:answer|solution)\b|\b(?:answer|solution) (?:is|will be) (?:always )?(?:possible|defined)\b", re.I)
_NOT = r"(?<!\bnot )(?<!\bnot necessarily )(?<!\bnecessarily )(?<!\bmay not be )(?<!\bneed not be )"
_GRAPH_CONTEXT = re.compile(r"\b(?:vert(?:ex|ices)|nodes?|edges?|graph)\b", re.I)
_SIMPLE = re.compile(r"\bno\s+(?:\w+\s+){0,2}?(?:self-?loops?|loops?|multiple|parallel|duplicate|repeated)\b|"
                     r"\b(?:does not|doesn't|do not|don't|cannot|can't|will not|won't)\s+(?:contain|have)\s+(?:any\s+)?(?:self-?loops?|loops?|multiple|parallel)\b|"
                     r"\bwithout\s+(?:self-?loops?|loops?|multiple|parallel)\b|\bat most one\b|\bat most once\b|\bno two\b|\bno other pairs?\b|\bno edge connects? (?:a |the )?(?:node|vertex) (?:with|to) itself\b", re.I)
WORDS = (
    ("tree", re.compile(r"\btree\b", re.I)),
    ("connected", re.compile(_NOT + r"\bconnected\b(?!\s+(?:by|with|to|via|components?)\b)", re.I)),
    ("acyclic", re.compile(r"\bacyclic\b|\bno cycles?\b|\bwithout cycles\b|\b(?:does not|doesn't|do not|don't)\s+(?:contain|have)\s+(?:any\s+)?cycles\b|\bDAG\b")),
    ("directed", re.compile(r"\bdirected\s+(?:graph|edges?|arcs?)\b|\b(?:edges|arcs|roads|graph)\s+(?:is|are)\s+directed\b|\bone-way\b", re.I)),
    ("simple", _SIMPLE),
    ("unique", re.compile(_NOT + r"\bdistinct\b|\bpairwise (?:different|distinct)\b|\ball different\b", re.I)),
    ("permutation", re.compile(r"\bpermutation\b", re.I)),
    ("sorted", re.compile(r"\bsorted\b|\bnon-?decreasing\b|\bin (?:strictly )?(?:increasing|ascending) order\b|\bascending\b", re.I)),
    ("descending", re.compile(r"\bnon-?increasing\b|\bin (?:strictly )?(?:decreasing|descending) order\b|\bdescending\b", re.I)),
    ("exactly", re.compile(r"\bexactly\b(?!\s+(?:\d+|[a-z]|one|two|three|four|five|six)\s+(?:space-separated\s+)?(?:integers?|numbers?|lines?|words?|strings?|characters?|letters?|tokens?|values?)\b)", re.I)),
    ("at_least_once", re.compile(r"\bat least once\b", re.I)),
)
_BOUND_NUM = r"(?:\d+\s*\u00b7\s*10\s*\^\s*\d+|10\s*\^\s*\d+|\d{1,3}(?: \d{3})+(?!\d)|\d+)"
_CMP_WORD = r"(?:(?:\bnot|n't|\bnever)\s+exceed(?:s|ing)?|\b(?:no |not )?(?:more|greater|larger|bigger|higher|less|smaller|lower) than(?: or equal to)?|\bat most|\bat least|\bup to)\b"
_CMP = re.compile(_CMP_WORD, re.I)
_CMP_NUM = re.compile(_CMP_WORD + r"\s+(" + _BOUND_NUM + r")(?!\w|\.\d)", re.I)
_RANGE_NUM = re.compile(r"\b(?:from|between)\s+(" + _BOUND_NUM + r")\s+(?:to|and)\s+(" + _BOUND_NUM + r")(?!\w|\.\d)", re.I)
# "an even positive integer n": the parity is stated as an adjective (1360C).
_ADJ_PARITY = re.compile(r"\b(odd|even)\s+(?:positive\s+|non-?negative\s+|natural\s+)?(?:integer|number)s?\s+([a-z][a-z0-9_]*)\b", re.I)
_SCALAR_PARITY = re.compile(r"\s*\(?\s*([a-z][a-z0-9_]*)\s+(?:is|must be)(?:\s+always)?\s+(odd|even)\s*[.)]*\s*", re.I)
_AGGREGATE = re.compile(r"\bsum\b|\btotal\b|\u2211|\\sum", re.I)
_ACROSS_CASES = re.compile(r"\b(?:all|every|each of the|overall) (?:test ?cases|cases|tests|queries|sets of input data)\b|\bin one (?:input|test)\b", re.I)
_OUTPUT_TERMS = re.compile(r"\b(?:output|print|prints|printed|answers?|checker|special judge|any of them|interactive)\b", re.I)
# A note that only says the statement gives no (further) constraint: the class
# of notes DE-12 lets the operator read instead of blocking. Any other note,
# e.g. one naming a constraint in its own words, keeps blocking.
_ABSENCE = re.compile(r"\b(?:not|n't|no|without)\b(?:\s+[\w-]+){0,4}?\s+(?:provid|specif|stat|mention|giv|defin|includ|list|impos|constraint|guarantee|restrict|limit|bound)\w*", re.I)
_FLIP = {"\u2264": "\u2265", "<": ">", "\u2265": "\u2264", ">": "<", "=": "=", "\u2260": "\u2260"}
_REL = {"\u2264": "le", "<": "lt", "\u2265": "ge", ">": "gt", "=": "eq"}


# R6: "less than its index", "not exceeding its position": a bound by the element's own index.
_OWN_INDEX = re.compile(r"\b(?:its|their|the element's|the item's)\s+(?:own\s+)?(?:index|indices|position|positions)\b", re.I)
# R6: the compared term right after the comparison is the subject's own index or the item
# itself: "p_i is less than i", "a smaller number than the vertex itself", "than its own number".
_OWN_AFTER = re.compile(r"\s*(?:(?:the|its|their)\s+(?:own\s+)?(?:index|indices|position|positions|number|label)\b|its\s+own\b"
                        r"|(?:(?:the|this|that)\s+)?(?:[\w'-]+\s+){0,2}?(?:itself|themselves)\b|(?P<index>[ij])(?![\w'{}]))", re.I)
# "has a smaller number than", "a larger index than": a comparison in words with a noun inside.
_CMP_NOUN = re.compile(r"\b(?:smaller|lower|less|greater|larger|bigger|higher)\s+(?:[\w'-]+\s+){1,2}?than\b", re.I)


def _own_bound(mf, text, end):
    """The comparison that ends at `end` bounds an item by its own index or number."""
    m = _OWN_AFTER.match(text, end)
    return m is not None and not (m.group("index") and mf.named([m.group("index")]))


def _indexed_by(term, var):
    """The term is an element indexed by `var` itself: p_i, p_{i}, pi for var i."""
    return any(x.lower() != var and re.fullmatch(r"[a-z][a-z0-9]*?_?\{?" + var + r"\}?'*", x.lower()) for x in _idents(term))


def _base(name):
    """Variable name without its index: a_i, a_{i}, ai, a1 -> a."""
    n = name.lower().replace("{", "").replace("}", "").rstrip("'")
    m = re.fullmatch(r"([a-z]+?)_?(?:i|j|\d+)", n)
    return m.group(1) if m else n.split("_")[0]


def _value(term):
    found = literal_numbers(term)
    if len(found) != 1:
        return None
    try:
        return int(next(iter(found)))
    except ValueError:
        return None


def _idents(term):
    return [m.group(0) for m in re.finditer(_ID, term)]


def _members(term):
    return [x.strip() for x in term.split(GROUP_SEP)]


def show(text):
    return text.replace(GROUP_SEP, ",")


def _segments(text, offset):
    """Group parentheses holding a relation or a guarantee word become their own segment."""
    chars = list(text)
    groups = []
    i = 0
    while i < len(text):
        if text[i] == "(" and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] in "_'")):
            depth, j = 0, i
            while j < len(text):
                depth += text[j] == "("
                depth -= text[j] == ")"
                if depth == 0:
                    break
                j += 1
            inner = text[i + 1:j]
            if _OPS.search(inner) or _MARKER.search(inner) or _CMP.search(inner) or any(rx.search(inner) for _, rx in WORDS):
                groups.append((offset + i + 1, inner))
                for k in range(i, min(j + 1, len(text))):
                    chars[k] = " "
                i = j + 1
                continue
        i += 1
    return [(offset, "".join(chars))] + groups


def _clauses(segment, offset):
    masked = _VAR_GROUP.sub(lambda m: m.group(1) + m.group(2).replace(",", GROUP_SEP), segment)
    out, start = [], 0
    for m in list(_SPLIT.finditer(masked)) + [None]:
        end = m.start() if m else len(masked)
        piece = masked[start:end].rstrip(" .;:")
        stripped = piece.strip()
        if stripped:
            out.append((offset + start + len(piece) - len(piece.lstrip()), stripped))
        if m:
            start = m.end()
    return out


def source_clauses(statement):
    """(normalized source, [(start, clause, in_input, sentence_end)]) in document order.

    The clause list is None when the statement has no Input section: coverage
    then cannot be complete and model notes keep blocking. Variable-group
    commas inside a clause are kept as GROUP_SEP (same length).
    """
    s = normalized_source(statement)
    head = re.search(r"(?m)^Input$", s)
    tail = re.search(r"(?m)^Output$", s[head.end():]) if head else None
    if not head or not tail:
        return s, None
    a, b = head.end(), head.end() + tail.start()
    stop = re.search(r"(?m)^(?:Examples?|Sample (?:Tests?|Examples?)|Notes?)$", s[b:])
    regions = [(0, s[:head.start()], False), (a, s[a:b], True), (b, s[b:b + stop.start()] if stop else s[b:], False)]
    found = []
    for base, region, inside in regions:
        pos = 0
        for line in region.split("\n"):
            line_at = base + pos
            pos += len(line) + 1
            cuts = [0] + [m.end() for m in _SENTENCE.finditer(line)] + [len(line)]
            for x, y in zip(cuts, cuts[1:]):
                sentence = line[x:y]
                if not sentence.strip() or (not inside and not _MARKER.search(sentence) and not _GIVEN.search(sentence)):
                    continue
                end = line_at + x + len(sentence.rstrip(" .;:"))
                for seg_at, seg in _segments(sentence, line_at + x):
                    found.extend((at, text, inside, end) for at, text in _clauses(seg, seg_at))
    found.sort()
    return s, found


def _chain(text):
    """Relation chains of a clause: [([(offset, term)], [op])]."""
    parts, ops, pos = [], [], 0
    for m in _OPS.finditer(text):
        parts.append((pos, text[pos:m.start()]))
        ops.append(m.group(0))
        pos = m.end()
    parts.append((pos, text[pos:]))
    chains, terms, cur = [], [], []

    def close():
        if len(terms) >= 2:
            chains.append((list(terms), list(cur)))
        terms.clear()
        cur.clear()

    def tail_of(at, part):
        m = _TERM_END.search(part)
        if m and m.group(0).strip():
            terms.append((at + m.start() + len(m.group(0)) - len(m.group(0).lstrip()), m.group(0).strip()))

    if not ops:
        return []
    for i, (at, part) in enumerate(parts):
        if i == 0:
            tail_of(at, part)
            continue
        if i < len(parts) - 1 and _TERM_FULL.match(part):
            if terms:
                cur.append(ops[i - 1])
            terms.append((at + len(part) - len(part.lstrip()), part.strip()))
            continue
        m = _TERM_START.match(part)
        if m and m.group(0).strip() and terms:
            cur.append(ops[i - 1])
            terms.append((at + len(m.group(0)) - len(m.group(0).lstrip()), m.group(0).strip()))
        close()
        if i < len(parts) - 1:
            tail_of(at, part)
    close()
    return chains


class _Manifest:
    def __init__(self, s, manifest, evidence, checks, constraints, repeat_quote, statement=""):
        self.flat = s.replace("\n", " ")
        self.fields = {f["name"]: f for f in manifest["fields"]}
        # R6: a record column is a list of values bounded like a list element.
        from .v4_records import column_view
        self.fields.update((c["name"], c) for c in column_view(manifest) if c["name"] not in self.fields)
        self.manifest = manifest
        self.relations = manifest.get("relations") or []
        covered = {(c.get("field"), c.get("attribute"), c.get("quote")) for c in checks
                   if c.get("status") == "literal_present_requires_semantic_review"}
        self.evidence = [(e["field"], e["attribute"], self.spans(e["quote"])) for e in evidence
                         if type(e) is dict and (e.get("field"), e.get("attribute"), e.get("quote")) in covered]
        self.constraints = [(p, self.spans(q)) for p, q in constraints if type(q) is str and q.strip()]
        self.declared = list(manifest.get("constraints") or [])
        self.repeat = manifest.get("repeat")
        self.repeat_spans = self.spans(repeat_quote) if repeat_quote else []
        self.edges = [f for f in manifest["fields"] if f.get("kind") == "edges"]
        self.edge_names = {e["name"] for e in self.edges}
        # DE-15: w_i names the list "weights" when the sentence is about its line.
        from .v4_auto_cite import symbol_aliases
        self.aliases = symbol_aliases(statement, manifest) if statement else {}

    def spans(self, quote):
        q = norm(quote)
        if not q:
            return []
        rx = re.compile(r"(?<![0-9A-Za-z])" + re.escape(q) + r"(?![0-9A-Za-z])")
        return [(m.start(), m.end()) for m in rx.finditer(self.flat)]

    @staticmethod
    def covers(spans, start, end):
        return any(a <= start and end <= b for a, b in spans)

    def named(self, names):
        out = set()
        for x in names:
            for f in self.fields:
                if x.lower() == f.lower() or _base(x) == f.lower():
                    out.add(f)
            if not out and x.lower() != _base(x) and _base(x) in self.aliases:
                out.add(self.aliases[_base(x)])
        return out

    def values(self, field, attr):
        f = self.fields[field]
        if attr == "max":
            return {v for v in (f.get("max"), f.get("declared_max")) if type(v) is int}
        if attr == "weights" and type(f.get("weights")) is dict:
            return {v for v in f["weights"].values() if type(v) is int}
        if attr in ("decimal_min", "decimal_max"):
            return {int(f[attr])}
        v = f.get(attr)
        return {v} if type(v) is int else set()

    def constraint_at(self, start, end, names=()):
        named = self.named(names)
        for predicate, spans in self.constraints:
            if not self.covers(spans, start, end):
                continue
            refs = set(re.findall(r'"(?:ref|len|sum|min_of|max_of|distinct|of)": "([A-Za-z][A-Za-z0-9_]*)"', json.dumps(predicate)))
            if not named or refs & named:
                return "constraint"
        return None

    def legacy_at(self, start, end):
        for field, attr, spans in self.evidence:
            if attr in LEGACY_SEMANTIC and self.covers(spans, start, end):
                return "%s.%s" % (field, attr)
        # A clause that names, in quotation marks, the declared value of a
        # verified legacy attribute (no word contained "WUB") is stated by it.
        text = self.flat[start:end]
        for field, attr, _ in self.evidence:
            value = self.fields[field].get(attr)
            for v in (value if type(value) is list else [value]):
                if attr in LEGACY_SEMANTIC and type(v) is str and len(v) >= 2 and re.search('["\u00ab\u201c]' + re.escape(v) + '["\u00bb\u201d]', text):
                    return "%s.%s" % (field, attr)
        return None

    def ints(self, flag):
        return next((f["name"] for f in self.fields.values() if f.get("kind") == "ints" and f.get(flag)), None)

    def edge_flag(self, flag):
        for e in self.edges:
            if e.get(flag):
                return "%s.%s" % (e["name"], flag)
            if flag in ("connected", "acyclic") and e.get("tree"):
                return "%s.tree" % e["name"]
        return None


# ---- R7: mappings of the clauses that the R7 constraint kinds state (small, separate functions) ----

def _word_total(mf, value, context):
    """R7: "their total length doesn't exceed 1000" over a repeated body of one word:
    the repeat total of that word's length with exactly this bound."""
    body = mf.manifest["fields"]
    total = (mf.repeat or {}).get("total")
    if (len(body) != 1 or body[0].get("kind") != "word" or not any(x.lower() == "length" or x.lower() == "lengths" for x in context)
            or type(total) is not dict or total.get("of") != body[0]["name"] or total.get("max") != value):
        return None
    return "repeat.total"


_CHRONOLOGICAL = re.compile(r"\bin (?:a |the )?chronological order\b", re.I)
_EXISTENCE = re.compile(r"\s+(?:one|a single)\b(?!\s+(?:of\s+)?(?:\d|[a-z]_|[a-z]\b))", re.I)
_ELEMENT_SET = re.compile(r"\b([A-Za-z][A-Za-z0-9]*_?\{?[ij]\}?)\s+(?:is|are)\s+(?:either\s+)?(zero|odd|even|0)"
                          r"(?:\s*,?\s*or\s+(zero|odd|even|0))?\b", re.I)


def _element_set(mf, m):
    """R7: the list's "allowed" value set is exactly the one the clause names (odd/even, zero)."""
    named = mf.named([m.group(1)])
    f = mf.fields[next(iter(named))] if len(named) == 1 else None
    spec = f.get("allowed") if f and f.get("kind") == "ints" else None
    if type(spec) is not dict:
        return None
    words = {w.lower() for w in m.groups()[1:] if w}
    residues = sorted({1} if "odd" in words else set()) + sorted({0} if "even" in words else set())
    values = [0] if words & {"zero", "0"} else []
    if ({"odd", "even"} <= words) or (residues and (spec.get("mod") != 2 or sorted(spec.get("residues", [])) != residues)) \
            or (not residues and "mod" in spec) or sorted(spec.get("values", [])) != values:
        return None
    return "%s.allowed" % f["name"]


_QUOTED_CHAR = re.compile(r"[\"'«“‘]([!-~])[\"'»”’]")
_EXACT_TIMES = re.compile(r"\bexactly\s+(once|twice|one|two|\d+)(?:\s+times?)?\b", re.I)


def _char_counts_clause(mf, start):
    """R7: "characters 'G' and 'T' appear exactly once": a word's char_counts give every quoted
    character of the sentence exactly the stated count."""
    head = mf.flat.rfind(". ", 0, start)
    sentence = mf.flat[head + 2 if head >= 0 else 0:]
    sentence = sentence[:sentence.find(". ") + 1 or None]
    chars = set(_QUOTED_CHAR.findall(sentence))
    times = _EXACT_TIMES.findall(sentence)
    if not chars or len(times) != 1:
        return None
    k = {"once": 1, "one": 1, "twice": 2, "two": 2}.get(times[0].lower()) or int(times[0])
    for f in mf.manifest["fields"]:
        counts = f.get("char_counts") if f.get("kind") == "word" else None
        if type(counts) is dict and all(counts.get(c) == k for c in chars):
            return "%s.char_counts" % f["name"]
    return None


_SUBSEQUENCE = re.compile(r"\b(?:string\s+)?([A-Za-z]\w*)\s+is\s+an?\s+subsequence\s+of\s+(?:the\s+)?(?:string\s+)?([A-Za-z]\w*)\b", re.I)


def _subsequence_clause(mf, text):
    """R7: "t is a subsequence of s": word t declares subsequence_of s."""
    m = _SUBSEQUENCE.search(text)
    if not m:
        return None
    t, s = mf.named([m.group(1)]), mf.named([m.group(2)])
    if len(t) == 1 and len(s) == 1 and mf.fields[next(iter(t))].get("subsequence_of") == next(iter(s)):
        return "%s.subsequence_of" % next(iter(t))
    return None


def _records_flag(mf, flag):
    """R7: whole rows of a record block in order ("the times are given in increasing order") or distinct."""
    f = next((f for f in mf.manifest["fields"] if f.get("kind") == "records" and f.get(flag)), None)
    return "%s.%s" % (f["name"], flag) if f else None


def _expression_bound(op, term):
    """R7: a comparison of a number with a combination of fields (n+m, n/k, 2h, n·m) or a
    "not equal" with a number: only a declared constraint can state it."""
    if op == "≠":
        return True
    shape = re.sub(_ID, "x", term).strip().strip("()|").strip()
    return bool(re.search(r"x\s*[-+*/·^]|[-+*/·^]\s*[x(]|\d\s*x|x\s*\(", shape))


def _implied_value(mf, field, attr, value):
    """R7: the clause's number is the scalar's bound before the relations narrowed it
    ("1 <= a, b", "a > b": a.min is 2, implied exactly by 1 and the relation)."""
    f = mf.fields.get(field)
    if not f or f.get("kind") != "int" or attr not in ("min", "max") or not mf.relations:
        return False
    from .v4_domain_proof import implied_bound
    current = f.get("declared_max", f.get("max")) if attr == "max" else f.get("min")
    return value != current and implied_bound(mf.manifest, field, attr, value) == current


_REL7 = {"≤": "le", "<": "lt", "≥": "ge", ">": "gt", "=": "eq", "≠": "ne"}
_SIDE = re.compile(r"\s*(" + _ID + r")\s*(?:([+-])\s*(\d{1,18}))?\s*")


def _side(mf, term):
    """R7: (field, constant) for a term that is one named field plus or minus an integer."""
    m = _SIDE.fullmatch(term.strip("() "))
    named = mf.named([m.group(1)]) if m else set()
    if len(named) != 1:
        return None
    return next(iter(named)), (int(m.group(3)) * (-1 if m.group(2) == "-" else 1)) if m.group(2) else 0


def _matches(relations, a, op, b):
    """The relation (left + offset op right) equal to the clause (a op b), both sides (field, constant)."""
    if op not in _REL7 or a[0] == b[0]:
        return None
    diff = a[1] - b[1]
    for r in relations:
        if type(r) is not dict:
            continue
        key = (r.get("left"), r.get("right"), r.get("op"), r.get("offset", 0))
        if key in ((a[0], b[0], _REL7[op], diff), (b[0], a[0], _REL7[_FLIP[op]], -diff)):
            return r
    return None


def _scalar_relation(mf, left, op, right):
    """R7: a declared scalar relation states the clause exactly, constant included."""
    a, b = _side(mf, left), _side(mf, right)
    r = _matches(mf.relations, a, op, b) if a and b else None
    if r is None:
        return None
    return "relation %s %s %s%s" % (r["left"], r["op"], r["right"], " offset %+d" % r["offset"] if r.get("offset") else "")


def _row_relation(mf, left, op, right):
    """R7: "l_i <= r_i" between two columns of one record block is that block's row relation."""
    a, b = _side(mf, left), _side(mf, right)
    if not a or not b:
        return None
    for f in mf.manifest["fields"]:
        names = {c.get("name") for c in f.get("columns") or [] if type(c) is dict} if f.get("kind") == "records" else set()
        if {a[0], b[0]} <= names:
            r = _matches(f.get("relations") or [], a, op, b)
            if r is not None:
                return "%s.relations %s %s %s" % (f["name"], r["left"], r["op"], r["right"])
    return None


# "four distinct integers a, b, c, d", "pairwise distinct numbers x, y and z"
_GROUP_ID = r"[A-Za-z][A-Za-z0-9]*(?:_\{[^{}\s]{1,12}\}|_[A-Za-z0-9]{1,6})?"
DISTINCT_GROUP = re.compile(r"\b(?:pairwise\s+)?(?:distinct|different)\s+(?:[\w-]+\s+){0,2}?(?:integers|numbers|values)\s+("
                            + _GROUP_ID + r"(?:\s*,\s*" + _GROUP_ID + r")*(?:\s*,?\s+and\s+" + _GROUP_ID + r")?)(?![\w{])", re.I)


def distinct_group(text):
    """R7: the names a "distinct integers a, b, c" phrase lists (at least two), else []."""
    m = DISTINCT_GROUP.search(text)
    if not m:
        return []
    names = [x for x in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", m.group(1)) if x]
    return names if len(names) >= 2 else []


def _distinct_scalars(mf, start):
    """R7: "distinct integers a, b, c, d" over scalars: every pair has a ne (or strict) relation.
    None when the clause lists no group of integer scalars, False when such a group is not stated."""
    names = distinct_group(mf.flat[start:start + 400].split(". ")[0])
    fields = [mf.named([x]) for x in names]
    if not names or any(len(f) != 1 for f in fields):
        return None
    fields = [next(iter(f)) for f in fields]
    if len(set(fields)) != len(fields) or any(mf.fields[f].get("kind") != "int" for f in fields):
        return None
    pairs = {(r.get("left"), r.get("right")) for r in mf.relations
             if type(r) is dict and (r.get("op") == "ne" or r.get("op") in ("lt", "gt")) and not r.get("offset")}
    if all((x, y) in pairs or (y, x) in pairs for i, x in enumerate(fields) for y in fields[i + 1:]):
        return "relations ne " + " ".join(fields)
    return False


def _number_atom(mf, value, start, end, names, aggregate, across, context=()):
    if aggregate:
        # A total over all cases is the repeat total (DE-16); within one body, a constraint.
        if across or mf.repeat:
            total = (mf.repeat or {}).get("total")
            for item in (total if type(total) is list else [total]):
                if type(item) is dict and item.get("max") == value and item.get("of") in mf.named(list(names) + list(context)):
                    return "repeat.total"
            return _word_total(mf, value, context)
        for predicate, spans in mf.constraints:
            if mf.covers(spans, start, end) and "sum" in json.dumps(predicate):
                return "constraint"
        return None
    named = mf.named(names) - mf.edge_names
    found = {}
    for field, attr, spans in mf.evidence:
        if not mf.covers(spans, start, end) or (value not in mf.values(field, attr) and not _implied_value(mf, field, attr, value)):
            continue
        if named and field not in named and field not in mf.edge_names:
            continue
        found.setdefault(field, "%s.%s" % (field, attr))
    if named and named <= set(found):
        return ", ".join(found[f] for f in sorted(named))
    if not named and found:
        return next(iter(found.values()))
    if mf.repeat and not named and mf.covers(mf.repeat_spans, start, end) and \
            value in {v for v in (mf.repeat.get("min"), mf.repeat.get("max"), mf.repeat.get("declared_max")) if type(v) is int}:
        return "repeat"
    return mf.constraint_at(start, end, names) or mf.legacy_at(start, end)


def _endpoint_chain(mf, terms, ops):
    """`base <= u, v <= n` (or `0 <= u < n`) over an edge list's vertex count is the edge list itself."""
    if len(terms) != 3:
        return None
    (_, low), (_, mid), (_, high) = terms
    if mf.named(_idents(mid)) - mf.edge_names:
        return None
    for e in mf.edges:
        base, n = e.get("base", 1), e.get("vertices_from")
        if _value(low) != base or ops[0] != "\u2264" or not _NUM_FULL.match(low):
            continue
        top = high.replace(" ", "")
        if (base == 1 and ops[1] == "\u2264" and top == n) or \
                (base == 0 and ((ops[1] == "<" and top == n) or (ops[1] == "\u2264" and top == n + "-1"))):
            return "%s.endpoints" % e["name"]
    return None


def _relation(mf, left, op, right, start, end):
    ln, rn = _idents(left), _idents(right)
    lf, rf = mf.named(ln), mf.named(rn)
    lb, rb = {_base(x) for x in ln}, {_base(x) for x in rn}
    # DE-18: a written-out order "a_1 <= a_2 <= ... <= a_n": consecutive literal
    # subscripts, or an ellipsis on one side, over one list.
    ellipsis = lambda names: len(names) == 1 and names[0] in ("ldots", "dots", "cdots")
    index = lambda x: re.fullmatch(r"[A-Za-z]_?\{?(\d+)\}?", x)
    pair = (len(ln) == len(rn) == 1 and lb == rb and index(ln[0]) and index(rn[0])
            and int(index(rn[0]).group(1)) == int(index(ln[0]).group(1)) + 1)
    if (pair and lf) or (ellipsis(ln) and rf) or (ellipsis(rn) and lf):
        f = mf.fields[next(iter(lf or rf))]
        if f.get("kind") == "ints":
            descending = op in "\u2265>"
            if (f.get("descending") if descending else f.get("sorted")) and (op not in "<>" or f.get("unique")):
                return "%s.%s" % (f["name"], "descending" if descending else "sorted")
    # Order between neighbouring elements: a_i >= a_{i+1}.
    if re.search(r"[+-]\s*1\b", left + " " + right) and lb == rb and len(lb) == 1 and lf:
        f = mf.fields[next(iter(lf))]
        if f.get("kind") == "ints":
            later_is_right = "+" in right or "-" in left
            descending = (op in "\u2265>") == later_is_right
            if (f.get("descending") if descending else f.get("sorted")) and (op not in "<>" or f.get("unique")):
                return "%s.%s" % (f["name"], "descending" if descending else "sorted")
        return mf.constraint_at(start, end, ln + rn)
    if op == "\u2260":
        # Distinct endpoints: a simple graph, a tree or an acyclic graph has no loops.
        e = next((e for e in mf.edges if e.get("simple") or e.get("tree") or e.get("acyclic")), None)
        if e and not (lf | rf) - mf.edge_names:
            return "%s.%s" % (e["name"], next(k for k in ("simple", "tree", "acyclic") if e.get(k)))
        return _scalar_relation(mf, left, op, right) or _row_relation(mf, left, op, right) or mf.constraint_at(start, end, ln + rn)
    # m <= n(n-1)/2 over the edge list's vertex count.
    for e in mf.edges:
        n, m = e.get("vertices_from"), e.get("count_from")
        if m and n and lf == {m} and op == "\u2264" and re.fullmatch(re.escape(n) + r"\(" + re.escape(n) + r"-1\)(?:/2)?", right.replace(" ", "")):
            if any(re.search(r'"ref": "%s"' % re.escape(m), json.dumps(p)) for p in mf.declared):
                return "constraint"
    if len(lf) == 1 and len(rf) == 1 and len(ln) == 1 and len(rn) == 1:
        a, b = next(iter(lf)), next(iter(rf))
        # R7: the relation must also carry the clause's constant ("k <= n-1" is n - 1 >= k, not n >= k).
        by = _scalar_relation(mf, left, op, right) or _row_relation(mf, left, op, right)
        if by:
            return by
        fa, fb = mf.fields[a], mf.fields[b]
        for lst, par, rel, bound in ((fa, fb, op, right), (fb, fa, _FLIP[op], left)):
            if lst.get("kind") == "ints" and par.get("kind") == "int":
                coef = re.fullmatch(r"(\d*)\s*[*\u00b7]?\s*" + re.escape(next(iter(_idents(bound)), "")), bound.strip(), re.I)
                factor = int(coef.group(1)) if coef and coef.group(1) else 1
                if rel == "\u2264" and lst.get("max_from") == par["name"] and coef and factor == lst.get("max_from_factor", 1):
                    return "%s.max_from" % lst["name"]
                if rel == "\u2265" and lst.get("min_from") == par["name"] and coef and factor == 1:
                    return "%s.min_from" % lst["name"]
    return mf.constraint_at(start, end, ln + rn)


def _relation_atom(mf, left, op, right, start, end):
    found = []
    for a in _members(left):
        for b in _members(right):
            by = _relation(mf, a, op, b, start, end)
            if not by:
                return None
            found.append(by)
    return ", ".join(dict.fromkeys(found))


def _word_atom(mf, word, start, end, graph):
    if word in ("tree", "connected", "acyclic") and not graph:
        return "not a graph statement"
    if word in ("tree", "connected", "acyclic", "directed"):
        return mf.edge_flag(word) or mf.constraint_at(start, end)
    if word in ("simple", "unique", "permutation"):
        e = next((e for e in mf.edges if e.get("simple") or (e.get("tree") and not e.get("directed"))), None)
        if word == "simple":
            if e:return "%s.%s" % (e["name"], "simple" if e.get("simple") else "tree")
            return mf.constraint_at(start,end)
        # R7: a group of integer scalars is distinct only by its pairwise relations, never by a list flag.
        scalars = _distinct_scalars(mf, start) if word == "unique" else None
        if scalars is not None:
            return scalars or mf.constraint_at(start, end)
        f = mf.ints("unique")
        if f and (word != "permutation" or mf.fields[f].get("max_from") or mf.fields[f].get("length_from")):
            return "%s.unique" % f
        if word == "unique" and e:
            return "%s.simple" % e["name"]
        return (_records_flag(mf, "unique") if word == "unique" else None) or mf.constraint_at(start, end) or mf.legacy_at(start, end)
    if word in ("sorted", "descending"):
        f = mf.ints(word)
        return ("%s.%s" % (f, word)) if f else (_records_flag(mf, word) or mf.constraint_at(start, end))
    return mf.constraint_at(start, end) or mf.legacy_at(start, end) or (_char_counts_clause(mf, start) if word == "exactly" else None)


def _verbal(mf, start, end):
    """A comparison in words names no field; a declared relation or field-bounded list states it."""
    if mf.relations:
        return "relation %s %s %s" % tuple(mf.relations[0].get(k) for k in ("left", "op", "right"))
    for f in mf.fields.values():
        if f.get("kind") == "ints" and (f.get("max_from") or f.get("min_from")):
            return "%s.%s" % (f["name"], "max_from" if f.get("max_from") else "min_from")
    return mf.constraint_at(start, end) or mf.legacy_at(start, end)


_DATA_TYPE = re.compile(r"\b\d+\s*-?\s*bits?\b[^.]*\b(?:integer|data|variable)?\s*types?\b", re.I)


def _atoms(mf, at, text, graph):
    # DE-18: "use at least 64-bit integer type" advises on data types; it bounds no input value.
    if _DATA_TYPE.search(text):
        return []
    atoms, claimed = [], []
    aggregate = _AGGREGATE.search(text) is not None
    across = _ACROSS_CASES.search(text) is not None
    for terms, ops in _chain(text):
        claimed += [(o, o + len(t)) for o, t in terms]
        by = _endpoint_chain(mf, terms, ops) if mf.edges else None
        if not by and mf.repeat and not mf.repeat_spans and len(terms) == 3 and ops == ["\u2264", "\u2264"] \
                and _NUM_FULL.match(terms[0][1]) and _NUM_FULL.match(terms[2][1]) and not mf.named(_idents(terms[1][1])):
            # A repeat count without a verified quotation (e.g. made by
            # structural repair) is anchored by the chain with its exact bounds.
            r = mf.repeat
            if (_value(terms[0][1]), _value(terms[2][1])) == (r.get("min"), r.get("declared_max", r.get("max"))):
                by = "repeat"
        if by:
            atoms.append({"kind": "range", "text": show(" ".join(t for _, t in terms)), "mapped_by": by})
            continue
        for (o1, t1), op, (o2, t2) in zip(terms, ops, terms[1:]):
            n1, n2 = _NUM_FULL.match(t1) is not None, _NUM_FULL.match(t2) is not None
            if n1 and n2:
                continue
            label = show("%s %s %s" % (t1, op, t2))
            if n1 or n2:
                o, t, var = (o1, t1, t2) if n1 else (o2, t2, t1)
                names = _idents(var)
                if len(names) == 1 and names[0] in ("i", "j") and not mf.named(names):
                    continue  # an index range "(1 <= i <= n)" describes positions
                if not aggregate and _expression_bound(op, var):
                    # R7: "n+m != 0", "n/k <= 10^5": no field bound states a bound on a combination.
                    atoms.append({"kind": "expression", "text": label, "mapped_by": mf.constraint_at(at + o1, at + o2 + len(t2), names)})
                    continue
                v = _value(t)
                by = None if v is None else _number_atom(mf, v, at + o, at + o + len(t), names, aggregate, across, _idents(text))
                atoms.append({"kind": "aggregate" if aggregate else "bound", "text": label, "mapped_by": by})
            else:
                index = next((_idents(t)[0] for t in (t1, t2) if len(_idents(t)) == 1 and _idents(t)[0] in ("i", "j") and not mf.named(_idents(t))), None)
                if index and any(_indexed_by(t, index) for t in (t1, t2)):
                    # R6: "p_i < i" bounds each element by its own index; no field
                    # bound states that, so only a constraint quoting it maps it.
                    atoms.append({"kind": "relation", "text": label, "mapped_by": mf.constraint_at(at + o1, at + o2 + len(t2))})
                    continue
                if index:
                    continue  # "i <= n" of an index range
                atoms.append({"kind": "relation", "text": label, "mapped_by": _relation_atom(mf, t1, op, t2, at + o1, at + o2 + len(t2))})
    numeric = set()
    for m in list(_CMP_NUM.finditer(text)) + list(_RANGE_NUM.finditer(text)):
        numeric.add(m.start())
        for g in range(1, (m.lastindex or 0) + 1):
            o = m.start(g)
            if any(a <= o < b for a, b in claimed):
                continue
            v = _value(m.group(g))
            by = None if v is None else _number_atom(mf, v, at + o, at + m.end(g), [], aggregate, across, _idents(text))
            atoms.append({"kind": "aggregate" if aggregate else "bound", "text": show(m.group(0)), "mapped_by": by})
    whole = (at, at + len(text))
    formal = bool(atoms) or bool(re.search(r"\d", text))
    for m in _CMP.finditer(text):
        if m.start() in numeric or _SIMPLE.match(text, m.start()):
            continue
        own = _OWN_INDEX.search(text, m.end()) is not None or _own_bound(mf, text, m.end())
        # R7: "there is at least one beautiful sequence" claims existence; no relation between
        # two fields states it (only a constraint or an attribute that quotes it).
        exists = _EXISTENCE.match(text, m.end()) is not None
        by = mf.constraint_at(*whole) or mf.legacy_at(*whole) or (None if formal or own or exists else _verbal(mf, *whole))
        atoms.append({"kind": "comparison", "text": m.group(0), "mapped_by": by})
    for m in _CMP_NOUN.finditer(text):
        # Only a bound by the item's own index is read here; no field bound states it.
        if _own_bound(mf, text, m.end()) or _OWN_INDEX.search(text, m.end()):
            atoms.append({"kind": "comparison", "text": m.group(0), "mapped_by": mf.constraint_at(*whole) or mf.legacy_at(*whole)})
    for word, rx in WORDS:
        m = rx.search(text)
        if m:
            atoms.append({"kind": word, "text": m.group(0), "mapped_by": _word_atom(mf, word, *whole, graph)})
    parity = _SCALAR_PARITY.fullmatch(text)
    for m in _CHRONOLOGICAL.finditer(text):
        # R7: "given in chronological order" is an order of the items (a sorted column, list or rows).
        if not re.search(r"\bnot\b|n't\b", text):
            atoms.append({"kind": "sorted", "text": m.group(0), "mapped_by": _word_atom(mf, "sorted", *whole, graph)})
    for m in _ELEMENT_SET.finditer(text):
        # R7: "a_i is either zero or odd": a value set of every element of a list.
        atoms.append({"kind": "element_set", "text": m.group(0), "mapped_by": _element_set(mf, m)})
    if parity:
        name, word = (part.lower() for part in parity.groups())
        if mf.fields.get(name, {}).get("kind") == "int":
            remainder = int(word == "odd")
            expr = {"mod": [{"ref": name}, 2]}
            exact = ({"eq": [expr, remainder]}, {"eq": [remainder, expr]},
                     {"ne": [expr, 1 - remainder]}, {"ne": [1 - remainder, expr]})
            covered = any(predicate in exact and mf.covers(spans, *whole) for predicate, spans in mf.constraints)
            atoms.append({"kind": "parity", "text": parity[0], "mapped_by": "constraint" if covered else None})
    for m in _ADJ_PARITY.finditer(text):
        word, name = m.group(1).lower(), m.group(2).lower()
        if mf.fields.get(name, {}).get("kind") != "int":
            continue
        remainder = int(word == "odd")
        expr = {"mod": [{"ref": name}, 2]}
        exact = ({"eq": [expr, remainder]}, {"eq": [remainder, expr]},
                 {"ne": [expr, 1 - remainder]}, {"ne": [1 - remainder, expr]})
        span = (at + m.start(), at + m.end())
        covered = any(predicate in exact and mf.covers(spans, *span) for predicate, spans in mf.constraints)
        atoms.append({"kind": "parity", "text": m.group(0), "mapped_by": "constraint" if covered else None})
    return atoms


def clause_coverage(statement, manifest, evidence, checks, constraints=(), repeat_quote=""):
    """Map every constraint-bearing source clause to the manifest.

    `checks` are the literal checks of `review_draft` (only verified quotations
    count), `constraints` pairs each declared predicate with its quotation, and
    `repeat_quote` is the verified repeat-count quotation (or empty).
    """
    s, found = source_clauses(statement)
    if found is None:
        return {"complete": False, "reason": "no Input section", "clauses": [], "unmapped": []}
    mf = _Manifest(s, manifest, evidence, checks, list(constraints), repeat_quote, statement)
    graph = _GRAPH_CONTEXT.search(statement) is not None
    result, oracle = [], []
    primary = previous = None  # last bearing clause / last clause of any kind
    pending = False            # a bare "that is" was just read
    restating_sentence = None  # sentence in which a restatement marker was read
    for at, text, _inside, sentence_end in found:
        lead = _MARKER_PREFIX.match(text)
        body_at, body = (at + lead.end(), text[lead.end():]) if lead and lead.end() < len(text) else (at, text)
        if FORMULA_MARK in text:
            # A formula the importer could not read: no description may claim
            # to state it; only the operator's transcription removes the mark.
            entry = {"text": show(text), "start": at, "end": at + len(text), "status": "unmapped",
                     "atoms": [{"kind": "formula_image", "text": show(text[:80]), "mapped_by": None}]}
            result.append(entry)
            primary = previous = entry
            continue
        if _ORACLE.search(body):
            oracle.append(show(text))
            continue
        atoms = _atoms(mf, body_at, body, graph)
        if not atoms and _MARKER.search(text):
            # A guarantee without formal content extends to the end of its
            # sentence ("..., no word contained ..."); only a constraint or an
            # exact legacy quotation covering it can state it.
            spans = [(body_at, body_at + len(body))] + ([(body_at, sentence_end)] if sentence_end > body_at + len(body) else [])
            by = (next((x for a, b in spans for x in (mf.constraint_at(a, b), mf.legacy_at(a, b)) if x), None)
                  or _char_counts_clause(mf, body_at) or _subsequence_clause(mf, body))
            atoms = [{"kind": "guarantee", "text": show(body[:80]), "mapped_by": by}]
        bare = _RESTATE.fullmatch(text.strip(" .")) is not None
        if bare or _RESTATE.match(text):
            restating_sentence = sentence_end
        if not atoms:
            if bare:
                pending = True
            elif restating_sentence != sentence_end:
                previous, pending = (at, at + len(text), show(text), False), False
            continue
        entry = {"text": show(text), "start": at, "end": at + len(text), "atoms": atoms}
        restating = pending or _RESTATE.match(text) is not None or restating_sentence == sentence_end
        pending = False
        mapped = all(a["mapped_by"] for a in atoms)
        if restating and primary is not None and previous is primary:
            entry.update(status="restates", restates=primary["text"])
        elif restating and previous is not None and type(previous) is tuple and not mapped:
            # "No passenger enters at the last stop. That is, b_n = 0": the
            # restatement and the clause it restates are one guarantee.
            a, b, said = previous[:3]
            by = mf.constraint_at(a, b) or mf.legacy_at(a, b)
            entry.update(status="restates" if by else "unmapped", restates=said, mapped_by=by)
            primary = entry
        else:
            entry["status"] = "mapped" if mapped else "unmapped"
            primary = entry
        previous = primary if entry["status"] != "restates" or "mapped_by" in entry else previous
        result.append(entry)
    unmapped = list(dict.fromkeys(c["text"] for c in result if c["status"] == "unmapped"))
    hints = {}
    for c in result:
        if c["status"] == "unmapped" and c["text"] not in hints:
            atom = next((a for a in c["atoms"] if not a["mapped_by"]), c["atoms"][0])
            hints[c["text"]] = repair_hint(atom, bool(mf.edges), c["text"])
    return {"complete": True, "clauses": result, "unmapped": unmapped, "hints": hints, "oracle_guarantees": oracle,
            "_spans": [(c["start"], c["end"]) for c in result if c["status"] != "unmapped"], "_source": mf.flat}


def formula_gap(statement):
    """The first constraint-bearing clause holding an untranscribed formula image, or ''."""
    if FORMULA_MARK not in statement:
        return ""
    _, found = source_clauses(statement)
    return next((show(text) for _, text, _, _ in found or () if FORMULA_MARK in text), "")


def repair_hint(atom, has_edges, clause=""):
    """What in the manifest could state an unmapped atom (repair feedback only)."""
    kind, text = atom["kind"], atom["text"]
    if kind == "formula_image":
        return "a formula on the original page is an image without text; the operator must type it (it cannot be inferred)"
    if kind == "relation" and "\u2260" in text:
        return "an edge list states it with simple: true (or tree / acyclic)" if has_edges else "declare a constraint (ne) quoting this sentence"
    if kind == "relation":
        return "a relations entry for two integer fields, min_from/max_from on a list, or a constraint quoting this sentence"
    if kind == "bound":
        return "cite this inequality for the field's min/max (or the repeat count)"
    if kind == "expression":
        return ('declare a constraint whose quote is this clause, e.g. "n+m != 0" is {"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]} '
                'and "n/k <= 10^5" is {"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}')
    if kind == "aggregate":
        return "a sum within one input body is a constraint with sum; a total over all test cases is repeat.total {of, max}"
    if kind == "parity":
        return "quote this clause and declare mod(field, 2) equal to 1 for odd or 0 for even"
    if kind in ("tree", "connected", "acyclic", "directed", "simple"):
        return "set %s: true on the edge list and cite this sentence" % kind
    if kind in ("unique", "permutation"):
        return ("set unique: true on the list (a permutation also needs min 1 and max_from n); separate integers on one line "
                "are distinct by relations {left, right, op: \"ne\"} between every pair")
    if kind in ("sorted", "descending"):
        return "set %s: true on the list" % kind
    if kind not in ("bound", "aggregate", "relation") and re.search(r"\b(?:evenness|parity|odd|even)\b", text + " " + clause, re.I):
        # The expression language counts list items by remainder.
        return ('declare a constraint whose quote is this sentence; a parity count uses {"count": {"of": "<list>", "mod": [2, 0]}} '
                '(even items) or [2, 1] (odd items), e.g. exactly one item differs in parity: '
                '{"any": [{"eq": [{"count": {"of": "<list>", "mod": [2, 0]}}, 1]}, {"eq": [{"count": {"of": "<list>", "mod": [2, 1]}}, 1]}]}')
    return "declare a constraint whose quote is this sentence"


FLAG_WORDS = {"tree": WORDS[0][1], "connected": WORDS[1][1], "acyclic": WORDS[2][1], "directed": WORDS[3][1], "simple": _SIMPLE}


def explicit_graph_guarantees(statement):
    """Positive source evidence for an edge list, excluding examples and
    illustrative output descriptions. A simple graph needs BOTH restrictions.
    The caller must bind the evidence to exactly one unambiguous edge list."""
    lines=[line.strip() for line in statement.splitlines()]
    try:a=lines.index("Input");b=lines.index("Output",a+1)
    except ValueError:return {}
    chunks=[]
    for i,line in enumerate(lines[:b]):
        if i==a or not line:continue
        for sentence in _SENTENCE.split(notation(line)):
            if a<i<b or _MARKER.search(sentence) or _GIVEN.search(sentence):
                chunks.append(sentence.strip())
    def match(rx):
        return [s for s in chunks if re.search(rx,s,re.I)]
    # Direct declarations, rather than phrases such as "connected by an edge"
    # or a graph appearing as an output choice.
    connected=match(r"\b(?:given |input )?(?:graph|network)\s+(?:is|will be|must be)\s+(?:always )?connected\b|\b(?:given|have got|have)\s+(?:a|an)\s+connected\s+(?:non-directed |undirected |directed )?(?:graph|network)\b")
    directed=match(r"\b(?:given|have got|have)\s+(?:a|an)\s+directed\s+graph\b|\b(?:graph|edges|arcs)\s+(?:is|are)\s+directed\b|\bdirected acyclic graph\b")
    acyclic=match(r"\b(?:graph|input graph)\s+(?:is|will be)\s+acyclic\b|\bdirected acyclic graph\b|\bgraph\s+(?:has|contains)\s+no cycles\b")
    tree=match(r"\b(?:given|have got|have)\s+(?:a|an)\s+(?:rooted )?tree\b|\b(?:given )?(?:graph|set of edges)\s+(?:is|specifies|forms)\s+a\s+(?:rooted )?tree\b")
    simple=match(r"\b(?:given|have got|have)\s+(?:a|an)\s+simple\s+(?:undirected |directed )?graph\b|\bgraph\s+is\s+simple\b")
    no_loop=match(r"\b(?:no|without)\s+(?:any )?(?:self-?loops?|loops)\b|\bno edge connects? (?:a |the )?(?:node|vertex) (?:with|to) itself\b|\bno (?:multiple|parallel|repeated|duplicate)\s+(?:edges|routes)\s+(?:or|and)\s+(?:self-?loops?|loops)\b|\b(?:[a-zA-Z]_\{?[ij]\}?|[a-zA-Z][ij]|[uvxy])\s*(?:\u2260|\\ne(?:q)?\b|!=)\s*(?:[a-zA-Z]_\{?[ij]\}?|[a-zA-Z][ij]|[uvxy])\b")
    # Restrict a symbolic inequality to an edge-describing sentence.
    no_loop=[s for s in no_loop if not re.search(r"\u2260|\\ne(?:q)?\b|!=",s) or re.search(r"\b(?:edge|edges|pair|pairs|vertices|friends|route|routes)\b",s,re.I)]
    no_parallel=match(r"\b(?:no|without)\s+(?:any )?(?:multiple|parallel|repeated|duplicate)\s+(?:edges|routes|arcs|connections)\b|\bat most one (?:edge|route|arc|connection) between (?:any )?(?:two|each pair of)\b|\b(?:each|every) (?:unordered )?pair (?:is |are )?(?:listed|given|written|specified) at most once\b")
    forbidden=re.compile(r"\b(?:may|can|might)\s+(?:contain|have|include)\b|\b(?:not necessarily|need not be|may not be|not guaranteed)\b",re.I)
    def clean(items):return [s for s in items if not forbidden.search(s)]
    result={}
    for flag,items in (("connected",connected),("directed",directed),("acyclic",acyclic),("tree",tree)):
        if clean(items):result[flag]=clean(items)
    if clean(simple):result["simple"]=clean(simple)
    elif clean(no_loop) and clean(no_parallel):result["simple"]=list(dict.fromkeys(clean(no_parallel)+clean(no_loop)))
    return result


def stating_sentences(statement, flag):
    """Sentences of the Input section (or guarantee / "you are given a graph"
    sentences elsewhere) that state a graph flag in its own words, as exact
    substrings of the flat normal form; negated or permissive wording does not count."""
    rx = FLAG_WORDS[flag]
    lines = [x.strip() for x in statement.split("\n")]
    try:
        a = lines.index("Input")
        b = a + 1 + lines[a + 1:].index("Output")
    except ValueError:
        return []
    out = []
    for i, line in enumerate(lines):
        if i == a or i == b or not line:
            continue
        flat = notation(line)
        cuts = [0] + [m.end() for m in _SENTENCE.finditer(flat)] + [len(flat)]
        for x, y in zip(cuts, cuts[1:]):
            sentence = flat[x:y].strip()
            if not (a < i < b or _MARKER.search(sentence) or _GIVEN.search(sentence)):
                continue
            if rx.search(sentence):
                out.append(sentence)
    return out


_QUOTED = re.compile(r"\"([^\"]{3,300})\"|\u201c([^\u201d]{3,300})\u201d|\u00ab([^\u00bb]{3,300})\u00bb|'([^']{3,300})'")
_RELATION_SNIPPET = re.compile(r"\S+\s*[\u2264<\u2265>\u2260=]\s*\S+(?:\s*[\u2264<\u2265>\u2260=]\s*\S+)*")


def note_blocks(note, coverage):
    """True when a model note must keep blocking although every clause is mapped.

    Only a note stating that the source gives no (further) constraint can
    become an operator note. It still blocks if coverage is incomplete, if it
    is about the output (answers, checkers), or if it quotes source text
    (quotation marks or a relation) that no mapped clause covers.
    """
    if not coverage.get("complete") or coverage.get("unmapped"):
        return True
    flat, mapped = coverage["_source"], coverage["_spans"]
    if not _ABSENCE.search(note) and not _OUTPUT_TERMS.search(note):
        # DE-16: a note that is a verbatim source sentence already mapped by the
        # manifest (the model repeating a represented guarantee) does not block.
        q = norm(note.replace("*", "\u00b7")).strip(" .")
        # DE-19: a restated sentence may start with a capital ("The sum of n ..." inside "... that the sum of n ...").
        hits = [m for m in re.finditer(re.escape(q), flat, re.I)] if len(q) >= 20 else []
        if hits and all(any(a <= m.start() + 1 and m.end() - 1 <= b for a, b in _merge(mapped, flat)) for m in hits):
            return False
        return True
    if _OUTPUT_TERMS.search(note):
        return True
    text = norm(note)
    snippets = [next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)]
    snippets += [m.group(0).strip(".,;()") for m in _RELATION_SNIPPET.finditer(text)]
    for snippet in snippets:
        q = norm(snippet)
        if len(q) < 3:
            continue
        for m in re.finditer(r"(?<![0-9A-Za-z])" + re.escape(q) + r"(?![0-9A-Za-z])", flat):
            if not any(a <= m.start() and m.end() <= b for a, b in mapped):
                return True
    return False


_JOINED = re.compile(r"[\s,;]*(?:and|or)?[\s,;]*", re.I)


def _merge(spans, flat=None):
    """Adjacent or overlapping mapped clause spans as one interval. DE-26: two mapped
    clauses joined only by punctuation and "and"/"or" are one span too."""
    out = []
    for a, b in sorted(spans):
        if out and (a <= out[-1][1] + 3 or (flat is not None and _JOINED.fullmatch(flat[out[-1][1]:a]))):
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def public(coverage):
    """Coverage report without the private position data."""
    return {k: v for k, v in coverage.items() if not k.startswith("_")}
