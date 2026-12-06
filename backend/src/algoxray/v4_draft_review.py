"""Check literal provenance, never infer that a quotation proves full semantics."""
import hashlib,re,string
ATTRS=("min","max","alphabet","choices","length","length_from","rows","rows_from","cols","cols_from","ones","separator","required_groups","exclude_repeated_token","max_from_factor","positive_steps_from","flow_role","decimal_min","decimal_max",
       "vertices_from","count_from","base","directed","simple","connected","tree","acyclic","weights","length_offset","count_offset",
       "allowed","char_counts","subsequence_of")
# Source wording that states each graph guarantee (checked case-insensitively).
GRAPH_WORDS={"tree":r"\btree\b","connected":r"\bconnected\b","acyclic":r"\bacyclic\b|\bno cycles?\b|\bDAG\b","directed":r"\bdirected\b|\bone-way\b","simple":r"\bno (?:multiple|repeated|parallel|duplicate)\b|\bno (?:self-?loops?|loops)\b|\bat most one edge\b|\bat most one(?:\s+[\w-]+){1,3}\s+(?:connect(?:s|ing)?|between)\b|\bappears? at most once\b|\b(?:each|every) (?:unordered )?pair (?:is |are )?(?:listed|given|written|specified) at most once\b|\bno edge connects? (?:a |the )?(?:node|vertex) (?:with|to) itself\b|\bdistinct\b|\bmultiple edges\b|\bself-?loops?\b"}


def pair_count_divisor(quote,count,vertices):
    """2 or 1 when the quote bounds `count` by n(n-1)/2 or n(n-1) of `vertices`, else None.

    Reads only the literal source inequality ("0 <= m <= n(n-1)/2"); spacing,
    multiplication signs and TeX dollars are typography, not meaning.
    """
    if type(quote) is not str or not count or not vertices:return None
    text=re.sub(r"\s|·|\*|\\cdot|\\times|\$","",notation(quote)).replace("<=","≤")
    c,v=re.escape(count),re.escape(vertices)
    found=re.search(r"(?<![A-Za-z0-9_])"+c+r"≤"+v+r"\("+v+r"-1\)(/2)?(?![A-Za-z0-9_(/])",text)
    return None if found is None else (2 if found.group(1) else 1)


def pair_count_bound(manifest,field):
    """The vertex-count field of the edge list whose size `field` gives, if any."""
    for f in manifest["fields"]:
        if f.get("kind")=="edges" and f.get("count_from")==field:
            return f.get("vertices_from")
    return None


_PARITY_WORDS={"odd":r"\bodd\b","even":r"\beven\b"}

def allowed_stated(value,quote):
    """R7: the quotation names exactly this value set: parity words ("either zero or odd"),
    "divisible by K" / "multiple of K" for residue 0, and zero; nothing it leaves out."""
    if type(value) is not dict or not ("mod" in value or value.get("values")):return False
    from .v4_clause_coverage import element_set,norm
    found=element_set(norm(quote))
    if found is not None:return found[1]==value  # Checker 1: the whole disjunction, read exactly
    q=notation(quote).lower();ok=True
    if "mod" in value:
        m,rs=value["mod"],value.get("residues")
        if type(rs) is not list or type(m) is not int:return False
        if rs==[0] and m>2 and "values" not in value:
            ok=re.search(r"\b(?:divisible by|multiples? of)\s+"+str(m)+r"\b",q) is not None
        else:ok=False
    else:ok=False
    return ok

_TIMES={1:r"exactly once|exactly one\b",2:r"exactly twice|exactly two\b"}

def counts_stated(value,quote):
    """R7: the quotation states exactly these counts, each bound to its own character phrase."""
    if type(value) is not dict or not value or any(type(k) is not int for k in value.values()):return False
    from .v4_clause_coverage import stated_counts,norm
    return stated_counts(norm(quote))==value

def relation_implied(manifest,f,attr,value,quote):
    """R7: a scalar min/max that is the tight bound the declared relations imply from a
    number the quotation states ("1 <= a, b <= 1000, a > b": a.min 2; "k <= n-1", n <= 2000: k.max 1999)."""
    if attr not in ("min","max") or f.get("kind")!="int" or type(value) is not int or not manifest.get("relations"):return False
    from .v4_domain_proof import implied_bound
    for x in literal_numbers(quote):
        if re.fullmatch(r"[-+]?\d+",x) and int(x)!=value and implied_bound(manifest,f["name"],attr,int(x))==value:return True
    return False
def bounding_offset(quote,field,fields):
    """R7: (other field, offset) when the quote bounds `field` by another field with a constant:
    "k <= n-1" and "k < n" give (n, -1), "k < n-1" gives (n, -2); else None."""
    t=notation(quote).replace(" ","").replace("\u2212","-")
    found=re.search(r"(?<![A-Za-z0-9_])"+re.escape(field)+r"(\u2264|<)([A-Za-z_][A-Za-z0-9_]*)(?:([-+])(\d{1,2}))?(?![A-Za-z0-9_(*/^\u00b7])",t)
    if not found:return None
    other=fields.get(found.group(2))
    if other is None or other["name"]==field or other["kind"]!="int":return None
    offset=(int(found.group(4))*(-1 if found.group(3)=="-" else 1) if found.group(3) else 0)-(found.group(1)=="<")
    return (other,offset) if offset else None

def bounding_field(quote,field,fields):
    """The other integer field that the quote names as this field's upper bound ("1 <= m <= n")."""
    t=notation(quote).replace(" ","")
    found=re.search(r"(?<![A-Za-z0-9_])"+re.escape(field)+r"≤([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_(\-+*/^·])",t)
    other=fields.get(found.group(1)) if found else None
    return other if other is not None and other["name"]!=field and other["kind"]=="int" else None

MANUAL_REVIEWS=(
    "Manual semantic review: graph edges, numbering and graph guarantees.",
    "Manual semantic review: tests are generated below the declared size bounds (worker capacity).",
    "Manual semantic review: declarative input guarantees and their source sentences.",
    "Manual semantic review: element bounds that refer to earlier fields.",
    "Manual semantic review: repeated cases and count bounds.",
    "Manual semantic review: scalar relations and their direction.",
    "Manual semantic review: list ordering and uniqueness.",
    "Manual semantic review: exhaustive text choices.",
    "Manual semantic review: dependent word lengths.",
    "Manual semantic review: compact character matrix dimensions and alphabet.",
    "Manual semantic review: positive decimal transition steps.",
    "Manual semantic review: balanced repeated flow and terminal state.",
    "Manual semantic review: exact positive decimal integer representation.",
    "Manual semantic review: required word character groups.",
    "Manual semantic review: excluded repeated-token words and scaled element bounds.",
    "Manual semantic review: separated word syntax and binary matrix cardinality.",
    "Manual semantic review: record rows, their count and column order.",
    "Manual semantic review: list and row counts with an offset.",
    "Manual semantic review: element value sets and exact character counts.",
)

_SPACES=re.compile(r"[\s\u00a0\u2002-\u200b\u202f\u205f\u3000]+")

def notation(text):
    """Typographic normal form for quotation matching (meaning is unchanged).

    Codeforces text uses thin/no-break spaces, TeX ``\\le`` and ``10^(9)``;
    a model quoting the same sentence writes ordinary spaces, ``<=`` or
    ``10^9``. Only spacing, inequality spelling, TeX delimiters and the
    parentheses of a decimal exponent are normalized.
    """
    t=text.replace("$$$","")
    # TeX thin spaces inside a grouped number ("150\,000") are digit grouping.
    t=re.sub(r"(?<=\d)\\[,;:!]\s*(?=\d{3}(?!\d))"," ",t)
    t=re.sub(r"\\leq?(?![A-Za-z])|<=|\u2a7d","\u2264",t)
    t=re.sub(r"\\geq?(?![A-Za-z])|>=|\u2a7e","\u2265",t)
    # DE-18: a decimal exponent in parentheses or TeX braces: 10^(9), 10^{14}.
    t=re.sub(r"\^\s*[({]\s*(\d{1,3})\s*[)}]",r"^\1",t)
    return _SPACES.sub(" ",t).strip()

def quote_in_source(quote,statement):
    if quote in statement:return True
    q=notation(quote)
    # The normalized fallback must not start or end inside a number or word.
    return len(q)>=3 and re.search(r"(?<![0-9A-Za-z])"+re.escape(q)+r"(?![0-9A-Za-z])",notation(statement)) is not None

_ELLIPSIS=r"(?:\.\.\.|…|\\[lc]?dots)"

def offset_stated(quote,source,offset):
    """R6: the quote states a size `source+offset`: "n-1 integers", "n - 1 lines",
    or an enumeration whose first and last indices give it ("a_2, ..., a_n" is n-1)."""
    if type(quote) is not str or type(source) is not str or type(offset) is not int:return False
    t=notation(quote).replace("−","-")
    s=re.escape(source)
    for m in re.finditer(r"(?<![A-Za-z0-9_])"+s+r"\s*([+-])\s*(\d)(?![0-9])",t):
        if int(m[2])*(1 if m[1]=="+" else -1)==offset:return True
    index=r"_?\{?\s*(%s)\s*\}?"
    first=index%r"\d+";last=index%(s+r"(?:\s*[+-]\s*\d)?")
    rx=r"(?<![A-Za-z0-9_])([A-Za-z][A-Za-z0-9]*)"+first+r"\s*,\s*(?:\1_?\{?\s*\d+\s*\}?\s*,\s*)?"+_ELLIPSIS+r"\s*,?\s*\1"+last+r"(?![A-Za-z0-9_])"
    for m in re.finditer(rx,t):
        tail=re.sub(r"\s","",m.group(3))[len(source):]
        if (int(tail) if tail else 0)-int(m[2])+1==offset:return True
    return False

def element_bound_hints(manifest,evidence,covered):
    """Actionable repair for a list bound quoted as an earlier field (0 <= a_i <= l)."""
    from .v4_records import column_view
    fields={f["name"]:f for f in manifest["fields"]};order=[f["name"] for f in manifest["fields"]];hints=[]
    # R6: a record column is a list of values placed with its block.
    for c in column_view(manifest):
        fields[c["name"]]=c;order.insert(order.index(c["column_of"]),c["name"])
    for item in evidence:
        f=fields.get(item.get("field")) if type(item) is dict else None
        attr=item.get("attribute") if f else None
        if not f or f["kind"]!="ints" or attr not in ("min","max") or (f["name"],attr) in covered or attr+"_from" in f:continue
        parts=[x.strip() for x in re.split(r"\u2264|<",notation(item.get("quote","")))]
        if len(parts)!=3:continue
        bound=(parts[0] if attr=="min" else parts[2]).lower()
        parent=fields.get(bound)
        if parent and parent["kind"]=="int" and order.index(bound)<order.index(f["name"]):
            hints.append("%s.%s: the quotation bounds every element by the earlier field %s; declare %s_from: \"%s\" and set %s to the %s of %s"%(
                f["name"],attr,bound,attr,bound,attr,attr,bound))
    return list(dict.fromkeys(hints))

def literal_numbers(quote):
    """Extract explicit decimal/grouped integers and bounded powers from quotes."""
    normalized=quote.replace("\u2009"," ").replace("\u202f"," ").replace("\u00a0"," ")
    # Preserve exponent intent; do not also treat the base/exponent as
    # independent constraints when they are one numeric literal.
    def expand(m):
        exponent=int(m[1] or m[2])
        return str(10**exponent) if exponent<=18 else "UNSUPPORTED_POWER"
    # a·10^k, a⋅10^k, a\cdot 10^k, a×10^k: one literal, the product.
    def scaled(m):
        exponent=int(m[2] or m[3])
        return str(int(m[1])*10**exponent) if exponent<=18 else "UNSUPPORTED_POWER"
    normalized=re.sub(r"(?<![\w.])(\d{1,6})\s*(?:\\cdot|⋅|·|×|\*)\s*10\s*\^\s*(?:\((\d{1,3})\)|(\d{1,3}))(?!\d)",scaled,normalized)
    normalized=re.sub(r"(?<!\w)10\s*\^\s*(?:\((\d{1,3})\)|(\d{1,3}))(?!\d)",expand,normalized)
    normalized=re.sub(r"(?<![\w\d])[-+]?\d{1,3}(?: \d{3})+(?![\w\d])",lambda m:m[0].replace(" ",""),normalized)
    return set(re.findall(r"(?<![A-Za-z0-9_])[-+]?\d+(?![A-Za-z0-9_])",normalized))

_UNITS=["one","two","three","four","five","six","seven","eight","nine","ten","eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen"]
_TENS=["twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"]
NUMBER_WORDS={w:i+1 for i,w in enumerate(_UNITS)}
NUMBER_WORDS.update({t:20+10*i for i,t in enumerate(_TENS)})
NUMBER_WORDS.update({t+"-"+u:20+10*i+j+1 for i,t in enumerate(_TENS) for j,u in enumerate(_UNITS[:9])})
# Longest first, so "twenty-six" is read whole and "seventeen" is not read as "seven".
_NUMBER=r"\d+|"+"|".join(sorted(NUMBER_WORDS,key=len,reverse=True))
_COUNTED=re.compile(r"\b("+_NUMBER+r")\s+(?:(?:space-separated|positive|non-negative|nonnegative|distinct)\s+)?(?:integers?|numbers?|lines?|rows?|columns?|values?|elements?|cells?)\b",re.I)
_ONES=re.compile(r"\b(?:exactly\s+)?(a single|a|"+_NUMBER+r")\s+(?:numbers?\s+)?(?:ones|one|1s)\b",re.I)
_ZEROES=re.compile(r"\b(?:zeroe?s|0s)\b",re.I)
_LISTED=re.compile(r"\b(?:numbers|digits|characters?|symbols?|letters)\s+([!-~](?:\s*,\s*[!-~])*\s*,?\s+(?:and|or)\s+[!-~])(?![A-Za-z0-9])",re.I)

_PRODUCT=r"\s*(<|≤)\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:·|⋅|\\cdot|\*|×|\\times)\s*([A-Za-z][A-Za-z0-9_]*)(?![A-Za-z0-9_])"

def chain_numbers(quote):
    """R7: exact values of the numeric terms of the quote's comparison chains (10^6 - 1 is 999999)."""
    from .v4_clause_coverage import _chain,_numeric,norm,_VAR_GROUP,GROUP_SEP
    masked=_VAR_GROUP.sub(lambda m:m.group(1)+m.group(2).replace(",",GROUP_SEP),norm(quote))
    return {v for terms,_ in _chain(masked) for _,term in terms if (v:=_numeric(term)) is not None}

def product_bound(quote,field,fields):
    """R5: "k < n·m" / "k <= n \\cdot m": the largest k the product of two integer fields allows."""
    m=re.search(r"(?<![A-Za-z0-9_])"+re.escape(field)+_PRODUCT,notation(quote))
    if not m:return None
    a,b=fields.get(m.group(2)),fields.get(m.group(3))
    if not a or not b or a.get("kind")!="int" or b.get("kind")!="int":return None
    return a.get("declared_max",a["max"])*b.get("declared_max",b["max"])-int(m.group(1)=="<")

def count_value(word):
    word=word.lower()
    return 1 if word in ("a","a single") else NUMBER_WORDS.get(word) or int(word)

def counted_numbers(quote):
    """Sizes written before a counted noun: "three integers", "five lines", "3 numbers"."""
    return {str(count_value(m[1])) for m in _COUNTED.finditer(quote)}

def ones_counts(quote):
    """How many ones a 0/1 grid holds: "a single number one", "exactly 3 ones"."""
    return {str(count_value(m[1])) for m in _ONES.finditer(quote)}

def listed_characters(quote):
    """Single characters listed by name: "numbers 1, 2 and 3", "characters a or b"."""
    listed=_LISTED.search(notation(quote))
    return set(re.findall(r"(?<![!-~])[!-~](?![!-~])",re.sub(r"\b(?:and|or)\b|,"," ",listed.group(1)))) if listed else set()

_CASE_LETTERS=r"\b%s (?:Latin|English) letters?\b"
_CASE_WORDED=(r"\b(?:consist\w*|contain\w*|compos\w*|made (?:up )?of|only of|of only)\s+(?:of\s+)?(?:only\s+)?(?:the\s+)?(?:\w+\s+){0,2}?"
              r"%s (?:(?:Latin|English) )?(?:alphabet )?(?:letters?|characters?)(?: of the (?:Latin|English) alphabet)?\b")

def _case_letters(case,quote):
    """R7: the whole alphabet of one case: "lowercase Latin letters", or a string that consists of
    "lowercase letters (of the Latin alphabet)"; never a narrower range or listed letters."""
    said=re.search(_CASE_LETTERS%case,quote,re.I) or re.search(_CASE_WORDED%case,quote,re.I)
    return said is not None and not _NARROWED.search(quote)
_NARROWED=re.compile(r"\bfirst\s+\w+\s+(?:\w+\s+){0,3}?(?:letters|characters)\b|\b(?:letters?|characters?)\s+(?:from|between)\b|\bexcept\b|\bother than\b"
                     r"|\bvowels?\b|\bconsonants?\b|[\"'\u00ab\u201c][A-Za-z][\"'\u00bb\u201d]",re.I)

def alphabet_supported(value, quote):
    # R5: "a binary string" is a string of the characters 0 and 1.
    if value in ("01","10") and re.search(r"\bbinary\s+(?:string|sequence|word|number)s?\b",quote,re.I):
        return True
    # R7: "lowercase letters of the Latin alphabet", "lowercase English letters", "small letters" (1492C);
    # never with a narrower range or listed letters ("the first k lowercase letters", "'a' to 'e'").
    lower=_case_letters(r"(?:lowercase|small)",quote)
    upper=_case_letters(r"(?:uppercase|capital|large)",quote)
    mixed=re.search(r"\b(?:uppercase and lowercase|lowercase and uppercase) (?:Latin|English) letters\b",quote,re.I) is not None
    return ((value == string.ascii_lowercase and lower and not re.search(r"uppercase|capital",quote,re.I)) or
            (value == string.ascii_uppercase and upper and not re.search(r"lowercase|small",quote,re.I)) or
            (value == string.ascii_letters and mixed) or
            (value == string.digits and re.search(r"\b(?:only (?:of )?digits|consists? (?:only )?of digits|digits only)\b",quote,re.I) is not None
             and not re.search(r"letters?",quote,re.I)) or
            # DE-17: "a string consisting of n decimal digits" (no narrower digit range named).
            (value == string.digits and re.search(r"\b(?:consist(?:s|ing)? (?:only )?of|string of) (?:\w+ )?(?:decimal )?digits\b",quote,re.I) is not None
             and not re.search(r"letters?|digits? (?:from|between|in)\b|\b[0-9] (?:to|and|-) [0-9]\b",quote,re.I)))

def explicit_token_choices(quote):
    """Recognize exhaustive, explicit token lists or two-component permutations.

    No inference from sample values. Restrict each component to one printable
    ASCII token, and keep the exact source quotation for semantic review.
    """
    clause=" ".join(quote.split())
    # Consecutive source lines, each one quoted alternative: '"Cube" (without quotes), if ...'.
    listed=re.findall(r'"([!-~]+?)"\s*\(without quotes\)',clause)
    if len(listed)>=2 and re.fullmatch(r'(?:"[!-~]+?"\s*\(without quotes\)[^"]*)+',clause):
        return sorted(set(listed))
    short=re.fullmatch(r'contains either characters "([01]{2})", if [A-Za-z]+ put the i-th magnet in the "plus-minus" position, or characters "([01]{2})", if [A-Za-z]+ put the magnet in the "minus-plus" position\.',clause)
    if short and set(short.groups())=={"01","10"}:return sorted(short.groups())
    composition=re.fullmatch(
        r"Each [A-Za-z]+ contains exactly one [A-Za-z]+ \(([!-~]+) or ([!-~]+)\) "
        r"and exactly one [A-Za-z]+ [A-Za-z]+ \(denoted as letter [«\"]([!-~]+)[»\"]\)\. "
        r"(?:Thus, there are no empty [A-Za-z]+\. )?"
        r"The [A-Za-z]+ and the [A-Za-z]+ can be written in any order\.",clause)
    if composition:
        a,b,c=composition.groups()
        if any(x in a+b+c for x in "()"):return None
        return sorted({a+c,c+a,b+c,c+b})
    # Exhaustive quoted alternatives in a single clause. Arbitrary prose,
    # samples, and omitted restrictions cannot be silently treated as enums.
    match=re.fullmatch(r"(?:Each [A-Za-z]+ (?:is|contains) )?(?:one of|either) (.+?)\.?",clause,re.I)
    if not match:return None
    raw=match.group(1)
    vals=re.findall(r'["\u00ab\x60]([!-~]+?)["\u00bb\x60]',raw)
    rest=re.sub(r'["\u00ab\x60]([!-~]+?)["\u00bb\x60]','TOKEN',raw)
    if not re.fullmatch(r"TOKEN(?:(?:,\s*(?:or\s+)?| or | and )TOKEN)*",rest):return None
    return sorted(set(vals)) if vals else None

def sample_issues(manifest,intake):
    from .v4_contracts import parse_stdin,CapacityError
    issues=[]
    for index,sample in enumerate((intake or {}).get("samples",[]),1):
        try:parse_stdin(manifest,sample["stdin"])
        except CapacityError as exc:issues.append(f"Sample {index}{CAPACITY_ISSUE}{exc}")
        except (ValueError,TypeError,KeyError) as exc:issues.append(f"Sample {index}: {exc}")
    return issues

# R6: a published sample that is legal but above the worker capacity is not a mismatch.
CAPACITY_ISSUE=": legal input above the worker capacity, not a format error: "

def capacity_issue(issue):
    return type(issue) is str and CAPACITY_ISSUE in issue

def resolve_semantic_review(package):
    """Explicit owner approval resolves only known semantic-review reminders."""
    p=dict(package)
    if "provenance" not in p:return p
    provenance=dict(p["provenance"])
    checked=review_draft(p["manifest"]["statement"],p["manifest"],provenance["evidence"],[])
    applicable=set(checked["provenance"]["unresolved"]) & set(MANUAL_REVIEWS)
    pending=provenance["unresolved"]
    reviewed=[x for x in pending if x in applicable]
    if reviewed:
        provenance["unresolved"]=[x for x in pending if x not in applicable]
        provenance["semantic_review"]=sorted(set(provenance.get("semantic_review",[])+reviewed))
        p["provenance"]=provenance
    return p

def review_draft(statement,manifest,evidence=(),unresolved=()):
    if type(evidence) is not list or len(evidence)>48:raise ValueError("Invalid constraint quotations")
    if type(unresolved) is not list or len(unresolved)>16 or any(type(x) is not str or not 1<=len(x)<=400 for x in unresolved):
        raise ValueError("Invalid unresolved constraints")
    from .v4_records import column_view
    columns=column_view(manifest)
    fields={f["name"]:f for f in manifest["fields"]};checks=[];covered=set()
    # R6: a record column is cited by its own name, like a field.
    fields.update((c["name"],c) for c in columns if c["name"] not in fields)
    for item in evidence:
        if type(item) is not dict or set(item)!={"field","attribute","quote"} or any(type(item[k]) is not str for k in item):
            raise ValueError("Invalid quotation entry")
        field,attr,quote=item["field"],item["attribute"],item["quote"]
        if field not in fields or attr not in ATTRS or attr not in fields[field] or not 1<=len(quote)<=600:
            raise ValueError("Unknown quoted field attribute")
        value=fields[field].get("declared_max",fields[field][attr]) if attr=="max" else fields[field][attr];found=quote_in_source(quote,statement)
        if attr in GRAPH_WORDS and type(value) is bool:
            literal=(not value) or (found and re.search(GRAPH_WORDS[attr],quote,re.I) is not None)
        elif (attr=="max" and found and fields[field]["kind"]=="int" and pair_count_bound(manifest,field) in fields
              and pair_count_divisor(quote,field,pair_count_bound(manifest,field)) is not None):
            # "m <= n(n-1)/2": the field maximum is that expression at the largest n.
            top=fields[pair_count_bound(manifest,field)].get("declared_max",fields[pair_count_bound(manifest,field)]["max"])
            literal=value==top*(top-1)//pair_count_divisor(quote,field,pair_count_bound(manifest,field))
        elif attr=="max" and found and fields[field]["kind"]=="int" and product_bound(quote,field,fields) is not None:
            # R5: "k < n·m": the maximum is the product of the declared maxima (minus one when strict).
            literal=value==product_bound(quote,field,fields)
        elif attr=="max" and found and fields[field]["kind"]=="int" and bounding_field(quote,field,fields) is not None:
            # The maximum of "m <= n" is the largest declared n; the per-case
            # relation itself is recorded separately and reviewed.
            other=bounding_field(quote,field,fields)
            literal=value==other.get("declared_max",other["max"])
        elif attr=="max" and found and fields[field]["kind"]=="int" and bounding_offset(quote,field,fields) is not None:
            # R7: the maximum of "k <= n-1" (or "k < n") is the largest declared n minus one.
            other,offset=bounding_offset(quote,field,fields)
            literal=value==other.get("declared_max",other["max"])+offset
        elif attr in ("vertices_from","count_from") and found:
            literal=re.search(r"(?<![A-Za-z0-9_])"+re.escape(str(value))+r"(?![A-Za-z0-9_])",notation(quote),re.I) is not None
        elif attr in ("length_offset","count_offset") and found:
            # R6: "n-1 integers" or "a_2, ..., a_n" states the offset of the size n.
            literal=offset_stated(quote,fields[field].get("length_from" if attr=="length_offset" else "count_from"),value)
        elif attr=="weights" and found and type(value) is dict:
            numbers=literal_numbers(quote);literal=str(value.get("min")) in numbers and str(value.get("max")) in numbers
        elif attr=="base" and found:
            literal=str(value) in literal_numbers(quote)
        elif attr=="min" and fields[field]["kind"]=="word" and value==1 and found and re.search(r"\bnon-?empty\b|\bnot empty\b",quote,re.I):
            literal=True
        elif attr in ("exclude_repeated_token","flow_role","positive_steps_from","required_groups"):
            # R6: these semantic attributes were accepted only for the exact sentences of
            # single problems; there is no general quotation rule for them, so a quote
            # never proves them and they stay with review (never the generic text match).
            literal=False
        elif attr in ("max","max_from_factor") and found and "max_from_factor" in fields[field]:
            f=fields[field];parent=fields.get(f["max_from"],{});factor=f["max_from_factor"]
            relation=re.fullmatch(r"1\s*(?:<=|\u2264)\s*[A-Za-z]i\s*(?:<=|\u2264)\s*(\d+)\s*([A-Za-z][A-Za-z0-9_]*)",quote)
            literal=bool(relation and int(relation[1])==factor and relation[2].lower()==f["max_from"] and f["max"]==factor*parent.get("max",-1))
        elif attr in ("min","max") and found and (attr+"_from") in fields[field] and "max_from_factor" not in fields[field]:
            # An element bound written as another field ("0 <= a_i <= l") is
            # cited by that field's name; its absolute value is the parent's.
            f=fields[field];parent=fields.get(f[attr+"_from"],{})
            named=re.search(r"(?<![A-Za-z0-9_])"+re.escape(f[attr+"_from"])+r"(?![A-Za-z0-9_])",quote,re.I) is not None
            literal=named and value==parent.get(attr)
        elif "decimal_min" in fields[field] and found and attr in ("min","max","alphabet","decimal_min","decimal_max"):
            f=fields[field];numbers=literal_numbers(quote)
            if attr=="alphabet":literal=value=="0123456789" and "integer" in quote
            elif attr in ("decimal_min","decimal_max"):literal=value in numbers
            else:
                bound=f["decimal_min" if attr=="min" else "decimal_max"]
                literal=bound in numbers and value==len(bound)
        elif attr=="ones" and found:
            # The count of ones of a 0/1 grid: "a single number one", "exactly 3 ones".
            literal=type(value) is int and str(value) in ones_counts(quote)
        elif attr=="separator" and found:
            literal=quote=='characters "'+value+'"' or quote=='separator "'+value+'"'
        elif attr=="allowed" and found:
            literal=allowed_stated(value,quote)
        elif attr=="char_counts" and found:
            literal=counts_stated(value,quote)
        elif attr=="subsequence_of" and found:
            # R7: only the word itself proves the relation; "a beautiful sequence exists" needs review.
            literal=re.search(r"\bsubsequence\b",quote,re.I) is not None and re.search(r"(?<![A-Za-z0-9_])"+re.escape(str(value))+r"(?![A-Za-z0-9_])",notation(quote)) is not None
        elif fields[field].get("ones") is not None and found and attr in ("min","max","rows","cols"):
            # A 0/1 grid described by counts: "five lines, each line contains five integers";
            # "consists of 24 zeroes and a single number one" bounds its values to 0..1.
            if attr in ("rows","cols"):
                literal=str(value) in literal_numbers(quote)|counted_numbers(quote)
            else:
                literal=(value==(0 if attr=="min" else 1) and _ZEROES.search(quote) is not None and bool(ones_counts(quote))) or str(value) in literal_numbers(quote)
        elif attr=="alphabet" and fields[field].get("separator") and found and type(value) is str:
            # A separated word: its alphabet is the listed tokens plus the separator.
            listed=listed_characters(quote)
            literal=bool(listed) and listed|{fields[field]["separator"]}==set(value)
        elif attr=="length_from" and fields[field]["kind"]=="word" and found:
            # R6: "the strings are of the same length" (any wording of equal lengths), not one sentence.
            literal=str(value) in quote or (len(fields)==2 and fields.get(value,{}).get("kind")=="word"
                and re.search(r"\b(?:strings|words|lines)\s+(?:are|have)\s+(?:of\s+)?(?:the\s+)?(?:same|equal)\s+lengths?\b",quote,re.I) is not None)
        elif (attr=="alphabet" and found and type(value) is str and 1<len(value)<=10 and
              re.search(r"\b(?:consist|contain|only|letters?|characters?|symbols?|either)\b",quote,re.I) and
              set(re.findall(r"[\"'\u00ab\u201c]([!-~])[\"'\u00bb\u201d]",quote))==set(value) and len(set(value))==len(value)):
            # "consisting of letters 'a' and 'b' only": the quoted characters are the alphabet.
            literal=True
        elif (attr=="alphabet" and found and type(value) is str and 1<len(value)<=10 and len(set(value))==len(value)
              and (listed:=re.search(r"\b(?:only\s+)?(?:characters?|symbols?)\s+([!-~](?:\s*,\s*[!-~])*\s*,?\s+(?:and|or)\s+[!-~])(?![A-Za-z0-9])",notation(quote),re.I))
              and set(re.findall(r"(?<![!-~])[!-~](?![!-~])",re.sub(r"\b(?:and|or)\b"," ",listed.group(1))))-{","}==set(value)):
            # DE-19: "consisting of only characters 0 and 1": unquoted single characters listed by name.
            literal=True
        elif attr=="choices":
            parsed=explicit_token_choices(quote)
            literal=found and parsed is not None and sorted(value)==parsed
        elif (attr=="min" and fields[field]["kind"] in ("int","ints") and found and type(value) is int and value<0
              and str(-value) in literal_numbers(quote) and re.search(r"\|[^|]{1,40}\|\s*\u2264",notation(quote))):
            # "|a_i| <= 10^9": an absolute-value bound is also the lower bound -10^9.
            literal=True
        elif (attr=="min" and fields[field]["kind"] in ("int","ints") and found and "min_from" not in fields[field] and
              ((value==1 and re.search(r"(?<!non-)\b(?:natural|positive)\b",quote,re.I)) or (value==0 and re.search(r"\bnon-?negative\b",quote,re.I)))):
            # "n natural numbers", "a positive integer n": the word is the lower bound.
            literal=True
        else:
            literal=found and ((str(value) in literal_numbers(quote) or (attr in ("length","rows","cols") and str(value) in counted_numbers(quote))
                                or (attr in ("min","max") and value in chain_numbers(quote)))
                               if type(value) is int else str(value) in quote or (attr=="alphabet" and alphabet_supported(value,quote)))
            if not literal:literal=found and relation_implied(manifest,fields[field],attr,value,quote)
        status="literal_present_requires_semantic_review" if literal else "unmatched_requires_review"
        checks.append({**item,"declared_value":value,"status":status})
        if literal:covered.add((field,attr))
    missing=[f["name"]+"."+a for f in list(manifest["fields"])+columns for a in ATTRS if a in f and (f["name"],a) not in covered
             and not ("choices" in f and a in ("min","max")) and not (f["kind"]=="word" and "length_from" in f and a in ("min","max")) and not (f["kind"] in ("edges","records") and (a in ("min","max") or f[a] is False)) and not (f["kind"]=="matrix" and "alphabet" in f and a in ("min","max"))]
    pending=list(dict.fromkeys(list(unresolved)+["Review uncited or unmatched attribute: "+x for x in missing]))
    pending=element_bound_hints(manifest,evidence,covered)+pending
    if manifest.get("schema_version")==2:
        if "repeat" in manifest:pending.append("Manual semantic review: repeated cases and count bounds.")
        if manifest.get("relations"):pending.append("Manual semantic review: scalar relations and their direction.")
        if manifest.get("constraints"):pending.append("Manual semantic review: declarative input guarantees and their source sentences.")
        if any(f["kind"]=="edges" for f in manifest["fields"]):pending.append("Manual semantic review: graph edges, numbering and graph guarantees.")
        if columns:pending.append("Manual semantic review: record rows, their count and column order.")
        if any("length_offset" in f or "count_offset" in f for f in manifest["fields"]):pending.append("Manual semantic review: list and row counts with an offset.")
        if any("allowed" in f or "char_counts" in f or "subsequence_of" in f for f in manifest["fields"]):pending.append("Manual semantic review: element value sets and exact character counts.")
        if any("declared_max" in f for f in manifest["fields"]) or "declared_max" in (manifest.get("repeat") or {}):
            pending.append("Manual semantic review: tests are generated below the declared size bounds (worker capacity).")
        if any(f["kind"]=="ints" and ("min_from" in f or "max_from" in f) and "max_from_factor" not in f for f in list(manifest["fields"])+columns):
            pending.append("Manual semantic review: element bounds that refer to earlier fields.")
        if any(f.get("sorted") or f.get("descending") or f.get("unique") for f in manifest["fields"]):pending.append("Manual semantic review: list ordering and uniqueness.")
        if any(f["kind"]=="word" and "length_from" in f for f in manifest["fields"]):pending.append("Manual semantic review: dependent word lengths.")
        if any("exclude_repeated_token" in f or "max_from_factor" in f for f in manifest["fields"]):pending.append("Manual semantic review: excluded repeated-token words and scaled element bounds.")
        if any("decimal_min" in f for f in manifest["fields"]):pending.append("Manual semantic review: exact positive decimal integer representation.")
        if any("flow_role" in f for f in manifest["fields"]):pending.append("Manual semantic review: balanced repeated flow and terminal state.")
        if any("positive_steps_from" in f for f in manifest["fields"]):pending.append("Manual semantic review: positive decimal transition steps.")
        if any("required_groups" in f for f in manifest["fields"]):pending.append("Manual semantic review: required word character groups.")
        if any("separator" in f or "ones" in f for f in manifest["fields"]):pending.append("Manual semantic review: separated word syntax and binary matrix cardinality.")
        if any(f["kind"]=="matrix" and "alphabet" in f for f in manifest["fields"]):pending.append("Manual semantic review: compact character matrix dimensions and alphabet.")
    if any("choices" in f for f in manifest["fields"]):pending.append("Manual semantic review: exhaustive text choices.")
    provenance={"statement_sha256":hashlib.sha256(statement.encode()).hexdigest(),"evidence":list(evidence),"unresolved":pending[:48]}
    return {"provenance":provenance,"checks":checks,"uncited_attributes":missing,
            "scope":"Exact quotation/literal checks only. Numeric direction, units and full mathematical fidelity require owner review."}

def validate_provenance(p, *, allow_pending_review=False):
    provenance=p.get("provenance")
    if provenance is None:return
    if type(provenance) is not dict or not {"statement_sha256","evidence","unresolved"}<=set(provenance)<={"statement_sha256","evidence","unresolved","semantic_review"}:
        raise ValueError("Invalid package provenance")
    expected=hashlib.sha256(p["manifest"]["statement"].encode()).hexdigest()
    if provenance["statement_sha256"]!=expected:raise ValueError("Provenance statement hash mismatch")
    pending=provenance["unresolved"]
    if type(pending) is not list or len(pending)>48 or any(type(x) is not str or len(x)>400 for x in pending):
        raise ValueError("Invalid unresolved constraints")
    checked=review_draft(p["manifest"]["statement"],p["manifest"],provenance["evidence"],[])
    reviewed=provenance.get("semantic_review",[])
    applicable=set(checked["provenance"]["unresolved"]) & set(MANUAL_REVIEWS)
    if type(reviewed) is not list or any(type(x) is not str or x not in applicable for x in reviewed):
        raise ValueError("Invalid semantic review record")
    if not allow_pending_review:
        if checked["uncited_attributes"]:raise ValueError("Resolve unmatched constraint quotations before approval: "+", ".join(checked["uncited_attributes"]))
        if pending:raise ValueError("Resolve draft constraints before approving this package")
    return checked

def field_schema(version=1):
    """Mutually exclusive shapes: an int-list has fixed OR dependent length, never both."""
    name={"type":"string","pattern":"^[a-z][a-z0-9_]{0,30}$"}
    number={"type":"integer"}
    def variant(kind,extra):
        properties={"name":name,"kind":{"const":kind},"min":number,"max":number,**extra}
        return {"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}
    variants=[variant("int",{}),variant("word",{"alphabet":{"type":"string"}}),variant("word",{"choices":{"type":"array","minItems":1,"maxItems":64,"items":{"type":"string","minLength":1,"maxLength":100}}}),
              variant("ints",{"length":{"type":"integer","minimum":0,"maximum":150000 if version == 2 else 100}}),
              variant("ints",{"length_from":{"type":"string"}})]
    for rows in ("rows","rows_from"):
        for cols in ("cols","cols_from"):
            variants.append(variant("matrix",{rows:{"type":"string"} if rows.endswith("_from") else {"type":"integer","minimum":1,"maximum":32},
                                               cols:{"type":"string"} if cols.endswith("_from") else {"type":"integer","minimum":1,"maximum":32}}))
            if version==2:
                variants.append(variant("matrix",{"alphabet":{"type":"string"},rows:{"type":"string"} if rows.endswith("_from") else {"type":"integer","minimum":1,"maximum":1000},
                                               cols:{"type":"string"} if cols.endswith("_from") else {"type":"integer","minimum":1,"maximum":1000}}))
    if version==2:
        variants.append(variant("int",{"positive_steps_from":{"type":"string"}}))
        variants.append(variant("int",{"flow_role":{"enum":["out","in"]}}))
        variants.append(variant("word",{"alphabet":{"const":"0123456789"},"decimal_min":{"type":"string","pattern":"^[1-9][0-9]{0,39}$"},"decimal_max":{"type":"string","pattern":"^[1-9][0-9]{0,39}$"}}))
        variants.append(variant("word",{"alphabet":{"type":"string"},"length_from":{"type":"string"}}))
        variants.append(variant("word",{"alphabet":{"type":"string"},"exclude_repeated_token":{"type":"string","minLength":1,"maxLength":16}}))
        variants.append(variant("word",{"alphabet":{"type":"string"},"required_groups":{"type":"array","minItems":1,"maxItems":8,"items":{"type":"string","minLength":1}}}))
        variants.append(variant("word",{"alphabet":{"type":"string"},"separator":{"type":"string","minLength":1,"maxLength":1}}))
        variants.append(variant("matrix",{"rows":{"type":"integer","minimum":1,"maximum":32},"cols":{"type":"integer","minimum":1,"maximum":32},"ones":{"type":"integer","minimum":0,"maximum":1024}}))
        for variant in variants:
            if variant["properties"]["kind"].get("const")=="ints":
                variant["properties"].update(sorted={"type":"boolean"}, descending={"type":"boolean"}, unique={"type":"boolean"},
                                             min_from={"type":"string"}, max_from={"type":"string"}, max_from_factor={"type":"integer","minimum":1,"maximum":16})
                # R6: "n-1 integers" is length_from n with length_offset -1.
                if "length_from" in variant["properties"]:variant["properties"]["length_offset"]={"type":"integer","minimum":-3,"maximum":3}
                # R7: an element value set (accepted when a draft declares it; see v4_value_sets).
                variant["properties"]["allowed"]={"type":"object"}
        # R7: exact character counts and subsequences of a word with an alphabet (accepted, not offered).
        variants.append({"type":"object","properties":{"name":name,"kind":{"const":"word"},"min":number,"max":number,"alphabet":{"type":"string"},
                                                       "length_from":{"type":"string"},"char_counts":{"type":"object"},"subsequence_of":{"type":"string"}},
                         "required":["name","kind","min","max","alphabet"],"additionalProperties":False,
                         "anyOf":[{"required":["char_counts"]},{"required":["subsequence_of"]}]})
        variants.append(records_schema())
    return {"oneOf":variants}

def records_schema():
    """R6: a block of count_from rows, each the same integer columns (min/max are derived).
    R7: optional column/block order and distinctness flags and row relations (v4_records)."""
    name={"type":"string","pattern":"^[a-z][a-z0-9_]{0,30}$"};number={"type":"integer"}
    flag={"type":"boolean"}
    column={"type":"object","properties":{"name":name,"kind":{"const":"int"},"min":number,"max":number,"min_from":{"type":"string"},"max_from":{"type":"string"},
                                          "sorted":flag,"descending":flag,"unique":flag},
            "required":["name","kind","min","max"],"additionalProperties":False}
    relation={"type":"object","properties":{"left":{"type":"string"},"right":{"type":"string"},"op":{"enum":["le","lt","ge","gt","eq","ne"]},"offset":{"type":"integer"}},
              "required":["left","right","op"],"additionalProperties":False}
    return {"type":"object","properties":{"name":name,"kind":{"const":"records"},"min":number,"max":number,"count_from":{"type":"string"},
            "count_offset":{"type":"integer","minimum":-3,"maximum":3},"columns":{"type":"array","minItems":1,"maxItems":16,"items":column},
            "sorted":flag,"descending":flag,"unique":flag,"relations":{"type":"array","minItems":1,"maxItems":16,"items":relation}},
            "required":["name","kind","count_from","columns"],"additionalProperties":False}
