"""Opt-in V3 live draft regression on captured real problem sources.

Read-only: no reference execution, approval, preparation or catalog writes.
"""
import argparse,json,time,urllib.request,urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from verify_browser import available_browser

def request(base,path,body=None,token=None):
    headers={"Content-Type":"application/json"}
    if token:headers["X-AlgoXRay-Token"]=token
    req=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=195) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as exc:return exc.code,json.load(exc)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",default="http://127.0.0.1:8015")
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    _,session=request(args.base,"/api/session")
    token=session["custom_code_token"]
    results=[]
    for source in sorted(args.sources.glob("*.json")):
        captured=json.loads(source.read_text(encoding="utf-8"))
        body={"statement":captured["statement"],"intake":captured["intake"],"schema_version":2,"model":"qwen2.5-coder:7b"}
        started=time.monotonic()
        print("start",source.stem,flush=True)
        status,r=request(args.base,"/api/v4/problem-engine/draft",body,token)
        (args.output/(source.stem+".json")).write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding="utf-8")
        result={"source":source.stem,"http":status,"seconds":round(time.monotonic()-started,2),
                "compiler_status":r.get("compiler",{}).get("status"),"sample_count":r.get("compiler",{}).get("sample_count"),
                "attempt_history":r.get("compiler",{}).get("history",[]),"repeat":r.get("manifest",{}).get("repeat"),
                "blockers":r.get("compiler",{}).get("blockers",[])}
        if status!=200:result["error"]=r
        results.append(result)
        print(json.dumps(result,ensure_ascii=True),flush=True)
        (args.output/"report.json").write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf-8")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=available_browser(),headless=True)
        page=browser.new_page();errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(args.base+"/v4")
        page.locator("#ux-tab-author").click()
        assert page.locator("#draft-schema").input_value()=="3"
        assert page.locator("#draft-schema option[value='2']").count()==1
        assert not errors,errors
        browser.close()
    print("browser: V3 and legacy V2 selectable; zero page errors",flush=True)

if __name__=="__main__":main()
