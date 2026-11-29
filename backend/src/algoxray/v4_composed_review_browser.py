"""Read-only, offline HTML projection for a validated private composed review.

No approval, storage or catalog endpoint. All untrusted source text is escaped.
The original package and the report must be verified together before rendering.
"""
import json
from html import escape
from .v4_composed_review import validate_review_report

_CLAIM_STATUS = {
    "pending_semantic_review": "Quotation matched; semantic review pending",
    "missing_or_unmatched_evidence": "Missing or unmatched evidence",
}
_QUOTE_STATUS = {
    "ambiguous_quote": "Ambiguous quotation",
    "quote_not_in_section": "Quotation not found in required section",
    "literal_unmatched_requires_review": "Numeric literal not matched; review required",
    "literal_present_requires_semantic_review": "Numeric literal present; semantic review required",
    "quote_present_requires_semantic_review": "Exact quotation present; semantic review required",
}
_STYLE = """
*{box-sizing:border-box}body{font:16px/1.5 system-ui,sans-serif;color:#17283a;background:#f6f8fb;margin:0}
main{max-width:1120px;margin:auto;padding:28px 20px 48px}h1{font-size:1.75rem;line-height:1.2;margin:.25em 0}
h2{font-size:1.2rem;margin-top:1.4em}h3{font-size:1rem;margin:.25em 0}
p{margin:.5em 0}header,section,article{min-width:0}section,.claim{background:white;border:1px solid #d8e0e8;border-radius:10px;padding:16px;margin:12px 0}
.warning{border-left:4px solid #9c5a13;background:#fff7e9;padding:12px;color:#653a0c}
.layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:16px;align-items:start}
pre,code{font: .85rem/1.55 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{background:#eef2f6;padding:12px;border-radius:5px;margin:.5em 0}
.claim{margin:8px 0;padding:12px}.claim.missing{border-left:4px solid #9c5a13}
blockquote{margin:8px 0;padding:8px 12px;border-left:2px solid #aab7c5;white-space:pre-wrap;overflow-wrap:anywhere}
small,.muted{color:#45576a}a{color:#174b87}summary{cursor:pointer;font-weight:600}
@media(max-width:720px){main{padding:16px 12px}.layout{display:block}}
"""

def _e(value):
    return escape(str(value), quote=True)

def _json(value):
    return _e(json.dumps(value, ensure_ascii=False, separators=(", ", ": ")))

def _claim(row, index):
    missing = row["status"] == "missing_or_unmatched_evidence"
    parts = [f'<article id="claim-{index}" class="claim{" missing" if missing else ""}">',
             f'<h3>{_e(row["kind"].replace("_", " ").title())}</h3>',
             f'<p><code>{_e(row["path"])}</code></p>',
             f'<p>Required value: <code>{_json(row["value"])}</code></p>',
             f'<p class="claim-status">{_e(_CLAIM_STATUS[row["status"]])}</p>']
    if not row["quotations"]:
        parts.append('<p class="muted">No source quotation supplied.</p>')
    for quote in row["quotations"]:
        parts.append(f'<blockquote>{_e(quote["quote"])}</blockquote>')
        span = ("; source characters " + str(quote["start"]) + "-" + str(quote["end"])
                if quote["start"] is not None else "")
        parts.append(f'<small>{_e(_QUOTE_STATUS[quote["status"]] + span)}</small>')
    parts.append("</article>")
    return "".join(parts)

def render_review_html(package, report):
    """Render only the server-recomputed report; reject stale or altered evidence."""
    checked = validate_review_report(package, report)
    manifest = package["manifest"]
    missing = set(checked["missing_evidence"])
    claims = checked["claims"]
    title = _e(manifest["title"])
    body = [
        '<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        f'<title>Private constraint review - {title}</title><style>{_STYLE}</style></head><body><main>',
        '<header><p class="muted">AlgoXRay / Private composed constraint review</p>',
        f'<h1>{title}</h1><p>Problem ID: <code>{_e(manifest["id"])}</code></p>',
        '<p class="warning" id="review-scope">Semantic review is mandatory. Public admission is disabled. '
        'A matched quotation is not proof of mathematical correctness or owner approval.</p></header>',
        '<section id="review-summary"><h2>Evidence summary</h2>',
        f'<p><strong>{len(claims)}</strong> claims; <strong>{len(missing)}</strong> missing or unmatched; '
        f'<strong>{len(claims)-len(missing)}</strong> matched quotations still requiring semantic review.</p>',
        f'<p>Output policy: <code>{_e(checked["output_policy"])}</code></p>',
        '<details><summary>Immutable evidence identities</summary>',
        f'<p>Package: <code>{_e(checked["package_sha256"])}</code></p>',
        f'<p>Statement: <code>{_e(checked["statement_sha256"])}</code></p>',
        f'<p>Grammar: <code>{_e(checked["grammar_sha256"])}</code></p></details>',
        '<h3>Missing evidence</h3>',
    ]
    if missing:
        body.append('<ul id="missing-evidence">')
        body.extend(f'<li><a href="#claim-{i}"><code>{_e(row["path"])}</code></a></li>'
                    for i,row in enumerate(claims) if row["path"] in missing)
        body.append("</ul>")
    else:
        body.append('<p id="missing-evidence">No missing quotation matches. Semantic review remains required.</p>')
    body.append('</section><div class="layout"><div><section id="source"><h2>Captured source sections</h2>')
    for key in ("input", "output"):
        span = checked["sections"][key]
        body.append(f'<h3>{key.title()}</h3><pre>{_e(manifest["statement"][span["start"]:span["end"]])}</pre>')
    body.append('</section><section id="samples"><h2>Sample input observations</h2>')
    if not checked["samples"]:
        body.append('<p>No captured sample inputs.</p>')
    for sample in checked["samples"]:
        if sample["status"] == "input_roundtrip_only":
            label = "Input roundtrip only; expected output not verified"
        else:
            label = "Input rejected: " + sample.get("detail", "")
        body.append(f'<p>Sample {sample["index"]}: {_e(label)}</p>')
    body.append('</section></div><section id="claims"><h2>Constraint claims</h2>')
    for key in ("input", "output"):
        body.append(f'<h3>{key.title()} claims</h3>')
        body.extend(_claim(row,i) for i,row in enumerate(claims) if row["section"] == key)
    body.append('</section></div><section><h2>Limitations</h2><ul>')
    body.extend(f'<li>{_e(item)}</li>' for item in checked["limitations"])
    body.append('</ul><p>Read-only private artifact. No approval, publication, or reference execution action is available.</p></section></main></body></html>')
    return "".join(body)
