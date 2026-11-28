# Catalog acceptance evidence

The browser rehearsal and paired development pilot used `10708a2d73b4be0d420dff3534e7c5de75a61247` with the dedicated Docker worker `sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107`. The browser command used a two-unit difference in its authored 1,000-position case. A one-unit difference is tolerated when the expected radius is one billion. The corrected verification script is stored on the branch.

| Evidence | Result |
|---|---|
| [Browser run reports](catalog-runs.json) | Two catalog problems, legal input validation, a witness reduced from 1,000 positions to one, recorded truncation, and twelve named checks on a corrected submission |
| [Live rehearsal](catalog-live-recording.webm) | Recorded browser workflow on the release engine, from fresh submission through the correction checks |
| [Paired development pilot](catalog-pilot.jsonl) | Four of four authored bugs revealed by the catalog arm, three of four by the conditional uniform arm, and zero false alarms in two correct programs per arm |
| [Follow-up measurements](catalog-followups.json) | Four authored mutations detected. The scalar boundary probe recorded both outcomes of its supported guard |

On `4f366c5c6e59a43b9bfaeae094c111f5d9dc3e65`, all 324 tests passed in Rider with Python 3.12.10. The same tests passed on an independent, clean source archive. The wheel build succeeded. The loopback catalog returned distinct results for a syntax error, a timeout, and an in-flight cancellation.

A separate size-dependent fault on the release worker produced run `de94ddf8c5ab4e9c86607b2afcd2ef0c`. It started at 1,000 positions and preserved the fault at 909 positions when the reduction budget expired, after 62 total worker calls. The following submission adds two units to the otherwise correct answer once at least 900 positions are present. Run it with the catalog search defaults on CF492B.

```python
n, l = map(int, input().split())
a = sorted(map(int, input().split()))
r = max(a[0], l - a[-1], max((b - x for x, b in zip(a, a[1:])), default=0) / 2)
print(r + 2 * (n >= 900))
```

The measurements are development evidence for curated, authored submissions. The independent held-out study requires a reviewed and frozen dataset.
