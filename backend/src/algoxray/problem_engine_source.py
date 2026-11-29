"""Conservative source-grammar candidates for common scalar/list input layouts.

The entire input section must match the supported syntax. Candidates still
require model review and owner approval; samples alone are not constraints.
"""
import re
import string

_ID=r"[A-Za-z][A-Za-z0-9_]*"
_NUM=r"[-+]?\d+(?:[ \u2009\u202f\u00a0]\d{3})*(?:\^(?:\(\d{1,2}\)|\d{1,2}))?"
_LE=r"(?:<=|\u2264|\\le)"

def numeric(s):
    if not re.fullmatch(_NUM,s):raise ValueError("Unsupported number")
    s=re.sub(r"\s","",s)
    if "^" in s:
        base,exponent=s.split("^",1)
        if base!="10" or int(exponent.strip("()"))>18:raise ValueError("Unsupported power")
        return 10**int(exponent.strip("()"))
    return int(s)
def input_section(statement):
    m=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement)
    return m.group(1).strip() if m else ""

def chain_fields(quote,names):
    """Bounds and ordering of 1-2 scalar fields, irrespective of input order."""
    parts=[x.strip() for x in re.split(_LE,quote)]
    if len(parts)!=len(names)+2 or not re.fullmatch(_NUM,parts[0]) or not re.fullmatch(_NUM,parts[-1]):
        return None
    if sorted(parts[1:-1])!=sorted(names) or len(set(names))!=len(names):return None
    lo,hi=numeric(parts[0]),numeric(parts[-1])
    if lo>hi:return None
    fields=[{"name":n.lower(),"kind":"int","min":lo,"max":hi} for n in names]
    relations=[]
    if len(names)==2:
        op="le" if parts[1]==names[0] else "ge"
        relations=[{"left":names[0].lower(),"right":names[1].lower(),"op":op}]
    return fields,relations

def scalar_list_candidate(statement,base):
    section=input_section(statement)
    if not section:return None
    lines=section.splitlines()
    header=lines[0].strip().replace("\u00a0"," ")
    # A single named scalar or two named scalars with an explicit inequality
    # chain. Accept ordinary descriptive prefixes/suffixes, not extra constraints.
    one=re.fullmatch(r"(?:The first(?: \(and the only\))?(?: input)? line(?: of the input)?|The only line) contains (?:a single |an |one )?integer(?: number)? ("+_ID+r") \(([^()]+)\)(?:\s*[\u2014\u2013-]\s*[A-Za-z ']+)?\.",header,re.I)
    two=re.fullmatch(r"(?:The (?:first|only) line(?: of the input)? contains|In a single line you are given) two integers ("+_ID+r") and ("+_ID+r")(?:\s*[\u2014\u2013-]\s*[A-Za-z ]+)? \(([^()]+)\)(?: separated by a single space|\s*[\u2014\u2013-]\s*the [A-Za-z ]+)?\.",header,re.I)
    if one:names=[one[1]];quote=one[2]
    elif two:names=[two[1],two[2]];quote=two[3]
    else:return None
    parsed=chain_fields(quote,names)
    if not parsed:return None
    fields,relations=parsed
    rows=[[f["name"] for f in fields]]
    evidence=[{"field":f["name"],"attribute":a,"quote":quote} for f in fields for a in ("min","max")]
    if len(lines)>1:
        tail=" ".join(line.strip() for line in lines[1:])
        # Explicit indexed list, length from a declared scalar, element bounds
        # independent of the rank/count relation. Restrict any explanatory tail
        # to a definition plus an optional explicit monotonicity constraint.
        array=re.fullmatch(r"The second line contains ("+_ID+r") space-separated integers (?P<letter>[A-Za-z])1,\s*(?P=letter)2,\s*\.\.\.,\s*(?P=letter)("+_ID+r") \(([^()]+)\)(.*)",tail,re.I)
        if not array:return None
        count,letter,last,bound,rest=array.groups()
        if count!=last or count not in names:return None
        parts=[x.strip() for x in re.split(_LE,bound)]
        if len(parts)!=3 or parts[1]!=letter+"i" or not re.fullmatch(_NUM,parts[0]) or not re.fullmatch(_NUM,parts[2]):return None
        lo,hi=numeric(parts[0]),numeric(parts[2])
        if lo>hi or letter.lower() in {f["name"] for f in fields}:return None
        # Restrict explanatory clause to a plain definition; extra semantic
        # statements are not swallowed. The formal ordering clause is checked.
        order=None
        if rest.startswith(","):
            definition=re.match(r", where "+re.escape(letter)+r"i is the [^.\n()]+?\.",rest)
            if not definition:return None
            if re.search(r"\b(?:must|distinct|unique|positive|nonnegative|sum|only|at least|at most|if|and|or)\b",definition[0],re.I):return None
            rest=rest[definition.end():].strip()
        else:rest=rest.strip()
        if rest=="." or not rest:pass
        else:
            ordered=re.fullmatch(r"The given sequence is (non-increasing|non-decreasing)(?: \(that is, for all i from 1 to "+re.escape(count)+r"\s*-\s*1 the following condition is fulfilled: "+re.escape(letter)+r"i\s*(\u2265|\u2264|>=|<=)\s*"+re.escape(letter)+r"i\s*\+\s*1\))?\.",rest,re.I)
            if not ordered:return None
            order=ordered[1].lower()
            if ordered[2] and ((order=="non-increasing")!=(ordered[2] in ("\u2265",">="))):return None
        field={"name":letter.lower(),"kind":"ints","min":lo,"max":hi,"length_from":count.lower()}
        if order:field["descending" if order=="non-increasing" else "sorted"]=True
        fields.append(field);rows.append([field["name"]])
        evidence.extend({"field":field["name"],"attribute":a,"quote":bound if a in ("min","max") else array[0].split(" space-separated",1)[0]} for a in ("min","max","length_from"))
        # Quote must occur verbatim, not the whitespace-normalized tail.
        if any(e["quote"] not in statement for e in evidence):return None
    m={**base,"fields":fields,"lines":rows}
    if relations:m["relations"]=relations
    return m,evidence

def scalar_group_candidate(statement,base):
    section=input_section(statement)
    # No extra lines or unexplained predicates. The header and all constraint
    # groups have to match; the prose suffix is a variable definition only.
    if "\n" in section:return None
    cleaned=section.replace("$$$","")
    header=re.fullmatch(r"The (?:first line(?: of the input)? contains|input contains) (?:three positive integer numbers in the first line:|three positive integers?|two integer numbers) (.*?) \((.*?)\)(?:,\s*the [A-Za-z ',]+|[\s\u00a0]*[\u2014\u2013-]\s*the [A-Za-z ',]+)?\.",cleaned)
    if not header:return None
    names=[x.strip() for x in re.split(r",|\s+and\s+",header[1])]
    if len(names) not in (2,3) or any(not re.fullmatch(_ID,x) for x in names):return None
    # Separate inequality groups only after a numeric upper bound.
    groups=re.split(r"(?<=\d),\s*(?=[-+]?\d+\s*(?:<=|\u2264|\\le))|(?<=\)),\s*(?=[-+]?\d+\s*(?:<=|\u2264|\\le))",header[2])
    by_name={};quotes={}
    for group in groups:
        pieces=[v.strip() for v in re.split(_LE,group)]
        if len(pieces)!=3:return None
        try:lo,hi=numeric(pieces[0]),numeric(pieces[2])
        except ValueError:return None
        if lo>hi:return None
        for name in (x.strip() for x in pieces[1].split(",")):
            if name not in names or name in by_name:return None
            by_name[name]={"name":name.lower(),"kind":"int","min":lo,"max":hi}
            # Original source quote, including TeX delimiters if necessary.
            quote=group if group in statement else "$$$"+group+"$$$"
            if quote not in statement:return None
            quotes[name]=quote
    if set(by_name)!=set(names):return None
    if len(set(x.lower() for x in names))!=len(names):return None
    fields=[by_name[x] for x in names]
    return {**base,"fields":fields,"lines":[[x["name"] for x in fields]]},[
        {"field":name.lower(),"attribute":a,"quote":quotes[name]} for name in names for a in ("min","max")]

def independent_words_candidate(statement,base):
    section=input_section(statement)
    single=re.fullmatch(r"The first line contains a word ("+_ID+r")\s*[\u2014\u2013-]\s*it consists of (uppercase and lowercase|lowercase) Latin letters and possesses the length from (\d+) to (\d+)\.",section)
    double=re.fullmatch(r"The first line contains word ("+_ID+r"), the second line contains word ("+_ID+r")\. The words consist of lowercase Latin letters\. The input data do not contain unnecessary spaces\. The words are not empty and their lengths do not exceed (\d+) symbols\.",section)
    if single:
        names=[single[1]];lo,hi=int(single[3]),int(single[4]);alphabet=string.ascii_letters if single[2]=="uppercase and lowercase" else string.ascii_lowercase
        qlo,qhi,qabc=single[3],single[4],single[2]+" Latin letters"
    elif double:
        names=[double[1],double[2]];lo,hi=1,int(double[3]);alphabet=string.ascii_lowercase
        qlo,qhi,qabc="The words are not empty",double[3],"lowercase Latin letters"
    else:return None
    if len(set(names))!=len(names) or lo>hi:return None
    fields=[{"name":n.lower(),"kind":"word","min":lo,"max":hi,"alphabet":alphabet} for n in names]
    return {**base,"fields":fields,"lines":[[f["name"]] for f in fields]},[
        {"field":f["name"],"attribute":a,"quote":q} for f in fields for a,q in (("min",qlo),("max",qhi),("alphabet",qabc))]

def bounded_word_candidate(statement,base):
    section=input_section(statement)
    m=re.fullmatch(r"The first line contains a non-empty string, that contains only lowercase (English|Latin) letters\s*[\u2014\u2013-]\s*the [A-Za-z ]+\. This string contains at most (\d+) letters\.",section)
    if not m:return None
    # Non-empty and at most give the actual lengths. Use exact quoted digits
    # only where present; the provenance checker recognizes non-empty.
    f={"name":"s","kind":"word","min":1,"max":int(m[2]),"alphabet":string.ascii_lowercase}
    return {**base,"fields":[f],"lines":[["s"]]},[
        {"field":"s","attribute":"min","quote":"non-empty string"},
        {"field":"s","attribute":"max","quote":m[2]},
        {"field":"s","attribute":"alphabet","quote":"lowercase "+m[1]+" letters"}]

def dependent_words_candidate(statement,base):
    section=input_section(statement)
    pair=re.fullmatch(r"Each of the first two lines contains a bought string\. The strings' lengths range from (\d+) to (\d+) inclusive\. It is guaranteed that (the strings are of the same length) and also consist of (uppercase and lowercase Latin letters)\.",section)
    if pair:
        lo,hi=int(pair[1]),int(pair[2])
        if not 1<=lo<=hi<=100:return None
        fields=[{"name":name,"kind":"word","min":lo,"max":hi,"alphabet":string.ascii_letters} for name in ("first","second")]
        fields[1]["length_from"]="first"
        evidence=[{"field":f["name"],"attribute":a,"quote":q} for f in fields for a,q in (("min",pair[1]),("max",pair[2]),("alphabet",pair[4]))]
        evidence.append({"field":"second","attribute":"length_from","quote":pair[3]})
        return {**base,"fields":fields,"lines":[["first"],["second"]]},evidence
    indexed=re.fullmatch(r'The first line contains integer ('+_ID+r') \(([^()]+)\) \s*[\u2014\u2013-]\s*the number of ([A-Za-z]+)s on the table\.\nThe next line contains string ('+_ID+r'), which represents the colors of the \3s\. (We\'ll consider the \3s in the row numbered from 1 to \1 from left to right\.) (Then the i-th character \4 equals "([A-Za-z])", if the i-th \3 is [A-Za-z]+, "([A-Za-z])", if it\'s [A-Za-z]+ and "([A-Za-z])", if it\'s [A-Za-z]+\.)',section)
    if not indexed:return None
    n,bound,_,name,length_quote,alphabet_quote,a,b,c=indexed.groups()
    if n==name or len({a,b,c})!=3:return None
    parsed=chain_fields(bound,[n])
    if not parsed:return None
    fields,relations=parsed
    count=fields[0]
    if not 1<=count["min"]<=count["max"]<=100:return None
    f={"name":name.lower(),"kind":"word","min":count["min"],"max":count["max"],"alphabet":a+b+c,"length_from":n.lower()}
    evidence=[{"field":x["name"],"attribute":k,"quote":bound} for x in (count,f) for k in ("min","max")]
    evidence.extend([{"field":f["name"],"attribute":"alphabet","quote":alphabet_quote},{"field":f["name"],"attribute":"length_from","quote":length_quote}])
    return {**base,"fields":[count,f],"lines":[[count["name"]],[f["name"]]]},evidence

def structured_domain_candidate(statement,base):
    section=input_section(statement)
    matrix=re.fullmatch(r"(The input consists of (\w+) lines, each line contains (\w+) integers): the j-th integer in the i-th line of the input represents the element of the matrix that is located on the intersection of the i-th row and the j-th column\. It is guaranteed that (the matrix consists of (\d+) zeroes and a single number one)\.",section)
    if matrix:
        words={"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}
        rows,cols=words.get(matrix[2]),words.get(matrix[3])
        if not rows or not cols or rows*cols!=int(matrix[5])+1:return None
        f={"name":"matrix","kind":"matrix","min":0,"max":1,"rows":rows,"cols":cols,"ones":1}
        return {**base,"fields":[f],"lines":[["matrix"]]},[{"field":"matrix","attribute":a,"quote":matrix[1 if a in ("rows","cols") else 4]} for a in ("rows","cols","min","max","ones")]
    expr=re.fullmatch(r'The first line contains a (non-empty string) ('+_ID+r')\s*[\u2014\u2013-]\s*the sum [A-Za-z ]+\. String \2 contains no spaces\. It only contains digits and characters "\+"\. Besides, (string \2 is a correct sum of numbers ([0-9]), ([0-9]) and ([0-9]))\. String \2 is at most (\d+) characters long\.',section)
    if expr:
        name=expr[2].lower();terms=expr[4]+expr[5]+expr[6];hi=int(expr[7])
        if len(set(terms))!=3 or not 1<=hi<=100:return None
        f={"name":name,"kind":"word","min":1,"max":hi,"alphabet":terms+"+","separator":"+"}
        return {**base,"fields":[f],"lines":[[name]]},[{"field":name,"attribute":a,"quote":q} for a,q in (("min",expr[1]),("max",expr[7]),("alphabet",expr[3]),("separator","characters "+chr(34)+"+"+chr(34)))]
    return None

def explicit_unsupported(statement):
    """Known unrepresentable source constructs; never erase a detected constraint."""
    s=input_section(statement)
    # Some problem statements place domain restrictions outside Input.
    # A guaranteed positive result after repeated conditional subtraction
    # constrains the legal (number, iteration-count) pairs.
    if re.search(r"guaranteed that the result will be (?:a )?positive integer",statement,re.I) and re.search(r"\bsubtract\w*[^.\n]{0,120}\btimes\b",statement,re.I):
        return "Positive-result guarantee after repeated operations requires a cross-field state-dependent predicate"
    if re.search(r"10\s*\^\s*\(?18\)?",s) and re.search(r"\binteger\b",s,re.I):
        return "Integer domain exceeds the exact numeric capacity of the current parser and UI"
    if re.search(r"\bThe next line contains string\b",s,re.I) and re.search(r"\bi-th character\b",s,re.I) and not dependent_words_candidate(statement,{}):
        return "String length depends on a preceding scalar; dependent word length is not supported"
    if re.search(r"\bnumber of people who exit at a given stop\b",s,re.I):
        return "Cumulative state and final-state constraints require a cross-row grammar"
    if re.search(r"\bstrings are of the same length\b",s,re.I) and not dependent_words_candidate(statement,{}):
        return "Equal length of separate string fields requires a dependent word-length grammar"
    if re.search(r"\bmatrix consists of \d+ zeroes and a single number one\b",s,re.I) and not structured_domain_candidate(statement,{}):
        return "Exact matrix value cardinality requires a global matrix constraint"
    if re.search(r"\bstring \w+ is a correct sum of numbers\b",s,re.I) and not structured_domain_candidate(statement,{}):
        return "Expression syntax requires a structured token grammar, not a character alphabet"
    return None
