"""Shared bounded line codec for legacy and composed input domains."""
import re

MAX_INTEGER = 2**63 - 1
_INTEGER=re.compile(r"[+-]?[0-9]{1,19}\Z")

def integers(tokens):
    if any(not _INTEGER.fullmatch(token) for token in tokens):
        raise ValueError("Expected bounded integer tokens")
    values = [int(token) for token in tokens]
    if any(not -MAX_INTEGER <= value <= MAX_INTEGER for value in values):
        raise ValueError("Integer token outside supported numeric range")
    return values

class LineReader:
    def __init__(self,stdin,byte_limit):
        if type(stdin) is not str or len(stdin.encode("utf-8"))>byte_limit:
            raise ValueError("Input too large or invalid")
        self.rows=iter(stdin.splitlines())
    def read_row(self):
        try:return next(self.rows).split()
        except StopIteration:raise ValueError("Missing input line") from None
    def finish(self):
        if any(row.strip() for row in self.rows):
            raise ValueError("Unexpected extra input lines")

def format_tokens(values):
    return " ".join(map(str,values))+"\n"
