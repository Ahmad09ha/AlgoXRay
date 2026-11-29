"""Verified public source labels; display metadata, never oracle authority.

Snapshot from https://codeforces.com/api/problemset.problems, 2026-11-29.
Keep published package digests unchanged; prefer explicit curator labels.
New imports can capture labels directly from the original problem page.
"""
import re
from urllib.parse import urlsplit
from unicodedata import normalize

SOURCE_TAGS = {'110A': ('implementation',), '112A': ('implementation', 'strings'), '116A': ('implementation',), '118A': ('implementation', 'strings'), '136A': ('implementation',), '144A': ('implementation',), '158A': ('*special', 'implementation'), '160A': ('greedy', 'sortings'), '1A': ('math',), '208A': ('strings',), '230A': ('greedy', 'sortings'), '231A': ('brute force', 'greedy'), '236A': ('brute force', 'implementation', 'strings'), '263A': ('implementation',), '266A': ('implementation',), '271A': ('brute force',), '281A': ('implementation', 'strings'), '282A': ('implementation',), '339A': ('greedy', 'implementation', 'sortings', 'strings'), '344A': ('implementation',), '363B': ('brute force', 'dp'), '41A': ('implementation', 'strings'), '427A': ('implementation',), '455A': ('dp',), '467A': ('implementation',), '469A': ('greedy', 'implementation'), '474B': ('binary search', 'implementation'), '492B': ('binary search', 'implementation', 'math', 'sortings'), '4A': ('brute force', 'math'), '50A': ('greedy', 'math'), '520A': ('implementation', 'strings'), '546A': ('brute force', 'implementation', 'math'), '580A': ('brute force', 'dp', 'implementation'), '59A': ('implementation', 'strings'), '617A': ('math',), '677A': ('implementation',), '706B': ('binary search', 'dp', 'implementation'), '71A': ('strings',), '791A': ('implementation',), '96A': ('implementation', 'strings'), '977A': ('implementation',)}

def problem_code(url):
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in ("codeforces.com","www.codeforces.com"):return None
    m=re.fullmatch(r"/(?:problemset/problem/(\d+)/([A-Za-z][A-Za-z0-9]*)|contest/(\d+)/problem/([A-Za-z][A-Za-z0-9]*))/?",u.path)
    return "".join(x for x in m.groups() if x).upper() if m else None

def checked_tags(values):
    if type(values) not in (list,tuple):return []
    result=[];seen=set()
    for raw in values:
        if type(raw) is not str:continue
        tag=raw.strip()
        if not 1<=len(tag)<=40 or not tag.isprintable():continue
        key=normalize("NFC",tag).casefold()
        if key not in seen:result.append(tag);seen.add(key)
        if len(result)==16:break
    return result

def source_tags(url,captured=()):
    # An unrecognized URL must not inherit labels from an unrelated source.
    code=problem_code(url)
    if not code:return []
    return checked_tags(captured) or list(SOURCE_TAGS.get(code,()))
