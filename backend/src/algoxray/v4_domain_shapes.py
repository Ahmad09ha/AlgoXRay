"""Bounded structured-word and fixed binary-matrix constraints."""
def positive_decimal_steps(value):
    """Largest number of decimal decrement/drop-zero steps retaining positivity.
    Each nonzero digit must be decremented to zero before removing it.
    The final decrement to zero is excluded. Runtime is bounded by digit count.
    """
    if type(value) is not int or value<1:raise ValueError("Positive decimal state required")
    digits=str(value)
    return sum(int(x) for x in digits)+len(digits)-2

def word_extents(field):
    lo,hi=field["min"],field["max"]
    if "separator" in field:
        lo+=1-lo%2;hi-=1-hi%2
    lo=max(lo,len(field.get("required_groups",[])))
    return lo,hi

def forbidden_repeat(field,value):
    token=field.get("exclude_repeated_token")
    return bool(token and len(value)%len(token)==0 and value==token*(len(value)//len(token)))

def repair_word(field,value):
    if not forbidden_repeat(field,value):return value
    return next(c for c in field["alphabet"] if c!=value[0])+value[1:]

def decimal_bounds(field):
    return int(field["decimal_min"]),int(field["decimal_max"])

def decimal_token(value):
    return type(value) is str and 1<=len(value)<=40 and value.isascii() and value.isdigit() and value[0]!="0"

def word_valid(field,value):
    if "decimal_min" in field:
        return decimal_token(value) and decimal_bounds(field)[0]<=int(value)<=decimal_bounds(field)[1]
    if forbidden_repeat(field,value):return False
    if any(not any(x in group for x in value) for group in field.get("required_groups",[])):return False
    if "separator" not in field:return True
    terms=value.split(field["separator"])
    return all(len(x)==1 and x in field["alphabet"] for x in terms)

def word_size(field,size):
    if "separator" not in field:return size
    lo,hi=word_extents(field)
    return max(lo,min(hi,size-(1-size%2)))

def matrix_binary(field,rng,side=None):
    n=field["rows"]*field["cols"];k=field["ones"]
    positions=set(range(n-k,n) if side=="minimum" else range(k) if side=="maximum" else rng.sample(range(n),k))
    return [[int(i*field["cols"]+j in positions) for j in range(field["cols"])] for i in range(field["rows"])]

def matrix_valid(field,value):
    return "ones" not in field or sum(x for row in value for x in row)==field["ones"]


def flow_fields(manifest):
    """Return names and per-row cap for a validated two-column balanced flow."""
    roles={f.get("flow_role"):f for f in manifest["fields"] if "flow_role" in f}
    if not roles:return None
    return roles["out"]["name"],roles["in"]["name"],roles["out"]["max"]

def flow_peak(manifest,rows):
    out,enter,_=flow_fields(manifest)
    balance=peak=0
    for row in rows:
        if row[out]>balance:raise ValueError("Flow departure exceeds the preceding balance")
        balance-=row[out]
        balance+=row[enter]
        peak=max(peak,balance)
    if balance!=0 or rows[-1][enter]!=0:raise ValueError("Flow must end empty with no final arrivals")
    return peak

def flow_rows(manifest,t,pick,mode=None):
    """Construct legal paths without rejection, preserving full row/count bounds."""
    out,enter,cap=flow_fields(manifest)
    if mode=="minimum":return [{out:0,enter:0} for _ in range(t)]
    if mode=="maximum":
        half=t//2
        return [{out:0,enter:cap} for _ in range(half)]+[{out:0,enter:0} for _ in range(t%2)]+[{out:cap,enter:0} for _ in range(half)]
    balance=0;rows=[]
    for i in range(t-1):
        remaining=t-i-1
        leave=pick(max(0,balance-remaining*cap),min(balance,cap))
        arrive=pick(0,min(cap,remaining*cap-balance+leave))
        rows.append({out:leave,enter:arrive})
        balance+=arrive-leave
    rows.append({out:balance,enter:0})
    return rows

def flow_reductions(manifest,rows):
    out,enter,_=flow_fields(manifest)
    yield [{out:0,enter:0} for _ in rows]
    # Match an arrival to the first later nonzero departure. Removing the
    # same amount leaves all intervening balances nonnegative.
    examined=0
    for i,row in enumerate(rows):
        if not row[enter]:continue
        for j in range(i+1,len(rows)):
            if rows[j][out]:
                amount=min(row[enter],rows[j][out])
                result=list(rows);result[i]={**row,enter:row[enter]-amount}
                result[j]={**rows[j],out:rows[j][out]-amount}
                yield result
                break
        examined+=1
        if examined>=8:break
