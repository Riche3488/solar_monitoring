#!/usr/bin/env python3
"""
당월 xlsx를 임시 디렉터리에 다운로드하고, 모든 발전소 파일을 검증한 뒤 교체한다.
"""
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).parent.parent))
from get_past_data import BASE_DIR, SITES, get_past_excel


def _col_to_idx(col: str) -> int:
    idx = 0
    for c in col.upper():
        idx = idx * 26 + (ord(c) - ord("A") + 1)
    return idx - 1


def _to_float(v) -> float | None:
    if v is None or str(v).strip() in ("", "-"):
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _parse_rows(path: Path, year: int, month: int) -> list[dict]:
    """xlsx에서 과거 날짜 행을 파싱해 {day, gen, hours} 리스트 반환. 오류 시 빈 리스트."""
    try:
        with zipfile.ZipFile(path) as z:
            strings: list[str] = []
            ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            if "xl/sharedStrings.xml" in z.namelist():
                root = ET.fromstring(z.read("xl/sharedStrings.xml").decode("utf-8"))
                for si in root.iter(f"{{{ns}}}si"):
                    strings.append("".join(t.text or "" for t in si.iter(f"{{{ns}}}t")))

            root = ET.fromstring(z.read("xl/worksheets/sheet1.xml").decode("utf-8"))
            today = date.today()
            rows = []
            for i, row in enumerate(root.iter(f"{{{ns}}}row")):
                if i < 2:
                    continue
                cells: dict[int, str | None] = {}
                for cell in row.iter(f"{{{ns}}}c"):
                    ref = cell.get("r", "")
                    col_str = re.sub(r"\d", "", ref)
                    if not col_str:
                        continue
                    col_idx = _col_to_idx(col_str)
                    t = cell.get("t", "")
                    v_el = cell.find(f"{{{ns}}}v")
                    if t == "s" and v_el is not None and v_el.text:
                        cells[col_idx] = strings[int(v_el.text)]
                    elif v_el is not None:
                        cells[col_idx] = v_el.text
                    else:
                        cells[col_idx] = None

                day_str = cells.get(1)
                if not day_str:
                    continue
                m = re.match(r"(\d+)", str(day_str))
                if not m:
                    continue
                day = int(m.group(1))
                try:
                    if date(year, month, day) > today:
                        continue
                except ValueError:
                    continue
                rows.append({
                    "day": day,
                    "gen": _to_float(cells.get(2)),
                    "hours": _to_float(cells.get(4)),
                })
        return rows
    except Exception as e:
        print(f"  [검증] 파일 파싱 오류: {e}")
        return []


def main() -> None:
    today = date.today()
    year, month = today.year, today.month
    filename = f"{year}-{month:02d}-01.xlsx"
    BASE_DIR.mkdir(parents=True, exist_ok=True)

    for attempt in (1, 2):
        print(f"Downloading {year}-{month:02d} for all sites (attempt {attempt}/2)...", flush=True)
        with TemporaryDirectory(dir=BASE_DIR) as temp_dir:
            staging = Path(temp_dir)
            try:
                get_past_excel(start=(year, month), end=(year, month), output_dir=staging)
                parsed = {}
                for folder in SITES.values():
                    xlsx = staging / folder / filename
                    if not xlsx.is_file():
                        raise RuntimeError(f"{folder}: {filename} 다운로드 누락")
                    rows = _parse_rows(xlsx, year, month)
                    count = sum(1 for r in rows if r["gen"] is not None or r["hours"] is not None)
                    nonzero = sum(1 for r in rows if (r["gen"] or 0) > 0 or (r["hours"] or 0) > 0)
                    print(f"  [검증] {folder}: {count}개 데이터 행 (0 초과: {nonzero}개)", flush=True)
                    if not count:
                        raise RuntimeError(f"{folder}: {filename}에 유효한 발전 데이터 없음")
                    parsed[folder] = rows
            except Exception as e:
                if attempt == 2:
                    raise
                print(f"  [경고] 다운로드 또는 검증 실패, 재시도: {e}", flush=True)
                continue

            _check_recent_zeros(parsed, year, month, today)
            for folder in SITES.values():
                target = BASE_DIR / folder / filename
                target.parent.mkdir(parents=True, exist_ok=True)
                (staging / folder / filename).replace(target)
            print("Download complete.", flush=True)
            return


def _check_recent_zeros(parsed: dict, year: int, month: int, today: date) -> None:
    """최근 N일 동안 한 사이트만 0이고 다른 사이트는 정상이면 경고 출력."""
    LOOKBACK = 5
    site_recent: dict[str, list[float | None]] = {}
    for folder, rows in parsed.items():
        recent = sorted(
            [r for r in rows if date(year, month, r["day"]) <= today],
            key=lambda r: r["day"],
            reverse=True,
        )[:LOOKBACK]
        site_recent[folder] = [r["gen"] for r in recent]

    for folder, gens in site_recent.items():
        other = [f for f in site_recent if f != folder]
        if not gens:
            continue
        all_zero = all((g is None or g == 0) for g in gens)
        if not all_zero:
            continue
        for other_folder in other:
            other_gens = site_recent[other_folder]
            other_has_data = any((g is not None and g > 0) for g in other_gens)
            if other_has_data:
                print(
                    f"  [경고] {folder}: 최근 {len(gens)}일 발전량 모두 0"
                    f" (반면 {other_folder}는 정상) — 포털 데이터 또는 발전소 상태 확인 필요",
                    flush=True,
                )


if __name__ == "__main__":
    main()
