"""Collect current inverter readings during daylight and publish the latest Firestore records."""

import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

from astral import Observer
from astral.sun import sunrise, sunset
from playwright.sync_api import Error as PlaywrightError, sync_playwright

from get_past_data import SITES, _login


KST = timezone(timedelta(hours=9))
# The Cloud Run task timeout is 100 seconds. Leave room to close the browser before sunset.
MIN_TIME_BEFORE_SUNSET = timedelta(minutes=2)
INVERTER_TAB = re.compile(r"^인버터\s+\d+\b")
DAILY_ENERGY = re.compile(r"^\s*(\d+|\d{1,3}(?:,\d{3})+)(\.\d+)?\s*kWh\s*$", re.IGNORECASE)


def load_observers(config: str) -> dict[str, Observer]:
    coordinates = json.loads(config)
    if not isinstance(coordinates, dict) or coordinates.keys() != SITES.keys():
        raise ValueError("SOLAR_SITE_LOCATIONS must contain coordinates for each configured site")

    observers = {}
    for site, pair in coordinates.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"{site}: expected latitude and longitude")
        lat, lon = map(float, pair)
        if not (32 < lat < 39 and 124 < lon < 132):
            raise ValueError(f"{site}: invalid coordinates for a site in Korea")
        observers[site] = Observer(latitude=lat, longitude=lon)
    return observers


def daylight_window(observer: Observer, now: datetime) -> tuple[datetime, datetime, datetime]:
    day = now.astimezone(KST).date()
    return (
        sunrise(observer, date=day, tzinfo=KST),
        sunset(observer, date=day, tzinfo=KST),
        sunrise(observer, date=day + timedelta(days=1), tzinfo=KST),
    )


def parse_inverter(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 4 or not (name := INVERTER_TAB.fullmatch(lines[0])):
        raise ValueError("Missing inverter name, model, output or state")
    output = re.fullmatch(r"(\d[\d,.]*)\s*kW", lines[2], re.IGNORECASE)
    state = lines[3].strip("[]").upper()
    if not output or not re.fullmatch(r"[\w /-]{1,24}", state) or state in ("-", "--"):
        raise ValueError("Invalid inverter output or state")
    power = float(output[1].replace(",", ""))
    if not math.isfinite(power):
        raise ValueError("Non-finite inverter output")
    return {"name": name[0], "powerKw": power, "state": state}


def collect_site(page, site: str) -> list[dict]:
    # The portal uses hash routes. Load a fresh document so an old site's tabs cannot match the wait.
    page.goto("about:blank")
    page.goto(f"https://hs3.hyundai-es.co.kr/#/siteWork?site_id={site}", wait_until="domcontentloaded")
    tabs = page.locator("main").get_by_role("tab", name=INVERTER_TAB)
    tabs.first.wait_for()
    readings = [parse_inverter(text) for text in tabs.all_inner_texts()]
    if not readings or len({value["name"] for value in readings}) != len(readings):
        raise ValueError("Missing or duplicate inverter readings")
    return readings


def collect_daily_energy(page) -> float:
    label = page.get_by_text("일간 누적 발전량", exact=True)
    value = page.get_by_role("listitem").filter(has=label).locator(".v-list-item__subtitle")
    # The site renders the unit before the numeric value arrives from the portal.
    text = value.filter(has_text=DAILY_ENERGY).inner_text(timeout=6000)
    match = DAILY_ENERGY.fullmatch(text)
    if not match:
        raise ValueError("Invalid daily energy reading")
    energy = float(match[1].replace(",", "") + (match[2] or ""))
    if not math.isfinite(energy):
        raise ValueError("Non-finite daily energy reading")
    return energy


def publish_latest(client, site_id: str, update: dict) -> None:
    from google.cloud import firestore

    ref = client.collection("live_generation").document(site_id)

    @firestore.transactional
    def write(transaction):
        previous = ref.get(transaction=transaction).to_dict() or {}
        timestamp = "collectedAt" if "collectedAt" in update else "sunriseAt"
        previous_timestamp = previous.get(timestamp)
        if not previous_timestamp or previous_timestamp < update[timestamp]:
            transaction.set(ref, update, merge=True)

    write(client.transaction())


def read_secret(project: str, secret: str) -> str:
    from google.cloud import secretmanager

    name = f"projects/{project}/secrets/{secret}/versions/1"
    with secretmanager.SecretManagerServiceClient(transport="rest") as client:
        response = client.access_secret_version(name=name, timeout=10, retry=None)
        return response.payload.data.decode("utf-8")


def main() -> None:
    secret_project = os.environ.get("SOLAR_SECRET_PROJECT")
    coordinates = (
        read_secret(secret_project, "solar-site-locations") if secret_project else os.environ["SOLAR_SITE_LOCATIONS"]
    )
    observers = load_observers(coordinates)
    now = datetime.now(KST)
    windows = {site: daylight_window(observer, now) for site, observer in observers.items()}
    active = [site for site, (start, end, _) in windows.items() if start <= now <= end - MIN_TIME_BEFORE_SUNSET]

    from google.cloud import firestore

    client = firestore.Client()
    # Publish daylight times independently of the portal so the status also works on days with no readings.
    for site, (start, end, next_start) in windows.items():
        publish_latest(client, SITES[site], {
            "sunriseAt": start,
            "sunsetAt": end,
            "nextSunriseAt": next_start,
        })

    if not active:
        print("No sites in the daylight collection window.", flush=True)
        return

    if secret_project:
        os.environ["HES_USERNAME"] = read_secret(secret_project, "solar-hes-username")
        os.environ["HES_PASSWORD"] = read_secret(secret_project, "solar-hes-password")
    failed = []
    with sync_playwright() as playwright, playwright.chromium.launch(headless=True) as browser:
        page = browser.new_page(timezone_id="Asia/Seoul")
        page.set_default_timeout(15000)
        _login(page, diagnostics=False)
        for site in active:
            _, end, _ = windows[site]
            if datetime.now(KST) > end - MIN_TIME_BEFORE_SUNSET:
                continue
            try:
                readings = collect_site(page, site)
            except (PlaywrightError, ValueError) as error:
                print(f"{SITES[site]}: {type(error).__name__} while reading inverter tabs", flush=True)
                failed.append(SITES[site])
                continue
            now = datetime.now(KST)
            if now >= end:
                continue
            record = {
                "powerKw": round(sum(reading["powerKw"] for reading in readings), 3),
                "inverters": readings,
                "collectedAt": now,
            }
            try:
                energy = collect_daily_energy(page)
            except (PlaywrightError, ValueError) as error:
                print(f"{SITES[site]}: {type(error).__name__} while reading daily energy", flush=True)
                failed.append(SITES[site])
            else:
                energy_at = datetime.now(KST)
                if energy_at < end:
                    record.update(todayEnergyKwh=energy, energyCollectedAt=energy_at)
            publish_latest(client, SITES[site], record)
            print(f"{SITES[site]}: published {len(readings)} inverter readings", flush=True)

    if failed:
        raise RuntimeError(f"Failed monitoring reads for: {', '.join(failed)}")


if __name__ == "__main__":
    main()
