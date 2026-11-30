"""Independent held-out controls for Phase 2.1 (sorting and greedy)."""

from heapq import nlargest, nsmallest
from itertools import combinations
import re
from textwrap import dedent


def integer_rows(raw):
    # Imported samples may separate rows by blank lines; tokens are what Codeforces reads.
    return [list(map(int, row.split())) for row in raw.strip().splitlines() if row.strip()]


def bounded(values, count, lo, hi):
    return len(values) == count and all(lo <= value <= hi for value in values)


def repeated_arrays(raw, *, min_n, max_t, item_cap=None):
    (count,), *rows = integer_rows(raw)
    if not 1 <= count <= max_t or len(rows) != 2 * count:
        raise ValueError("Wrong number of cases")
    arrays = []
    for header, array in zip(rows[::2], rows[1::2]):
        (n,) = header
        if not min_n <= n <= 50 or not bounded(array, n, 1, n if item_cap is None else item_cap):
            raise ValueError("Array size or values outside declared bounds")
        arrays.append(array)
    return arrays


def single_array(raw):
    (n,), array = integer_rows(raw)
    if not 1 <= n <= 100 or not bounded(array, n, 1, 100):
        raise ValueError("Column sizes outside declared bounds")
    return array


def puzzle_input(raw):
    (students, puzzles), sizes = integer_rows(raw)
    if not 2 <= students <= puzzles <= 50 or not bounded(sizes, puzzles, 4, 1000):
        raise ValueError("Puzzle count or size outside declared bounds")
    return students, sizes


def swap_input(raw):
    (count,), *rows = integer_rows(raw)
    if not 1 <= count <= 200 or len(rows) != 3 * count:
        raise ValueError("Wrong number of cases")
    cases = []
    for header, a, b in zip(rows[::3], rows[1::3], rows[2::3]):
        n, k = header
        if not 1 <= n <= 30 or not 0 <= k <= n or not all(bounded(array, n, 1, 30) for array in (a, b)):
            raise ValueError("Swap count or array outside declared bounds")
        cases.append((k, a, b))
    return cases


def lines(answers):
    return "\n".join(map(str, answers))


def puzzle_oracle(raw):
    students, sizes = puzzle_input(raw)
    return str(min(hi - lo for lo in sizes for hi in sizes
                   if hi >= lo and sum(lo <= value <= hi for value in sizes) >= students))


def gravity_oracle(raw):
    sizes = single_array(raw)
    columns = [0] * len(sizes)
    for height in range(1, max(sizes) + 1):
        layer_count = sum(size >= height for size in sizes)
        for index in range(len(sizes) - layer_count, len(sizes)):
            columns[index] += 1
    return " ".join(map(str, columns))


def remove_input(raw):
    return repeated_arrays(raw, min_n=1, max_t=1000, item_cap=100)


def remove_oracle(raw):
    return lines("YES" if max(a) - min(a) + 1 == len(set(a)) else "NO"
                 for a in remove_input(raw))


def coach_input(raw):
    return repeated_arrays(raw, min_n=2, max_t=1000, item_cap=1000)


def coach_oracle(raw):
    return lines(min(abs(x - y) for x, y in combinations(array, 2)) for array in coach_input(raw))


def swap_oracle(raw):
    return lines(sum(a) + max(sum(nlargest(i, b)) - sum(nsmallest(i, a)) for i in range(k + 1))
                 for k, a, b in swap_input(raw))


def boats_input(raw):
    return repeated_arrays(raw, min_n=1, max_t=1000)


def boats_oracle(raw):
    def best(array):
        a = sorted(array)
        maximum = 0
        for target in range(2 * a[0], 2 * a[-1] + 1):
            left, right, teams = 0, len(a) - 1, 0
            while left < right:
                total = a[left] + a[right]
                if total == target:
                    teams += 1
                if total <= target:
                    left += 1
                if total >= target:
                    right -= 1
            maximum = max(maximum, teams)
        return maximum

    return lines(best(a) for a in boats_input(raw))


def case(problem, read, oracle, reference, bug, witness, invalid, *, family="sorting_greedy"):
    number, index = re.fullmatch(r"(\d+)([A-Z][0-9]?)", problem).groups()
    return {"url": f"https://codeforces.com/problemset/problem/{number}/{index}",
            "family": family, "legal": read, "oracle": oracle,
            "reference": dedent(reference).lstrip(), "bug": bug, "witness": witness, "invalid": invalid}


SORTING_CASES = {
    "337A": case("337A", puzzle_input, puzzle_oracle, """
        n, m = map(int, input().split())
        f = sorted(map(int, input().split()))
        print(min(f[i + n - 1] - f[i] for i in range(m - n + 1)))
        """, ("min(f[i", "max(f[i"), "2 3\n4 5 9\n", ["3 2\n4 5", "2 2\n3 5", "2 3\n4 5"]),
    "405A": case("405A", single_array, gravity_oracle, """
        input()
        print(*sorted(map(int, input().split())))
        """, ("input().split())))", "input().split()), reverse=True))"), "3\n3 1 2\n",
        ["0\n", "1\n101", "2\n1", "1\n-1"]),
    "1399A": case("1399A", remove_input, remove_oracle, """
        for _ in range(int(input())):
            input()
            a = sorted(map(int, input().split()))
            print("YES" if all(y - x <= 1 for x, y in zip(a, a[1:])) else "NO")
        """, ("y - x <= 1", "y - x < 1"), "1\n2\n1 2\n", ["0", "1\n2\n1", "1\n1\n101"]),
    "1353B": case("1353B", swap_input, swap_oracle, """
        for _ in range(int(input())):
            n, k = map(int, input().split())
            a = sorted(map(int, input().split()))
            b = sorted(map(int, input().split()), reverse=True)
            total = sum(a)
            for i in range(k):
                if b[i] > a[i]:
                    total += b[i] - a[i]
            print(total)
        """, ("b[i] > a[i]", "b[i] < a[i]"), "1\n1 1\n1\n4\n",
        ["1\n1 2\n1\n2", "1\n2 0\n1\n1 2", "1\n1 0\n31\n1"]),
    "1360B": case("1360B", coach_input, coach_oracle, """
        for _ in range(int(input())):
            input()
            skills = sorted(map(int, input().split()))
            print(min(b - a for a, b in zip(skills, skills[1:])))
        """, ("min(b - a", "max(b - a"), "1\n3\n1 2 5\n", ["1\n1\n1", "1\n2\n1 1001", "2\n2\n1 2"]),
    "1399C": case("1399C", boats_input, boats_oracle, """
        from collections import Counter
        for _ in range(int(input())):
            n = int(input())
            counts = Counter(map(int, input().split()))
            best = 0
            for target in range(2, 2 * n + 1):
                pairs = sum(min(counts[x], counts[target - x]) for x in counts if x < target - x)
                if target % 2 == 0:
                    pairs += counts[target // 2] // 2
                best = max(best, pairs)
            print(best)
        """, ("counts[target // 2] // 2", "0"), "1\n2\n1 1\n", ["1\n2\n1 3", "1\n0", "1\n2\n1"]),
}
