"""Live browser regression for required word groups and length capacity.

Uses isolated stores and does not publish to the operator's catalog.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright
from verify_browser import available_browser

ROOT = Path(__file__).resolve().parents[1]
REFERENCES={
    "208A":"s=input()\nprint(' '.join(w for w in s.split('WUB') if w))\n",
    "677A":"n,h=map(int,input().split())\na=list(map(int,input().split()))\nprint(n+sum(x>h for x in a))\n",
    "96A":"s=input().strip()\nprint('YES' if '0'*7 in s or '1'*7 in s else 'NO')\n",
    "281A":"s=input()\nprint(s[0].upper()+s[1:])\n"
}
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--intake", type=Path, required=True)
    args=parser.parse_args()
    problem=args.intake.stem
    assert problem in REFERENCES
    if problem=="96A":
        field,key,value="s","required_groups",["0","1"]
        stdin="0"*99+"1";expected="YES";bad="0000000"
    elif problem=="208A":
        field,key,value="s","exclude_repeated_token","WUB"
        stdin="WUB"*66+"AB";expected="AB";bad="WUBWUB"
    elif problem=="677A":
        field,key,value="a","max_from_factor",2
        stdin="1000 1000\n"+" ".join(["2000"]*1000);expected="2000";bad="2 3\n1 7"
    else:
        field,key,value="s","max",1000
        stdin="a"+"B"*999;expected="A"+"B"*999;bad="a"*1001
    imported=json.loads(args.intake.read_text(encoding="utf-8"))
    statement=imported["statement"]
    samples=imported["samples"]
    sample=samples[0]
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    env={**os.environ,"PYTHONPATH":os.pathsep.join([str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]),
         "ALGOXRAY_V4_IMAGE":args.image,"ALGOXRAY_V4_PACKAGE_STORE":str(out/"packages"),
         "ALGOXRAY_V4_PREPARATION_STORE":str(out/"preparation"),"ALGOXRAY_V4_REPAIR_STORE":str(out/"repairs")}
    errors=[]
    with (out/"server.log").open("w",encoding="utf-8") as log:
        server=subprocess.Popen([sys.executable,"-m","algoxray.cli","serve","--port",str(port)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(80):
                try:
                    with urllib.request.urlopen(base+"/api/health",timeout=1) as response:
                        if response.status==200:break
                except OSError:
                    if server.poll() is not None:raise RuntimeError("Test server failed")
                    time.sleep(.25)
            else:raise RuntimeError("Test server did not start")
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=available_browser(),headless=True)
                page=browser.new_page(viewport={"width":1360,"height":950})
                page.on("pageerror",lambda error:errors.append(str(error)))
                page.goto(base+"/v4")
                page.locator("#ux-tab-author").click()
                page.locator("#statement").fill(statement)
                page.locator("#manual-samples").evaluate("(el,value)=>{el.value=JSON.stringify(value);el.dispatchEvent(new Event('input',{bubbles:true}));}",samples)
                page.locator("#draft-schema").evaluate("(el)=>{el.value='3';el.dispatchEvent(new Event('change',{bubbles:true}));}")
                print("Starting real local model draft",flush=True)
                with page.expect_response(lambda r:"/api/v4/problem-engine/draft" in r.url,timeout=180000) as result:
                    page.locator("#draft").click()
                response=result.value
                data=response.json()
                (out/"draft.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
                assert response.status==200,data
                assert data["compiler"]["status"]=="draft_validated",data
                assert next(f for f in data["manifest"]["fields"] if f["name"]==field)[key]==value
                assert data["constraint_review"]["uncited_attributes"]==[]
                page.wait_for_function("()=>!busy && JSON.parse(document.getElementById('package').value).manifest.fields.length==="+str(3 if problem=="677A" else 1),timeout=15000)
                page.locator("#ux-author-step-1").click()
                ref=page.locator("#ux-reference-source")
                expect(ref).to_be_visible()
                rows=page.locator("#ux-control-form-list .ux-human-test")
                page.wait_for_function("()=>document.querySelectorAll('#ux-control-form-list .ux-human-test').length>=2")
                assert rows.nth(0).locator("textarea").nth(0).input_value().strip()==sample["stdin"].strip()
                ref.fill(REFERENCES[problem])
                assert rows.nth(1).locator("textarea").nth(0).input_value().strip()==samples[1]["stdin"].strip()
                assert rows.nth(1).locator("textarea").nth(1).input_value().strip()==samples[1]["stdout"].strip()
                # Both original input/output pairs are automatically populated.
                # Save a large, independently computed boundary test instead
                # of sample two, without touching the production catalog.
                rows.nth(1).locator("textarea").nth(0).fill(stdin)
                rows.nth(1).locator("textarea").nth(1).fill(expected)
                with page.expect_response(lambda r:"/packages/draft/preflight" in r.url,timeout=15000) as saved:
                    page.locator("#ux-save-controls").click()
                assert saved.value.status==200,saved.value.text()
                expect(page.locator("#ux-control-form-status")).to_contain_text("حُفظت")
                pkg=json.loads(page.locator("#package").input_value())
                assert pkg["controls"][1]["expected"]==expected
                assert pkg["controls"][0]["expected"]==sample["stdout"].strip()
                assert not list((out/"packages").glob("*.json"))
                # Invalid input must identify the row and not overwrite the saved draft.
                rows.nth(1).locator("textarea").nth(0).fill(bad)
                page.locator("#ux-save-controls").click()
                expect(page.locator("#ux-control-form-status")).to_contain_text("الاختبار 2")
                assert json.loads(page.locator("#package").input_value())==pkg
                rows.nth(1).locator("textarea").nth(0).fill(stdin)
                page.locator("#ux-save-controls").click()
                expect(page.locator("#ux-control-form-status")).to_contain_text("حُفظت")
                page.locator("#ux-author-step-2").click()
                expect(page.locator("#deep-prepare-start")).to_be_visible()
                # Explicit operator approval, real isolated reference execution.
                token=page.request.get(base+"/api/session").json()["custom_code_token"]
                approval=page.request.post(base+"/api/v4/packages/approve",headers={"X-AlgoXRay-Token":token},data={"package":pkg,"owner_reviewed":True},timeout=60000)
                report={"draft_status":response.status,"domain_key":key,"domain_value":value,
                        "problem":problem,"sample_prefill":True,
                        "invalid_row_rejected":True,"approval_status":approval.status,
                        "approval":approval.json(),"browser_errors":errors}
                (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
                assert approval.status==200 and approval.json()["status"]=="approved_by_owner",report
                assert not errors,errors
                page.screenshot(path=str(out/"operator.png"),full_page=True)
                browser.close()
                print("LIVE AUTHORING VERIFIED:",problem,"valid boundary, invalid input rejected, sample prefill, owner approval",flush=True)
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()

if __name__=="__main__":main()
