"""Bounded structured-word and fixed binary-matrix constraints."""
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

def word_valid(field,value):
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
