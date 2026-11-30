"""Independent held-out controls for Phase 2.2 (binary search)."""

from bisect import bisect_left
from itertools import pairwise

from dynamic_journey_sorting import bounded, case, integer_rows, lines


def batches(raw, width, max_cases):
    (count,), *rows = integer_rows(raw)
    if not 1 <= count <= max_cases or len(rows) != width * count:
        raise ValueError("Wrong number of cases")
    return zip(*(rows[i::width] for i in range(width)))


def array_case(head, a, *, max_n, max_budget, max_value):
    n, budget = head
    if not 1 <= n <= max_n or not 1 <= budget <= max_budget or not bounded(a, n, 1, max_value):
        raise ValueError("Array, length or budget out of bounds")
    return a, budget


def median_input(raw):
    head, a = integer_rows(raw)
    if head[0] % 2 != 1:
        raise ValueError("The median input must have odd length")
    return array_case(head, a, max_n=200000, max_budget=10**9, max_value=10**9)


def aquarium_input(raw):
    cases = [array_case(head, a, max_n=200000, max_budget=10**9, max_value=10**9)
             for head, a in batches(raw, 2, 10000)]
    if sum(len(a) for a, _ in cases) > 200000:
        raise ValueError("Total column count is too large")
    return cases


def poison_input(raw):
    cases = [array_case(head, a, max_n=100, max_budget=10**18, max_value=10**9)
             for head, a in batches(raw, 2, 1000)]
    if any(x >= y for a, _ in cases for x, y in pairwise(a)):
        raise ValueError("Attack timestamps must strictly increase")
    return cases


def cookies_input(raw):
    head, a, b = integer_rows(raw)
    _, powder = array_case(head, a, max_n=1000, max_budget=1000, max_value=1000)
    if not bounded(b, len(a), 1, 1000):
        raise ValueError("Stock quantities out of bounds")
    return a, b, powder


def oil_input(raw):
    (n, k), = integer_rows(raw)
    if not 1 <= n <= 10**9 or not 2 <= k <= 10:
        raise ValueError("Program size or reduction factor out of bounds")
    return n, k


def steps_input(raw):
    cases = []
    for head, a, queries in batches(raw, 3, 100):
        n, q = head
        if not 1 <= n <= 200000 or not 1 <= q <= 200000 or not bounded(a, n, 1, 10**9) or not bounded(queries, q, 0, 10**9):
            raise ValueError("Step or query data out of bounds")
        cases.append((a, queries))
    if sum(len(a) for a, _ in cases) > 200000 or sum(len(q) for _, q in cases) > 200000:
        raise ValueError("Aggregate bound exceeded")
    return cases


def water_level(sorted_columns, budget):
    level = sorted_columns[0]
    for width, top in enumerate(sorted_columns[1:], 1):
        step_cost = width * (top - level)
        if step_cost > budget:
            return level + budget // width
        level = top
        budget -= step_cost
    return level + budget // len(sorted_columns)


def median_oracle(raw):
    a, k = median_input(raw)
    return str(water_level(sorted(a)[len(a) // 2:], k))


def aquarium_oracle(raw):
    return lines(water_level(sorted(a), water) for a, water in aquarium_input(raw))


def poison_oracle(raw):
    def duration(attacks, health):
        previous = 0
        active = len(attacks)
        for gap in sorted(y - x for x, y in pairwise(attacks)):
            if active * (gap - previous) >= health:
                return previous + (health + active - 1) // active
            health -= active * (gap - previous)
            previous = gap
            active -= 1
        return previous + health

    return lines(duration(a, health) for a, health in poison_input(raw))


def cookies_oracle(raw):
    need, stock, powder = cookies_input(raw)
    upper = min((have + powder) // unit for have, unit in zip(stock, need))
    for count in range(upper, -1, -1):
        if sum(max(0, unit * count - have) for unit, have in zip(need, stock)) <= powder:
            return str(count)


def oil_oracle(raw):
    n, k = oil_input(raw)

    def capacity(value):
        digit_sum = 0
        remaining = value
        while remaining:
            remaining, digit = divmod(remaining, k)
            digit_sum += digit
        return (k * value - digit_sum) // (k - 1)

    return str(1 + bisect_left(range(1, n + 1), n, key=capacity))


def steps_oracle(raw):
    answer = []
    for a, queries in steps_input(raw):
        row = [0] * len(queries)
        pos = total = 0
        for index in sorted(range(len(queries)), key=queries.__getitem__):
            while pos < len(a) and a[pos] <= queries[index]:
                total += a[pos]
                pos += 1
            row[index] = total
        answer.append(" ".join(map(str, row)))
    return lines(answer)


BINARY_CASES = {
    "1201C": case("1201C", median_input, median_oracle, """
        n, k = map(int, input().split())
        tail = sorted(map(int, input().split()))[n // 2:]
        low, high = tail[0], tail[0] + k + 1
        while high - low > 1:
            mid = (low + high) // 2
            if sum(max(0, mid - v) for v in tail) <= k:
                low = mid
            else:
                high = mid
        print(low)
        """, ("<= k:", "< k:"), "1 2\n1\n", ["2 1\n1 2", "1 0\n1", "1 1\n0"], family="binary_search"),
    "1873E": case("1873E", aquarium_input, aquarium_oracle, """
        for _ in range(int(input())):
            n, budget = map(int, input().split())
            a = list(map(int, input().split()))
            low, high = 1, min(a) + budget + 1
            while high - low > 1:
                mid = (low + high) // 2
                cost = sum(max(0, mid - v) for v in a)
                if cost <= budget:
                    low = mid
                else:
                    high = mid
            print(low)
        """, ("cost <= budget", "cost < budget"), "1\n1 1\n1\n", ["1\n1 0\n1", "1\n2 1\n1", "1\n1 1\n0"], family="binary_search"),
    "1613C": case("1613C", poison_input, poison_oracle, """
        from itertools import pairwise
        for _ in range(int(input())):
            n, h = map(int, input().split())
            a = list(map(int, input().split()))
            gaps = [y - x for x, y in pairwise(a)]
            low, high = 0, h
            while high - low > 1:
                mid = (low + high) // 2
                if mid + sum(min(gap, mid) for gap in gaps) >= h:
                    high = mid
                else:
                    low = mid
            print(high)
        """, (">= h:", "> h:"), "1\n2 6\n1 6\n", ["1\n2 1\n2 2", "1\n1 0\n1", "1\n1 1000000000000000001\n1"], family="binary_search"),
    "670D1": case("670D1", cookies_input, cookies_oracle, """
        n, k = map(int, input().split())
        a = list(map(int, input().split()))
        b = list(map(int, input().split()))
        low, high = 0, 2001
        while high - low > 1:
            mid = (high + low) // 2
            if sum(max(0, r * mid - s) for r, s in zip(a, b)) <= k:
                low = mid
            else:
                high = mid
        print(low)
        """, ("<= k:", "< k:"), "1 2\n3\n4\n", ["1 0\n1\n1", "1 1\n0\n1", "2 1\n1\n1 1"], family="binary_search"),
    "165B": case("165B", oil_input, oil_oracle, """
        n, k = map(int, input().split())
        low, high = 0, n
        while high - low > 1:
            mid = (low + high) // 2
            remaining = mid
            total = 0
            while remaining:
                total += remaining
                remaining //= k
            if total >= n:
                high = mid
            else:
                low = mid
        print(high)
        """, ("total >= n", "total > n"), "4 2\n", ["0 2", "1 1", "1 11"], family="binary_search"),
    "1742E": case("1742E", steps_input, steps_oracle, """
        from bisect import bisect_right
        from itertools import accumulate
        for _ in range(int(input())):
            n, q = map(int, input().split())
            a = list(map(int, input().split()))
            queries = map(int, input().split())
            mx = list(accumulate(a, max))
            sums = list(accumulate(a, initial=0))
            print(*(sums[bisect_right(mx, k)] for k in queries))
        """, ("bisect_right(mx, k)", "bisect_right(mx, k - 1)"), "1\n1 1\n5\n5\n",
        ["1\n1 1\n0\n0", "1\n1 1\n1\n-1", "1\n2 1\n1\n1"], family="binary_search"),
}
