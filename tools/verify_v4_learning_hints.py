"""Live learning-hints regression against published 71A; read-only catalog."""
import argparse,json,time,uuid
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from verify_browser import available_browser

SOURCE="t = int(input())\n\nfor _ in range(t):\n    s = input().strip()\n\n    if len(s) < 10:\n        print(s)\n    else:\n        print(f'{s[0]}{len(s) - 2}{s[-1]}')\n"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8014")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=available_browser(),headless=True)
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        entries=page.request.get(args.url+"/api/v4/catalog").json()
        problem=next(p for p in entries if p["code"]=="71A")
        page.goto(args.url+"/v4/catalog")
        expect(page.locator("#problem")).not_to_have_value("")
        body={"problem_id":problem["id"],"package_key":problem["key"],"source":SOURCE,
              "analysis_id":uuid.uuid4().hex,"mode":"search","model":"qwen2.5-coder:7b","use_ai":True,"defer_ai":True}
        started=time.monotonic()
        response=page.request.post(args.url+"/api/v4/catalog/learning/analyze",data=body,timeout=180000)
        assert response.ok,response.text()
        data=response.json()
        assert data["status"]=="observed_mismatch",data["status"]
        assert data["search"]["prepared_suite"]
        assert data["witness"]["student"]["stdout"].strip()=="a8j"
        assert data["witness"]["reference"]["stdout"].strip()=="abcdefghij"
        assert data["ai"]["status"]=="pending"
        assert any(h["line"]==6 for h in data["learning_hints"] if "line" in h)
        print("Prepared suite still valid; original witness confirmed",flush=True)
        result=page.request.post(args.url+"/api/v4/catalog/learning/explain",data={"key":data["explanation_key"]},timeout=180000)
        assert result.ok,result.text()
        explanation=result.json()
        report={"analysis_status":data["status"],"prepared_suite":data["search"]["prepared_suite"],
                "witness":data["witness"]["stdin"],"ai":explanation,"seconds":round(time.monotonic()-started,2)}
        (args.output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
        print(json.dumps(report,ensure_ascii=True),flush=True)
        assert explanation["status"]=="ok",explanation
        data["ai"]=explanation
        page.evaluate("data=>render(data,'search')",data)
        page.locator("#tab-hints").click()
        for _ in range(4):
            if page.locator("#next-hint").is_visible():page.locator("#next-hint").click()
        expect(page.locator("#hint-list li")).to_have_count(5)
        assert explanation["learning_hints"][-1]["authority"]=="witness_verified",explanation
        assert not errors,errors
        page.screenshot(path=str(args.output/"hints.png"),full_page=True)
        browser.close()
        print("Live model, verified witness edit, five progressive hints, browser verified",flush=True)
if __name__=="__main__":main()
