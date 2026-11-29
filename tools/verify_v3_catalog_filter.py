"""Check real catalog filter transitions, including the empty result state."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",default="http://127.0.0.1:8014")
    p.add_argument("--candidate",action="store_true",help="Serve only the candidate catalog HTML/JS from this worktree")
    args=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        page=browser.new_page()
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        if args.candidate:
            page.route(args.base+"/v4/catalog",lambda r:r.fulfill(path=str(root/"web/v4-catalog.html"),content_type="text/html; charset=utf-8"))
            page.route("**/static/v4-catalog.js*",lambda r:r.fulfill(path=str(root/"web/static/v4-catalog.js"),content_type="application/javascript; charset=utf-8"))
        page.goto(args.base+"/v4/catalog",wait_until="domcontentloaded",timeout=30000)
        page.wait_for_function("document.querySelectorAll('#problem option').length>1 && !document.querySelector('#problem-tag').disabled")
        report=page.evaluate("""async()=>{
          const cat=await fetch('/api/v4/catalog').then(r=>r.json()),sel=document.querySelector('#problem'),tags=document.querySelector('#problem-tag'),search=document.querySelector('#problem-search');
          const key=s=>s.normalize('NFC').trim().toLowerCase(),fail=(x,m)=>{if(!x)throw Error(m)};
          fail(sel.value==='', 'Initial selection must not be Vanya or any other forced problem');
          fail(document.querySelector('#analyze').disabled,'Initial analyze must be disabled');
          let transitions=0;
          const values=Array.from(tags.options).map(x=>x.value);
          function check(tag,term){
            tags.value=tag;tags.dispatchEvent(new Event('change'));
            search.value=term;search.dispatchEvent(new Event('input'));
            const expected=cat.filter(p=>(!tag||p.tags.some(t=>key(t)===tag))&&[p.code,p.title,p.id,...p.tags].some(v=>v&&key(v).includes(key(term))));
            const actual=Array.from(sel.options).map(o=>o.value).filter(Boolean);
            fail(JSON.stringify(actual)===JSON.stringify(expected.map(p=>p.id)), 'Wrong options '+tag+' '+term);
            const p=cat.find(p=>p.id===sel.value);
            fail(expected.length?expected.some(x=>x.id===sel.value):sel.value==='', 'Wrong selected id '+tag);
            fail(expected.length?document.querySelector('#statement').textContent===p.statement:document.querySelector('#problem-link').hidden, 'Stale statement/link '+tag);
            fail(document.querySelector('#analyze').disabled===!expected.length, 'Incorrect analyze state');
            if(tag&&!cat.find(p=>p.id==='cf492b')?.tags.some(t=>key(t)===tag))fail(!actual.includes('cf492b'),'Vanya leaked into '+tag);
            transitions++;
          }
          for(const tag of [...values,...values.slice().reverse()]){
             check(tag,'');check(tag,'__no_such_problem__');check(tag,'');
             check(tag,'vanya');check(tag,'');
          }
          return {problems:cat.length,tags:values.length-1,transitions};
        }""")
        assert not errors,errors
        print(report)
        browser.close()
if __name__=="__main__":main()
