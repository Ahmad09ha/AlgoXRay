# Step 3.5 hybrid rerun (owner decision 2026-11-30), from a frozen copy.
#   A: all 18 held-out problems on local Qwen 7B (re-imported statements, 445B with operator formula text)
#   B: problems that stop at understanding again with Groq gpt-oss-120b for understanding only
#      (statement + samples); preparation and hints stay on local Qwen 7B. Local cap 20/day/model.
param([string]$Src, [string]$Runs = 'D:/icips-dynamic-runs', [string]$Image = 'sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107')
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONPATH = "$Src/backend/src"; $env:ALGOXRAY_SRC = $env:PYTHONPATH
$py = 'D:/icips-v4/.venv/Scripts/python.exe'; $tool = "$Src/tools/verify_dynamic_journey.py"
$common = @('--cache', "$Runs/sources", '--statement-source', "$Runs/sources-35", '--image', $Image, '--parallel', '1')
foreach ($set in 'graph', 'de05') {
    & $py $tool --set $set --output "$Runs/$set-35" @common > "$Runs/$set-35.txt" 2> "$Runs/$set-35.err"
}
'local' | Set-Content "$Runs/run35-local.done"
$ids = (& $py "$Src/tools/stopped_ids.py" "$Runs/graph-35" "$Runs/de05-35").Trim()
$ids | Set-Content "$Runs/run35-cloud-ids.txt"
if ($ids) {
    & $py $tool --only ($ids -split ' ') --output "$Runs/cloud-35" @common --understanding-model 'openai/gpt-oss-120b' --cloud-consent --understanding-interval 20 > "$Runs/cloud-35.txt" 2> "$Runs/cloud-35.err"
}
'done' | Set-Content "$Runs/run35.done"
