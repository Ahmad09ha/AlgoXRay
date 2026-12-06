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
# Legacy attributes that fix a word's whole syntax (a separated sum, required groups).
_LEGACY_SYNTAX = {"separator", "required_groups", "exclude_repeated_token", "flow_role", "positive_steps_from"}


def _pre(text):
    t = re.sub(r"\\neq?(?![A-Za-z])|!=|\u2260", "\u2260", text)
    # R7: a TeX fraction is a quotient: \frac{n}{k} <= 10^5 is (n)/(k) <= 10^5 (239A).
    t = re.sub(r"\\[dt]?frac\s*\{([^{}]{1,40})\}\s*\{([^{}]{1,40})\}", r"(\1)/(\2)", t)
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
# Checker round 5: "(x, y <= 100)" is a group too, though no number precedes it.
_VAR_GROUP_HEAD = re.compile(r"((?:^|(?<=[(;]))\s*)(%s(?:\s*,\s*%s)+\s*)(?=[\u2264<\u2265>])" % (_MEMBER, _MEMBER))


def mask_groups(text):
    """Commas of variable groups before a comparison become GROUP_SEP (same length)."""
    text = _VAR_GROUP.sub(lambda m: m.group(1) + m.group(2).replace(",", GROUP_SEP), text)
    return _VAR_GROUP_HEAD.sub(lambda m: m.group(1) + m.group(2).replace(",", GROUP_SEP), text)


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
# R7 (checker R2): a sentence that also speaks of the tests ("Hacks and tests both satisfy ...")
# states a guarantee of the tests too; it is read like any other sentence.
_HACK_TESTS = re.compile(r"\b(?:tests?|testing)\b(?!\s*cases?)|\bboth\b|\bas well\b|\balso\b|\bjury\b", re.I)


def hack_only(sentence):
    """R7: the sentence opens with hacks and says nothing about the tests themselves."""
    return _HACK.match(sentence) is not None and not _HACK_TESTS.search(sentence)


# R7: a guarantee that something exists or relates two inputs ("t is a subsequence of s",
# "there is at least one beautiful sequence") needs a constraint that states it (1492C).
_EXISTS = re.compile(r"\bthere (?:is|are|exists?|will be) (?:always )?(?:at least one|exactly one|an?|some)\b"
                     r"|\bsub(?:sequence|string|array|segment|word|set)s? of\b|\bprefix of\b|\bsuffix of\b"
                     r"|\bcan (?:always )?be (?:obtained|formed|made|transformed|reached|built|achieved|constructed|split|divided)\b"
                     r"|\bis (?:always )?(?:possible|reachable|achievable|solvable)\b|\bexists?\b", re.I)
# R7: a flag word under a negation states no requirement: "not guaranteed to be distinct",
# "not necessarily sorted", "need not be connected" (593A). "may"/"can" do not negate:
# "a_i can be any distinct integers" still requires distinct values.
# Checker R4: the negation must be in the flag word's own clause ("not zero and are pairwise
# distinct" still states distinctness), and "necessarily" alone does not negate.
_NEGATED = re.compile(r"(?:\bnot\b|n't\b|\bnever\b|\bneither\b|\bnor\b|\bno longer\b)[\w\s'-]{0,90}$", re.I)
_STRONG_CUT = re.compile(r"[,;:()]|\bbut\b|\bwhile\b|\bwhereas\b", re.I)
# A guarantee about the solution, not the input format: the manifest cannot
# state it, so it is listed for the operator instead of blocking.
# R7: "the words are not guaranteed to be distinct" is no guarantee at all (1363A, 593A).
_NOT_GUARANTEED = re.compile(r"(?:\bnot|n't|\bnever)\s+(?:\w+\s+)?guaranteed\b|\bno guarantee", re.I)
_ORACLE = re.compile(r"\b(?:answer|solution)s?\s+(?:always\s+)?exists?\b|\bthere (?:is|exists) (?:always )?(?:at least one |an? )?(?:valid )?(?:answer|solution)\b|\b(?:answer|solution) (?:is|will be) (?:always )?(?:possible|defined)\b", re.I)
# Checker: "necessarily distinct" (without "not") is a requirement, not a negation.
_NOT = r"(?<!\bnot )(?<!\bnot necessarily )(?<!\bmay not be )(?<!\bneed not be )"
_GRAPH_CONTEXT = re.compile(r"\b(?:vert(?:ex|ices)|nodes?|edges?|graph)\b", re.I)
# Checker R1: only wording that means "equal values": are equal / identical / the same,
# coincide, have the same (or equal) value, are located at the same position. Never "have the
# same remainder", "share a divisor", "are equal modulo 3", "have equal parity".
_NO_TWO = re.compile(r"\bno two\s+(?P<noun>(?:[\w-]+\s+){0,3}?)(?:are\s+(?:equal|identical|the same)|coincide|"
                     r"have\s+(?:the same|equal)\s+values?|are\s+(?:located|placed|situated)\s+(?:at|in|on)\s+the\s+same\s+"
                     r"(?:position|point|place|cell|coordinate)|lie\s+(?:at|in|on)\s+the\s+same\s+(?:position|point|place|cell))\b", re.I)
_NO_TWO_TAIL = re.compile(r"^\s*(?:modulo|mod|in|by|under|after|when|with|as|remainders?|parity|divisors?|digits?|lengths?|colou?rs?|sums?|bits?)\b", re.I)
# A noun of text items: their equality is not the distinctness of an integer list.
_STRINGY = re.compile(r"\b(?:strings?|words?|names?|lines?|logins?|passwords?|letters?|characters?|rows?|columns?|substrings?)\b", re.I)


def no_two(text):
    """The "no two X are equal" match that states distinct values, else None."""
    m = _NO_TWO.search(text)
    if not m or _NO_TWO_TAIL.match(text[m.end():]) or _NEIGHBOURS.search(text):
        return None
    tail = text[m.end():]
    # Checker D4: "equal, except zeros" is not distinctness, nor "the same distance/age".
    if re.match(r"\s*,?\s*(?:except|unless|other than|apart from|besides|but|excluding|save)\b", tail, re.I):
        return None
    if re.search(r"the same$", m.group(0), re.I) and re.match(r"\s+(?!(?:values?|numbers?|integers?)\b)[A-Za-z]", tail):
        return None
    return m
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
    """True when the flag word matched by `m` is under a negation in its clause.

    Checker D2: a negation distributes over a coordinated list ("not necessarily sorted or
    distinct", "it is not guaranteed that ... sorted or distinct"); "and"/"or" starts a new
    clause only when a verb or "always/also" follows it ("not zero and are pairwise distinct").
    """
    window = _STRONG_CUT.split(text[max(0, m.start() - 120):m.start()])[-1]
    for c in reversed(list(re.finditer(r"\b(?:and|or)\b", window, re.I))):
        if re.search(r"\b(?:is|are|be|been|was|were|always|also)\b", window[c.end():], re.I):
            window = window[c.end():]
            break
    return _NEGATED.search(window) is not None


def stated(rx, text):
    """The first match of a flag word that is not negated, else None."""
    return next((m for m in rx.finditer(text) if not negated(text, m)), None)


# --- Checker G3: a comparison of integer fields in an exact normal form ----------------------------
# A side is a polynomial over int fields with integer coefficients, divided by a product of fields
# whose minimum is at least 1 (so "n/k <= 10^5" is n <= 10^5*k). A comparison becomes "P <= 0"
# (P < 0 is P + 1 <= 0 on integers), "P = 0" or "P != 0" with a fixed sign. Two comparisons state
# the same clause only when their normal forms are equal: same operator, same expression, same number.

_OPNAME = {"≤": "le", "<": "lt", "≥": "ge", ">": "gt", "=": "eq", "≠": "ne"}


def _padd(a, b):
    r = dict(a)
    for k, v in b.items():
        r[k] = r.get(k, 0) + v
    return {k: v for k, v in r.items() if v}


def _pmul(a, b):
    r = {}
    for k1, v1 in a.items():
        for k2, v2 in b.items():
            k = tuple(sorted(k1 + k2))
            r[k] = r.get(k, 0) + v1 * v2
    return {k: v for k, v in r.items() if v}


def _pneg(a):
    return {k: -v for k, v in a.items()}


def _pconst(c):
    return {(): c} if c else {}


def _int_field(mf, name):
    found = [f for f in mf.named([name]) if mf.fields[f].get("kind") == "int"]
    return found[0] if len(found) == 1 else None


def _positive(mf, poly):
    """A single monomial with a positive coefficient over fields whose minimum is at least 1."""
    return (len(poly) == 1 and next(iter(poly.values())) > 0
            and all(type(mf.fields[x].get("min")) is int and mf.fields[x]["min"] >= 1 for x in next(iter(poly))))


def _side(mf, text):
    """(numerator, denominator) polynomials of a chain term, or None when it is not exact arithmetic on int fields."""
    t = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", text).replace("·", "*").replace("×", "*")
    tokens = re.findall(r"\d+|%s|[-+*/^()]|\S" % _ID, t)
    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def take():
        pos[0] += 1
        return tokens[pos[0] - 1]

    def atom():
        x = peek()
        if x is None:
            raise ValueError
        take()
        if x == "(":
            v = expr()
            if take() != ")":
                raise ValueError
            return v
        if x.isdigit():
            return _pconst(int(x)), {(): 1}
        f = _int_field(mf, x) if re.fullmatch(_ID, x) else None
        if not f:
            raise ValueError
        return {(f,): 1}, {(): 1}

    def power():
        n, d = atom()
        if peek() == "^":
            take()
            en, ed = unary()
            if set(n) - {()} or set(en) - {()} or d != {(): 1} or ed != {(): 1}:
                raise ValueError
            e = en.get((), 0)
            if not 0 <= e <= 63:
                raise ValueError
            n = _pconst(n.get((), 0) ** e)
        return n, d

    def unary():
        if peek() == "-":
            take()
            n, d = unary()
            return _pneg(n), d
        if peek() == "+":
            take()
        return power()

    def term():
        n, d = unary()
        while peek() is not None and peek() not in ("+", "-", ")"):
            division = False
            if peek() in ("*", "/"):
                division = take() == "/"
            n2, d2 = unary()  # an operator, or an implicit product: 2k, 2(n+1)
            if division:
                if not _positive(mf, n2):
                    raise ValueError
                n, d = _pmul(n, d2), _pmul(d, n2)
            else:
                n, d = _pmul(n, n2), _pmul(d, d2)
        return n, d

    def expr():
        n, d = term()
        while peek() in ("+", "-"):
            sign = take()
            n2, d2 = term()
            n2 = _pneg(n2) if sign == "-" else n2
            n, d = _padd(_pmul(n, d2), _pmul(n2, d)), _pmul(d, d2)
        return n, d

    try:
        value = expr()
    except (ValueError, IndexError, RecursionError, TypeError):
        return None
    return value if pos[0] == len(tokens) else None


def _normal(poly, op):
    if op in ("ge", "gt"):
        poly, op = _pneg(poly), {"ge": "le", "gt": "lt"}[op]
    if op == "lt":
        poly, op = _padd(poly, _pconst(1)), "le"
    if op in ("eq", "ne") and poly and poly[min(poly)] < 0:
        poly = _pneg(poly)
    return op, frozenset(poly.items())


def clause_form(mf, left, op, right):
    """The exact normal form of "left op right" over int fields, or None."""
    if op not in _OPNAME or GROUP_SEP in left + right:
        return None
    a, b = _side(mf, left), _side(mf, right)
    if a is None or b is None:
        return None
    # Denominators are positive: a/d1 op b/d2  <=>  a*d2 op b*d1.
    return _normal(_padd(_pmul(a[0], b[1]), _pneg(_pmul(b[0], a[1]))), _OPNAME[op])


def _pred_poly(mf, e):
    if type(e) is int:
        return _pconst(e)
    if type(e) is not dict or len(e) != 1:
        return None
    (k, v), = e.items()
    if k == "ref" and type(v) is str and mf.fields.get(v, {}).get("kind") == "int":
        return {(v,): 1}
    if k in ("add", "sub", "mul") and type(v) is list and v:
        parts = [_pred_poly(mf, x) for x in v]
        if any(p is None for p in parts) or (k != "add" and len(parts) != 2):
            return None
        if k == "sub":
            return _padd(parts[0], _pneg(parts[1]))
        out = parts[0]
        for p in parts[1:]:
            out = _padd(out, p) if k == "add" else _pmul(out, p)
        return out
    return None


def predicate_forms(mf, predicate):
    """Normal forms of the comparisons a declared predicate asserts (itself, or each member of "all")."""
    if type(predicate) is not dict or len(predicate) != 1:
        return set()
    (k, v), = predicate.items()
    if k == "all" and type(v) is list:
        return set().union(*(predicate_forms(mf, x) for x in v)) if v else set()
    if k in ("le", "lt", "ge", "gt", "eq", "ne") and type(v) is list and len(v) == 2:
        # R7: an exact quotient operand {"ratio": [p, q]} with a positive denominator is p/q.
        def side(e):
            if type(e) is dict and set(e) == {"ratio"} and type(e["ratio"]) is list and len(e["ratio"]) == 2:
                n, d = _pred_poly(mf, e["ratio"][0]), _pred_poly(mf, e["ratio"][1])
                return (n, d) if n is not None and d is not None and _positive(mf, d) else None
            p = _pred_poly(mf, e)
            return (p, {(): 1}) if p is not None else None
        a, b = side(v[0]), side(v[1])
        if a is not None and b is not None:
            return {_normal(_padd(_pmul(a[0], b[1]), _pneg(_pmul(b[0], a[1]))), k)}
    return set()


def _idents(term):
    return [m.group(0) for m in re.finditer(_ID, term)]


def _members(term):
    # R7: a separator inside a subscript (a_{i,j}) does not split the term.
    return [x.strip() for x in re.split(GROUP_SEP + r"(?![^{}]*\})", term)]


def show(text):
    return text.replace(GROUP_SEP, ",").replace(AND_SEP, "and")


# Checker round 3: "x and y are even", "a, b and c are distinct", "both x and y are positive":
# the coordinated subject stays one clause, so the property holds for every field of it.
AND_SEP = "\x01\x01\x01"
_COORD_SUBJECT = re.compile(r"(?<![\w'])(?<![\u2264<\u2265>=\u2260]\s)(?<![\u2264<\u2265>=\u2260])(?:(?:both|all|each of)\s+)?%s(?:\s*,\s*%s)*(?:\s*,?\s+and\s+%s|\s*,\s*%s)"
                            r"(?:\s+(?:both|all|each))?(?=\s+(?:are|must|should|have to)\b)" % (_ID, _ID, _ID, _ID), re.I)
# "x is even and so is y": the predicate of the clause before holds for y too.
# Checker D-A': also "as is y", "y too", "y as well", "and also y", "the same holds for y".
_FIELD_LIST = r"%s(?:\s*(?:,|and)\s*%s)*" % (_ID, _ID)
_SO_IS = re.compile(r"^(?:and\s+)?(?:so\s+(?:is|are|does|do|must)\s+(%s)|as\s+(?:is|are|does|do)\s+(%s)|(?:also\s+)?(%s)\s+(?:too|as well|also|likewise|similarly)|"
                    r"also\s+(%s)|the same (?:holds |is true |applies )?(?:for|to)\s+(%s)|(?:likewise|similarly)(?:\s+for)?\s+(%s))\s*$" % ((_FIELD_LIST,) * 6), re.I)


def so_subject(so):
    return next(g for g in so.groups() if g)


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
    masked = mask_groups(segment)
    # R7: a comma inside a subscript (a_{i,j}) does not end a clause (1703E).
    masked = re.sub(r"\{[^{}]*\}", lambda m: m.group(0).replace(",", GROUP_SEP), masked)
    masked = _COORD_SUBJECT.sub(lambda m: m.group(0).replace(",", GROUP_SEP).replace(" and ", " " + AND_SEP + " "), masked)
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
                if hack_only(sentence):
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
        out += [line[x:y].strip() for x, y in zip(cuts, cuts[1:]) if hack_only(line[x:y])]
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
        self.statement = statement
        self._about = None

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
            # Checker G3: the exact number, never a neighbour of it.
            if value is not None and value not in {int(x) for x in re.findall(r"(?<![\w\"])-?\d+(?![\w\"])", text)}:
                continue
            if every and named and not named <= refs:
                continue
            if not named or refs & named:
                return "constraint"
        return None

    def constraint_form(self, start, end, form):
        """Checker G3: a declared constraint quoting the clause asserts the same comparison
        (equal normal form: operator, expression and number)."""
        for predicate, spans in self.constraints:
            if self.covers(spans, start, end) and form in predicate_forms(self, predicate):
                return "constraint"
        return None

    def described_list(self, clause):
        """Checker O1: the one integer list that the clause's own sentence names or counts ("n integers
        a_i ..., all distinct"), or, for "These integers/numbers ...", the one list that the sentence
        before names when no other list was described before it; else None (ambiguous or input-wide)."""
        self.sentence_lists(clause)
        sentences = [text for text, _ in self._about]

        def lists_of(text):
            named = self.prose_named(text) - self.edge_names
            out = {f for f in named if self.fields[f].get("kind") == "ints"}
            return out | {f for f, v in self.fields.items() if v.get("kind") == "ints"
                          and (v.get("length_from") in named or v.get("count_from") in named)}
        at = next((i for i, text in enumerate(sentences) if clause and clause in text), None)
        if at is None:
            return None
        own = lists_of(sentences[at])
        if len(own) == 1:
            return next(iter(own))
        if own or at == 0 or not re.match(r"\s*(?:these|those|such|they|their|the above)\b", clause, re.I):
            return None
        before = lists_of(sentences[at - 1])
        earlier = set().union(*(lists_of(t) for t in sentences[:at]))
        return next(iter(before)) if len(before) == 1 and earlier == before else None

    def sentence_lists(self, clause):
        """Integer lists that the source sentences holding this clause are about (v4_auto_cite.subjects)."""
        if self._about is None:
            from .v4_auto_cite import source_sentences, subjects
            found = source_sentences(self.statement) if self.statement else []
            self._about = [(norm(s["text"]), about) for s, about in zip(found, subjects(found, self.manifest))] if found else []
        out = set()
        for text, about in self._about:
            if clause and clause in text:
                out |= {n for n in about if self.fields.get(n, {}).get("kind") == "ints"}
        return out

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


# ---- R7 (r7/constraints): mappings of the clauses that the R7 constraint kinds state ----
# Each maps a clause only to the attribute that states it exactly; anything unread maps nothing.

def _word_total(mf, value, context):
    """"their total length doesn't exceed 1000" over a repeated body of one word: the repeat
    total of that word's length with exactly this bound."""
    body = mf.manifest["fields"]
    total = (mf.repeat or {}).get("total")
    if (len(body) != 1 or body[0].get("kind") != "word" or not any(x.lower() in ("length", "lengths") for x in context)
            or type(total) is not dict or total.get("of") != body[0]["name"] or total.get("max") != value):
        return None
    return "repeat.total"


def _implied_value(mf, field, attr, value):
    """The clause's number is the scalar's bound before the relations narrowed it exactly
    ("1 <= a, b", "a > b": a.min 2 is implied by 1 and the relation)."""
    f = mf.fields.get(field)
    if not f or f.get("kind") != "int" or attr not in ("min", "max") or not mf.relations:
        return False
    from .v4_domain_proof import implied_bound
    current = f.get("declared_max", f.get("max")) if attr == "max" else f.get("min")
    return value != current and implied_bound(mf.manifest, field, attr, value) == current


def relation_form(r):
    """Exact normal form of a declared scalar relation (left + offset op right), comparable with
    clause_form: "k <= n-1", "k < n", {n, k, gt} and {n, k, ge, offset -1} are one form."""
    if (type(r) is not dict or r.get("op") not in ("le", "lt", "ge", "gt", "eq", "ne") or type(r.get("offset", 0)) is not int
            or type(r.get("left")) is not str or type(r.get("right")) is not str):
        return None
    poly = _padd(_padd({(r["left"],): 1}, {(r["right"],): -1}), _pconst(r.get("offset", 0)))
    return _normal(poly, r["op"])


def _relation_by_form(mf, left, op, right):
    form = clause_form(mf, left, op, right)
    if form is None:
        return None
    for r in mf.relations:
        if relation_form(r) == form:
            return "relation %s %s %s%s" % (r["left"], r["op"], r["right"], " offset %+d" % r["offset"] if r.get("offset") else "")
    return None


_ROW_TERM = re.compile(r"\s*([A-Za-z][A-Za-z0-9]*?)_?(?:\{([ij])\}|([ij]))'*\s*(?:([-+])\s*(\d{1,18}))?\s*")


def row_term(term, columns):
    """(column, index letter, constant) for "l_i", "r_{i} + 1" over the columns of one block; None for
    anything else, in particular a shifted index (l_{i+1}, r_{i-1}): that relates two different rows."""
    m = _ROW_TERM.fullmatch(term.strip("() "))
    if not m or m.group(1) not in columns:
        return None
    return m.group(1), m.group(2) or m.group(3), (int(m.group(5)) * (-1 if m.group(4) == "-" else 1)) if m.group(4) else 0


def _row_relation(mf, left, op, right):
    """"l_i <= r_i" between two columns of one record block, same row (same index): its row relation."""
    if op not in _OPNAME:
        return None
    for f in mf.manifest["fields"]:
        cols = [c.get("name") for c in f.get("columns") or [] if type(c) is dict] if f.get("kind") == "records" else []
        a, b = row_term(left, cols), row_term(right, cols)
        if not a or not b or a[1] != b[1] or a[0] == b[0]:
            continue
        form = _normal(_padd(_padd({(a[0],): 1}, {(b[0],): -1}), _pconst(a[2] - b[2])), _OPNAME[op])
        for r in f.get("relations") or []:
            if relation_form(r) == form:
                return "%s.relations %s %s %s" % (f["name"], r["left"], r["op"], r["right"])
    return None


def _records_flag(mf, flag, start):
    """A record block or column flag maps an order/distinct clause only when the source rule reads
    that clause as being about exactly that block or column (v4_auto_cite.record_order_target)."""
    blocks = [f for f in mf.manifest["fields"] if f.get("kind") == "records"]
    if not blocks or not mf.statement:
        return None
    from .v4_auto_cite import record_order_target
    head = mf.flat.rfind(". ", 0, start)
    sentence = mf.flat[head + 2 if head >= 0 else 0:]
    sentence = sentence[:sentence.find(". ") + 1 or None]
    target = record_order_target(mf.statement, mf.manifest, sentence)
    if target is None:
        return None
    block, column = target
    f = next(x for x in blocks if x["name"] == block)
    holder = f if column is None else next(c for c in f["columns"] if c["name"] == column)
    return "%s.%s" % (column or block, flag) if holder.get(flag) else None


def _expression_bound(op, term):
    """A comparison of a number with a combination of fields, or a "not equal": a constraint states it."""
    return op == "≠" or _compound(term)


# "four distinct integers a, b, c, d", "pairwise distinct numbers x, y and z"
_GROUP_ID = r"[A-Za-z][A-Za-z0-9]*(?:_\{[^{}\s]{1,12}\}|_[A-Za-z0-9]{1,6})?"
DISTINCT_GROUP = re.compile(r"\b(?:pairwise\s+)?(?:distinct|different)\s+(?:[\w-]+\s+){0,2}?(?:integers|numbers|values)\s+("
                            + _GROUP_ID + r"(?:\s*,\s*" + _GROUP_ID + r")*(?:\s*,?\s+and\s+" + _GROUP_ID + r")?)(?![\w{])", re.I)


def distinct_group(text):
    """The names a "distinct integers a, b, c" phrase lists (at least two), else []."""
    m = DISTINCT_GROUP.search(text)
    if not m or negated(text, m):
        return []
    names = [x for x in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", m.group(1)) if x]
    return names if len(names) >= 2 else []


def _distinct_scalars(mf, start):
    """"distinct integers a, b, c, d" over scalars: every pair has a ne (or strict) relation.
    None when the clause lists no group of integer scalars, False when such a group is not stated."""
    names = distinct_group(mf.flat[start:start + 400].split(". ")[0])
    fields = [mf.named([x]) for x in names]
    if not names or any(len(f) != 1 for f in fields):
        return None
    fields = [next(iter(f)) for f in fields]
    if len(set(fields)) != len(fields) or any(mf.fields[f].get("kind") != "int" for f in fields):
        return None
    pairs = {(r.get("left"), r.get("right")) for r in mf.relations
             if type(r) is dict and r.get("op") in ("ne", "lt", "gt") and not r.get("offset")}
    if all((x, y) in pairs or (y, x) in pairs for i, x in enumerate(fields) for y in fields[i + 1:]):
        return "relations ne " + " ".join(fields)
    return False


_CHRONOLOGICAL = re.compile(r"\bin (?:a |the )?chronological order\b", re.I)
_ALT = r"(?!(?:and|but|that|there|which|so)\b)(?:an?\s+)?[\w-]+"
_ELEMENT_SET = re.compile(r"\b([A-Za-z][A-Za-z0-9]*_?\{?[ij]\}?)\s+(?:is|are)\s+(?:always\s+)?(?:either\s+)?"
                          r"(" + _ALT + r"(?:\s*,\s*" + _ALT + r")*(?:\s*,?\s*or\s+" + _ALT + r")*)", re.I)
_CONDITIONAL = re.compile(r"\b(?:if|when|whenever|unless|then|where|while|otherwise|such that|so that)\b", re.I)
_ALL_ELEMENTS = re.compile(r"\bguaranteed\b|\bit is known\b|\byou may assume\b|\b(?:each|every|all|any)\b", re.I)
_SET_WORDS = {"zero": ("value", 0), "one": ("value", 1), "odd": ("residue", 1), "even": ("residue", 0)}


def element_set(text):
    """(element symbol, allowed spec) for "a_i is either zero or odd": every alternative must be
    read (zero, one, odd, even or a number); a range word (positive, negative, non-negative), any
    unread word, both parities or a conditional sentence give None."""
    m = _ELEMENT_SET.search(text)
    # A guarantee about every element ("it is guaranteed that", "each a_i"), never a description.
    if not m or _CONDITIONAL.search(text[:m.start()]) or not _ALL_ELEMENTS.search(text[:m.start()]) or negated(text, m):
        return None
    alternatives = [x.strip() for x in re.split(r"\s*,\s*(?:or\s+)?|\s+or\s+", m.group(2)) if x.strip()]
    residues, values = set(), set()
    for x in alternatives:
        x = re.sub(r"^(?:an?|the)\s+", "", x.lower())
        if x in _SET_WORDS:
            kind, v = _SET_WORDS[x]
            (residues if kind == "residue" else values).add(v)
        elif re.fullmatch(r"-?\d{1,18}", x):
            values.add(int(x))
        else:
            return None
    if residues == {0, 1} or not alternatives:
        return None
    spec = {}
    if residues:
        spec.update(mod=2, residues=sorted(residues))
    if values:
        spec["values"] = sorted(values)
    return m.group(1), spec


def _element_set(mf, text):
    """The list's "allowed" value set is exactly the one the clause names."""
    found = element_set(text)
    if not found:
        return None
    named = mf.named([found[0]])
    f = mf.fields[next(iter(named))] if len(named) == 1 else None
    if f and f.get("kind") == "ints" and f.get("allowed") == found[1]:
        return "%s.allowed" % f["name"]
    return None


_QUOTED_CHAR = re.compile(r"[\"'«“‘]([!-~])[\"'»”’]")
_EXACT_TIMES = re.compile(r"\bexactly\s+(once|twice|one|two|three|\d+)(?:\s+times?)?\b", re.I)
_NUMBERS = {"once": 1, "one": 1, "twice": 2, "two": 2, "three": 3}
_Q = r"[\"'«“‘][!-~][\"'»”’]"
# "characters 'G' and 'T' appear (in this line) exactly once"
_COUNT_SUBJECT = re.compile(r"\b(?:characters?|letters?|symbols?)\s+(" + _Q + r"(?:\s*,\s*" + _Q + r")*(?:\s*,?\s*and\s+" + _Q + r")?)\s+"
                            r"(?:each\s+)?(?:appears?|occurs?)\s+(?:[\w-]+\s+){0,4}?exactly\s+(once|twice|\w+\s+times?)\b", re.I)
# "exactly one character is 'B'", "exactly two characters 'G'", "exactly one 'G'"
_COUNT_OBJECT = re.compile(r"\bexactly\s+(one|two|three|\d+)\s+(?:(?:characters?|letters?|symbols?|cells?)\s+(?:(?:is|are|equal\s+to)\s+)?)?(" + _Q + r")", re.I)


def stated_counts(text):
    """{character: count} that a sentence states, each count bound to its own character phrase;
    None when the sentence states none or one this grammar cannot read exactly. A conjunct
    ("..., and that '.' marks an empty cell") without a count is ignored; in a conjunct with a
    count, every quoted character must be read ("exactly two 'G' and one 'T'" is not)."""
    found = {}
    for part in re.split(r"\b(?:and|but)\s+that\b|;", text):
        if not _EXACT_TIMES.search(part):
            continue
        counts = _stated_counts_part(part)
        if counts is None:
            return None
        for ch, k in counts.items():
            if found.get(ch, k) != k:
                return None
            found[ch] = k
    return found or None


def _stated_counts_part(text):
    found = {}
    for m in _COUNT_SUBJECT.finditer(text):
        word = m.group(2).lower().split()[0]
        k = _NUMBERS.get(word) or (int(word) if word.isdigit() else None)
        if k is None:
            return None
        for ch in _QUOTED_CHAR.findall(m.group(1)):
            if found.get(ch, k) != k:
                return None
            found[ch] = k
    for m in _COUNT_OBJECT.finditer(text):
        word = m.group(1).lower()
        k = _NUMBERS.get(word) or int(word)
        ch = _QUOTED_CHAR.findall(m.group(2))[0]
        if found.get(ch, k) != k:
            return None
        found[ch] = k
    # Every "exactly" of the sentence must have been read; otherwise the reading may be partial.
    if len(_EXACT_TIMES.findall(text)) > len(list(_COUNT_SUBJECT.finditer(text))) + len(list(_COUNT_OBJECT.finditer(text))):
        return None
    if set(_QUOTED_CHAR.findall(text)) - set(found):
        return None
    return found or None


def _sentence_of(mf, start):
    head = mf.flat.rfind(". ", 0, start)
    sentence = mf.flat[head + 2 if head >= 0 else 0:]
    return sentence[:sentence.find(". ") + 1 or None]


def _char_counts_clause(mf, start):
    """"characters 'G' and 'T' appear exactly once": a word's char_counts give each stated
    character exactly its stated count."""
    counts = stated_counts(_sentence_of(mf, start))
    if not counts:
        return None
    for f in mf.manifest["fields"]:
        declared = f.get("char_counts") if f.get("kind") == "word" else None
        if type(declared) is dict and all(declared.get(c) == k for c, k in counts.items()):
            return "%s.char_counts" % f["name"]
    return None


_SUBSEQUENCE = re.compile(r"\b(?:string\s+)?([A-Za-z]\w*)\s+is\s+an?\s+subsequence\s+of\s+(?:the\s+)?(?:string\s+)?([A-Za-z]\w*)\b", re.I)


def _subsequence_clause(mf, text):
    """"t is a subsequence of s": word t declares subsequence_of s."""
    m = _SUBSEQUENCE.search(text)
    if not m or negated(text, m):
        return None
    t, s = mf.named([m.group(1)]), mf.named([m.group(2)])
    if len(t) == 1 and len(s) == 1 and mf.fields[next(iter(t))].get("subsequence_of") == next(iter(s)):
        return "%s.subsequence_of" % next(iter(t))
    return None


def _number_atom(mf, value, start, end, names, aggregate, across, context=(), form=None, span=None):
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
    # Checker G2/G3: a constraint states the bound only if it asserts the same comparison; one
    # that cannot be read as such must at least name every field of the clause and its number.
    if form is not None:
        by = mf.constraint_form(*(span or (start, end)), form)
    else:
        by = mf.constraint_at(start, end, names, value=value, every=True)
    return by or mf.legacy_at(start, end)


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
        return _relation_constraint(mf, left, op, right, start, end, ln + rn)
    if op == "\u2260":
        # Distinct endpoints: a simple graph, a tree or an acyclic graph has no loops.
        e = next((e for e in mf.edges if e.get("simple") or e.get("tree") or e.get("acyclic")), None)
        if e and not (lf | rf) - mf.edge_names:
            return "%s.%s" % (e["name"], next(k for k in ("simple", "tree", "acyclic") if e.get(k)))
        return (_relation_by_form(mf, left, op, right) or _row_relation(mf, left, op, right)
                or _relation_constraint(mf, left, op, right, start, end, ln + rn))
    # m <= n(n-1)/2 over the edge list's vertex count.
    for e in mf.edges:
        n, m = e.get("vertices_from"), e.get("count_from")
        if m and n and lf == {m} and op == "\u2264" and re.fullmatch(re.escape(n) + r"\(" + re.escape(n) + r"-1\)(?:/2)?", right.replace(" ", "")):
            if any(re.search(r'"ref": "%s"' % re.escape(m), json.dumps(p)) for p in mf.declared):
                return "constraint"
    if len(lf) == 1 and len(rf) == 1 and len(ln) == 1 and len(rn) == 1:
        a, b = next(iter(lf)), next(iter(rf))
        # R7: a relation states only the same comparison, compared as exact normal forms with its
        # offset: "k <= n-1" is {n, k, gt} or {n, k, ge, offset -1}, never n >= k (1081C).
        by = _relation_by_form(mf, left, op, right) or _row_relation(mf, left, op, right)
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
    return _relation_constraint(mf, left, op, right, start, end, ln + rn)


def _relation_constraint(mf, left, op, right, start, end, names):
    """Checker G2/G3: a constraint states a relation clause only if it asserts the same
    comparison (exact normal form); when the clause is not exact arithmetic on int fields
    (list elements, indices), the constraint must at least name every field of the clause."""
    form = clause_form(mf, left, op, right)
    if form is not None:
        return mf.constraint_form(start, end, form)
    return mf.constraint_at(start, end, names, every=True)


def _relation_atom(mf, left, op, right, start, end):
    """Every member pair of a relation chain link must be stated."""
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
            # Checker R1: only wording of equal values, about the list the clause names (or, when
            # it names no field, the one list its sentence is about), never about text items.
            text = mf.flat[start:end]
            two = no_two(text)
            wide = input_wide(mf, text) if two else None
            if wide:
                return mf.constraint_at(start, end, wide, every=True)
            if not mf.edges and two and not _STRINGY.search(two.group("noun")):
                named = {f for f in mf.prose_named(text) if mf.fields[f].get("kind") == "ints"}
                guess = not mf.prose_named(text) and len(integer_fields(mf)) <= 1  # checker D-B'
                lists = named or (mf.sentence_lists(text) if guess else set())
                if not named and not mf.prose_named(text) and len(integer_fields(mf)) > 1:
                    own = mf.described_list(text)  # checker O1: the one list its sentence describes
                    if not own:
                        return mf.constraint_at(start, end, integer_fields(mf), every=True)
                    lists = {own}
                if len(lists) == 1 and mf.fields[next(iter(lists))].get("unique"):
                    return "%s.unique" % next(iter(lists))
            return mf.constraint_at(start,end)
        # Checker round 3: distinctness of the fields the clause names: unique on that very list,
        # or "x != y" for every pair of named integers; never an unrelated unique list.
        text = mf.flat[start:end]
        wide = input_wide(mf, text)
        if wide:
            return mf.constraint_at(start, end, wide, every=True)  # one list's unique is not all of them
        # R7: "four distinct integers a, b, c, d": the group the sentence lists, by pairwise relations.
        group = _distinct_scalars(mf, start) if word == "unique" else None
        if group is not None:
            return group or mf.constraint_at(start, end)
        named = mf.prose_named(text) - mf.edge_names
        sub = start
        for coordinated in _COORD_SUBJECT.finditer(text):
            # "a and b are distinct": in a coordinated subject "a" is a field, not the article.
            named |= mf.named([x for x in _idents(coordinated.group(0)) if x.lower() not in ("and", "both")]) - mf.edge_names
            sub = start + coordinated.start()  # the quote may cover this sentence only
        if not named and not mf.edges and len(integer_fields(mf)) > 1 and not mf.described_list(text):
            # Checker D-B': "the given numbers are pairwise distinct" names no field while the input
            # has several integer fields: no guess at one list; a representation of all of them.
            # Checker O1: unless its sentence describes exactly one list ("n integers a_i ..., all distinct").
            return ((_records_flag(mf, "unique", start) if word == "unique" else None)
                    or mf.constraint_at(start, end, integer_fields(mf), every=True) or mf.legacy_at(start, end))
        if not named and not mf.edges and len(integer_fields(mf)) > 1:
            named = {mf.described_list(text)}
        lists = {f for f in named if mf.fields[f].get("kind") == "ints"}
        scalars = {f for f in named if mf.fields[f].get("kind") == "int"}
        if word == "unique" and not lists and len(scalars) >= 2:
            pairs = [(x, y) for i, x in enumerate(sorted(scalars)) for y in sorted(scalars)[i + 1:]]
            # R7: a declared ne relation states "x != y" in the same exact normal form.
            if all(mf.constraint_form(sub, end, _normal({(x,): 1, (y,): -1}, "ne"))
                   or any(relation_form(r) == _normal({(x,): 1, (y,): -1}, "ne") for r in mf.relations) for x, y in pairs):
                return "constraint"
            return None
        if not lists and scalars:
            # "n distinct integers", "n - the length of the permutation": the list counted by n.
            lists = {f for f, v in mf.fields.items() if v.get("kind") == "ints" and (v.get("length_from") in scalars or v.get("max_from") in scalars)}
        if not lists:
            lists = mf.sentence_lists(text)
        if not lists and not named:
            lists = {f for f, v in mf.fields.items() if v.get("kind") == "ints"}
        if len(lists) == 1:
            f = next(iter(lists))
            if mf.fields[f].get("unique") and (word != "permutation" or mf.fields[f].get("max_from") or mf.fields[f].get("length_from")):
                return "%s.unique" % f
            return mf.constraint_at(start, end, [f], every=True) or mf.legacy_at(start, end)
        if word == "unique" and e and not lists:
            return "%s.simple" % e["name"]
        return ((_records_flag(mf, "unique", start) if word == "unique" else None)
                or mf.constraint_at(start, end, sorted(named), every=True) or mf.legacy_at(start, end))
    if word in ("sorted", "descending"):
        f = _list_flag(mf, word)
        return ("%s.%s" % (f, word)) if f else (_records_flag(mf, word, start) or mf.constraint_at(start, end))
    return mf.constraint_at(start, end) or mf.legacy_at(start, end) or (_char_counts_clause(mf, start) if word == "exactly" else None)


def _list_flag(mf, flag):
    """An integer list (not a record column) with this flag; record columns go through _records_flag."""
    return next((f["name"] for f in mf.fields.values() if f.get("kind") == "ints" and f.get(flag) and "column_of" not in f), None)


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


# Checker G1/D1/D3: a property of a field. The subject is the field identifier(s) right before
# the verb ("n is", "k1 and k2 are", "all a_i are", "k divides"), or a noun that can only mean the
# input's one list or one string ("all numbers are", "the string is"). What follows is read like a
# clause: words that another atom reads (distinct, sorted, bounds), types and definitions are
# removed; a range-implied property (positive, non-negative, "0 or 1", integer) maps by the range;
# anything left is a property that only a constraint naming every field can state.
_PRED_VERB = re.compile(r"\b(?:is|are|must be|should be|has to be|have to be|divides|divide)\b", re.I)
_SUBJECT_IDS = re.compile(r"((?:%s)(?:\s*(?:,|and|\x00|\x01\x01\x01)\s*(?:%s))*)(?:\s+(?:both|all|each))?\s*$" % (_ID, _ID))
_LISTY = re.compile(r"\b(?:numbers|integers|values|elements|array|sequence|list|permutation)\s*$", re.I)
_TEXTY = re.compile(r"\b(?:string|word|text|password|name)\s*$", re.I)
_DEFINITION = re.compile(r"^(?:the|its|their|this|these|those|given|denoted|called|defined|described|written|used|read|"
                         r"numbered|indexed|separated|listed|printed|as follows|followed|in|on|at|from|for|of|to|"
                         r"equal to the (?:number|length|size|sum|count))\b"
                         r"|\b(?:if|when|means|denotes|represents|corresponds|indicates|shows|describes)\b", re.I)
# "not guaranteed to be distinct", "not necessarily sorted": no requirement at all.
_NON_GUARANTEE = re.compile(r"^(?:\w+\s+)?(?:not\s+(?:\w+\s+)?(?:guaranteed|necessarily|always|required|assumed|obliged)|"
                            r"need not|may|might|can|could|neither|nor|(?:do|does) not (?:have|need) to)\b", re.I)
# "never repeated", "do not repeat": a double negative that states distinct values.
REPEAT_NEG = re.compile(r"\b(?:never|not)\s+(?:be\s+)?repeated\b|\bdo(?:es)?\s+not\s+repeat\b|\bwithout\s+repetitions?\b|\bno\s+repetitions?\b", re.I)
_PRED_STOP = {"a", "an", "the", "all", "each", "every", "pairwise", "strictly", "integer", "integers", "number", "numbers",
              "value", "values", "element", "elements", "given", "also", "always", "guaranteed", "known", "to", "be", "of",
              "in", "order", "and", "or", "between", "from", "inclusive", "length", "size", "string", "strings", "word",
              "words", "sequence", "array", "list", "character", "characters", "letter", "letters", "digit", "digits",
              "line", "lines", "symbol", "symbols", "lowercase", "uppercase", "latin", "english", "small", "capital",
              "binary", "decimal", "consisting", "consists", "containing", "contains", "only", "either", "not", "by",
              "than", "single", "exactly", "one", "both", "respectively", "it", "they", "them", "with", "that", "is", "are",
              "same", "non-empty", "nonempty", "empty", "natural", "whole", "real", "inclusively", "separated", "space",
              "spaces", "s", "necessarily", "mutually", "other", "each other"}
_SIGN = {"positive": (1, None), "natural": (1, None), "non-negative": (0, None), "nonnegative": (0, None),
         "negative": (None, -1), "non-positive": (None, 0), "nonpositive": (None, 0)}


def _divisible_forms(field, k, negative):
    """The predicates that state "field is (not) divisible by k" exactly (k = 2: parity)."""
    expr = {"mod": [{"ref": field}, k]}
    forms = [{"ne": [expr, 0]}, {"ne": [0, expr]}] if negative else [{"eq": [expr, 0]}, {"eq": [0, expr]}]
    if k == 2:
        r = 1 if negative else 0
        forms += [{"eq": [expr, r]}, {"eq": [r, expr]}, {"ne": [expr, 1 - r]}, {"ne": [1 - r, expr]}]
    return forms


def _asserts(mf, span, forms):
    """A declared constraint quoting the span asserts one of these predicates (itself or in "all")."""
    for predicate, spans in mf.constraints:
        if not mf.covers(spans, *span):
            continue
        members = predicate["all"] if type(predicate) is dict and list(predicate) == ["all"] and type(predicate["all"]) is list else [predicate]
        if any(x in forms for x in members):
            return True
    return False


_INPUT_WIDE = re.compile(r"\bin the (?:whole |entire )?input\b|\ball (?:the )?(?:given )?(?:numbers|integers|values|elements)\b|"
                         r"\ball given\b|\bevery (?:number|integer|value)\b", re.I)


def integer_fields(mf):
    """Integer lists and the integers that are not a size of something else."""
    sizes = {f.get(k) for f in mf.manifest["fields"] for k in ("length_from", "count_from", "rows_from", "cols_from", "vertices_from")}
    return sorted(f for f, v in mf.fields.items() if v.get("kind") == "ints" or (v.get("kind") == "int" and f not in sizes))


def input_wide(mf, text):
    """Checker round 5: integer fields an input-wide clause ("all numbers in the input are
    distinct") is about, when it names no field and there are several of them; else None."""
    if not _INPUT_WIDE.search(text) or mf.prose_named(text):
        return None
    found = integer_fields(mf)
    return found if len(found) > 1 else None


def _within(mf, fields, low, high):
    """Every field's declared range lies inside [low, high] (None: unbounded)."""
    if not fields:
        return False
    for f in fields:
        field = mf.fields[f]
        lo, hi = field.get("min"), field.get("declared_max", field.get("max"))
        if field.get("kind") not in ("int", "ints") or type(lo) is not int or type(hi) is not int:
            return False
        if (low is not None and lo < low) or (high is not None and hi > high):
            return False
    return True


def _predicate(mf, text, atoms):
    """[(text, fields, mapped_by)] for the properties of fields stated in the clause."""
    out = []
    for m in _PRED_VERB.finditer(text):
        before = re.split(r"\b(?:that|which|where|whereas|if|when|while|such)\b|[.;:](?:\s|$)", text[:m.start()])[-1]
        begin = m.start() - len(before) + len(before) - len(before.lstrip())
        verb = m.group(0).lower()
        prop = (text[m.start():] if verb.startswith("divide") else text[m.end():]).strip()
        if not prop or _NOT_GUARANTEED.search(text[:m.start()]) or _NON_GUARANTEE.match(prop) or _DEFINITION.search(prop):
            continue
        if re.search(r"\b(?:one|two|three|some|none|any|most|several|\d+)\s+of\b|\bno\s+two\b", before, re.I):
            continue  # "exactly one of the numbers is odd": a count, read by its own atom, not a property of each
        ids = _SUBJECT_IDS.search(before)
        fields = set()
        if ids:
            fields = {f for f in mf.named([x for x in _idents(ids.group(1)) if x not in ("a", "A", "I", "and")])} - mf.edge_names
        if not fields:
            if _LISTY.search(before):
                fields = mf.sentence_lists(text) or {f for f, v in mf.fields.items() if v.get("kind") == "ints"}
                fields = fields if len(fields) == 1 else set()
            elif _TEXTY.search(before):
                words = [f for f, v in mf.fields.items() if v.get("kind") in ("word", "matrix")]  # a character grid too
                fields = set(words) if len(words) == 1 else set()
            else:
                continue  # a story subject ("the friend is ..."), not the input
        low = prop.lower()
        values = re.fullmatch(r"(?:either\s+)?(-?\d+)((?:\s*,\s*(?:or\s+)?-?\d+|\s+or\s+-?\d+)+)", low)
        if values:
            stated = {int(x) for x in re.findall(r"-?\d+", low)}
            ok = all(mf.fields[f].get("kind") in ("int", "ints") and type(mf.fields[f].get("min")) is int
                     and set(range(mf.fields[f]["min"], mf.fields[f].get("declared_max", mf.fields[f].get("max")) + 1)) == stated
                     for f in fields) and bool(fields)
            out.append((text[begin:], fields, ", ".join("%s.range" % f for f in sorted(fields)) if ok else None, begin))
            continue
        quoted = re.findall(r"[\"'\u00ab\u201c]([^\"'\u00bb\u201d]{1,10})[\"'\u00bb\u201d]", prop)
        if quoted:
            # "s_i is either 'R' or 'L'": the alphabet of the field, exactly those characters.
            ok = bool(fields) and all(type(mf.fields[f].get("alphabet")) is str and set(mf.fields[f]["alphabet"]) == set(quoted)
                                      and all(len(q) == 1 for q in quoted) for f in fields)
            out.append((text[begin:], fields, ", ".join("%s.alphabet" % f for f in sorted(fields)) if ok else None, begin))
            continue
        if re.fullmatch(r"(?:(?:always|all|also)\s+)?(?:not\s+(?:equal\s+to\s+)?(?:zero|0)|non-?zero|different from (?:zero|0))", low):
            ok = bool(fields) and all(mf.fields[f].get("kind") in ("int", "ints") and type(mf.fields[f].get("min")) is int
                                      and not mf.fields[f]["min"] <= 0 <= mf.fields[f].get("declared_max", mf.fields[f].get("max"))
                                      for f in fields)
            out.append((text[begin:], fields, ", ".join("%s.range excludes 0" % f for f in sorted(fields)) if ok else None, begin))
            continue
        divisible = re.fullmatch(r"(?:(?:always|also|all)\s+)?(not\s+)?(?:(?:an?\s+)?multiple of|divisible by)\s+(\d+)", low)
        if divisible:
            k, negative = int(divisible.group(2)), bool(divisible.group(1))
            ints = fields and all(mf.fields[f].get("kind") == "int" for f in fields)
            need = [_divisible_forms(f, k, negative) for f in sorted(fields)] if ints and k >= 1 else [[]]
            out.append((text[begin:], fields, None, begin, need))
            continue
        rest = REPEAT_NEG.sub(" ", prop)
        for _, rx in WORDS:
            rest = rx.sub(" ", rest)
        for rx in (_CMP_NUM, _RANGE_NUM, _SIMPLE, _CMP):
            rest = rx.sub(" ", rest)
        rest = re.sub(r"[\u2264<\u2265>\u2260=]\s*\S+", " ", rest)
        rest = re.sub(r"\d+", " ", rest)
        words = re.findall(r"[A-Za-z][\w'-]*", rest)
        signs = [w.lower() for w in words if w.lower() in _SIGN]
        if signs and not all(_within(mf, fields, *_SIGN[w]) for w in signs):
            out.append((text[begin:], fields, None, begin))
            continue
        content = [w for w in words if w.lower() not in _PRED_STOP and w.lower() not in _SIGN and not mf.named([w])]
        if not content or (any(a["kind"] == "parity" for a in atoms) and {w.lower() for w in content} <= {"even", "odd"}):
            continue
        # Checker E1: only a constraint that asserts this very property maps it. The expression
        # language states parity and divisibility by a number (mod); a power of two, primality,
        # coprimality, "k divides n" or a palindrome have no such form, so they always block.
        need = [[]]
        if fields and len(content) == 1 and content[0].lower() in ("even", "odd") and \
                all(mf.fields[f].get("kind") == "int" for f in fields):
            remainder = int(content[0].lower() == "odd") ^ bool(re.search(r"\bnot\b", prop, re.I))
            need = [_divisible_forms(f, 2, False) if remainder == 0 else _divisible_forms(f, 2, True) for f in sorted(fields)]
        out.append((text[begin:], fields, None, begin, need))
    return out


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
                    form = clause_form(mf, t1, op, t2)
                    by = mf.constraint_form(*span, form) if form is not None else None
                elif op == "\u2260":
                    form = clause_form(mf, t1, op, t2)
                    by = _excluded(mf, names, v) or (mf.constraint_form(*span, form) if form is not None
                                                     else mf.constraint_at(*span, names, value=v, every=True))
                else:
                    form = None if aggregate else clause_form(mf, t1, op, t2)
                    by = _number_atom(mf, v, at + o, at + o + len(t), names, aggregate, across, _idents(text), form, span)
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
                    atoms.append({"kind": "relation", "text": label, "mapped_by": mf.constraint_at(at + o1, at + o2 + len(t2), _idents(t1) + _idents(t2), every=True)})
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
    if REPEAT_NEG.search(text) and not any(a["kind"] == "unique" for a in atoms):
        atoms.append({"kind": "unique", "text": REPEAT_NEG.search(text).group(0), "mapped_by": _word_atom(mf, "unique", *whole, graph)})
    if exists:
        atoms.append({"kind": "existence", "text": exists.group(0),
                      "mapped_by": mf.constraint_at(*whole) or mf.legacy_at(*whole) or _subsequence_clause(mf, text)})
    parity = _SCALAR_PARITY.fullmatch(text)
    for m in _CHRONOLOGICAL.finditer(text):
        # R7: "given in chronological order" is an order of the items (a sorted column, list or rows).
        if not re.search(r"\bnot\b|n't\b", text):
            atoms.append({"kind": "sorted", "text": m.group(0), "mapped_by": _word_atom(mf, "sorted", *whole, graph)})
    if element_set(text):
        # R7: "each a_i is either zero or odd": a value set of every element of a list.
        atoms.append({"kind": "element_set", "text": _ELEMENT_SET.search(text).group(0), "mapped_by": _element_set(mf, text)})
    if parity:
        name, word = (part.lower() for part in parity.groups())
        if mf.fields.get(name, {}).get("kind") == "int":
            remainder = int(word == "odd")
            expr = {"mod": [{"ref": name}, 2]}
            exact = ({"eq": [expr, remainder]}, {"eq": [remainder, expr]},
                     {"ne": [expr, 1 - remainder]}, {"ne": [1 - remainder, expr]})
            covered = _asserts(mf, whole, list(exact))  # also a member of "all"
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
        covered = _asserts(mf, span, list(exact))
        atoms.append({"kind": "parity", "text": m.group(0), "mapped_by": "constraint" if covered else None})
    # Checker G1/D3: properties of fields, also alongside other atoms ("a power of two not exceeding 1024").
    for said, fields, by, begin, *need in _predicate(mf, text, atoms):
        span = (at + begin, at + len(text))
        need = need[0] if need else [[]]
        if by is None:
            # Checker E1: every field of the clause needs a constraint asserting exactly this
            # property ("x and y are even": both); an empty form list means no constraint can.
            if all(forms for forms in need) and all(_asserts(mf, span, forms) for forms in need):
                by = "constraint"
        if by is None:
            # A field whose syntax is a verified legacy attribute (a separated sum "1+2+3") states
            # the property of its own words; those attributes stay under manual semantic review.
            by = next(("%s.%s" % (f, a) for f, a, _ in mf.evidence if a in _LEGACY_SYNTAX and f in fields), None)
        if by is None and element_set(text):
            # R7: "each a_i is either zero or odd": the list's value set, exactly the stated one.
            by = _element_set(mf, text)
        if by is None:
            by = _subsequence_clause(mf, said)  # R7: "t is a subsequence of s"
        parity = bool(need[0]) and any(f.get("mod", [None, 0])[1] == 2 for x in need[0] for f in x.get(next(iter(x)), []) if type(f) is dict)
        atoms.append({"kind": "parity" if parity else "predicate", "text": show(said[:80]), "mapped_by": by})
    return atoms


def _so_atoms(mf, so, last, graph):
    """Checker round 5: "x is even and so is y" states the clause before for y: its atoms are
    read again with y as the subject, inside the same sentence; unread, it blocks."""
    at, body, _ = last
    verb = _PRED_VERB.search(body)
    subject = _SUBJECT_IDS.search(body[:verb.start()]) if verb else None
    begin = at + (subject.start(1) if subject else verb.start() if verb else 0)  # the span starts at the first subject
    atoms = _atoms(mf, begin, so_subject(so) + " " + body[verb.start():], graph) if verb else []
    return atoms or [{"kind": "predicate", "text": show(so.group(0)), "mapped_by": None}]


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
    last_clause = []           # (start, text, sentence end) of the clauses read so far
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
        so = _SO_IS.match(body.strip())
        so = so if so and mf.named([x for x in _idents(so_subject(so)) if x.lower() != "and"]) else None
        before = [c for c in last_clause if c[2] == sentence_end and _PRED_VERB.search(c[1])]
        if so and not before:
            atoms = [{"kind": "predicate", "text": show(body), "mapped_by": None}]  # an ellipsis with nothing to repeat
        if so and before:
            atoms = _so_atoms(mf, so, before[-1], graph)
        elif so:
            pass
        else:
            atoms = _atoms(mf, body_at, body, graph)
        last_clause.append((body_at, body, sentence_end))
        if not atoms and _MARKER.search(text) and not _NOT_GUARANTEED.search(text):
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
            "hack_notes": hack_sentences(statement),
            "_fields": sorted(mf.fields),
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
    if output_only(note, coverage.get("_fields", ())):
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


# Checker R3: a property of the input written in output words ("for an n that is always even",
# "assuming the array is a permutation") is an input constraint: such a note keeps blocking.
_INPUT_WORDS = re.compile(r"\b(?:even|odd|permutations?|sorted|ascending|descending|increasing|decreasing|distinct|unique|"
                          r"bound\w*|positive|negative|non-?negative|prime|divisible|power|always|never|assum\w*|guarantee\w*|"
                          r"array|sequence|list|string|integers?|numbers?|at most|at least|exceed\w*|less|greater|range|between|"
                          r"equal|length|size|valid|connected|tree|graph)\b", re.I)


def output_only(note, fields=()):
    """R7: a remark about the format of the printed answer only (leading zeros of the output, line
    breaks), naming no input, guarantee, relation, number or quotation and no checking risk."""
    text = norm(note)
    return (_OUTPUT_TERMS.search(note) is not None and not _OUTPUT_RISK.search(note)
            and not re.search(r"\binput\b|\bgiven\b|\bguarantee|\bconstraint|\bstatement\b|\bbound", note, re.I)
            and not _RELATION_SNIPPET.search(text) and not _QUOTED.search(text) and not re.search(r"\d", text)
            and not _INPUT_WORDS.search(note)
            and not re.search(r"(?<![\w'])(?![aAI](?![\w']))[A-Za-z](?:_\w+)?(?![\w'])", note)
            and not any(re.search(r"(?<![\w'])%s(?![\w'])" % re.escape(f), note) for f in fields if f not in ("a", "A", "I"))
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
