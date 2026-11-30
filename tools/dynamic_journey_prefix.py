"""Independent held-out controls for Phase 2.3 (prefix sums and counting)."""

from bisect import bisect_left, bisect_right
from itertools import accumulate, groupby, pairwise

from dynamic_journey_binary import batches
from dynamic_journey_sorting import bounded, case, integer_rows, lines


def counted_arrays(raw, *, max_cases, max_n, max_total, cap):
    result = []
    for header, array in batches(raw, 2, max_cases):
        (n,) = header
        if not 1 <= n <= max_n or not bounded(array, n, 1, n if cap is None else cap):
            raise ValueError("Array violates bounds")
        result.append(array)
    if sum(map(len, result)) > max_total:
        raise ValueError("Aggregate size exceeded")
    return result


def differences(raw):
    return counted_arrays(raw, max_cases=10000, max_n=200000, max_total=200000, cap=None)


def three_parts(raw):
    (n,), a = integer_rows(raw)
    if not 1 <= n <= 500000 or not bounded(a, n, -10**9, 10**9):
        raise ValueError("Array violates bounds")
    return a


def digit_cases(raw):
    t, *rows = raw.strip().splitlines()
    if not 1 <= int(t) <= 1000 or len(rows) != 2 * int(t):
        raise ValueError("Wrong number of cases")
    words = [word.strip() for word in rows[1::2]]
    for n, word in zip(rows[::2], words):
        if not 1 <= int(n) <= 100000 or len(word) != int(n) or not word.isascii() or not word.isdigit():
            raise ValueError("Wrong digit string")
    if sum(map(len, words)) > 100000:
        raise ValueError("Aggregate size exceeded")
    return words


def query_input(raw):
    s, m, *rows = raw.strip().splitlines()
    s = s.strip()
    if not 2 <= len(s) <= 100000 or set(s) - {".", "#"} or not 1 <= int(m) <= 100000 or len(rows) != int(m):
        raise ValueError("Wrong string or query count")
    queries = []
    for row in rows:
        l, r = map(int, row.split())
        if not 1 <= l < r <= len(s):
            raise ValueError("Wrong query bounds")
        queries.append((l, r))
    return s, queries


def trucks(raw):
    return counted_arrays(raw, max_cases=10000, max_n=150000, max_total=150000, cap=10**9)


def buckets(raw):
    return counted_arrays(raw, max_cases=10000, max_n=200000, max_total=200000, cap=10**9)


def pair_count(values):
    counts = (len(list(group)) for _, group in groupby(sorted(values)))
    return sum(n * (n - 1) // 2 for n in counts)


def difference_oracle(raw):
    return lines(pair_count(value - i for i, value in enumerate(a)) for a in differences(raw))


def three_part_oracle(raw):
    a = three_parts(raw)
    total = sum(a)
    if total % 3:
        return "0"
    cuts = list(accumulate(a[:-1]))
    right = [i for i, value in enumerate(cuts) if value == 2 * (total // 3)]
    return str(sum(len(right) - bisect_right(right, i) for i, value in enumerate(cuts) if value == total // 3))


def digit_oracle(raw):
    return lines(pair_count(value - i for i, value in enumerate(accumulate(map(int, word), initial=0)))
                 for word in digit_cases(raw))


def query_oracle(raw):
    s, queries = query_input(raw)
    equal = [i for i, (a, b) in enumerate(pairwise(s), 1) if a == b]
    return lines(bisect_left(equal, r) - bisect_left(equal, l) for l, r in queries)


def truck_oracle(raw):
    def difference(a):
        prefix = list(accumulate(a, initial=0))
        answer = 0
        for size in range(1, len(a) + 1):
            if len(a) % size == 0:
                loads = [y - x for x, y in pairwise(prefix[::size])]
                answer = max(answer, max(loads) - min(loads))
        return answer
    return lines(difference(a) for a in trucks(raw))


def bucket_oracle(raw):
    def square(x):
        root = bisect_left(range(15000000), x, key=lambda val: val * val)
        return "YES" if root * root == x else "NO"
    return lines(square(sum(a)) for a in buckets(raw))


PREFIX_CASES = {
    "1520D": case("1520D", differences, difference_oracle, """
        from collections import Counter
        for _ in range(int(input())):
            input()
            counts = Counter()
            answer = 0
            for i, value in enumerate(map(int,input().split())):
                key = value - i
                answer += counts[key]
                counts[key] += 1
            print(answer)
        """, ("key = value - i", "key = value + i"), "1\n2\n1 2\n",
        ["1\n2\n1 3", "1\n2\n1", "0"], family="prefix_counting"),
    "466C": case("466C", three_parts, three_part_oracle, """
        input()
        a = list(map(int,input().split()))
        target, rest = divmod(sum(a),3)
        if rest:
            print(0)
        else:
            total = ways = first = 0
            for value in a[:-1]:
                total += value
                if total == 2 * target:
                    ways += first
                if total == target:
                    first += 1
            print(ways)
        """, ("ways += first", "ways += first + (total == target)"), "3\n0 0 0\n",
        ["0", "3\n0 0", "1\n1000000001"], family="prefix_counting"),
    "1398C": case("1398C", digit_cases, digit_oracle, """
        for _ in range(int(input())):
            input()
            seen = {0: 1}
            prefix = ways = 0
            for digit in input().strip():
                prefix += int(digit) - 1
                ways += seen.get(prefix, 0)
                seen[prefix] = seen.get(prefix, 0) + 1
            print(ways)
        """, ("int(digit) - 1", "int(digit)"), "1\n1\n1\n",
        ["1\n1\n12", "1\n1\nx", "2\n1\n1"], family="prefix_counting"),
    "313B": case("313B", query_input, query_oracle, """
        s = input()
        pref = [0]
        for i in range(1,len(s)):
            pref.append(pref[-1] + (s[i] == s[i-1]))
        for _ in range(int(input())):
            l, r = map(int,input().split())
            print(pref[r-1] - pref[l-1])
        """, ("pref[l-1]", "pref[l]"), "##\n1\n1 2\n",
        ["#.\n1\n1 1", "#.\n1\n1 3", "x#\n1\n1 2"], family="prefix_counting"),
    "1899B": case("1899B", trucks, truck_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = list(map(int,input().split()))
            best = 0
            for size in range(1,n+1):
                if n % size == 0:
                    loads = [sum(a[i:i+size]) for i in range(0,n,size)]
                    best = max(best, max(loads) - min(loads))
            print(best)
        """, ("best = max(best,", "best = min(best,"), "1\n2\n1 3\n",
        ["1\n0", "1\n2\n1 0", "1\n3\n1 2"], family="prefix_counting"),
    "1915C": case("1915C", buckets, bucket_oracle, """
        from math import isqrt
        for _ in range(int(input())):
            input()
            count = sum(map(int,input().split()))
            print("YES" if isqrt(count)**2 == count else "NO")
        """, ("isqrt(count)**2", "isqrt(count)"), "1\n1\n4\n",
        ["1\n1\n0", "1\n2\n1", "0"], family="prefix_counting"),
}
