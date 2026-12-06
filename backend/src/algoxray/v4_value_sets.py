"""R7: element value sets and exact character counts.

ints "allowed": {"mod": m, "residues": [r, ...], "values": [v, ...]}
    every element x satisfies x % m in residues, or x is one of values
    ("a_i is either zero or odd" is {"mod": 2, "residues": [1], "values": [0]}).
    Either part may be absent, not both; not with unique.
word "char_counts": {"G": 1, "T": 1}
    each listed character occurs exactly that many times ("characters 'G' and 'T'
    appear exactly once"); the other alphabet characters fill the rest.

Both are checked exactly on every input and constructed directly (never by retries).
"""
MAX_MODULUS = 10**6
MAX_VALUES = 16
MAX_COUNTED = 16


def _int(x):
    return type(x) is int


def allowed_ok(spec, x):
    return (x in spec.get("values", ())) or ("mod" in spec and x % spec["mod"] in spec["residues"])


def snap(spec, x, lo, hi):
    """The allowed value in [lo, hi] nearest to x (the smaller on a tie), or None."""
    found = [v for v in spec.get("values", ()) if lo <= v <= hi]
    if "mod" in spec:
        m = spec["mod"]
        for r in spec["residues"]:
            below = x - (x - r) % m
            for v in (below, below + m):
                if lo <= v <= hi:
                    found.append(v)
            # x outside [lo, hi]: the first such value inside the interval.
            first = lo + (r - lo) % m
            if first <= hi:
                found.append(first)
                last = first + (hi - first) // m * m
                found.append(last)
    return min(found, key=lambda v: (abs(v - x), v)) if found else None


def validate_allowed(f):
    spec = f["allowed"]
    if (f["kind"] != "ints" or type(spec) is not dict or not spec or set(spec) - {"mod", "residues", "values"}
            or ("mod" in spec) != ("residues" in spec) or f.get("unique")):
        raise ValueError("allowed needs an integer list without unique and {mod, residues} and/or values")
    if "mod" in spec:
        m, rs = spec["mod"], spec["residues"]
        if (not _int(m) or not 2 <= m <= MAX_MODULUS or type(rs) is not list or not 1 <= len(rs) < m
                or any(not _int(r) or not 0 <= r < m for r in rs) or len(set(rs)) != len(rs)):
            raise ValueError("allowed residues must be distinct values in 0..mod-1 (not all of them), 2 <= mod <= 10^6")
    if "values" in spec:
        vs = spec["values"]
        if (type(vs) is not list or not 1 <= len(vs) <= MAX_VALUES or any(not _int(v) for v in vs) or len(set(vs)) != len(vs)
                or any(not f["min"] <= v <= f["max"] for v in vs)):
            raise ValueError("allowed values must be 1..16 distinct integers within the element bounds")
    if snap(spec, f["min"], f["min"], f["max"]) is None:
        raise ValueError("No allowed element value lies within the element bounds")


def prove_allowed(proof, f, lower, upper):
    """With bounds from earlier integers, every legal interval must hold an allowed value:
    proved when it always has at least `mod` values (then every residue occurs)."""
    spec = f["allowed"]
    if len(lower) == 1 and len(upper) == 1:
        return  # constant bounds: checked by validate_allowed
    if "mod" not in spec or any(proof.upper_bound((1, lo), (-1, hi)) > 1 - spec["mod"] for lo in lower for hi in upper):
        raise ValueError("An allowed element value cannot be guaranteed within bounds that follow earlier fields")


def shape_list(f, values, lo, hi):
    spec = f["allowed"]
    out = [snap(spec, x, lo, hi) for x in values]
    if None in out:
        raise ValueError("No allowed element value in the resolved bounds: " + f["name"])
    if f.get("descending"):
        out.sort(reverse=True)
    elif f.get("sorted"):
        out.sort()
    return out


def counted_total(f):
    return sum(f["char_counts"].values())


def validate_counts(f, low, high):
    """`low`..`high`: every length the word may take."""
    counts = f["char_counts"]
    if (f["kind"] != "word" or "alphabet" not in f or type(counts) is not dict or not 1 <= len(counts) <= MAX_COUNTED
            or any(k in f for k in ("choices", "separator", "required_groups", "exclude_repeated_token", "decimal_min"))):
        raise ValueError("char_counts needs a word with an alphabet and 1..16 counted characters")
    for ch, k in counts.items():
        if type(ch) is not str or len(ch) != 1 or ch not in f["alphabet"] or not _int(k) or not 0 <= k <= 1000:
            raise ValueError("char_counts maps alphabet characters to counts 0..1000")
    total = sum(counts.values())
    free = [c for c in f["alphabet"] if c not in counts]
    if low < total or (not free and high > total):
        raise ValueError("char_counts cannot hold for every allowed length of the word")


def counts_ok(f, value):
    return all(value.count(ch) == k for ch, k in f["char_counts"].items())


def shape_word(f, value, rng):
    """The word of the same length with exactly the counted characters at random places."""
    counts = f["char_counts"]
    n = len(value)
    free = [c for c in f["alphabet"] if c not in counts]
    chars = [c if c not in counts else free[i % len(free)] if free else c for i, c in enumerate(value)]
    places = rng.sample(range(n), counted_total(f))
    at = 0
    for ch in sorted(counts):
        for p in places[at:at + counts[ch]]:
            chars[p] = ch
        at += counts[ch]
    return "".join(chars)


# ---- word "subsequence_of": "t is a subsequence of s" ------------------------------------------

def is_subsequence(t, s):
    it = iter(s)
    return all(ch in it for ch in t)


def validate_subsequence(f, prior):
    src = prior.get(f["subsequence_of"]) if type(f.get("subsequence_of")) is str else None
    if (f["kind"] != "word" or not src or src["kind"] != "word" or "alphabet" not in f or "alphabet" not in src
            or any(k in f or k in src for k in ("choices", "separator", "required_groups", "exclude_repeated_token", "decimal_min", "char_counts"))
            or "subsequence_of" in src):
        raise ValueError("subsequence_of names an earlier free word; both words need an alphabet")
    if not set(src["alphabet"]) <= set(f["alphabet"]):
        raise ValueError("Every character of the source word must be allowed in its subsequence")


def prove_subsequence(proof, f, src):
    """Every legal prefix lets the word be no longer than its source: len(f) <= len(src)."""
    from .v4_domain_proof import literal, variable
    def length(w, side):
        g = w.get("length_from")
        if type(g) is str and g in proof.index:
            return variable(g)
        return literal(w["min"] if side == "low" else w["max"])
    if proof.upper_bound((1, length(f, "high")), (-1, length(src, "low"))) > 0:
        raise ValueError("A subsequence may be longer than its source word")


def shape_subsequence(value, source, rng):
    """A subsequence of `source` with the length of `value` (random positions, kept in order)."""
    if len(value) > len(source):
        raise ValueError("Subsequence longer than its source word")
    return "".join(source[p] for p in sorted(rng.sample(range(len(source)), len(value))))
