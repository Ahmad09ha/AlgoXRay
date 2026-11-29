"""Read-only live check and simulated publish response regression."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from verify_browser import available_browser

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8014")
    parser.add_argument("--job",required=True)
    args=parser.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=available_browser(),headless=True)
        def open_page(mock=False):
            page=browser.new_page()
            errors=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.add_init_script(f"sessionStorage.setItem('algoxray-preparation-job','{args.job}')")
            if mock:
                page.route("**/api/v4/catalog/publication/history",lambda route:route.fulfill(json={"revision":0,"current":None,"history":[]}))
            with page.expect_response(lambda r:"/api/v4/preparation/status" in r.url) as status:
                page.goto(args.url+"/v4")
            job=status.value.json()
            assert job["status"]=="completed"
            page.locator("#ux-tab-author").click()
            page.locator("#ux-author-step-2").click()
            return page,job,errors
        page,job,errors=open_page()
        expect(page.locator("#deep-publish-message")).to_contain_text("تم نشر المسألة بنجاح")
        expect(page.locator("#deep-prepare-publish")).to_be_disabled()
        expect(page.locator("#deep-publish-student")).to_be_visible()
        assert not errors,errors
        print("live persisted publication recognized, student link visible",flush=True)
        page.close()
        page,job,errors=open_page(mock=True)
        expect(page.locator("#deep-publish-message")).to_contain_text("لم تُنشر")
        page.route("**/api/v4/preparation/publish",lambda route:route.fulfill(status=409,json={"detail":"V4 busy"}))
        page.locator("#deep-prepare-reviewed").check()
        page.locator("#deep-prepare-publish").click()
        expect(page.locator("#deep-publish-message")).to_contain_text("تعذر نشر الحزمة")
        expect(page.locator("#deep-prepare-publish")).to_be_enabled()
        page.unroute("**/api/v4/preparation/publish")
        page.route("**/api/v4/preparation/publish",lambda route:route.fulfill(json={"status":"published","prepared_key":job["artifact_key"],"prepared_tests":job["tests"]}))
        page.locator("#deep-prepare-publish").click()
        expect(page.locator("#deep-publish-message")).to_contain_text("تم نشر المسألة بنجاح")
        expect(page.locator("#deep-publish-student")).to_be_visible()
        expect(page.locator("#deep-prepare-publish")).to_be_disabled()
        assert not errors,errors
        print("simulated failure/retry/success verified, no catalog writes",flush=True)
        browser.close()
if __name__=="__main__":main()
