"""Check the student hint against a real failing execution and contradictory AI text."""
import argparse
import json
import uuid
from playwright.sync_api import sync_playwright,expect
from verify_browser import available_browser

SOURCE="t = int(input())\n\nfor _ in range(t):\n    s = input().strip()\n\n    if len(s) < 10:\n        print(s)\n    else:\n        print(f'{s[0]}{len(s) - 2}{s[-1]}')\n"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8014")
    args=parser.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=available_browser(),headless=True)
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        entries=page.request.get(args.url+"/api/v4/catalog").json()
        problem=next(p for p in entries if p["code"]=="71A")
        page.goto(args.url+"/v4/catalog")
        expect(page.locator("#problem")).not_to_have_value("")
        result=page.request.post(args.url+"/api/v4/catalog/analyze",data={
            "problem_id":problem["id"],"package_key":problem["key"],"source":SOURCE,
            "analysis_id":uuid.uuid4().hex,"mode":"trace","stdin":"1\nabcdefghij\n","use_ai":False},timeout=90000)
        assert result.ok,result.text()
        data=result.json()
        assert data["status"]=="observed_mismatch",data["status"]
        assert data["witness"]["student"]["stdout"].strip()=="a8j"
        assert data["witness"]["reference"]["stdout"].strip()=="abcdefghij"
        check=page.evaluate("""data=>{const h=boundaryHint(data,data.witness);
           return {hint:h, accepted:boundaryHint({...data,status:'no_witness_found'},data.witness),
           noTrace:boundaryHint(data,{...data.witness,trace:{events:[]}}),
           semantic:boundaryHint(data,{...data.witness,judgment:{status:'rejected',reference_output_is_example:true}})};
        }""",data)
        assert check["hint"],check
        assert check["hint"]["line"]==6,check
        assert "len(s) = 10" in check["hint"]["text"]
        assert "a8j" in check["hint"]["text"]
        assert not any(check[k] for k in ("accepted","noTrace","semantic"))
        data["ai"]={"status":"ok","suggestions":[{"text":"contradictory invented diagnosis","line":6,"event_ids":[data["witness"]["trace"]["events"][check["hint"]["index"]]["event_id"]]}]}
        page.evaluate("data=>render(data,'trace')",data)
        page.locator("#tab-hints").click()
        expect(page.locator("#hint-list")).to_contain_text("len(s) = 10")
        expect(page.locator("#hint-list")).to_contain_text("a8j")
        expect(page.locator("#ai-hints")).not_to_contain_text("contradictory invented diagnosis")
        page.locator("#hint-list button").first.click()
        expect(page.locator("#tab-trace")).to_have_attribute("aria-selected","true")
        assert not errors,errors
        print(json.dumps(check,ensure_ascii=True),flush=True)
        print("real counterexample, trace navigation, contradictory model suppression verified",flush=True)
        browser.close()
if __name__=="__main__":main()
