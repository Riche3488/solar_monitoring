from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from scripts import live_monitor


LOCATIONS = '{"M0823":[37.3,127.6],"M0824":[37.4,127.7]}'


class LiveMonitorTest(TestCase):
    def test_summer_sunset_is_later_than_winter_sunset(self):
        observer = live_monitor.load_observers(LOCATIONS)["M0823"]
        summer = datetime(2026, 6, 21, 12, tzinfo=live_monitor.KST)
        winter = datetime(2026, 12, 21, 12, tzinfo=live_monitor.KST)
        _, summer_sunset, _ = live_monitor.daylight_window(observer, summer)
        _, winter_sunset, _ = live_monitor.daylight_window(observer, winter)
        self.assertGreater(summer_sunset.hour, winter_sunset.hour)

    def test_off_hours_do_not_start_browser(self):
        for hour in (4, 23):
            with self.subTest(hour=hour), patch.dict(live_monitor.os.environ, {"SOLAR_SITE_LOCATIONS": LOCATIONS}), \
                    patch.object(live_monitor, "datetime") as clock, patch.object(live_monitor, "sync_playwright") as browser:
                clock.now.return_value = datetime(2026, 12, 21, hour, tzinfo=live_monitor.KST)
                live_monitor.main()
                browser.assert_not_called()

    def test_sunset_itself_is_outside_the_collection_window(self):
        observers = live_monitor.load_observers(LOCATIONS)
        noon = datetime(2026, 12, 21, 12, tzinfo=live_monitor.KST)
        latest_sunset = max(live_monitor.daylight_window(observer, noon)[1] for observer in observers.values())
        with patch.dict(live_monitor.os.environ, {"SOLAR_SITE_LOCATIONS": LOCATIONS}), \
                patch.object(live_monitor, "datetime") as clock, patch.object(live_monitor, "sync_playwright") as browser:
            clock.now.return_value = latest_sunset - timedelta(seconds=1)
            live_monitor.main()
            browser.assert_not_called()
            clock.now.return_value = latest_sunset
            live_monitor.main()
            browser.assert_not_called()

    def test_night_run_only_accesses_location_secret(self):
        with patch.dict(live_monitor.os.environ, {"SOLAR_SECRET_PROJECT": "solar-test"}), \
                patch.object(live_monitor, "datetime") as clock, patch.object(live_monitor, "read_secret") as read:
            clock.now.return_value = datetime(2026, 12, 21, 23, tzinfo=live_monitor.KST)
            read.return_value = LOCATIONS
            live_monitor.main()
            read.assert_called_once_with("solar-test", "solar-site-locations")

    def test_zero_is_a_valid_reading_and_missing_output_is_rejected(self):
        reading = live_monitor.parse_inverter("인버터 1\n\nHPC-050HL-U1-OU\n\n0.0KW\n\nSTOP")
        self.assertEqual(reading, {"name": "인버터 1", "powerKw": 0.0, "state": "STOP"})
        with self.assertRaises(ValueError):
            live_monitor.parse_inverter("인버터 1\nHPC-050HL-U1-OU\n-\nSTOP")

    def test_new_site_never_reads_tabs_from_previous_hash_route(self):
        html = """<main><div role="tab"></div></main><script>
        const showReading = () => {
          const kw = location.hash.endsWith('M0823') ? '12.5' : '33.1';
          document.querySelector('[role=tab]').innerText = `인버터 1\nHPC-050HL-U1-OU\n${kw}KW\nRUN`;
        };
        showReading();
        addEventListener('hashchange', () => setTimeout(showReading, 250));
        </script>"""
        with sync_playwright() as playwright, playwright.chromium.launch() as browser:
            page = browser.new_page()
            page.route("https://hs3.hyundai-es.co.kr/**", lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"))
            self.assertEqual(live_monitor.collect_site(page, "M0823")[0]["powerKw"], 12.5)
            self.assertEqual(live_monitor.collect_site(page, "M0824")[0]["powerKw"], 33.1)
