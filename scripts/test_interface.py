"""Exercise the local interface at desktop and mobile sizes using installed Edge.

Start `python -m http.server 8001 --bind 127.0.0.1` in the project first.
Run with `python scripts/test_interface.py`; screenshots go to the requested folder.
"""
import argparse
import json
from pathlib import Path

def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--output", type=Path, default=Path("analysis/interface"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as runner:
        browser = runner.chromium.launch(channel="msedge", headless=True)
        reports = []
        for name, width, height in [("desktop", 1440, 1000), ("laptop", 1280, 720), ("mobile", 390, 844), ("small-mobile", 360, 740)]:
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(args.url, wait_until="networkidle")
            assert page.locator("#welcomeDialog").is_visible()
            assert page.locator(".welcome-rules button:enabled").count() == 2
            assert page.locator('[data-intro-layer="precipitation"]').is_disabled()
            assert page.locator('[data-layer="precipitation"]').is_disabled()
            assert "PIRMS DARBA KARTĒ" not in page.locator("#welcomeDialog").inner_text()
            page.screenshot(path=str(args.output / f"{name}-welcome.png"))
            page.locator("#startTour").click()
            assert page.locator("#tourTitle").inner_text() == "Sāciet ar riska karti"
            page.locator("#tourNext").click()
            assert page.locator('[data-layer="frost"]').get_attribute("aria-pressed") == "true"
            page.locator("#tourNext").click()
            assert page.locator('[data-layer="snow"]').get_attribute("aria-pressed") == "true"
            page.screenshot(path=str(args.output / f"{name}-tour.png"))
            page.locator("#tourNext").click()
            assert not page.locator("#tourCard").is_visible()
            assert page.locator("#riskView").is_visible()
            page.reload(wait_until="networkidle")
            assert page.locator("#welcomeDialog").is_visible(), "Welcome must appear after every reload"
            page.locator("#enterMap").click()
            page.evaluate("document.dispatchEvent(new CustomEvent('kiri:layer', {detail:'precipitation'}))")
            assert page.locator('[data-layer="risk"]').get_attribute("aria-pressed") == "true", "Development model is blocked beyond its button"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "No horizontal overflow"
            page.locator(".operations summary").click()
            assert page.locator("#operationsDatasets li").count() == 7
            page.screenshot(path=str(args.output / f"{name}-status.png"))
            page.locator(".operations summary").click()
            page.locator('[data-layer="frost"]').click()
            assert page.locator("#frostControls").is_visible()
            report = page.locator('#frostControls a[type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"]')
            assert report.count() == 1
            response = context.request.get(args.url + "/" + report.get_attribute("href"))
            assert response.status == 200 and response.body().startswith(b"PK"), "Word report is served"
            page.screenshot(path=str(args.output / f"{name}-frost.png"))
            page.locator('[data-layer="snow"]').click()
            assert page.locator("#snowControls").is_visible()
            page.locator(".extra-layers summary").click()
            page.locator('[data-model="moisture"]').click()
            page.wait_for_timeout(500)
            assert page.locator("#moistureControls").is_visible(), "Research moisture remains available"
            page.locator('[data-layer="risk"]').click()
            page.wait_for_timeout(150)
            # A map click at country scale must zoom and open the exact clicked cell.
            point = page.evaluate("() => { const p = map.latLngToContainerPoint([56.68, 25.9]); return {x:p.x,y:p.y}; }")
            page.locator("#map").click(position=point)
            page.wait_for_function("!document.querySelector('.info').hidden && document.querySelector('#resultStatus').textContent !== 'Ielādē šūnas rezultātu…'")
            assert page.evaluate("map.getZoom() >= 10")
            assert page.locator("#infoTitle").inner_text() == page.evaluate("selectedMunicipality.properties.municipality_name")
            assert page.locator(".condition-row").count() == 2
            assert not page.locator("#resultTechnical").evaluate("element => element.open")
            assert page.locator("#resultStatus").inner_text() in ["Ierobežojums nav konstatēts", "Izkliede ir ierobežota", "Brīdinājums pirms izkliedes", "Risku nevar pilnībā novērtēt"]
            assert page.evaluate("snowForecast.hours[snowHourIndex] === new Date(Math.floor(Date.now()/3600000)*3600000).toISOString().replace('.000Z','Z')")
            page.screenshot(path=str(args.output / f"{name}-cell.png"))
            page.locator('[data-condition-model="snow"]').click()
            assert page.locator('[data-layer="snow"]').get_attribute("aria-pressed") == "true"
            page.locator('[data-layer="risk"]').click()
            page.locator("#infoClose").click()
            assert not page.locator(".info").is_visible()
            if name == "desktop":
                requests = []
                page.on("request", lambda request: requests.append(request.url) if "/thermal/history/" in request.url and request.url.endswith("latest.json") else None)
                page.locator("#riskTimelineSlider").evaluate("slider => { slider.value = Number(slider.max) - 1; slider.dispatchEvent(new Event('input', { bubbles: true })); }")
                assert not requests, "Dragging only previews the date"
                page.locator("#riskTimelineSlider").dispatch_event("change")
                page.wait_for_function("selectedArchive?.riskTimeline === true")
                assert len(requests) == 1, "Commit loads one historical snapshot"
                assert page.locator("#riskTimelineTime").inner_text() != "Aktuāli"
                assert page.evaluate("new Date(selectedArchive.captured_at_utc).getUTCMinutes() === 0")
                page.screenshot(path=str(args.output / "desktop-history.png"))
                page.locator("#riskTimelineLatest").click()
                page.wait_for_function("selectedArchive === undefined")
            page.locator("#guideButton").click()
            assert page.locator("#welcomeDialog").is_visible()
            page.locator('[data-intro-layer="frost"]').click()
            assert page.locator("#tourCard").is_visible()
            assert page.locator('[data-layer="frost"]').get_attribute("aria-pressed") == "true"
            page.locator("#tourClose").click()
            assert not errors, errors
            reports.append({"viewport": name, "javascript_errors": errors, "all_checks_passed": True})
            context.close()
        browser.close()
    print(json.dumps(reports))


if __name__ == "__main__":
    main()
