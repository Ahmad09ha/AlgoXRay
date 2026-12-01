"""Second held-out set (DE-18): twenty Codeforces problems rated 800-1500.

Chosen and written after DE-17 and before any DE-18 change was run on them;
bounds were copied from the imported Input sections. Same control shape as
dynamic_journey_heldout: legality checker, independent oracle, reference,
one seeded bug, a witness on which it differs, and illegal probes.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
from itertools import combinations, groupby

from dynamic_journey_sorting import bounded, case


def rows(raw):
    return [list(map(int, row.split())) for row in raw.strip().splitlines() if row.strip()]


def lines(values):
    return "\n".join(map(str, values))


def lined(raw):
    return [row.strip() for row in raw.strip().splitlines() if row.strip()]


def scalars(raw, max_cases, bounds):
    (t,), *rest = rows(raw)
    if not 1 <= t <= max_cases or len(rest) != t:
        raise ValueError("Wrong number of cases")
    for row in rest:
        if len(row) != len(bounds) or not all(lo <= v <= hi for v, (lo, hi) in zip(row, bounds)):
            raise ValueError("Case out of bounds")
    return rest


def arrays(raw, max_cases, max_n, lo, hi, min_n=1):
    (t,), *rest = rows(raw)
    if not 1 <= t <= max_cases or len(rest) != 2 * t:
        raise ValueError("Wrong number of cases")
    out = []
    for (n, *extra), a in zip(rest[::2], rest[1::2]):
        if extra or not min_n <= n <= max_n or not bounded(a, n, lo, hi):
            raise ValueError("Array out of bounds")
        out.append(a)
    return out


def ok(f):
    def check(raw):
        f(raw)
        return True
    return check


# 1370A Maximum GCD
gcd_cases = lambda raw: scalars(raw, 100, [(2, 10**6)])
def gcd_oracle(raw):
    return lines(max(d for d in (n // 2, 1) if 2 * d <= n) for n, in gcd_cases(raw))


# 1419A Digit Game
def digit_game(raw):
    t, *rest = lined(raw)
    if not 1 <= int(t) <= 100 or len(rest) != 2 * int(t):
        raise ValueError("Wrong number of matches")
    out = []
    for n, s in zip(rest[::2], rest[1::2]):
        if not 1 <= int(n) <= 1000 or len(s) != int(n) or not s.isdigit() or s[0] == "0":
            raise ValueError("Not an n-digit positive integer")
        out.append(s)
    return out
def digit_oracle(raw):
    out = []
    for s in digit_game(raw):
        raze = [int(c) for i, c in enumerate(s, 1) if i % 2]
        breach = [int(c) for i, c in enumerate(s, 1) if i % 2 == 0]
        if len(s) % 2:   # the last digit is on an odd position: Raze keeps an odd one if any
            out.append(1 if any(d % 2 for d in raze) else 2)
        else:
            out.append(2 if any(d % 2 == 0 for d in breach) else 1)
    return lines(out)


# 1421A XORwice
xor_cases = lambda raw: scalars(raw, 10**4, [(1, 10**9)] * 2)
def xor_oracle(raw):
    return lines((a | b) - (a & b) for a, b in xor_cases(raw))


# 1426A Floor Number
floor_cases = lambda raw: scalars(raw, 1000, [(1, 1000)] * 2)
def floor_oracle(raw):
    out = []
    for n, x in floor_cases(raw):
        floor, last = 1, 2
        while last < n:
            floor, last = floor + 1, last + x
        out.append(floor)
    return lines(out)


# 1462A Favorite Sequence
board_cases = lambda raw: arrays(raw, 300, 300, 1, 10**9)
def board_oracle(raw):
    out = []
    for b in board_cases(raw):
        n = len(b)
        out.append(" ".join(str(b[i // 2] if i % 2 == 0 else b[n - 1 - i // 2]) for i in range(n)))
    return lines(out)


# 1478A Nezzar and Colorful Balls
def balls(raw):
    (t,), *rest = rows(raw)
    if not 1 <= t <= 100 or len(rest) != 2 * t:
        raise ValueError("Wrong number of cases")
    out = []
    for (n,), a in zip(rest[::2], rest[1::2]):
        if not 1 <= n <= 100 or not bounded(a, n, 1, n) or any(x > y for x, y in zip(a, a[1:])):
            raise ValueError("Balls out of bounds or unsorted")
        out.append(a)
    return out
def balls_oracle(raw):
    return lines(max(len(list(g)) for _, g in groupby(a)) for a in balls(raw))


# 1520A Do Not Be Distracted!
def tasks(raw):
    t, *rest = lined(raw)
    if not 1 <= int(t) <= 1000 or len(rest) != 2 * int(t):
        raise ValueError("Wrong number of cases")
    out = []
    for n, s in zip(rest[::2], rest[1::2]):
        if not 1 <= int(n) <= 50 or len(s) != int(n) or not (s.isascii() and s.isalpha() and s.isupper()):
            raise ValueError("Wrong task string")
        out.append(s)
    return out
def tasks_oracle(raw):
    out = []
    for s in tasks(raw):
        keys = [k for k, _ in groupby(s)]
        out.append("YES" if len(keys) == len(set(keys)) else "NO")
    return lines(out)


# 1537A Arithmetic Array
mean_cases = lambda raw: arrays(raw, 1000, 50, -10**4, 10**4)
def mean_oracle(raw):
    out = []
    for a in mean_cases(raw):
        s, n = sum(a), len(a)
        # Appending k non-negative integers with total c keeps mean 1 iff s + c == n + k.
        # The fewest appended values: try 0, then 1, then exactly the excess s - n.
        out.append(min(k for k in {0, 1, max(0, s - n)} if (k == 0 and s == n) or (k > 0 and n + k - s >= 0)))
    return lines(out)


# 1551A Polycarp and Coins
coin_cases = lambda raw: scalars(raw, 10**4, [(1, 10**9)])
def coin_oracle(raw):
    out = []
    for n, in coin_cases(raw):
        c2 = min((c for c in range(max(0, n // 3 - 2), n // 3 + 3) if 2 * c <= n), key=lambda c: abs(n - 2 * c - c))
        out.append("%d %d" % (n - 2 * c2, c2))
    return lines(out)


# 1560A Dislike of Threes
three_cases = lambda raw: scalars(raw, 100, [(1, 1000)])
def three_oracle(raw):
    liked = [x for x in range(1, 4000) if x % 3 and str(x)[-1] != "3"]
    return lines(liked[k - 1] for k, in three_cases(raw))


# 1538C Number of Pairs
def pair_sums(raw):
    (t,), *rest = rows(raw)
    if not 1 <= t <= 10**4 or len(rest) != 2 * t:
        raise ValueError("Wrong number of cases")
    out = []
    for (n, l, r), a in zip(rest[::2], rest[1::2]):
        if not 1 <= n <= 2 * 10**5 or not 1 <= l <= r <= 10**9 or not bounded(a, n, 1, 10**9):
            raise ValueError("Case out of bounds")
        out.append((l, r, a))
    if sum(len(a) for _, _, a in out) > 2 * 10**5:
        raise ValueError("Total n exceeded")
    return out
def pair_oracle(raw):
    # Two pointers over the sorted array: pairs with sum <= r minus pairs with sum <= l - 1.
    def at_most(a, bound):
        i, j, count = 0, len(a) - 1, 0
        while i < j:
            if a[i] + a[j] <= bound:
                count, i = count + j - i, i + 1
            else:
                j -= 1
        return count
    return lines(at_most(sorted(a), r) - at_most(sorted(a), l - 1) for l, r, a in pair_sums(raw))


# 1324D Pair of Topics
def topics(raw):
    (n,), a, b = rows(raw)
    if not 2 <= n <= 2 * 10**5 or not bounded(a, n, 1, 10**9) or not bounded(b, n, 1, 10**9):
        raise ValueError("Topics out of bounds")
    return a, b
def topic_oracle(raw):
    a, b = topics(raw)
    c = sorted(x - y for x, y in zip(a, b))
    # Two pointers: for each right end, every left element with c[i] + c[j] > 0 pairs with it.
    i, j, count = 0, len(c) - 1, 0
    while i < j:
        if c[i] + c[j] > 0:
            count, j = count + j - i, j - 1
        else:
            i += 1
    return str(count)


# 1690D Black and White Stripe
def stripe(raw):
    t, *rest = lined(raw)
    if not 1 <= int(t) <= 10**4 or len(rest) != 2 * int(t):
        raise ValueError("Wrong number of cases")
    out = []
    for head, s in zip(rest[::2], rest[1::2]):
        n, k = map(int, head.split())
        if not 1 <= k <= n <= 2 * 10**5 or len(s) != n or set(s) - set("WB"):
            raise ValueError("Wrong stripe")
        out.append((k, s))
    if sum(len(s) for _, s in out) > 2 * 10**5:
        raise ValueError("Total n exceeded")
    return out
def stripe_oracle(raw):
    out = []
    for k, s in stripe(raw):
        prefix = [0]
        for ch in s:
            prefix.append(prefix[-1] + (ch == "W"))
        out.append(min(prefix[i + k] - prefix[i] for i in range(len(s) - k + 1)))
    return lines(out)


# 455A Boredom
def boredom(raw):
    (n,), a = rows(raw)
    if not 1 <= n <= 10**5 or not bounded(a, n, 1, 10**5):
        raise ValueError("Sequence out of bounds")
    return a
def boredom_oracle(raw):
    count = Counter(boredom(raw))
    # best[v]: the most points using values <= v (a different order of states than the reference).
    best = [0] * (max(count) + 1)
    for v in range(1, len(best)):
        best[v] = max(best[v - 1], (best[v - 2] if v >= 2 else 0) + v * count.get(v, 0))
    return str(best[-1])


# 1676E Eating Queries
def eating(raw):
    (t,), *rest = rows(raw)
    if not 1 <= t <= 1000:
        raise ValueError("Wrong number of cases")
    out, i, total_n, total_q = [], 0, 0, 0
    for _ in range(t):
        n, q = rest[i]
        a = rest[i + 1]
        queries = rest[i + 2:i + 2 + q]
        if not 1 <= n <= 150000 or not 1 <= q <= 150000 or not bounded(a, n, 1, 10**4) or len(queries) != q:
            raise ValueError("Case out of bounds")
        if not all(len(x) == 1 and 1 <= x[0] <= 2 * 10**9 for x in queries):
            raise ValueError("Query out of bounds")
        out.append((a, [x[0] for x in queries]))
        i += 2 + q
        total_n += n
        total_q += q
    if i != len(rest) or total_n > 150000 or total_q > 150000:
        raise ValueError("Wrong structure or totals")
    return out
def eating_oracle(raw):
    out = []
    for a, queries in eating(raw):
        a = sorted(a, reverse=True)
        # Offline: queries in increasing order share one growing prefix.
        answer, s, k = {}, 0, 0
        for x in sorted(set(queries)):
            while k < len(a) and s < x:
                s, k = s + a[k], k + 1
            answer[x] = k if s >= x else -1
        out.extend(answer[x] for x in queries)
    return lines(out)


# 1373B 01 Game
def game(raw):
    t, *rest = lined(raw)
    if not 1 <= int(t) <= 1000 or len(rest) != int(t):
        raise ValueError("Wrong number of cases")
    if not all(1 <= len(s) <= 100 and not set(s) - set("01") for s in rest):
        raise ValueError("Wrong binary string")
    return rest
def game_oracle(raw):
    out = []
    for s in game(raw):
        moves = 0
        while "01" in s or "10" in s:
            i = s.find("01") if "01" in s else s.find("10")
            s, moves = s[:i] + s[i + 2:], moves + 1
        out.append("DA" if moves % 2 else "NET")
    return lines(out)


# 1353A Most Unstable Array
unstable_cases = lambda raw: scalars(raw, 10**4, [(1, 10**9)] * 2)
def unstable_oracle(raw):
    # n == 1: no neighbours; n == 2: [0, m]; otherwise [0, m, 0, ...] counts m twice.
    return lines(0 if n == 1 else m * min(2, n - 1) for n, m in unstable_cases(raw))


# 1328B K-th Beautiful String
def strings(raw):
    (t,), *rest = rows(raw)
    if not 1 <= t <= 10**4 or len(rest) != t:
        raise ValueError("Wrong number of cases")
    for n, k in rest:
        if not 3 <= n <= 10**5 or not 1 <= k <= min(2 * 10**9, n * (n - 1) // 2):
            raise ValueError("Case out of bounds")
    if sum(n for n, _ in rest) > 10**5:
        raise ValueError("Total n exceeded")
    return rest
def strings_oracle(raw):
    out = []
    from math import isqrt
    for n, k in strings(raw):
        # Strings come in groups by the first b: the m-th group has m strings.
        m = (isqrt(8 * k) + 1) // 2
        while m * (m + 1) // 2 < k:
            m += 1
        while m > 1 and (m - 1) * m // 2 >= k:
            m -= 1
        j = k - m * (m - 1) // 2
        word = ["a"] * n
        word[n - 1 - m] = word[n - j] = "b"
        out.append("".join(word))
    return lines(out)


# 1366B Shuffle
def shuffle(raw):
    (t,), *rest = rows(raw)
    if not 1 <= t <= 100:
        raise ValueError("Wrong number of cases")
    out, i = [], 0
    for _ in range(t):
        n, x, m = rest[i]
        ops = rest[i + 1:i + 1 + m]
        if not 1 <= n <= 10**9 or not 1 <= m <= 100 or not 1 <= x <= n or len(ops) != m:
            raise ValueError("Case out of bounds")
        if not all(len(o) == 2 and 1 <= o[0] <= o[1] <= n for o in ops):
            raise ValueError("Operation out of bounds")
        out.append((x, ops))
        i += 1 + m
    if i != len(rest):
        raise ValueError("Wrong structure")
    return out
def shuffle_oracle(raw):
    out = []
    for x, ops in shuffle(raw):
        reach = (x, x)
        for l, r in ops:
            if not (r < reach[0] or l > reach[1]):
                reach = (min(reach[0], l), max(reach[1], r))
        out.append(reach[1] - reach[0] + 1)
    return lines(out)


# 1367B Even Array
parity_cases = lambda raw: arrays(raw, 1000, 40, 0, 1000)
def parity_oracle(raw):
    out = []
    for a in parity_cases(raw):
        wrong_even = sum(1 for i, v in enumerate(a) if i % 2 == 0 and v % 2)
        wrong_odd = sum(1 for i, v in enumerate(a) if i % 2 and v % 2 == 0)
        out.append(wrong_even if wrong_even == wrong_odd else -1)
    return lines(out)


HELDOUT2_CASES = {
    "1370A": case("1370A", ok(gcd_cases), gcd_oracle, """
        for _ in range(int(input())):
            n = int(input())
            print(n // 2)
        """, ("n // 2", "(n + 1) // 2"), "1\n3\n", ["0\n", "1\n1", "1\n1000001"], family="math"),
    "1419A": case("1419A", ok(digit_game), digit_oracle, """
        for _ in range(int(input())):
            n = int(input())
            s = input().strip()
            if n % 2:
                print(1 if any(int(c) % 2 for c in s[0::2]) else 2)
            else:
                print(2 if any(int(c) % 2 == 0 for c in s[1::2]) else 1)
        """, ("s[1::2]", "s[0::2]"), "1\n2\n12\n", ["1\n2\n1", "1\n2\n01", "0\n"], family="games"),
    "1421A": case("1421A", ok(xor_cases), xor_oracle, """
        for _ in range(int(input())):
            a, b = map(int, input().split())
            print(a ^ b)
        """, ("a ^ b", "a | b"), "1\n3 1\n", ["0\n", "1\n0 1", "1\n1 1000000001"], family="math"),
    "1426A": case("1426A", ok(floor_cases), floor_oracle, """
        for _ in range(int(input())):
            n, x = map(int, input().split())
            print(1 if n <= 2 else (n - 3) // x + 2)
        """, ("(n - 3) // x + 2", "(n - 2) // x + 2"), "1\n5 3\n", ["0\n", "1\n0 1", "1\n1 1001"], family="math"),
    "1462A": case("1462A", ok(board_cases), board_oracle, """
        for _ in range(int(input())):
            n = int(input())
            b = input().split()
            out = []
            i, j = 0, n - 1
            while i <= j:
                out.append(b[i])
                if i != j:
                    out.append(b[j])
                i += 1
                j -= 1
            print(*out)
        """, ("if i != j:\n            out.append(b[j])", "out.append(b[j])"), "1\n1\n5\n", ["0\n", "1\n1\n0", "1\n2\n1"], family="implementation"),
    "1478A": case("1478A", ok(balls), balls_oracle, """
        from collections import Counter
        for _ in range(int(input())):
            input()
            a = input().split()
            print(max(Counter(a).values()))
        """, ("max(Counter(a).values())", "len(Counter(a))"), "1\n2\n1 1\n", ["1\n2\n2 1", "1\n2\n1 3", "1\n1\n0"], family="greedy"),
    "1520A": case("1520A", ok(tasks), tasks_oracle, """
        for _ in range(int(input())):
            input()
            s = input().strip()
            seen = set()
            ok = True
            for i, c in enumerate(s):
                if c in seen and s[i - 1] != c:
                    ok = False
                seen.add(c)
            print("YES" if ok else "NO")
        """, (" and s[i - 1] != c", ""), "1\n2\nAA\n", ["1\n2\nA", "1\n1\na", "0\n"], family="strings"),
    "1537A": case("1537A", ok(mean_cases), mean_oracle, """
        for _ in range(int(input())):
            n = int(input())
            s = sum(map(int, input().split()))
            print(0 if s == n else s - n if s > n else 1)
        """, ("else 1", "else n - s"), "1\n2\n0 0\n", ["1\n1\n10001", "1\n2\n1", "0\n"], family="math"),
    "1551A": case("1551A", ok(coin_cases), coin_oracle, """
        for _ in range(int(input())):
            n = int(input())
            c1 = c2 = n // 3
            if n % 3 == 1:
                c1 += 1
            elif n % 3 == 2:
                c2 += 1
            print(c1, c2)
        """, ("c2 += 1", "c1 += 2"), "1\n2\n", ["0\n", "1\n0", "1\n1000000001"], family="math"),
    "1560A": case("1560A", ok(three_cases), three_oracle, """
        for _ in range(int(input())):
            k = int(input())
            x = 0
            while k:
                x += 1
                if x % 3 and x % 10 != 3:
                    k -= 1
            print(x)
        """, (" and x % 10 != 3", ""), "1\n9\n", ["0\n", "1\n0", "1\n1001"], family="implementation"),
    "1538C": case("1538C", ok(pair_sums), pair_oracle, """
        from bisect import bisect_left, bisect_right
        for _ in range(int(input())):
            n, l, r = map(int, input().split())
            a = sorted(map(int, input().split()))
            ans = 0
            for i, x in enumerate(a):
                ans += bisect_right(a, r - x, i + 1) - bisect_left(a, l - x, i + 1)
            print(ans)
        """, ("bisect_right(a, r - x, i + 1)", "bisect_left(a, r - x, i + 1)"), "1\n2 2 2\n1 1\n",
        ["1\n1 2 1\n1", "1\n2 1 1\n1", "0\n"], family="binary_search"),
    "1324D": case("1324D", ok(topics), topic_oracle, """
        from bisect import bisect_right
        n = int(input())
        a = list(map(int, input().split()))
        b = list(map(int, input().split()))
        c = sorted(x - y for x, y in zip(a, b))
        ans = 0
        for i, x in enumerate(c):
            ans += n - bisect_right(c, -x, i + 1)
        print(ans)
        """, ("bisect_right(c, -x, i + 1)", "bisect_right(c, -x, i)"), "2\n2 1\n1 1\n",
        ["1\n1\n1", "2\n0 1\n1 1", "2\n1 1\n1"], family="binary_search"),
    "1690D": case("1690D", ok(stripe), stripe_oracle, """
        for _ in range(int(input())):
            n, k = map(int, input().split())
            s = input().strip()
            w = s[:k].count('W')
            best = w
            for i in range(k, n):
                w += (s[i] == 'W') - (s[i - k] == 'W')
                best = min(best, w)
            print(best)
        """, ("(s[i - k] == 'W')", "(s[i - k + 1] == 'W')"), "1\n2 1\nWB\n",
        ["1\n2 3\nWB", "1\n2 1\nWX", "1\n2 1\nW"], family="sliding_window"),
    "455A": case("455A", ok(boredom), boredom_oracle, """
        n = int(input())
        cnt = [0] * 100002
        for x in map(int, input().split()):
            cnt[x] += 1
        take = skip = 0
        for v in range(1, 100001):
            take, skip = skip + v * cnt[v], max(take, skip)
        print(max(take, skip))
        """, ("skip + v * cnt[v]", "take + v * cnt[v]"), "2\n1 2\n", ["0\n", "1\n0", "2\n1"], family="dynamic_programming"),
    "1676E": case("1676E", ok(eating), eating_oracle, """
        from bisect import bisect_left
        from itertools import accumulate
        for _ in range(int(input())):
            n, q = map(int, input().split())
            pref = list(accumulate(sorted(map(int, input().split()), reverse=True)))
            for _ in range(q):
                i = bisect_left(pref, int(input()))
                print(i + 1 if i < n else -1)
        """, ("bisect_left(pref", "bisect_right(pref"), "1\n1 1\n5\n5\n",
        ["1\n1 1\n5", "1\n1 1\n10001\n1", "1\n1 1\n5\n0"], family="binary_search"),
    "1373B": case("1373B", ok(game), game_oracle, """
        for _ in range(int(input())):
            s = input().strip()
            print("DA" if min(s.count('0'), s.count('1')) % 2 else "NET")
        """, ("min(s.count('0'), s.count('1')) % 2", "min(s.count('0'), s.count('1')) % 2 == 0"), "1\n01\n",
        ["1\n012", "0\n", "1\n" + "0" * 101], family="games"),
    "1353A": case("1353A", ok(unstable_cases), unstable_oracle, """
        for _ in range(int(input())):
            n, m = map(int, input().split())
            print(0 if n == 1 else m if n == 2 else 2 * m)
        """, ("2 * m", "m"), "1\n3 5\n", ["0\n", "1\n0 1", "1\n1 1000000001"], family="math"),
    "1328B": case("1328B", ok(strings), strings_oracle, """
        for _ in range(int(input())):
            n, k = map(int, input().split())
            s = ['a'] * n
            for i in range(n - 2, -1, -1):
                if k <= n - i - 1:
                    s[i] = 'b'
                    s[n - k] = 'b'
                    break
                k -= n - i - 1
            print(''.join(s))
        """, ("s[n - k] = 'b'", "s[n - k - 1] = 'b'"), "1\n3 1\n", ["1\n2 1", "1\n3 4", "1\n3 0"], family="math"),
    "1366B": case("1366B", ok(shuffle), shuffle_oracle, """
        for _ in range(int(input())):
            n, x, m = map(int, input().split())
            lo = hi = x
            for _ in range(m):
                l, r = map(int, input().split())
                if l <= hi and lo <= r:
                    lo = min(lo, l)
                    hi = max(hi, r)
            print(hi - lo + 1)
        """, ("l <= hi and lo <= r", "l < hi and lo < r"), "1\n3 1 1\n1 2\n",
        ["1\n3 4 1\n1 2", "1\n3 1 1\n2 1", "1\n3 1 2\n1 2"], family="intervals"),
    "1367B": case("1367B", ok(parity_cases), parity_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = list(map(int, input().split()))
            e = sum(1 for i, v in enumerate(a) if i % 2 == 0 and v % 2)
            o = sum(1 for i, v in enumerate(a) if i % 2 and v % 2 == 0)
            print(-1 if e != o else e)
        """, ("-1 if e != o else e", "e"), "1\n1\n1\n", ["1\n1\n1001", "1\n41\n" + "0 " * 41, "1\n2\n0"], family="greedy"),
}