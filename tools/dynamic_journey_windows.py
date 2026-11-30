"""Independent held-out controls for Phase 2.4 (two pointers and sliding windows)."""

from bisect import bisect_left, bisect_right
from collections import deque
from itertools import accumulate, pairwise

from dynamic_journey_binary import array_case, batches
from dynamic_journey_prefix import counted_arrays
from dynamic_journey_sorting import bounded, case, integer_rows, lines


def books(raw):
    head, a = integer_rows(raw)
    return array_case(head, a, max_n=100000, max_budget=10**9, max_value=10000)


def letters(raw):
    header, word = raw.strip().splitlines()
    n, k = map(int, header.split())
    word = word.strip()
    if not 1 <= n <= 100000 or not 0 <= k <= n or len(word) != n or set(word) - {"a", "b"}:
        raise ValueError("Length, budget or alphabet out of bounds")
    return word, k


def friends(raw):
    header, *rows = integer_rows(raw)
    n, d = header
    if not 1 <= n <= 100000 or not 1 <= d <= 10**9 or len(rows) != n:
        raise ValueError("Input size out of bounds")
    if not all(bounded(row, 2, 0, 10**9) for row in rows):
        raise ValueError("Friend data out of bounds")
    return rows, d


def sweets(raw):
    return counted_arrays(raw, max_cases=10000, max_n=200000, max_total=200000, cap=10000)


def turns(raw):
    return counted_arrays(raw, max_cases=5000, max_n=1000, max_total=200000, cap=1000)


def fruit(raw):
    cases = []
    for head, a, heights in batches(raw, 3, 1000):
        a, limit = array_case(head, a, max_n=200000, max_budget=10**9, max_value=10000)
        if not bounded(heights, len(a), 1, 10**9):
            raise ValueError("Tree heights out of bounds")
        cases.append((a, heights, limit))
    if sum(len(a) for a, _, _ in cases) > 200000:
        raise ValueError("Aggregate size exceeded")
    return cases


def max_length(a, limit):
    sums = list(accumulate(a, initial=0))
    return max((bisect_right(sums, prefix + limit) - i - 1 for i, prefix in enumerate(sums)), default=0)


def book_oracle(raw):
    return str(max_length(*books(raw)))


def letter_oracle(raw):
    word, k = letters(raw)
    best = 0
    for char in "ab":
        cuts = [-1, *(i for i, value in enumerate(word) if value != char), len(word)]
        if len(cuts) <= k + 2:
            return str(len(word))
        best = max(best, max(right - left - 1 for left, right in zip(cuts, cuts[k + 1:])))
    return str(best)


def friend_oracle(raw):
    rows, d = friends(raw)
    money, value = zip(*sorted(rows))
    sums = list(accumulate(value, initial=0))
    return str(max(sums[bisect_left(money, amount + d)] - sums[i] for i, amount in enumerate(money)))


def sweet_oracle(raw):
    def equal(a):
        prefixes = {total: i for i, total in enumerate(accumulate(a), 1)}
        return max((i + prefixes[value] for i, value in enumerate(accumulate(reversed(a)), 1)
                    if value in prefixes and i + prefixes[value] <= len(a)), default=0)
    return lines(equal(a) for a in sweets(raw))


def turn_oracle(raw):
    def take(a):
        remaining = deque(a)
        total = [0, 0]
        size = move = 0
        while remaining:
            current = 0
            pop = remaining.popleft if move % 2 == 0 else remaining.pop
            while remaining and current <= size:
                current += pop()
            total[move % 2] += current
            size = current
            move += 1
        return f"{move} {total[0]} {total[1]}"
    return lines(take(a) for a in turns(raw))


def fruit_oracle(raw):
    def best(a, heights, limit):
        cuts = [0, *(i for i, (x, y) in enumerate(pairwise(heights), 1) if x % y), len(a)]
        return max(max_length(a[left:right], limit) for left, right in pairwise(cuts))
    return lines(best(a, h, limit) for a, h, limit in fruit(raw))


WINDOW_CASES = {
    "279B": case("279B", books, book_oracle, """
        n, t = map(int,input().split())
        a = list(map(int,input().split()))
        left = total = best = 0
        for right, value in enumerate(a):
            total += value
            while total > t:
                total -= a[left]
                left += 1
            best = max(best,right-left+1)
        print(best)
        """, ("max(best,right-left+1)", "max(best,right-left)"), "1 5\n5\n",
        ["1 0\n1", "2 1\n1", "1 1\n0"], family="sliding_window"),
    "676C": case("676C", letters, letter_oracle, """
        n, k = map(int,input().split())
        s = input().strip()
        best = 0
        for goal in 'ab':
            left = changed = 0
            for right, letter in enumerate(s):
                changed += letter != goal
                while changed > k:
                    changed -= s[left] != goal
                    left += 1
                best = max(best,right-left+1)
        print(best)
        """, ("max(best,right-left+1)", "max(best,right-left)"), "2 1\nab\n",
        ["2 3\nab", "2 1\nac", "2 0\na"], family="sliding_window"),
    "580B": case("580B", friends, friend_oracle, """
        n, d = map(int,input().split())
        a = sorted(tuple(map(int,input().split())) for _ in range(n))
        left = total = best = 0
        for money, value in a:
            total += value
            while money-a[left][0] >= d:
                total -= a[left][1]
                left += 1
            best = max(best,total)
        print(best)
        """, ("money-a[left][0] >= d", "money-a[left][0] > d"), "2 3\n1 5\n4 7\n",
        ["1 0\n1 1", "1 1\n-1 1", "2 1\n1 1"], family="sliding_window"),
    "1669F": case("1669F", sweets, sweet_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = list(map(int,input().split()))
            left, right = 0, n-1
            x = y = best = 0
            while left <= right:
                if x <= y:
                    x += a[left]
                    left += 1
                else:
                    y += a[right]
                    right -= 1
                if x == y:
                    best = n - (right-left+1)
            print(best)
        """, ("while left <= right:", "while left < right:"), "1\n2\n1 1\n",
        ["0", "1\n1\n0", "1\n2\n1"], family="sliding_window"),
    "1352D": case("1352D", turns, turn_oracle, """
        for _ in range(int(input())):
            n = int(input())
            a = list(map(int,input().split()))
            left, right = 0, n-1
            previous = moves = alice = bob = 0
            while left <= right:
                eaten = 0
                while left <= right and eaten <= previous:
                    if moves % 2 == 0:
                        eaten += a[left]
                        left += 1
                    else:
                        eaten += a[right]
                        right -= 1
                if moves % 2 == 0:
                    alice += eaten
                else:
                    bob += eaten
                moves += 1
                previous = eaten
            print(moves,alice,bob)
        """, ("eaten <= previous", "(eaten < previous or eaten == 0)"), "1\n3\n1 2 1\n",
        ["1\n1\n0", "1\n2\n1", "1\n2\n1 1001"], family="sliding_window"),
    "1873F": case("1873F", fruit, fruit_oracle, """
        for _ in range(int(input())):
            n, k = map(int,input().split())
            a = list(map(int,input().split()))
            h = list(map(int,input().split()))
            left = total = best = 0
            for right, value in enumerate(a):
                if right and h[right-1] % h[right]:
                    left, total = right, 0
                total += value
                while total > k:
                    total -= a[left]
                    left += 1
                best = max(best,right-left+1)
            print(best)
        """, ("h[right-1] % h[right]", "h[right] % h[right-1]"), "1\n2 3\n1 1\n4 2\n",
        ["1\n1 0\n1\n1", "1\n1 1\n1\n0", "1\n2 1\n1\n1 1"], family="sliding_window"),
}
