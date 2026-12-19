"""Browser UAT. Prefer scripts/run_uat.py for an isolated temporary workspace."""

import io
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = os.getenv("REPOATLAS_URL", "http://127.0.0.1:8010")


def main():
    results, errors = [], []

    def passed(name):
        results.append({"case": name, "status": "passed"})

    report_path = ROOT / "artifacts" / "uat-results.json"
    report_path.parent.mkdir(exist_ok=True)
    try:
        with sync_playwright() as p:
            channel = os.getenv("BROWSER_CHANNEL", "msedge")
            browser = p.chromium.launch(
                headless=True, **({"channel": channel} if channel != "chromium" else {})
            )
            page = browser.new_page(viewport={"width": 1440, "height": 1100}, device_scale_factor=1)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(BASE)
            expect(page.locator("#mode-label")).to_have_text("Evidence-only mode")
            passed("Application loads with truthful offline-mode label")
            if page.locator(".repo-item").count() == 0:
                page.locator("#question").fill("Where is the configuration?")
                page.locator("#ask-button").click()
                expect(page.locator("#connect-dialog")).to_be_visible()
                page.locator("#close-dialog").click()
                passed("Empty workspace guides the user to connect a repository")
            page.locator("#demo-button").click()
            expect(page.locator("#repo-name")).to_have_text("atlas-shop", timeout=30000)
            expect(page.locator("#stat-files")).to_have_text("8")
            expect(page.locator("#ask-button")).to_be_enabled()
            passed("Demo imports and shows accurate repository statistics")
            page.locator("#demo-button").click()
            expect(page.locator("#ask-button")).to_be_enabled()
            expect(page.locator(".repo-item")).to_have_count(1)
            passed("Repeated demo import does not duplicate the snapshot")
            page.locator("#toast").evaluate("node => node.hidden = true")
            page.screenshot(path=str(ROOT / "artifacts" / "desktop.png"), full_page=True)
            page.locator("[data-question]").nth(1).click()
            expect(page.locator("#question")).to_have_value(
                "How does calculate_total apply discounts and delivery charges?"
            )
            page.locator("#question").press("Enter")
            expect(page.locator("#answer-text")).to_contain_text("Evidence-only mode")
            passed("Suggested question and Enter submission return cited evidence")
            page.locator(".citation-link").first.click()
            expect(page.locator("#source-path")).to_have_text("shop/pricing.py")
            expect(page.locator("#source-code .highlight").first).to_be_visible()
            passed("Citation opens the correct file with highlighted source lines")
            page.screenshot(path=str(ROOT / "artifacts" / "investigation.png"), full_page=True)
            with page.expect_download() as download:
                page.locator("#export-answer").click()
            export = Path(download.value.path()).read_text(encoding="utf-8")
            assert "shop/pricing.py" in export and "evidence-only" in export and "bundled-v1" in export
            passed("Markdown export contains source paths, mode, and snapshot")
            page.locator('[data-tab="explore"]').click()
            page.locator("#file-filter").fill("orders")
            expect(page.locator("#file-list button")).to_have_count(1)
            page.locator("#file-list button").first.click()
            expect(page.locator("#explorer-content")).to_contain_text("class OrderService")
            page.locator("#file-filter").fill("no-file-matches")
            expect(page.locator("#file-list")).to_contain_text("No files match")
            passed("Source explorer filters files and handles no matches")
            page.locator('[data-tab="graph"]').click()
            page.locator("#graph-focus").select_option("shop/orders.py")
            expect(page.locator("#graph-details")).to_contain_text("shop/pricing.py")
            page.locator("#graph-details button", has_text="shop/pricing.py").click()
            expect(page.locator("#graph-focus")).to_have_value("shop/pricing.py")
            passed("Dependency graph focus and reverse dependencies work")
            page.locator('[data-tab="evaluation"]').click()
            expect(page.locator("#evaluation-content tbody tr")).to_have_count(12)
            expect(page.locator("#evaluation-content")).to_contain_text("not answer correctness")
            passed("Evaluation shows measured results and benchmark limitations")
            page.locator('[data-tab="ask"]').click()
            page.locator("#question").fill("zygophonicquux")
            page.locator("#ask-button").click()
            expect(page.locator("#answer-text")).to_contain_text("could not find supporting evidence")
            passed("Unsupported question yields an explicit no-evidence response")
            page.reload()
            expect(page.locator("#repo-name")).to_have_text("atlas-shop")
            page.locator("#history button").first.click()
            expect(page.locator("#question-title")).to_have_text("zygophonicquux")
            passed("Repository selection and investigation history survive reload")
            page.route(
                "**/api/repos/*/ask",
                lambda route: route.fulfill(
                    status=502,
                    content_type="application/json",
                    body=json.dumps({"detail": "Temporary service failure"}),
                ),
            )
            page.locator("#question").fill("error handling")
            page.locator("#ask-button").click()
            expect(page.locator("#toast")).to_contain_text("Temporary service failure")
            expect(page.locator("#ask-button")).to_be_enabled()
            page.unroute("**/api/repos/*/ask")
            passed("API failure surfaces a useful error and restores controls")
            # This is a UI fixture, not a live LLM verification.
            repo_id = page.locator(".repo-item.active").get_attribute("data-id")
            response = page.request.post(
                BASE + f"/api/repos/{repo_id}/ask", data={"question": "cache expiration"}
            ).json()
            response.update(mode="generated", answer="Cache expiration is checked during reads [1].")
            page.route(
                "**/api/repos/*/ask",
                lambda route: route.fulfill(content_type="application/json", body=json.dumps(response)),
            )
            page.locator("#question").fill("cache expiration")
            page.locator("#ask-button").click()
            expect(page.locator("#answer-meta")).to_contain_text("AI answer")
            expect(page.locator("#answer-text")).to_contain_text("Cache expiration")
            page.locator(".citation-link").first.click()
            expect(page.locator("#source-path")).to_have_text("shop/cache.py")
            page.unroute("**/api/repos/*/ask")
            passed("Generated-answer UI and citations render correctly using a mocked response")
            page.locator("#add-repo").click()
            page.locator("#zip-file").set_input_files(
                {"name": "bad.zip", "mimeType": "application/zip", "buffer": b"not an archive"}
            )
            expect(page.locator("#toast")).to_contain_text("valid ZIP")
            expect(page.locator("#github-submit")).to_be_enabled()
            passed("Invalid archive is rejected and the import dialog recovers")
            page.locator("#github-url").fill("https://example.com/owner/repo")
            page.locator("#github-submit").click()
            expect(page.locator("#toast")).to_contain_text("public repository URL")
            passed("Unsupported repository host is rejected in the UI")
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as z:
                z.writestr(
                    "src/demo.py",
                    "# <script>window.sourceExecuted=true</script>\ndef browser_demo():\n    return 7\n",
                )
            page.locator("#zip-file").set_input_files(
                {"name": "ui-smoke.zip", "mimeType": "application/zip", "buffer": stream.getvalue()}
            )
            expect(page.locator("#repo-name")).to_have_text("ui-smoke", timeout=30000)
            expect(page.locator("#connect-dialog")).not_to_be_visible()
            expect(page.locator("#history button")).to_have_count(0)
            passed("ZIP import creates a separate snapshot with isolated history")
            page.locator('[data-tab="explore"]').click()
            expect(page.locator("#file-filter")).to_have_value("")
            page.locator("#file-list button").first.click()
            expect(page.locator("#explorer-path")).to_have_text("src/demo.py")
            expect(page.locator("#explorer-content")).to_contain_text("<script>")
            assert page.evaluate("window.sourceExecuted") is None
            passed("Uploaded directory paths are preserved and source HTML is inert")
            page.locator(".repo-item", has_text="atlas-shop").click()
            expect(page.locator("#file-list button")).to_have_count(8)
            expect(page.locator("#explorer-content")).to_have_text("")
            page.locator(".repo-item", has_text="ui-smoke").click()
            expect(page.locator("#file-list button")).to_have_count(1)
            passed("Repository switching clears stale source and filter state")
            page.locator('[data-tab="graph"]').click()
            expect(page.locator("#graph-details")).to_contain_text("No resolved local imports")
            passed("Single-file repository has a valid empty dependency graph")
            page.once("dialog", lambda dialog: dialog.dismiss())
            page.locator("#delete-repo").click()
            expect(page.locator("#repo-name")).to_have_text("ui-smoke")
            passed("Canceling deletion preserves the repository")
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("#delete-repo").click()
            expect(page.locator("#repo-name")).to_have_text("atlas-shop")
            passed("Confirmed deletion removes only the selected snapshot")
            for width in (390, 320):
                page.set_viewport_size({"width": width, "height": 844})
                for tab in ("ask", "explore", "graph", "evaluation"):
                    page.locator(f'[data-tab="{tab}"]').click()
                    if tab == "evaluation":
                        expect(page.locator("#evaluation-content tbody tr")).to_have_count(12)
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), (
                        f"Overflow: {width}px {tab}"
                    )
            passed("All four views fit 320px and 390px mobile widths")
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator('[data-tab="ask"]').click()
            page.locator("#toast").evaluate("node => node.hidden = true")
            page.screenshot(path=str(ROOT / "artifacts" / "mobile.png"), full_page=True)
            page.once("dialog", lambda dialog: dialog.accept())
            page.locator("#delete-repo").click()
            expect(page.locator("#repo-name")).to_have_text("Code intelligence")
            page.locator('[data-tab="explore"]').click()
            expect(page.locator("#explorer-content")).to_have_text("")
            expect(page.locator("#file-list")).to_contain_text("Connect a repository")
            passed("Deleting the last repository clears source content and statistics")
            assert page.request.get(BASE + "/openapi.json").json()["info"]["title"] == "RepoAtlas"
            assert "frame-ancestors 'none'" in page.request.get(BASE).headers["content-security-policy"]
            passed("OpenAPI schema and browser security headers are available")
            if os.getenv("REPOATLAS_CHECK_SWAGGER", "1") == "1":
                page.goto(BASE + "/docs")
                expect(page.locator(".swagger-ui .info .title")).to_contain_text("RepoAtlas", timeout=30000)
                passed("Swagger documentation loads successfully")
            assert not errors, errors
            passed("No uncaught JavaScript errors across acceptance scenarios")
            browser.close()
    except Exception as exc:
        results.append({"case": "Acceptance run interrupted", "status": "failed", "detail": str(exc)[:800]})
        raise
    finally:
        report_path.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "browser": os.getenv("BROWSER_CHANNEL", "msedge"),
                    "mode": "offline; generated-answer UI uses a mocked response",
                    "passed": sum(r["status"] == "passed" for r in results),
                    "failed": sum(r["status"] == "failed" for r in results),
                    "cases": results,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    print(f"Browser UAT: {len(results)} acceptance scenarios passed; no JavaScript errors.")


if __name__ == "__main__":
    main()
