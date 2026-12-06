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

R7 (per clause, not per sentence): a bound of an expression of several fields
(n+m != 0, n/k <= 10^5, \\frac{n}{k}) is stated only by a constraint naming all
of them and its number; x != v only by a range that excludes v; x = v only by a
range equal to the stated values; a relation only by the same relation after
exact integer offsets (k <= n-1 is k < n); numbers are evaluated exactly
(10^6 - 1); a comparison sign that no chain reads, an existence or cross-input
guarantee, and a verbal comparison naming other fields stay unmapped. Negated
flag words ("not guaranteed to be distinct") and sentences about hacks are not
requirements of the tests.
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
    # R7: a TeX fraction is a quotient: \frac{n}{k} <= 10^5 is (n)/(k) <= 10^5 (239A).
    t = re.sub(r"\\[dt]?frac\s*\{([^{}]{1,40})\}\s*\{([^{}]{1,40})\}", r"(\1)/(\2)", t)
    # TeX strict comparisons (a_i \lt a_{i+1}) are relations like < and > (AX-R2, 1613C).
    t = re.sub(r"\\lt(?![A-Za-z])", "<", t)
    t = re.sub(r"\\gt(?![A-Za-z])", ">", t)
    # A subscript is one identifier: a_{i + 1} is written like a_{i+1}.
    t = re.sub(r"_\{([^{}]{1,12})\}", lambda m: "_{" + m.group(1).replace(" ", "") + "}", t)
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
# R7: |s| (a length) or |a_i| (an absolute value) is one term of a chain.
_ABS = r"\|[^|\u2264<\u2265>\u2260=;,]{1,30}\|"
# "2h" (implicit product) before a plain number so that it is one term.
# R7: an ellipsis inside a written-out order (t_1 <= t_2 <= \ldots <= t_n) is one term.
_ELL = r"\\[lc]?dots|\u2026|\.\.\."
_ATOM = r"(?:\d+%s|%s|%s(?:\s*%s)?|%s|%s|%s)" % (_ID, _NUM, _ID, _PAREN, _PAREN, _ABS, _ELL)
_EXPR = r"%s(?:\s*[-+*/\u00b7^]\s*%s)*" % (_ATOM, _ATOM)
_GROUP = r"%s(?:\s*\x00\s*%s)+" % (_EXPR, _EXPR)
_TERM_END = re.compile(r"(?:%s|%s)\s*$" % (_GROUP, _EXPR))
_TERM_START = re.compile(r"^\s*(?:%s|%s)" % (_GROUP, _EXPR))
_TERM_FULL = re.compile(r"^\s*(?:%s|%s)\s*$" % (_GROUP, _EXPR))
_NUM_FULL = re.compile(r"^\s*(?:%s)\s*$" % _NUM)
# "1 <= v, u <= n": the commas of a variable group are not clause boundaries.
_MEMBER = r"(?:%s|%s)" % (_ID, _ABS)  # R7: "1 <= |s|, |t| <= 20" is one group too
_VAR_GROUP = re.compile(r"((?:^|(?<=[\s(,;]))(?:%s)\s*[\u2264<\u2265>])(\s*%s(?:\s*,\s*%s)+\s*)(?=[\u2264<\u2265>])" % (_NUM, _MEMBER, _MEMBER))
_SPLIT = re.compile(r";|(?<!guaranteed),|:(?=\s)|(?<![0-9)])\s+(?:and|but|while|whereas)\s+(?![0-9(])")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"\u00ab(])")
_RESTATE = re.compile(r"^(?:that is|i\.\s?e\.?|in other words|more formally|formally|this (?:particularly |also )?means(?: that)?)\b", re.I)
_MARKER = re.compile(r"\bguaranteed\b|\bit is known\b|\byou may assume\b", re.I)
# "You are given a directed acyclic graph ...": a sentence outside Input that
# describes the input graph. It selects the sentence; it is not itself a guarantee.
_GIVEN = re.compile(r"\byou are given an? (?:[\w-]+,?\s+){0,5}?(?:graph|tree|forest|DAG)\b", re.I)
_MARKER_PREFIX = re.compile(r"^(?:it(?:'|\u2019| i)s (?:also )?guaranteed,? that|it is known that|you may assume that|guaranteed that)\s+", re.I)
# R7: a sentence that opens with hacks ("In hacks ...", "For hacks ...") describes the
# input a hacker may give, not a guarantee about the tests (1244A); it is listed, not mapped.
_HACK = re.compile(r"^\W*(?:(?:in|for|during|when making)\s+(?:the\s+|a\s+)?hacks?\b|hacks?\b)", re.I)
# R7: a guarantee that something exists or relates two inputs ("t is a subsequence of s",
# "there is at least one beautiful sequence") needs a constraint that states it (1492C).
_EXISTS = re.compile(r"\bthere (?:is|are|exists?|will be) (?:always )?(?:at least one|exactly one|an?|some)\b"
                     r"|\bsub(?:sequence|string|array|segment|word|set)s? of\b|\bprefix of\b|\bsuffix of\b"
                     r"|\bcan (?:always )?be (?:obtained|formed|made|transformed|reached|built|achieved|constructed|split|divided)\b"
                     r"|\bis (?:always )?(?:possible|reachable|achievable|solvable)\b|\bexists?\b", re.I)
# R7: a flag word under a negation states no requirement: "not guaranteed to be distinct",
# "not necessarily sorted", "need not be connected" (593A). "may"/"can" do not negate:
# "a_i can be any distinct integers" still requires distinct values.
_NEGATED = re.compile(r"(?:\bnot\b|n't\b|\bnever\b|\bnecessarily\b)[\w\s,'-]{0,30}$", re.I)
# A guarantee about the solution, not the input format: the manifest cannot
# state it, so it is listed for the operator instead of blocking.
# R7: "the words are not guaranteed to be distinct" is no guarantee at all (1363A, 593A).
_NOT_GUARANTEED = re.compile(r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+)?guaranteed\b|\bno guarantee", re.I)
_ORACLE = re.compile(r"\b(?:answer|solution)s?\s+(?:always\s+)?exists?\b|\bthere (?:is|exists) (?:always )?(?:at least one |an? )?(?:valid )?(?:answer|solution)\b|\b(?:answer|solution) (?:is|will be) (?:always )?(?:possible|defined)\b", re.I)
_NOT = r"(?<!\bnot )(?<!\bnot necessarily )(?<!\bnecessarily )(?<!\bmay not be )(?<!\bneed not be )"
_GRAPH_CONTEXT = re.compile(r"\b(?:vert(?:ex|ices)|nodes?|edges?|graph)\b", re.I)
_NO_TWO = re.compile(r"\bno two\s+(?:[\w-]+\s+){0,3}?(?:are|is|have|has|share|lie|located|coincide|stand|occupy|equal)\b", re.I)
_NEIGHBOURS = re.compile(r"\b(?:adjacent|consecutive|neighbou?ring|neighbou?rs?|successive|in a row)\b", re.I)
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
    v = _numeric(term)
    if v is not None:
        return v
    found = literal_numbers(term)
    if len(found) != 1:
        return None
    try:
        return int(next(iter(found)))
    except ValueError:
        return None


def _arith(text):
    """The exact integer value of a numeric expression (10^6 - 1, 2·10^5, 2^31 - 1), else None."""
    s = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", text.strip()).replace("\u00b7", "*").replace(" ", "")
    tokens = re.findall(r"\d+|[-+*^()]|.", s)
    if not tokens or any(not re.fullmatch(r"\d+|[-+*^()]", x) for x in tokens):
        return None
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        pos[0] += 1
        return tokens[pos[0] - 1]

    def atom():
        x = take() if peek() is not None else None
        if x == "(":
            v = expr()
            if take() != ")":
                raise ValueError
            return v
        if x is None or not x.isdigit():
            raise ValueError
        return int(x)

    def power():
        v = atom()
        if peek() == "^":
            take()
            e = unary()
            if e < 0 or e > 63 or abs(v) > 10 ** 6:
                raise ValueError
            v = v ** e
        return v

    def unary():
        if peek() in ("-", "+"):
            sign = -1 if take() == "-" else 1
            return sign * unary()
        return power()

    def term():
        v = unary()
        while peek() == "*":
            take()
            v *= unary()
        return v

    def expr():
        v = term()
        while peek() in ("+", "-"):
            v = v + term() if take() == "+" else v - term()
        return v

    try:
        v = expr()
    except (ValueError, IndexError, RecursionError):
        return None
    return v if pos[0] == len(tokens) and abs(v) < 10 ** 40 else None


def _numeric(term):
    """The value of a chain term that is only a number or exact arithmetic on numbers."""
    t = term.strip()
    if not t or re.search(r"[A-Za-z_|]", t) or not re.search(r"\d", t):
        return None
    return _arith(t)


def _compound(term):
    """True when a chain term is an expression of fields (n+m, n/k, 2k, (n)/(k)), not one field."""
    for member in _members(term):
        # A subscript (a_{i+1}, a[i]) is part of its identifier.
        bare = re.sub(r"_\{[^{}]*\}|\[[^\[\]]*\]", "_", member.strip())
        if bare.startswith("|") and bare.endswith("|"):
            bare = bare[1:-1].strip()
        if len(_idents(bare)) != 1 or re.search(r"[-+*/\u00b7^()]|\d[A-Za-z]", bare):
            return True
    return False


_LIN = re.compile(r"\s*(%s)\s*(?:([-+])\s*(\d{1,2}))?\s*" % _ID)


def linear_relation(left, op, right):
    """(a, op, b) for an exact integer relation between two fields with constant offsets.

    "k <= n-1" is k < n and "a < b+1" is a <= b; any other offset, or a term
    that is not one identifier with an optional +-c, gives None.
    """
    lm, rm = _LIN.fullmatch(left), _LIN.fullmatch(right)
    if not lm or not rm or op not in "\u2264<\u2265>=":
        return None
    ca = int(lm.group(3)) * (-1 if lm.group(2) == "-" else 1) if lm.group(2) else 0
    cb = int(rm.group(3)) * (-1 if rm.group(2) == "-" else 1) if rm.group(2) else 0
    d = cb - ca  # left op right  <=>  a op b + d
    if d == 0:
        return lm.group(1), op, rm.group(1)
    exact = {("\u2264", -1): "<", ("<", 1): "\u2264", ("\u2265", 1): ">", (">", -1): "\u2265"}
    return (lm.group(1), exact[(op, d)], rm.group(1)) if (op, d) in exact else None


def negated(text, m):
    """True when the flag word matched by `m` is under a negation in its clause."""
    return _NEGATED.search(text[max(0, m.start() - 60):m.start()]) is not None


def stated(rx, text):
    """The first match of a flag word that is not negated, else None."""
    return next((m for m in rx.finditer(text) if not negated(text, m)), None)


def _idents(term):
    return [m.group(0) for m in re.finditer(_ID, term)]


def _members(term):
    # R7: a separator inside a subscript (a_{i,j}) does not split the term.
    return [x.strip() for x in re.split(GROUP_SEP + r"(?![^{}]*\})", term)]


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
    # R7: a comma inside a subscript (a_{i,j}) does not end a clause (1703E).
    masked = re.sub(r"\{[^{}]*\}", lambda m: m.group(0).replace(",", GROUP_SEP), masked)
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
                if _HACK.match(sentence):
                    continue
                end = line_at + x + len(sentence.rstrip(" .;:"))
                for seg_at, seg in _segments(sentence, line_at + x):
                    found.extend((at, text, inside, end) for at, text in _clauses(seg, seg_at))
    found.sort()
    return s, found


def hack_sentences(statement):
    """R7: Input sentences that only describe hacks (listed for the operator, never mapped)."""
    s = normalized_source(statement)
    head = re.search(r"(?m)^Input$", s)
    tail = re.search(r"(?m)^Output$", s[head.end():]) if head else None
    if not head or not tail:
        return []
    out = []
    for line in s[head.end():head.end() + tail.start()].split("\n"):
        cuts = [0] + [m.end() for m in _SENTENCE.finditer(line)] + [len(line)]
        out += [line[x:y].strip() for x, y in zip(cuts, cuts[1:]) if _HACK.match(line[x:y])]
    return out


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
            if x in ("a", "A", "I") and not self.math:
                continue  # an article or the pronoun in prose (R7)
            for f in self.fields:
                if x.lower() == f.lower() or _base(x) == f.lower():
                    out.add(f)
            if not out and x.lower() != _base(x) and _base(x) in self.aliases:
                out.add(self.aliases[_base(x)])
        return out

    math = True

    def prose_named(self, text):
        """Fields named in a clause read as prose (the article "a" is not field a)."""
        self.math = False
        try:
            return self.named(_idents(text))
        finally:
            self.math = True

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

    def constraint_at(self, start, end, names=(), value=None, every=False):
        """A declared constraint whose quotation covers the clause and names its fields.

        R7: with `every`, the predicate must name every field of the clause (not one of
        them), and with `value` it must contain that literal (or the next integer, for a
        strict comparison written the other way): a constraint about other fields or
        numbers of the same sentence does not state this clause.
        """
        named = self.named(names)
        for predicate, spans in self.constraints:
            if not self.covers(spans, start, end):
                continue
            text = json.dumps(predicate)
            refs = set(re.findall(r'"(?:ref|len|sum|min_of|max_of|distinct|of)": "([A-Za-z][A-Za-z0-9_]*)"', text))
            if value is not None and not {value, value - 1, value + 1} & {int(x) for x in re.findall(r"(?<![\w\"])-?\d+(?![\w\"])", text)}:
                continue
            if every and named and not named <= refs:
                continue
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


def _number_atom(mf, value, start, end, names, aggregate, across, context=()):
    if aggregate:
        # A total over all cases is the repeat total (DE-16); within one body, a constraint.
        if across or mf.repeat:
            total = (mf.repeat or {}).get("total")
            for item in (total if type(total) is list else [total]):
                if type(item) is dict and item.get("max") == value and item.get("of") in mf.named(list(names) + list(context)):
                    return "repeat.total"
            return None
        for predicate, spans in mf.constraints:
            if mf.covers(spans, start, end) and "sum" in json.dumps(predicate):
                return "constraint"
        return None
    named = mf.named(names) - mf.edge_names
    found = {}
    for field, attr, spans in mf.evidence:
        if not mf.covers(spans, start, end) or value not in mf.values(field, attr):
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


def _excluded(mf, names, value):
    """R7: "x != v" is stated by the field domain only when v lies outside every named field's range."""
    named = mf.named(names) - mf.edge_names
    if not named:
        return None
    for f in sorted(named):
        field = mf.fields[f]
        low, high = field.get("min"), field.get("declared_max", field.get("max"))
        if field.get("kind") not in ("int", "ints") or type(low) is not int or type(high) is not int or low <= value <= high:
            return None
    return ", ".join("%s.range excludes %d" % (f, value) for f in sorted(named))


def _equal_values(mf, var, values):
    """R7: "a_i = 0 or a_i = 1" is stated by the range 0..1 only when the values are exactly that range."""
    named = mf.named(_idents(var)) - mf.edge_names
    if len(named) != 1:
        return False
    f = mf.fields[next(iter(named))]
    low, high = f.get("min"), f.get("declared_max", f.get("max"))
    return type(low) is int and type(high) is int and high - low < 64 and set(values) == set(range(low, high + 1))


def _endpoint_chain(mf, terms, ops):
    """`base <= u, v <= n` (or `0 <= u < n`) over an edge list's vertex count is the edge list itself."""
    if len(terms) != 3:
        return None
    (_, low), (_, mid), (_, high) = terms
    if mf.named(_idents(mid)) - mf.edge_names:
        return None
    for e in mf.edges:
        base, n = e.get("base", 1), e.get("vertices_from")
        if _numeric(low) != base or ops[0] != "\u2264":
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
    ellipsis = lambda names, term="": (len(names) == 1 and names[0] in ("ldots", "dots", "cdots")) or \
        re.fullmatch(r"\s*(?:\u2026|\.\.\.)\s*", term) is not None
    index = lambda x: re.fullmatch(r"[A-Za-z]_?\{?(\d+)\}?", x)
    pair = (len(ln) == len(rn) == 1 and lb == rb and index(ln[0]) and index(rn[0])
            and int(index(rn[0]).group(1)) == int(index(ln[0]).group(1)) + 1)
    if (pair and lf) or (ellipsis(ln, left) and rf) or (ellipsis(rn, right) and lf):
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
        return mf.constraint_at(start, end, ln + rn)
    # m <= n(n-1)/2 over the edge list's vertex count.
    for e in mf.edges:
        n, m = e.get("vertices_from"), e.get("count_from")
        if m and n and lf == {m} and op == "\u2264" and re.fullmatch(re.escape(n) + r"\(" + re.escape(n) + r"-1\)(?:/2)?", right.replace(" ", "")):
            if any(re.search(r'"ref": "%s"' % re.escape(m), json.dumps(p)) for p in mf.declared):
                return "constraint"
    if len(lf) == 1 and len(rf) == 1 and len(ln) == 1 and len(rn) == 1:
        a, b = next(iter(lf)), next(iter(rf))
        # R7: a relation states only the same comparison: "k <= n-1" is k < n, never n >= k (1081C).
        exact = linear_relation(left, op, right)
        if exact and mf.named([exact[0]]) == {a} and mf.named([exact[2]]) == {b}:
            rel = exact[1]
            for r in mf.relations:
                if (r.get("left"), r.get("right"), r.get("op")) in ((a, b, _REL.get(rel)), (b, a, _REL.get(_FLIP[rel]))):
                    return "relation %s %s %s" % (r["left"], r["op"], r["right"])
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
            # R7: "no two prizes are located at the same position" about the draft's only list,
            # which is unique; never "no two adjacent/consecutive ..." (938B).
            lists = [f for f in mf.fields.values() if f.get("kind") == "ints"]
            text = mf.flat[start:end]
            if (not mf.edges and len(lists) == 1 and lists[0].get("unique") and _NO_TWO.search(text)
                    and not _NEIGHBOURS.search(text)):
                return "%s.unique" % lists[0]["name"]
            return mf.constraint_at(start,end)
        f = mf.ints("unique")
        if f and (word != "permutation" or mf.fields[f].get("max_from") or mf.fields[f].get("length_from")):
            return "%s.unique" % f
        if word == "unique" and e:
            return "%s.simple" % e["name"]
        return mf.constraint_at(start, end) or mf.legacy_at(start, end)
    if word in ("sorted", "descending"):
        f = mf.ints(word)
        return ("%s.%s" % (f, word)) if f else mf.constraint_at(start, end)
    return mf.constraint_at(start, end) or mf.legacy_at(start, end)


def _verbal(mf, start, end, text=""):
    """A comparison in words; a declared relation or field-bounded list states it.

    R7: only one between fields the clause itself names ("k does not exceed n"); any
    relation of the draft no longer stands for every comparison in words (1492C).
    """
    named = mf.prose_named(text)
    for r in mf.relations:
        if {r.get("left"), r.get("right")} <= named:
            return "relation %s %s %s" % tuple(r.get(k) for k in ("left", "op", "right"))
    for f in mf.fields.values():
        for key in ("max_from", "min_from"):
            if f.get("kind") == "ints" and f.get(key) and {f["name"], f[key]} <= named:
                return "%s.%s" % (f["name"], key)
    return mf.constraint_at(start, end) or mf.legacy_at(start, end)


_DATA_TYPE = re.compile(r"\b\d+\s*-?\s*bits?\b[^.]*\b(?:integer|data|variable)?\s*types?\b", re.I)


def _atoms(mf, at, text, graph):
    # DE-18: "use at least 64-bit integer type" advises on data types; it bounds no input value.
    if _DATA_TYPE.search(text):
        return []
    atoms, claimed = [], []
    aggregate = _AGGREGATE.search(text) is not None
    across = _ACROSS_CASES.search(text) is not None
    chains = _chain(text)
    equalities = {}
    for terms, ops in chains:
        for (_, t1), op, (_, t2) in zip(terms, ops, terms[1:]):
            if op == "=" and (_numeric(t1) is None) != (_numeric(t2) is None):
                var, num = (t2, t1) if _numeric(t1) is not None else (t1, t2)
                equalities.setdefault(var.replace(" ", ""), []).append(_numeric(num))
    for terms, ops in chains:
        claimed += [(o, o + len(t)) for o, t in terms]
        by = _endpoint_chain(mf, terms, ops) if mf.edges else None
        if not by and mf.repeat and not mf.repeat_spans and len(terms) == 3 and ops == ["\u2264", "\u2264"] \
                and _numeric(terms[0][1]) is not None and _numeric(terms[2][1]) is not None and not mf.named(_idents(terms[1][1])):
            # A repeat count without a verified quotation (e.g. made by
            # structural repair) is anchored by the chain with its exact bounds.
            r = mf.repeat
            if (_numeric(terms[0][1]), _numeric(terms[2][1])) == (r.get("min"), r.get("declared_max", r.get("max"))):
                by = "repeat"
        if by:
            atoms.append({"kind": "range", "text": show(" ".join(t for _, t in terms)), "mapped_by": by})
            continue
        for (o1, t1), op, (o2, t2) in zip(terms, ops, terms[1:]):
            n1, n2 = _numeric(t1) is not None, _numeric(t2) is not None
            if n1 and n2:
                continue
            label = show("%s %s %s" % (t1, op, t2))
            if n1 or n2:
                o, t, var = (o1, t1, t2) if n1 else (o2, t2, t1)
                names = _idents(var)
                if len(names) == 1 and names[0] in ("i", "j") and not mf.named(names):
                    continue  # an index range "(1 <= i <= n)" describes positions
                v = _numeric(t)
                span = (at + min(o1, o2), at + max(o1 + len(t1), o2 + len(t2)))
                if _compound(var) and not aggregate:
                    # R7: n+m != 0, n/k <= 10^5, 2k <= n: bounds of the single fields never
                    # state a bound of an expression; only a constraint about all of them does.
                    by = mf.constraint_at(*span, names, value=v, every=True)
                elif op == "\u2260":
                    by = _excluded(mf, names, v) or mf.constraint_at(*span, names, value=v, every=True)
                else:
                    by = _number_atom(mf, v, at + o, at + o + len(t), names, aggregate, across, _idents(text))
                    if by and op == "=" and not aggregate and not by.startswith("constraint") and by != "repeat" \
                            and not _equal_values(mf, var, equalities.get(var.replace(" ", ""), [])):
                        by = None  # R7: "x = 5" is not stated by x.min = 5 alone
                    if by and var.strip().startswith("|") and op in "\u2264<" and not aggregate:
                        # R7: |a_i| <= v on integers is -v <= a_i <= v: the lower end must say so too.
                        for f in mf.named(names) - mf.edge_names:
                            if mf.fields[f].get("kind") in ("int", "ints") and mf.fields[f].get("min") != -v:
                                by = None
                kind = "aggregate" if aggregate else "expression" if _compound(var) or op == "\u2260" else "bound"
                atoms.append({"kind": kind, "text": label, "mapped_by": by})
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
    # R7: a comparison sign that no chain could read (an unparsed formula) still bears a
    # constraint; only a constraint quoting the clause can state it (239A: \frac{n}{k}).
    if len(_OPS.findall(text)) > sum(len(ops) for _, ops in chains):
        atoms.append({"kind": "formula", "text": show(text[:80]), "mapped_by": mf.constraint_at(at, at + len(text))})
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
    exists = _EXISTS.search(text)
    for m in _CMP.finditer(text):
        if m.start() in numeric or _SIMPLE.match(text, m.start()):
            continue
        own = _OWN_INDEX.search(text, m.end()) is not None or _own_bound(mf, text, m.end())
        by = mf.constraint_at(*whole) or mf.legacy_at(*whole) or (None if formal or own or exists else _verbal(mf, *whole, text))
        atoms.append({"kind": "comparison", "text": m.group(0), "mapped_by": by})
    for m in _CMP_NOUN.finditer(text):
        # Only a bound by the item's own index is read here; no field bound states it.
        if _own_bound(mf, text, m.end()) or _OWN_INDEX.search(text, m.end()):
            atoms.append({"kind": "comparison", "text": m.group(0), "mapped_by": mf.constraint_at(*whole) or mf.legacy_at(*whole)})
    for word, rx in WORDS:
        m = stated(rx, text)
        if m:
            atoms.append({"kind": word, "text": m.group(0), "mapped_by": _word_atom(mf, word, *whole, graph)})
    if exists:
        atoms.append({"kind": "existence", "text": exists.group(0), "mapped_by": mf.constraint_at(*whole) or mf.legacy_at(*whole)})
    parity = _SCALAR_PARITY.fullmatch(text)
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
        if not atoms and _MARKER.search(text) and not _NOT_GUARANTEED.search(text):
            # A guarantee without formal content extends to the end of its
            # sentence ("..., no word contained ..."); only a constraint or an
            # exact legacy quotation covering it can state it.
            spans = [(body_at, body_at + len(body))] + ([(body_at, sentence_end)] if sentence_end > body_at + len(body) else [])
            by = next((x for a, b in spans for x in (mf.constraint_at(a, b), mf.legacy_at(a, b)) if x), None)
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
            "hack_notes": hack_sentences(statement),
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
        return ('an expression of several fields (or a value excluded by !=) is not stated by field bounds: declare a constraint '
                'whose quote is this sentence and whose predicate names every field, e.g. n+m != 0 is {"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}')
    if kind == "formula":
        return "a formula the compiler cannot read: declare a constraint whose quote is this sentence, or keep it in unresolved"
    if kind == "existence":
        return ("an existence or cross-input guarantee (a valid object exists, one string is a subsequence of another): declare a constraint "
                "quoting this sentence if the grammar can state it; otherwise keep it in unresolved, quoted exactly")
    if kind == "aggregate":
        return "a sum within one input body is a constraint with sum; a total over all test cases is repeat.total {of, max}"
    if kind == "parity":
        return "quote this clause and declare mod(field, 2) equal to 1 for odd or 0 for even"
    if kind in ("tree", "connected", "acyclic", "directed", "simple"):
        return "set %s: true on the edge list and cite this sentence" % kind
    if kind in ("unique", "permutation"):
        return "set unique: true on the list (a permutation also needs min 1 and max_from n)"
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

    R7: a note saying that something is not expressible/representable always
    blocks, and so does one naming a relation the statement never writes; a
    remark about the printed format only (no input, number, relation, quotation
    or checking risk such as several answers) is recorded for the operator.
    """
    if not coverage.get("complete") or coverage.get("unmapped"):
        return True
    if unrepresentable(note):
        return True
    flat, mapped = coverage["_source"], coverage["_spans"]
    if output_only(note):
        return False  # R7: about the printed answer's format only; recorded for the operator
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
    relations = [m.group(0).strip(".,;()") for m in _RELATION_SNIPPET.finditer(text)]
    snippets += relations
    for snippet in snippets:
        q = norm(snippet)
        if len(q) < 3:
            continue
        hits = list(re.finditer(r"(?<![0-9A-Za-z])" + re.escape(q) + r"(?![0-9A-Za-z])", flat))
        if not hits and snippet in relations:
            return True  # R7: a relation the note names but the statement never writes so: unsure, block
        for m in hits:
            if not any(a <= m.start() and m.end() <= b for a, b in mapped):
                return True
    return False


# R7: a note saying that the draft could not state something names a constraint that is
# missing from the draft; it always blocks (239A: "n/k <= 10^5 is not directly expressible").
UNREPRESENTABLE = re.compile(
    r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+){0,3}?(?:expressible|representable|expressed|represented|supported|captured|encoded|encodable|modell?ed|"
    r"possible to (?:express|represent|encode|model))\b"
    r"|\b(?:cannot|can't|could not|couldn't|unable to|no way to)\s+(?:\w+\s+){0,3}?(?:express|represent|encode|model|capture|support)\w*\b"
    r"|\b(?:inexpressible|unrepresentable|unsupported)\b", re.I)
# R7: what makes an output remark matter for checking: several valid answers, a checker,
# precision, letter case, or order. Such a note keeps blocking.
_OUTPUT_RISK = re.compile(r"\b(?:multiple|several|many|more than one|any (?:of|valid|correct|possible|one|order)|all (?:possible|valid)|"
                          r"checker|special judge|interactive|tolerance|precision|absolute|relative|error|floating|real|decimal|"
                          r"order|possible (?:outputs?|answers?)|number of (?:possible )?(?:outputs?|answers?)|any case|upper|lower|case-insensitive|"
                          r"solutions?)\b", re.I)


def output_only(note):
    """R7: a remark about the format of the printed answer only (leading zeros of the output, line
    breaks), naming no input, guarantee, relation, number or quotation and no checking risk."""
    text = norm(note)
    return (_OUTPUT_TERMS.search(note) is not None and not _OUTPUT_RISK.search(note)
            and not re.search(r"\binput\b|\bgiven\b|\bguarantee|\bconstraint|\bstatement\b|\bbound", note, re.I)
            and not _RELATION_SNIPPET.search(text) and not _QUOTED.search(text) and not re.search(r"\d", text)
            and not unrepresentable(note))


_NONE_THAT = re.compile(r"(?:\bthat|\bwhich)\s+(?:are\s+|is\s+)?$", re.I)


def unrepresentable(note):
    """R7: the note says that some constraint could not be stated by the draft.

    "No constraints that cannot be expressed" (an absence note with a relative
    clause) is not such a claim; any other wording of it is.
    """
    for m in UNREPRESENTABLE.finditer(note):
        before = note[:m.start()]
        if _NONE_THAT.search(before) and _ABSENCE.search(before):
            continue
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
