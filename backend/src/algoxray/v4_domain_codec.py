"""Shared bounded line codec for legacy and composed input domains."""
import re

_INTEGER=re.compile(r"[+-]?[0-9]{1,16}\Z")

def integers(tokens):
    if any(not _INTEGER.fullmatch(token) for token in tokens):
        raise ValueError("Expected bounded integer tokens")
    return [int(token) for token in tokens]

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
