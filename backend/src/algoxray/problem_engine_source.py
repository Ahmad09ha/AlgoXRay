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

def stated_integer_beyond_capacity(section):
    """True only when a stated power of ten exceeds the exact integer range (2**63-1).
    Bounds such as 10^18 or 2*10^18 are exact and supported (AX-R2-005)."""
    from .v4_domain_codec import MAX_INTEGER
    for coef,exp in re.findall(r"(?:(\d+)\s*(?:\u00b7|\u22c5|\*|x|\u00d7|\\cdot|\\times)\s*)?10\s*\^\s*[({]?\s*(\d+)\s*[)}]?",section):
        if int(coef or 1)*10**int(exp)>MAX_INTEGER:
            return True
    return False

def explicit_unsupported(statement):
    """Known unrepresentable source constructs; never erase a detected constraint."""
    s=input_section(statement)
    # Some problem statements place domain restrictions outside Input.
    # A guaranteed positive result after repeated conditional subtraction
    # constrains the legal (number, iteration-count) pairs.
    if re.search(r"guaranteed that the result will be (?:a )?positive integer",statement,re.I) and re.search(r"\bsubtract\w*[^.\n]{0,120}\btimes\b",statement,re.I) and not positive_steps_candidate(statement,{}):
        return "Positive-result guarantee after repeated operations requires a cross-field state-dependent predicate"
    if stated_integer_beyond_capacity(s) and re.search(r"\binteger\b",s,re.I) and not exact_decimal_candidate(statement,{}):
        return "Integer domain exceeds the exact numeric capacity of the current parser and UI"
    if re.search(r"\bThe next line contains string\b",s,re.I) and re.search(r"\bi-th character\b",s,re.I) and not dependent_words_candidate(statement,{}):
        return "String length depends on a preceding scalar; dependent word length is not supported"
    if re.search(r"\bnumber of people who exit at a given stop\b",s,re.I) and not balanced_flow_candidate(statement,{}):
        return "Cumulative state and final-state constraints require a cross-row grammar"
    if re.search(r"\bstrings are of the same length\b",s,re.I) and not dependent_words_candidate(statement,{}):
        return "Equal length of separate string fields requires a dependent word-length grammar"
    if re.search(r"\bmatrix consists of \d+ zeroes and a single number one\b",s,re.I) and not structured_domain_candidate(statement,{}):
        return "Exact matrix value cardinality requires a global matrix constraint"
    if re.search(r"\bstring \w+ is a correct sum of numbers\b",s,re.I) and not structured_domain_candidate(statement,{}):
        return "Expression syntax requires a structured token grammar, not a character alphabet"
    return None


def common_counted_candidate(statement,base):
    """Strict whole-section recognizers for common scalar, word and counted-array layouts."""
    section=input_section(statement)
    one=re.fullmatch(r"The single line contains integer ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*the year number\.",section)
    if one:
        name,quote=one.groups();parsed=chain_fields(quote,[name])
        if not parsed:return None
        fields,_=parsed
        return {**base,"fields":fields,"lines":[[fields[0]["name"]]]},[{"field":fields[0]["name"],"attribute":a,"quote":quote} for a in ("min","max")]
    word=re.fullmatch(r"The first line represents input string of [A-Za-z]+'s program\. This string only consists of (uppercase and lowercase Latin letters) and its length is from (\d+) to (\d+), inclusive\.",section)
    if word:
        alphabet,lo,hi=word.groups()
        f={"name":"s","kind":"word","alphabet":string.ascii_letters,"min":int(lo),"max":int(hi)}
        quotes=[("min",lo),("max",hi),("alphabet",alphabet)]
        guarantee="It is guaranteed that this string is not empty."
        if guarantee in statement:
            if 'Vowels are letters "A", "O", "Y", "E", "U", "I", and the rest are consonants.' not in statement:return None
            if "deletes all the vowels," not in statement:return None
            f["required_groups"]=["".join(c for c in string.ascii_letters if c not in "aoyeuiAOYEUI")]
            quotes.append(("required_groups",guarantee))
        return {**base,"fields":[f],"lines":[["s"]]},[{"field":"s","attribute":a,"quote":q} for a,q in quotes]
    football=re.fullmatch(r'The first input line contains a (non-empty string) consisting of (characters "0" and "1"), which represents players\. The length of the string does not exceed (\d+) characters\. (There\'s at least one player from each team present on the field\.)',section)
    if football:
        lo,abc,hi,group=football.groups()
        f={"name":"s","kind":"word","alphabet":"01","min":1,"max":int(hi),"required_groups":["0","1"]}
        return {**base,"fields":[f],"lines":[["s"]]},[{"field":"s","attribute":a,"quote":q} for a,q in (("min",lo),("max",hi),("alphabet",abc),("required_groups",group))]
    capital=re.fullmatch(r"A single line contains a (non-empty word)\. This word consists of (lowercase and uppercase English letters)\. The length of the word will not exceed ("+_NUM+r")\.",section)
    if capital:
        qlo,abc,qhi=capital.groups();hi=numeric(qhi)
        if not 1<=hi<=1000:return None
        f={"name":"s","kind":"word","alphabet":string.ascii_letters,"min":1,"max":hi}
        return {**base,"fields":[f],"lines":[["s"]]},[{"field":"s","attribute":x,"quote":q} for x,q in (("min",qlo),("max",qhi),("alphabet",abc))]
    counted=re.fullmatch(r"The first line contains integer ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of [A-Za-z]+\.\s+The second line contains a sequence of (\1) integers (?P<coin>[A-Za-z])1, (?P=coin)2, \.\.\., (?P=coin)\1 \(([^()]+)\)\s*[\u2014\u2013-]\s*the [A-Za-z]+' values\. All numbers are separated with spaces\.",section)
    if counted:
        n,nquote,_,a,quote=counted.groups();parsed=chain_fields(nquote,[n]);values=chain_fields(quote,[a+"i"])
        if not parsed or not values:return None
        fields,_=parsed;v=values[0][0]
        f={"name":a.lower(),"kind":"ints","min":v["min"],"max":v["max"],"length_from":n.lower()}
        return {**base,"fields":[*fields,f],"lines":[[n.lower()],[a.lower()]]},[
            *[{"field":n.lower(),"attribute":x,"quote":nquote} for x in ("min","max")],
            *[{"field":a.lower(),"attribute":x,"quote":quote} for x in ("min","max")],
            {"field":a.lower(),"attribute":"length_from","quote":"a sequence of "+n+" integers"}]
    dependent=re.fullmatch(r"The first line contains a single integer ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*(the number of characters in the string)\.\nThe second line contains the string\. The string consists only of (uppercase and lowercase Latin letters)\.",section)
    if dependent:
        n,quote,_,alphabet=dependent.groups();parsed=chain_fields(quote,[n])
        if not parsed:return None
        fields,_=parsed;c=fields[0]
        f={"name":"s","kind":"word","min":c["min"],"max":c["max"],"alphabet":string.ascii_letters,"length_from":n.lower()}
        return {**base,"fields":[c,f],"lines":[[n.lower()],["s"]]},[
            *[{"field":name,"attribute":x,"quote":quote} for name in (n.lower(),"s") for x in ("min","max")],
            {"field":"s","attribute":"alphabet","quote":alphabet},{"field":"s","attribute":"length_from","quote":dependent[0].split("\n")[0]}]
    repeated=re.fullmatch(r"The first line contains a single integer ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of [A-Za-z]+\.\nThe i-th of the next \1 lines contains two integers ([A-Za-z])i and ([A-Za-z])i \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of people who already live in the i-th room and the room's capacity\.",section)
    if repeated:
        n,nquote,a,b,quote=repeated.groups();parsed=chain_fields(nquote,[n]);body=chain_fields(quote,[a+"i",b+"i"])
        if not parsed or not body:return None
        c=parsed[0][0];fields,relations=body
        names={a.lower()+"i":a.lower(),b.lower()+"i":b.lower()}
        for f in fields:f["name"]=names[f["name"]]
        for r in relations:r.update(left=names[r["left"]],right=names[r["right"]])
        return {**base,"fields":fields,"lines":[[a.lower(),b.lower()]],"repeat":{"min":c["min"],"max":c["max"]},"relations":relations},[
            {"field":f["name"],"attribute":x,"quote":quote} for f in fields for x in ("min","max")]
    return None


def correlated_lists_candidate(statement,base):
    section=input_section(statement)
    gift=re.fullmatch(r"The first line contains one integer ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*the quantity of friends [A-Za-z]+ invited to the party\. The second line contains \1 space-separated integers: the i-th number is ([A-Za-z])i\s*[\u2014\u2013-]\s*the number of a friend who gave a gift to friend number i\. It is guaranteed that each friend received exactly one gift\. It is possible that some friends do not share [A-Za-z]+'s ideas of giving gifts to somebody else\. Those friends gave the gifts to themselves\.",section)
    if gift:
        n,quote,a=gift.groups()
        # The entire statement supplies the indexing and one-to-one guarantee.
        if ("He numbered all his friends with integers from 1 to "+n+".") not in statement or ("a friend number i gave a gift to a friend number "+a+"i.") not in statement:return None
        parsed=chain_fields(quote,[n])
        if not parsed:return None
        fields,_=parsed;count=fields[0]
        if count["min"]!=1:return None
        f={"name":a.lower(),"kind":"ints","min":1,"max":count["max"],"length_from":n.lower(),"max_from":n.lower(),"unique":True}
        return {**base,"fields":[count,f],"lines":[[n.lower()],[a.lower()]]},[
            {"field":name,"attribute":k,"quote":quote} for name in (n.lower(),a.lower()) for k in ("min","max")]+[
            {"field":a.lower(),"attribute":"length_from","quote":n+" space-separated integers"}]
    # A count in a header, two separately counted unique subsets. The second
    # format is explicitly declared identical and named in the body.
    levels=re.fullmatch(r"The first line contains a single integer ("+_ID+r") \(([^()]+)\)\.\s+The next line contains an integer ("+_ID+r") \(([^()]+)\) at first, then follows \3 distinct integers (?P<level>[A-Za-z])1,\s*(?P=level)2,\s*\.\.\.,\s*(?P=level)\3 \(([^()]+)\)\. These integers denote the indices of levels Little X can pass\. The next line contains the levels Little Y can pass in the same format\. It's assumed that levels are numbered from 1 to \1\.",section)
    if levels:
        n,nquote,p,pquote,a,aquote=levels.groups()
        second=re.search(r"Little Y can pass only ("+_ID+r") levels of the game\.",statement)
        if not second:return None
        q=second[1]
        if len({n,p,q,a})!=4:return None
        parsed=chain_fields(nquote,[n])
        if not parsed:return None
        c=parsed[0][0];pp=[x.strip() for x in re.split(_LE,pquote)];aa=[x.strip() for x in re.split(_LE,aquote)]
        if c["min"]!=1 or pp!=["0",p,n] or aa!=["1",a+"i",n]:return None
        if len({n.lower(),p.lower(),q.lower(),a.lower(),"b"})!=5:return None
        n,p,q,a=n.lower(),p.lower(),q.lower(),a.lower();hi=c["max"]
        fields=[c,{"name":p,"kind":"int","min":0,"max":hi},{"name":a,"kind":"ints","min":1,"max":hi,"length_from":p,"max_from":n,"unique":True},
                {"name":q,"kind":"int","min":0,"max":hi},{"name":"b","kind":"ints","min":1,"max":hi,"length_from":q,"max_from":n,"unique":True}]
        evidence=[{"field":n,"attribute":k,"quote":nquote} for k in ("min","max")]
        for name in (p,q):evidence.extend([{"field":name,"attribute":"min","quote":pquote},{"field":name,"attribute":"max","quote":nquote}])
        for name,length,quote in ((a,p,p+" distinct integers"),("b",q,second[0])):
            evidence.extend([{"field":name,"attribute":"min","quote":aquote},{"field":name,"attribute":"max","quote":nquote},{"field":name,"attribute":"length_from","quote":quote}])
        return {**base,"fields":fields,"lines":[[n],[p,a],[q,"b"]],"relations":[{"left":n,"right":p,"op":"ge"},{"left":n,"right":q,"op":"ge"}]},evidence
    soldiers=re.fullmatch(r"The first input line contains the only integer ("+_ID+r") \(([^()]+)\) which represents the number of soldiers in the line\. The second line contains integers (?P<height>[A-Za-z])1,\s*(?P=height)2,\s*\.\.\.,\s*(?P=height)\1 \(([^()]+)\) the values of the soldiers' heights in the order of soldiers' heights' increasing in the order from the beginning of the line to its end\. The numbers are space-separated\. Numbers (?P=height)1,\s*(?P=height)2,\s*\.\.\.,\s*(?P=height)\1 are not necessarily different\.",section)
    if soldiers:
        if "the soldiers lined up in the arbitrary order." not in statement:return None
        n,nquote,a,quote=soldiers.groups();parsed=chain_fields(nquote,[n]);values=chain_fields(quote,[a+"i"])
        if not parsed or not values:return None
        c=parsed[0][0];v=values[0][0]
        f={"name":a.lower(),"kind":"ints","min":v["min"],"max":v["max"],"length_from":n.lower()}
        return {**base,"fields":[c,f],"lines":[[n.lower()],[a.lower()]]},[
            *[{"field":n.lower(),"attribute":x,"quote":nquote} for x in ("min","max")],
            *[{"field":a.lower(),"attribute":x,"quote":quote} for x in ("min","max")],
            {"field":a.lower(),"attribute":"length_from","quote":nquote}]
    return None


def scaled_and_token_candidate(statement,base):
    section=input_section(statement)
    dub=re.fullmatch(r'The input consists of a single (non-empty string), consisting only of (uppercase English letters), the string\'s length doesn\'t exceed (\d+) characters\. It is guaranteed that before Vasya remixed the song, no word contained substring "WUB" in it; Vasya didn\'t change the word order\. (It is also guaranteed that initially the song had at least one word\.)',section)
    if dub:
        lo,abc,hi,guard=dub.groups()
        f={"name":"s","kind":"word","min":1,"max":int(hi),"alphabet":string.ascii_uppercase,"exclude_repeated_token":"WUB"}
        return {**base,"fields":[f],"lines":[["s"]]},[{"field":"s","attribute":k,"quote":v} for k,v in (("min",lo),("max",hi),("alphabet",abc),("exclude_repeated_token",guard))]
    fence=re.fullmatch(r"The first line of the input contains two integers ("+_ID+r") and ("+_ID+r") \(([^()]+),\s*([^()]+)\)\s*[\u2014\u2013-]\s*the number of friends and the height of the fence, respectively\.\s+The second line contains \1 integers ([A-Za-z])i \(([^()]+)\), the i-th of them is equal to the height of the i-th person\.",section)
    if fence:
        n,h,nq,hq,a,aq=fence.groups()
        one=chain_fields(nq,[n]);two=chain_fields(hq,[h])
        scaled=re.fullmatch(r"1\s*(?:<=|\u2264)\s*"+re.escape(a)+r"i\s*(?:<=|\u2264)\s*(\d+)\s*"+re.escape(h),aq)
        if not one or not two or not scaled:return None
        factor=int(scaled[1])
        if not 1<=factor<=16:return None
        nf,hf=one[0][0],two[0][0]
        f={"name":a.lower(),"kind":"ints","min":1,"max":factor*hf["max"],"length_from":nf["name"],"max_from":hf["name"],"max_from_factor":factor}
        return {**base,"fields":[nf,hf,f],"lines":[[nf["name"],hf["name"]],[f["name"]]]},[
            *[{"field":x["name"],"attribute":k,"quote":q} for x,q in ((nf,nq),(hf,hq)) for k in ("min","max")],
            *[{"field":f["name"],"attribute":k,"quote":aq} for k in ("min","max","max_from_factor")],
            {"field":f["name"],"attribute":"length_from","quote":n+" integers"}]
    return None


def positive_steps_candidate(statement,base):
    section=input_section(statement)
    # Math markup is removed only for the numeric grammar; provenance remains
    # literal original text. Do not use this shortcut for other transitions.
    if ("if the last digit of the number is non-zero, she decreases the number by one;" not in statement
        or "if the last digit of the number is zero, she divides the number by 10 (i.e. removes the last digit)." not in statement
        or "It is guaranteed that the result will be positive integer number." not in statement):return None
    match=re.fullmatch(r"The first line of the input contains two integer numbers \$\$\$("+_ID+r")\$\$\$ and \$\$\$("+_ID+r")\$\$\$ \(\$\$\$([^$]+)\$\$\$, \$\$\$([^$]+)\$\$\$\)\s*[\u2014\u2013-]\s*the number from which Tanya will subtract and the number of subtractions correspondingly\.",section)
    if not match:return None
    n,k,nquote,kquote=match.groups()
    if n==k or "You are given an integer number $$$"+n+"$$$." not in statement or "Tanya will subtract one from it $$$"+k+"$$$ times." not in statement:return None
    left=chain_fields(nquote,[n]);right=chain_fields(kquote,[k])
    if not left or not right:return None
    a,b=left[0][0],right[0][0]
    b["positive_steps_from"]=a["name"]
    return {**base,"fields":[a,b],"lines":[[a["name"],b["name"]]]},[
        *[{"field":a["name"],"attribute":x,"quote":nquote} for x in ("min","max")],
        *[{"field":b["name"],"attribute":x,"quote":kquote} for x in ("min","max")],
        {"field":b["name"],"attribute":"positive_steps_from","quote":"It is guaranteed that the result will be positive integer number."}]


def balanced_flow_candidate(statement,base):
    section=input_section(statement)
    depart="The number of people who exit at a given stop does not exceed the total number of people in the tram immediately before it arrives at the stop."
    arrive="No passenger will enter the train at the last stop."
    if "The tram is empty before it arrives at the first stop." not in statement or "all exiting passengers exit before any entering passenger enters the tram." not in statement:return None
    match=re.fullmatch(r"The first line contains a single number ("+_ID+r") \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of the tram's stops\.\nThen \1 lines follow, each contains two integers ([A-Za-z])i and ([A-Za-z])i \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of passengers that exits the tram at the i-th stop, and the number of passengers that enter the tram at the i-th stop\. The stops are given from the first to the last stop in the order of tram's movement\.\n"+re.escape(depart)+r" More formally, \. This particularly means that (?:\3)1\s*=\s*0\.\nAt the last stop, all the passengers exit the tram and it becomes empty\. More formally, \.\n"+re.escape(arrive)+r" That is, \4"+r"\1\s*=\s*0\.",section)
    if not match:return None
    n,nquote,a,b,quote=match.groups()
    parsed=chain_fields(nquote,[n])
    parts=[x.strip() for x in re.split(_LE,quote)]
    if not parsed or len(parts)!=3 or [x.strip() for x in parts[1].split(",")]!=[a+"i",b+"i"]:return None
    lo,hi=numeric(parts[0]),numeric(parts[2]);count=parsed[0][0]
    if a==b or lo!=0 or count["min"]<2:return None
    fields=[{"name":name.lower(),"kind":"int","min":lo,"max":hi,"flow_role":role} for name,role in ((a,"out"),(b,"in"))]
    return {**base,"fields":fields,"lines":[[a.lower(),b.lower()]],"repeat":{"min":count["min"],"max":count["max"]}},[
        *[{"field":f["name"],"attribute":attr,"quote":quote} for f in fields for attr in ("min","max")],
        {"field":a.lower(),"attribute":"flow_role","quote":depart},{"field":b.lower(),"attribute":"flow_role","quote":arrive}]


def exact_decimal_candidate(statement,base):
    section=input_section(statement)
    pattern=r"(The only line contains an integer ("+_ID+r") \(([^()]+(?:\(\d+\)[^()]*)?)\)\.)(?:\nPlease do not use the %lld specificator to read or write 64-bit numbers in [C\u0421]\+\+\. It is preferred to use the cin, cout streams or the %I64d specificator\.)?"
    match=re.fullmatch(pattern,section)
    if not match:return None
    whole,name,quote=match.groups();parsed=chain_fields(quote,[name])
    if not parsed:return None
    scalar=parsed[0][0];lo,hi=scalar["min"],scalar["max"]
    if not 1<=lo<=hi or hi<=10**15 or hi>10**40-1:return None
    f={"name":name.lower(),"kind":"word","alphabet":"0123456789","min":len(str(lo)),"max":len(str(hi)),
       "decimal_min":str(lo),"decimal_max":str(hi)}
    return {**base,"fields":[f],"lines":[[f["name"]]]},[
        {"field":f["name"],"attribute":attr,"quote":whole if attr=="alphabet" else quote}
        for attr in ("min","max","alphabet","decimal_min","decimal_max")]


def large_counted_candidate(statement,base):
    section=input_section(statement)
    match=re.fullmatch(r"The first line contains integer ("+_ID+r") \(([^()]+(?:\(\d+\)[^()]*)?)\)(?: that shows how many numbers are in [A-Za-z]+'s sequence)?\.\nThe second line contains \1 integers (?P<item>[A-Za-z])1,\s*(?P=item)2,\s*\.\.\.,\s*(?P=item)\1 \(([^()]+(?:\(\d+\)[^()]*)?)\)\.",section)
    if not match:return None
    n,quote,a,bounds_quote=match.groups()
    count=chain_fields(quote,[n]);values=chain_fields(bounds_quote,[a+"i"])
    if not count or not values:return None
    scalar=count[0][0];item=values[0][0]
    if not 1<=scalar["min"]<=scalar["max"]<=150000:return None
    f={"name":a.lower(),"kind":"ints","min":item["min"],"max":item["max"],"length_from":n.lower()}
    return {**base,"fields":[scalar,f],"lines":[[n.lower()],[a.lower()]]},[
        *[{"field":n.lower(),"attribute":attr,"quote":quote} for attr in ("min","max")],
        *[{"field":a.lower(),"attribute":attr,"quote":bounds_quote} for attr in ("min","max")],
        {"field":a.lower(),"attribute":"length_from","quote":n+" integers"}]


def short_token_rows_candidate(statement,base):
    section=input_section(statement)
    match=re.fullmatch(r'The first line of the input contains an integer ('+_ID+r') \(([^()]+)\)\s*[\u2014\u2013-]\s*the number of magnets\. Then \1 lines follow\. The i-th line \(([^()]+)\) (contains either characters "([01]{2})", if [A-Za-z]+ put the i-th magnet in the "plus-minus" position, or characters "([01]{2})", if [A-Za-z]+ put the magnet in the "minus-plus" position\.)',section)
    if not match:return None
    n,quote,index,clause,a,b=match.groups()
    parsed=chain_fields(quote,[n])
    if not parsed or {a,b}!={"01","10"}:return None
    count=parsed[0][0]
    parts=[x.strip() for x in re.split(_LE,index)]
    if parts!=["1","i",n] or count["min"]!=1 or count["max"]>100000:return None
    f={"name":"magnet","kind":"word","min":2,"max":2,"choices":sorted((a,b))}
    return {**base,"fields":[f],"lines":[["magnet"]],"repeat":{"min":count["min"],"max":count["max"]}},[
        {"field":"magnet","attribute":attr,"quote":clause} for attr in ("min","max","choices")]
