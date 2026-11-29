"""Live local-model and browser regression for repeated-word authoring.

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
STATEMENT = ("Input The first line contains an integer n (1 ≤ n ≤ 100). "
             "Each of the following n lines contains one word. All the words consist of "
             "lowercase Latin letters and possess the lengths of from 1 to 100 characters. "
             "Output Print n lines, abbreviating words longer than 10 characters as first letter, "
             "number of interior letters, and last letter.")
SAMPLE = {"stdin":"4\nword\nlocalization\ninternationalization\npneumonoultramicroscopicsilicovolcanoconiosis\n",
          "stdout":"word\nl10n\ni18n\np43s\n"}
REFERENCE = ("n = int(input())\nfor _ in range(n):\n    w = input()\n"
             "    print(w if len(w) <= 10 else w[0] + str(len(w)-2) + w[-1])\n")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", required=True)
    args=parser.parse_args()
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
                page.locator("#statement").fill(STATEMENT)
                page.locator("#manual-samples").evaluate("(el,value)=>{el.value=JSON.stringify(value);el.dispatchEvent(new Event('input',{bubbles:true}));}",[SAMPLE])
                page.locator("#draft-schema").evaluate("(el)=>{el.value='2';el.dispatchEvent(new Event('change',{bubbles:true}));}")
                print("Starting real local model draft",flush=True)
                with page.expect_response(lambda r:"/api/v4/packages/draft" in r.url,timeout=180000) as result:
                    page.locator("#draft").click()
                response=result.value
                data=response.json()
                (out/"draft.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
                assert response.status==200,data
                assert data["manifest"]["repeat"]=={"min":1,"max":100},data["manifest"]
                assert data["constraint_review"]["uncited_attributes"]==[]
                page.wait_for_function("()=>!busy && JSON.parse(document.getElementById('package').value).manifest.repeat.max===100",timeout=15000)
                page.locator("#ux-author-step-1").click()
                ref=page.locator("#ux-reference-source")
                expect(ref).to_be_visible()
                rows=page.locator("#ux-control-form-list .ux-human-test")
                expect(rows).to_have_count(2)
                assert rows.nth(0).locator("textarea").nth(0).input_value().strip()==SAMPLE["stdin"].strip()
                ref.fill(REFERENCE)
                rows.nth(0).locator("textarea").nth(0).fill("\n  4  \n word \n localization \n internationalization \n pneumonoultramicroscopicsilicovolcanoconiosis \n\n")
                rows.nth(0).locator("textarea").nth(1).fill("\n "+SAMPLE["stdout"]+"\n")
                words=["a","abcdefghij","abcdefghijk","z"*100]*25
                stdin="100\n"+"\n".join(words)+"\n"
                stdout="\n".join(w if len(w)<=10 else w[0]+str(len(w)-2)+w[-1] for w in words)
                rows.nth(1).locator("textarea").nth(0).fill(stdin)
                rows.nth(1).locator("textarea").nth(1).fill(stdout)
                with page.expect_response(lambda r:"/packages/draft/preflight" in r.url,timeout=15000) as saved:
                    page.locator("#ux-save-controls").click()
                assert saved.value.status==200,saved.value.text()
                expect(page.locator("#ux-control-form-status")).to_contain_text("حُفظت")
                pkg=json.loads(page.locator("#package").input_value())
                assert [c["case"]["t"] for c in pkg["controls"]]==[4,100]
                assert pkg["controls"][0]["expected"]==SAMPLE["stdout"].strip()
                assert not list((out/"packages").glob("*.json"))
                # Invalid input must identify the row and not overwrite the saved draft.
                rows.nth(1).locator("textarea").nth(0).fill("101\nword")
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
                report={"draft_status":response.status,"repeat":data["manifest"]["repeat"],
                        "saved_case_counts":[4,100],"sample_prefill":True,"whitespace_normalized":True,
                        "invalid_row_rejected":True,"approval_status":approval.status,
                        "approval":approval.json(),"browser_errors":errors}
                (out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
                assert approval.status==200 and approval.json()["status"]=="approved_by_owner",report
                assert not errors,errors
                page.screenshot(path=str(out/"operator.png"),full_page=True)
                browser.close()
                print("LIVE AUTHORING VERIFIED: 4 and 100 cases, whitespace, sample, owner approval",flush=True)
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill();server.wait()

if __name__=="__main__":main()
