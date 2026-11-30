"""Independent held-out controls for Phase 2.5 (dynamic programming)."""

from itertools import accumulate
from math import comb, inf

from dynamic_journey_sorting import bounded, case, integer_rows, lines

MODULUS = 10**9 + 7


def cut_lengths(n, sizes):
    counts = [-1] * (n + 1)
    counts[0] = 0
    for position in range(n):
        if counts[position] < 0:
            continue
        for size in sizes:
            if position + size <= n:
                counts[position + size] = max(counts[position + size], counts[position] + 1)
    return counts[n]


def ribbon(raw):
    row, = integer_rows(raw)
    if not bounded(row, 4, 1, 4000) or cut_lengths(row[0], row[1:]) < 0:
        raise ValueError("The ribbon must have a legal decomposition")
    return row[0], row[1:]


def vacation(raw):
    (n,), days = integer_rows(raw)
    if not 1 <= n <= 100 or not bounded(days, n, 0, 3):
        raise ValueError("Invalid vacation activities")
    return days


def flowers(raw):
    (q, k), *queries = integer_rows(raw)
    if not 1 <= q <= 100000 or not 1 <= k <= 100000 or len(queries) != q:
        raise ValueError("Invalid query count or flower length")
    if not all(len(row) == 2 and 1 <= row[0] <= row[1] <= 100000 for row in queries):
        raise ValueError("Invalid flower query")
    return k, queries


def reversal(raw):
    first, costs, *words = raw.strip().splitlines()
    (n,) = map(int, first.split())
    prices = list(map(int, costs.split()))
    words = [word.strip() for word in words]
    if not 2 <= n <= 100000 or not bounded(prices, n, 0, 10**9) or len(words) != n:
        raise ValueError("Invalid string or price count")
    if sum(map(len, words)) > 100000 or not all(w.isascii() and w.islower() and w.isalpha() for w in words):
        raise ValueError("Invalid string length or alphabet")
    return prices, words


def tree(raw):
    (n, k, d), = integer_rows(raw)
    if not 1 <= n <= 100 or not 1 <= d <= k <= 100:
        raise ValueError("Invalid path weight bounds")
    return n, k, d


def divisors(raw):
    row, = integer_rows(raw)
    if not bounded(row, 2, 1, 2000):
        raise ValueError("Counts out of bounds")
    return row


def ribbon_oracle(raw):
    n, sizes = ribbon(raw)
    return str(cut_lengths(n, sizes))


def vacation_oracle(raw):
    days = vacation(raw)
    prior = {0: 0}
    for options in days:
        current = {0: max(prior.values())}
        for activity in (1, 2):
            if activity & options:
                current[activity] = 1 + max(days_active for previous, days_active in prior.items() if previous != activity)
        prior = current
    return str(len(days) - max(prior.values()))


def flower_oracle(raw):
    k, queries = flowers(raw)
    limit = max(b for _, b in queries)
    counts = [1] + [0] * limit
    for i in range(limit):
        for length in (1, k):
            if i + length <= limit:
                counts[i + length] = (counts[i + length] + counts[i]) % MODULUS
    prefix = list(accumulate(counts))
    return lines((prefix[b] - prefix[a - 1]) % MODULUS for a, b in queries)


def reversal_oracle(raw):
    prices, words = reversal(raw)
    next_states = {"\U0010ffff": 0}
    for price, word in reversed(list(zip(prices, words))):
        current = {}
        for option, cost in ((word, 0), (word[::-1], price)):
            best = min((total + cost for following, total in next_states.items() if option <= following), default=inf)
            current[option] = min(current.get(option, inf), best)
        next_states = current
    best = min(next_states.values())
    return str(best if best != inf else -1)


def tree_oracle(raw):
    n, k, d = tree(raw)

    def compositions(cap):
        counts = [1] + [0] * n
        for total in range(n):
            for edge in range(1, min(cap, n - total) + 1):
                counts[total + edge] = (counts[total + edge] + counts[total]) % MODULUS
        return counts[n]

    return str((compositions(k) - compositions(d - 1)) % MODULUS)


def divisors_oracle(raw):
    n, k = divisors(raw)
    answer = 0
    for end in range(1, n + 1):
        value = end
        ways = 1
        prime = 2
        while prime * prime <= value:
            exponent = 0
            while value % prime == 0:
                value //= prime
                exponent += 1
            ways *= comb(k + exponent - 1, exponent)
            prime += 1
        if value != 1:
            ways *= k
        answer = (answer + ways) % MODULUS
    return str(answer)


DP_CASES = {
    "189A": case("189A", ribbon, ribbon_oracle, """
        n, *lengths = map(int,input().split())
        dp = [0] + [-10000]*n
        for total in range(1,n+1):
            for length in lengths:
                if length <= total:
                    dp[total] = max(dp[total],1+dp[total-length])
        print(dp[n])
        """, ("if length <= total:", "if length < total:"), "2 1 2 3\n",
        ["7 2 2 2", "0 1 1 1", "1 1 1 4001"], family="dynamic_programming"),
    "698A": case("698A", vacation, vacation_oracle, """
        input()
        rest, contest, gym = 0, 1000, 1000
        for day in map(int,input().split()):
            rest, contest, gym = (
                min(rest,contest,gym)+1,
                min(rest,gym) if day & 1 else 1000,
                min(rest,contest) if day & 2 else 1000,
            )
        print(min(rest,contest,gym))
        """, ("min(rest,gym)", "min(rest,gym,contest)"), "2\n1 1\n",
        ["0", "1\n4", "2\n1"], family="dynamic_programming"),
    "474D": case("474D", flowers, flower_oracle, """
        q, k = map(int,input().split())
        queries = [tuple(map(int,input().split())) for i in range(q)]
        cap = max(b for a,b in queries)
        mod = 10**9+7
        ways, prefix = [1]+[0]*cap, [0]*(cap+1)
        for i in range(1,cap+1):
            ways[i] = (ways[i-1]+(ways[i-k] if i>=k else 0)) % mod
            prefix[i] = (prefix[i-1]+ways[i]) % mod
        for a,b in queries:
            print((prefix[b]-prefix[a-1])%mod)
        """, ("prefix[a-1]", "prefix[a]"), "1 2\n1 1\n",
        ["1 0\n1 1", "1 1\n2 1", "2 1\n1 1"], family="dynamic_programming"),
    "706C": case("706C", reversal, reversal_oracle, """
        n = int(input())
        cost = list(map(int,input().split()))
        words = [input() for _ in range(n)]
        previous = (words[0],words[0][::-1])
        dp = [0,cost[0]]
        for i in range(1,n):
            current = (words[i],words[i][::-1])
            nxt = [float('inf')]*2
            for a in range(2):
                for b in range(2):
                    if current[b] >= previous[a]:
                        nxt[b] = min(nxt[b], dp[a]+(cost[i] if b else 0))
            previous, dp = current, nxt
        best = min(dp)
        print(best if best < float('inf') else -1)
        """, ("current[b] >= previous[a]", "current[b] > previous[a]"), "2\n1 1\na\na\n",
        ["1\n0\na","2\n0 -1\na\nb","2\n0 0\nA\nb"], family="dynamic_programming"),
    "431C": case("431C", tree, tree_oracle, """
        n,k,d = map(int,input().split())
        mod = 10**9+7
        dp = [[0,0] for _ in range(n+1)]
        dp[0][0] = 1
        for total in range(1,n+1):
            for edge in range(1,min(k,total)+1):
                for used in (0,1):
                    target = used or int(edge >= d)
                    dp[total][target] = (dp[total][target]+dp[total-edge][used])%mod
        print(dp[n][1])
        """, ("edge >= d", "edge > d"), "1 1 1\n",
        ["0 1 1","1 1 2","1 101 1"],family="dynamic_programming"),
    "414B": case("414B", divisors, divisors_oracle, """
        n,k = map(int,input().split())
        mod = 10**9+7
        dp = [0]+[1]*n
        for _ in range(k-1):
            nxt = [0]*(n+1)
            for value in range(1,n+1):
                for multiple in range(value,n+1,value):
                    nxt[multiple] = (nxt[multiple]+dp[value])%mod
            dp = nxt
        print(sum(dp)%mod)
        """, ("range(value,n+1,value)", "range(2*value,n+1,value)"), "1 2\n",
        ["0 1","1 0","2001 1"],family="dynamic_programming"),
}
