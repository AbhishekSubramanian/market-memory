"""Optional local browser smoke test. Run from the repository root."""
from pathlib import Path
import re
import os
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not page.locator(".amount").evaluate_all(
        "items => items.some(item => item.scrollWidth > item.clientWidth + 1)")


def app(page, url):
    page.goto(url)
    status = page.locator("#status")
    expect(status).to_have_text("The screen flips")
    expect(page.locator("#before .amount")).to_have_text("$11.89")
    expect(page.locator("#latest .amount")).to_have_text("$2.97")
    expect(page.locator("#timeline a")).to_have_count(3)
    fits(page)
    page.fill("#cutoff", "2019-10-31")
    expect(status).to_have_text("No earlier value")
    expect(page.locator("#timeline")).to_contain_text("Same day · excluded")
    page.locator("#timeline button").first.click()
    expect(status).to_have_text("The screen flips")
    page.fill("#threshold", "2.97")
    expect(status).to_have_text("Same result, different values")
    page.select_option("#op", "gt")
    expect(status).to_have_text("The screen flips")
    page.locator("#timeline button").last.click()
    expect(status).to_have_text("No later filing")
    page.click("#reset")
    expect(status).to_have_text("The screen flips")
    page.select_option("#period", index=1)
    expect(page.locator("#before .amount")).to_have_text("$3.03")
    page.select_option("#metric", index=1)
    expect(page.locator("#latest .amount")).to_have_text("$13,686,000,000")
    page.select_option("#period", index=0)
    expect(page.locator("#before .amount")).to_have_text("$55,256,000,000")
    expect(status).to_have_text("Same result")
    fits(page)
    page.fill("#threshold", "NaN")
    expect(page.locator("#error")).to_be_visible()
    expect(page.locator("#result")).to_be_hidden()
    page.click("#reset")
    expect(status).to_have_text("The screen flips")


def explainer(page):
    page.goto(Path("release.html").resolve().as_uri())
    headline = page.locator("#headline")
    expect(headline).to_have_text("The answer flips.")
    expect(page.locator(".receipt a")).to_have_count(3)
    expect(page.locator("#before")).to_have_text("$11.89")
    expect(page.locator("#after")).to_have_text("$2.97")
    fits(page)
    page.select_option("#when", "2019-10-31")
    expect(headline).to_have_text("No earlier report.")
    page.select_option("#when", "2020-10-30")
    expect(headline).to_have_text("The answer flips.")
    page.select_option("#when", "2020-10-31")
    expect(headline).to_have_text("The two figures match.")
    page.select_option("#when", "2021-10-30")
    expect(headline).to_have_text("All three filings count.")
    page.click("#reset")
    for cents, title in [("297", "Both figures pass."), ("298", "The answer flips."),
                         ("1189", "The answer flips."), ("1190", "Both figures fail.")]:
        page.fill("#limit", cents)
        expect(headline).to_have_text(title)
    page.click("#reset")
    expect(page.locator("#amount")).to_have_text("$5.00")
    page.click("summary")
    expect(page.locator("details p").first).to_be_visible()
    fits(page)


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        process = subprocess.Popen([sys.executable, "-m", "market_memory", "--port", "0"],
                                   stdout=subprocess.PIPE, text=True)
        try:
            url = re.search(r"http://\S+", process.stdout.readline())[0]
            for width in [320, 390, 768, 1280]:
                page = browser.new_page(viewport={"width": width, "height": 900})
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                app(page, url)
                page.context.set_offline(True)
                explainer(page)
                assert not errors, errors
                print(f"App and offline explainer interactions and layout passed at {width}px")
                page.close()
        finally:
            process.terminate()
            process.wait(timeout=5)
            browser.close()


if __name__ == "__main__":
    main()
