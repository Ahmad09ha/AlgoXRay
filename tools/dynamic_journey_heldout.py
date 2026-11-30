"""Held-out controls (DE-17): twenty Codeforces problems rated 800-1400.

None of these problems was read, run or diagnosed while the engines were
developed; they measure understanding and preparation on unseen statements.
Each control has an independent legality checker, an independent oracle, a
reference, one seeded bug, a witness on which the bug differs and illegal
probes the drafted grammar must reject.
"""

from dynamic_journey_sorting import bounded, case


def tokens(raw):
    return raw.split()


def rows(raw):
    return [list(map(int, row.split())) for row in raw.strip().splitlines() if row.strip()]


def cases(raw, width, max_cases):
    (count,), *rest = rows(raw)
    if not 1 <= count <= max_cases or len(rest) != width * count:
        raise ValueError("Wrong number of cases")
    return [rest[i * width:(i + 1) * width] for i in range(count)]


def scalar_cases(raw, max_cases, bounds):
    result = []
    for (row,) in cases(raw, 1, max_cases):
        if len(row) != len(bounds) or not all(lo <= v <= hi for v, (lo, hi) in zip(row, bounds)):
            raise ValueError("Case out of bounds")
        result.append(row)
    return result


def lines(values):
    return "\n".join(map(str, values))


# 4A Watermelon
def melon(raw):
    (w,), = rows(raw)
    if not 1 <= w <= 100:
        raise ValueError("w out of bounds")
    return True


def melon_oracle(raw):
    (w,), = rows(raw)
    return "YES" if any(a % 2 == 0 and (w - a) % 2 == 0 for a in range(2, w - 1)) else "NO"


# 158A Next Round
def round_input(raw):
    (n, k), a = rows(raw)
    if not 1 <= k <= n <= 50 or not bounded(a, n, 0, 100) or any(x < y for x, y in zip(a, a[1:])):
        raise ValueError("Scores out of bounds or increasing")
    return True


def round_oracle(raw):
    (n, k), a = rows(raw)
    return str(sum(1 for x in a if x > 0 and x >= a[k - 1]))


# 231A Team
def team(raw):
    (n,), *grid = rows(raw)
    if not 1 <= n <= 1000 or len(grid) != n or not all(bounded(r, 3, 0, 1) for r in grid):
        raise ValueError("Opinions out of bounds")
    return True


def team_oracle(raw):
    (n,), *grid = rows(raw)
    return str(sum(1 for r in grid if sum(r) >= 2))


# 1A Theatre Square
def square(raw):
    (n, m, a), = rows(raw)
    if not all(1 <= v <= 10**9 for v in (n, m, a)):
        raise ValueError("Out of bounds")
    return True


def square_oracle(raw):
    (n, m, a), = rows(raw)
    return str(-(-n // a) * -(-m // a))


# 263A Beautiful Matrix
def matrix(raw):
    grid = rows(raw)
    if len(grid) != 5 or not all(bounded(r, 5, 0, 1) for r in grid) or sum(map(sum, grid)) != 1:
        raise ValueError("Not a 5x5 matrix with a single one")
    return True


def matrix_oracle(raw):
    grid = rows(raw)
    i, j = next((i, j) for i in range(5) for j in range(5) if grid[i][j])
    return str(abs(i - 2) + abs(j - 2))


# 339A Helpful Maths
def maths(raw):
    s, = tokens(raw)
    terms = s.split("+")
    if len(s) > 100 or not all(t in ("1", "2", "3") for t in terms):
        raise ValueError("Not a sum of 1, 2 and 3")
    return True


def maths_oracle(raw):
    s, = tokens(raw)
    return "+".join(sorted(s.split("+"), key=int))


# 466A Cheap Travel
def travel(raw):
    row, = rows(raw)
    if not bounded(row, 4, 1, 1000):
        raise ValueError("Out of bounds")
    return True


def travel_oracle(raw):
    (n, m, a, b), = rows(raw)
    return str(min(i * b + max(0, n - i * m) * a for i in range(n + 1)))


# 1475A Odd Divisor
def odd(raw):
    scalar_cases(raw, 10**4, [(2, 10**14)])
    return True


def odd_oracle(raw):
    return lines("NO" if n & (n - 1) == 0 else "YES" for n, in scalar_cases(raw, 10**4, [(2, 10**14)]))


# 1328A Divisibility Problem
def divisible(raw):
    scalar_cases(raw, 10**4, [(1, 10**9)] * 2)
    return True


def divisible_oracle(raw):
    return lines(-a % b for a, b in scalar_cases(raw, 10**4, [(1, 10**9)] * 2))


# 1399B Gifts Fixing
def gifts(raw):
    for (n,), a, b in cases(raw, 3, 1000):
        if not 1 <= n <= 50 or not bounded(a, n, 1, 10**9) or not bounded(b, n, 1, 10**9):
            raise ValueError("Gifts out of bounds")
    return True


def gifts_oracle(raw):
    out = []
    for (n,), a, b in cases(raw, 3, 1000):
        x, y = min(a), min(b)
        out.append(sum(max(p - x, q - y) for p, q in zip(a, b)))
    return lines(out)


# 1873B Good Kid
def kid(raw):
    for (n,), a in cases(raw, 2, 10**4):
        if not 1 <= n <= 9 or not bounded(a, n, 0, 9):
            raise ValueError("Digits out of bounds")
    return True


def kid_oracle(raw):
    out = []
    for (n,), a in cases(raw, 2, 10**4):
        best = 0
        for i in range(n):
            p = 1
            for j, v in enumerate(a):
                p *= v + (i == j)
            best = max(best, p)
        out.append(best)
    return lines(out)


# 1490C Sum of Cubes
def cubes(raw):
    scalar_cases(raw, 100, [(1, 10**12)])
    return True


def cubes_oracle(raw):
    cube = {i ** 3 for i in range(1, 10**4 + 1)}
    return lines("YES" if any(x - c in cube for c in cube if c < x) else "NO"
                 for x, in scalar_cases(raw, 100, [(1, 10**12)]))


# 1374B Multiply by 2, divide by 6
def moves(raw):
    scalar_cases(raw, 2 * 10**4, [(1, 10**9)])
    return True


def moves_oracle(raw):
    out = []
    for n, in scalar_cases(raw, 2 * 10**4, [(1, 10**9)]):
        # n * 2**p / 6**q == 1 after p doublings and q divisions.
        found = [p + q for q in range(40) for p in range(q + 1) if n * 2**p == 6**q]
        out.append(min(found) if found else -1)
    return lines(out)


# 734A Anton and Danik
def games(raw):
    n, s = tokens(raw)
    if not 1 <= int(n) <= 100000 or len(s) != int(n) or set(s) - set("AD"):
        raise ValueError("Wrong outcome string")
    return True


def games_oracle(raw):
    n, s = tokens(raw)
    a, d = s.count("A"), s.count("D")
    return "Anton" if a > d else "Danik" if d > a else "Friendship"


# 1352C K-th Not Divisible by n
def kth(raw):
    scalar_cases(raw, 1000, [(2, 10**9), (1, 10**9)])
    return True


def kth_oracle(raw):
    out = []
    for n, k in scalar_cases(raw, 1000, [(2, 10**9), (1, 10**9)]):
        lo, hi = 1, 2 * 10**9
        while lo < hi:
            mid = (lo + hi) // 2
            if mid - mid // n >= k:
                hi = mid
            else:
                lo = mid + 1
        out.append(lo)
    return lines(out)


# 1366A Shovels and Swords
def tools(raw):
    scalar_cases(raw, 1000, [(0, 10**9)] * 2)
    return True


def tools_oracle(raw):
    out = []
    for a, b in scalar_cases(raw, 1000, [(0, 10**9)] * 2):
        lo, hi = 0, min(a, b)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if a + b >= 3 * mid:
                lo = mid
            else:
                hi = mid - 1
        out.append(lo)
    return lines(out)


# 1360C Similar Pairs
def pairs(raw):
    for (n,), a in cases(raw, 2, 1000):
        if not 2 <= n <= 50 or n % 2 or not bounded(a, n, 1, 100):
            raise ValueError("Array out of bounds or odd length")
    return True


def pairs_oracle(raw):
    out = []
    for (n,), a in cases(raw, 2, 1000):
        odd_count = sum(v % 2 for v in a)
        near = any(abs(x - y) == 1 for x in a for y in a)
        out.append("YES" if odd_count % 2 == 0 or near else "NO")
    return lines(out)


# 1612C Chat Ban
def ban(raw):
    scalar_cases(raw, 10**4, [(1, 10**9), (1, 10**18)])
    return True


def ban_oracle(raw):
    out = []
    for k, x in scalar_cases(raw, 10**4, [(1, 10**9), (1, 10**18)]):
        def sent(m):
            up = min(m, k)
            down = m - up
            return up * (up + 1) // 2 + down * (k - 1) - down * (down - 1) // 2
        lo, hi = 1, 2 * k - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if sent(mid) >= x:
                hi = mid
            else:
                lo = mid + 1
        out.append(lo)
    return lines(out)


# 1195C Basketball Exercise
def team_rows(raw):
    (n,), h1, h2 = rows(raw)
    if not 1 <= n <= 100000 or not bounded(h1, n, 1, 10**9) or not bounded(h2, n, 1, 10**9):
        raise ValueError("Heights out of bounds")
    return True


def team_rows_oracle(raw):
    (n,), h1, h2 = rows(raw)
    best = [[0] * 3 for _ in range(n + 1)]
    for i in range(n):
        for last in range(3):
            best[i + 1][0] = max(best[i + 1][0], best[i][last])
            if last != 1:
                best[i + 1][1] = max(best[i + 1][1], best[i][last] + h1[i])
            if last != 2:
                best[i + 1][2] = max(best[i + 1][2], best[i][last] + h2[i])
    return str(max(best[n]))


# 996A Hit the Lottery
def lottery(raw):
    (n,), = rows(raw)
    if not 1 <= n <= 10**9:
        raise ValueError("Out of bounds")
    return True


def lottery_oracle(raw):
    (n,), = rows(raw)
    hundreds, rest = divmod(n, 100)
    small = [0] + [10**9] * rest
    for value in range(1, rest + 1):
        small[value] = min(small[value - bill] + 1 for bill in (1, 5, 10, 20) if bill <= value)
    return str(hundreds + small[rest])


HELDOUT_CASES = {
    "4A": case("4A", melon, melon_oracle, """
        w = int(input())
        print("YES" if w % 2 == 0 and w > 2 else "NO")
        """, (" and w > 2", ""), "2\n", ["0", "101", "2 2"], family="math"),
    "158A": case("158A", round_input, round_oracle, """
        n, k = map(int, input().split())
        a = list(map(int, input().split()))
        print(sum(1 for x in a if x >= a[k-1] and x > 0))
        """, (" and x > 0", ""), "2 1\n0 0\n", ["2 3\n5 4", "2 1\n1 2", "1 1\n101"], family="implementation"),
    "231A": case("231A", team, team_oracle, """
        n = int(input())
        print(sum(1 for _ in range(n) if sum(map(int, input().split())) >= 2))
        """, (">= 2", "> 2"), "1\n1 1 0\n", ["0", "1\n1 2 0", "2\n1 1 1"], family="implementation"),
    "1A": case("1A", square, square_oracle, """
        n, m, a = map(int, input().split())
        print(((n + a - 1) // a) * ((m + a - 1) // a))
        """, ("(n + a - 1) // a", "(n // a + 1)"), "2 2 2\n", ["0 1 1", "1 1 1000000001", "1 1"], family="math"),
    "263A": case("263A", matrix, matrix_oracle, """
        for i in range(5):
            row = list(map(int, input().split()))
            if 1 in row:
                print(abs(i - 2) + abs(row.index(1) - 2))
        """, ("abs(row.index(1) - 2)", "(row.index(1) - 2)"), "0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n1 0 0 0 0\n",
        ["0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0",
         "1 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n1 0 0 0 0",
         "2 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0"], family="implementation"),
    "339A": case("339A", maths, maths_oracle, """
        print("+".join(sorted(input().strip().split("+"))))
        """, ("sorted(input().strip().split(\"+\"))", "input().strip().split(\"+\")"), "2+1\n",
        ["4+1", "1++2", "1+2+", "1+" * 50 + "1"], family="sorting_greedy"),
    "466A": case("466A", travel, travel_oracle, """
        n, m, a, b = map(int, input().split())
        print(min(n * a, (n // m) * b + (n % m) * a, ((n + m - 1) // m) * b))
        """, (", ((n + m - 1) // m) * b", ""), "3 2 5 1\n", ["0 1 1 1", "1 1 1 1001", "1 1 1"], family="greedy"),
    "1475A": case("1475A", odd, odd_oracle, """
        for _ in range(int(input())):
            n = int(input())
            while n % 2 == 0:
                n //= 2
            print("YES" if n > 1 else "NO")
        """, ("while n % 2 == 0:\n        n //= 2\n    ", ""), "1\n4\n", ["0\n", "1\n1", "1\n100000000000001"], family="math"),
    "1328A": case("1328A", divisible, divisible_oracle, """
        for _ in range(int(input())):
            a, b = map(int, input().split())
            print((b - a % b) % b)
        """, ("(b - a % b) % b", "b - a % b"), "1\n4 2\n", ["0\n", "1\n0 1", "1\n1 1000000001"], family="math"),
    "1399B": case("1399B", gifts, gifts_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = list(map(int, input().split()))
            b = list(map(int, input().split()))
            x, y = min(a), min(b)
            print(sum(max(p - x, q - y) for p, q in zip(a, b)))
        """, ("max(p - x, q - y)", "(p - x) + (q - y)"), "1\n2\n1 2\n1 2\n",
        ["1\n1\n0\n1", "1\n2\n1 1\n1", "1\n51\n" + "1 " * 51 + "\n" + "1 " * 51], family="greedy"),
    "1873B": case("1873B", kid, kid_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = sorted(map(int, input().split()))
            a[0] += 1
            p = 1
            for v in a:
                p *= v
            print(p)
        """, ("a[0] += 1", "a[-1] += 1"), "1\n2\n1 2\n", ["1\n1\n10", "1\n10\n1 1 1 1 1 1 1 1 1 1", "1\n2\n1"], family="greedy"),
    "1490C": case("1490C", cubes, cubes_oracle, """
        for _ in range(int(input())):
            x = int(input())
            ok = False
            a = 1
            while a * a * a < x:
                b = round((x - a ** 3) ** (1 / 3))
                for c in (b - 1, b, b + 1):
                    if c >= 1 and a ** 3 + c ** 3 == x:
                        ok = True
                a += 1
            print("YES" if ok else "NO")
        """, ("while a * a * a < x:", "while a * a * a * 2 < x:"), "1\n2\n", ["0\n", "1\n0", "1\n1000000000001"], family="binary_search"),
    "1374B": case("1374B", moves, moves_oracle, """
        for _ in range(int(input())):
            n = int(input())
            twos = threes = 0
            while n % 2 == 0:
                n //= 2
                twos += 1
            while n % 3 == 0:
                n //= 3
                threes += 1
            print(-1 if n != 1 or twos > threes else 2 * threes - twos)
        """, (" or twos > threes", ""), "1\n4\n", ["0\n", "1\n0", "1\n1000000001"], family="math"),
    "734A": case("734A", games, games_oracle, """
        input()
        s = input().strip()
        a, d = s.count("A"), s.count("D")
        print("Anton" if a > d else "Danik" if d > a else "Friendship")
        """, ("\"Danik\" if d > a", "\"Danik\" if d >= a"), "2\nAD\n", ["2\nA", "1\nB", "0\n"], family="strings"),
    "1352C": case("1352C", kth, kth_oracle, """
        for _ in range(int(input())):
            n, k = map(int, input().split())
            print(k + (k - 1) // (n - 1))
        """, ("(k - 1) // (n - 1)", "k // (n - 1)"), "1\n2 1\n", ["0\n", "1\n1 1", "1\n2 0"], family="binary_search"),
    "1366A": case("1366A", tools, tools_oracle, """
        for _ in range(int(input())):
            a, b = map(int, input().split())
            print(min(a, b, (a + b) // 3))
        """, (", (a + b) // 3", ""), "1\n2 2\n", ["0\n", "1\n-1 1", "1\n1 1000000001"], family="greedy"),
    "1360C": case("1360C", pairs, pairs_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = sorted(map(int, input().split()))
            odd = sum(v % 2 for v in a)
            near = any(y - x == 1 for x, y in zip(a, a[1:]))
            print("YES" if odd % 2 == 0 or near else "NO")
        """, (" or near", ""), "1\n2\n1 2\n", ["1\n3\n1 2 3", "1\n2\n0 1", "1\n2\n1"], family="sorting_greedy"),
    "1612C": case("1612C", ban, ban_oracle, """
        def sent(k, m):
            if m <= k:
                return m * (m + 1) // 2
            r = 2 * k - 1 - m
            return k * k - r * (r + 1) // 2
        for _ in range(int(input())):
            k, x = map(int, input().split())
            lo, hi = 1, 2 * k - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if sent(k, mid) >= x:
                    hi = mid
                else:
                    lo = mid + 1
            print(lo)
        """, ("sent(k, mid) >= x", "sent(k, mid) > x"), "1\n3 6\n", ["0\n", "1\n0 1", "1\n1 1000000000000000001"], family="binary_search"),
    "1195C": case("1195C", team_rows, team_rows_oracle, """
        n = int(input())
        x = list(map(int, input().split()))
        y = list(map(int, input().split()))
        a = b = 0
        for i in range(n):
            a, b = max(a, b + x[i]), max(b, a + y[i])
        print(max(a, b))
        """, ("max(a, b + x[i])", "b + x[i]"), "3\n3 1 1\n1 1 3\n", ["0\n\n", "1\n0\n1", "2\n1 1\n1"], family="dynamic_programming"),
    "996A": case("996A", lottery, lottery_oracle, """
        n = int(input())
        count = 0
        for bill in (100, 20, 10, 5, 1):
            count += n // bill
            n %= bill
        print(count)
        """, ("(100, 20, 10, 5, 1)", "(100, 10, 5, 1)"), "20\n", ["0", "1000000001", "1 1"], family="greedy"),
}