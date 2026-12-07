"""TourAPI(한국관광공사_국문 관광정보 서비스_GW, KorService2) 전국 수집.

인증키: 환경변수 TOURAPI_KEY 또는 프로젝트 폴더의 `.env` 파일 한 줄 `TOURAPI_KEY=...` (Decoding 키).
`.env`는 어디에도 올리지 않는다.

사용:
  python scripts/collect_tourapi.py probe 47     # 키 확인 + 경북 유형별 건수만
  python scripts/collect_tourapi.py collect 47   # 경북 수집 → data/tourapi/raw/YYYYMMDD/47/
지역(법정동 시·도 코드): 47 경상북도(1순위) → 46 전라남도(2순위) → 41 경기도(3순위). 2026-12-06 EJ 결정.
  python scripts/collect_tourapi.py codes        # 지역·분류 코드 이름표 → data/tourapi/codes/
  python scripts/collect_tourapi.py stay         # 전국 숙박(유형 32) → 한옥만 골라 data/tourapi/stay/YYYYMMDD/hanok.json
                                                 # (빌드 build_places_osm.py가 가장 최근 것을 지역별로 넣는다)
결과는 날짜별 폴더(data/tourapi/raw/YYYYMMDD/)에 유형별 JSON으로 남는다. 한 번 받은 페이지는 다시 받지 않는다(이어받기).
"""
import json, os, sys, time, datetime
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://apis.data.go.kr/B551011/KorService2/"
AREAS = {"47": "경상북도", "46": "전라남도", "41": "경기도"}
TYPES = {12: "관광지", 14: "문화시설", 15: "축제공연행사", 25: "여행코스", 28: "레포츠", 32: "숙박", 38: "쇼핑", 39: "음식점"}
KEEP = ["contentid", "contenttypeid", "title", "addr1", "addr2", "zipcode", "tel", "mapx", "mapy", "mlevel",
        "areacode", "sigungucode", "lDongRegnCd", "lDongSignguCd", "cat1", "cat2", "cat3",
        "lclsSystm1", "lclsSystm2", "lclsSystm3", "firstimage", "firstimage2", "createdtime", "modifiedtime"]


def key():
    k = os.environ.get("TOURAPI_KEY", "").strip()
    env = os.path.join(ROOT, ".env")
    if not k and os.path.exists(env):
        for line in open(env, encoding="utf8"):
            if line.strip().startswith("TOURAPI_KEY="):
                k = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not k:
        sys.exit("인증키가 없습니다. 프로젝트 폴더 .env 에 TOURAPI_KEY=<Decoding 키> 를 넣으세요.")
    return k


CALLS = 0  # 이번 실행에서 부른 횟수(하루 한도 관리용)


class QuotaError(RuntimeError):
    pass


def call(op, **params):
    global CALLS
    p = {"serviceKey": key(), "MobileOS": "ETC", "MobileApp": "TripPlanner", "_type": "json"}
    p.update(params)
    for attempt in range(4):
        CALLS += 1
        try:
            r = requests.get(BASE + op, params=p, timeout=60)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                j = r.json()
                hdr = j.get("response", {}).get("header", {})
                if hdr.get("resultCode") not in (None, "0000"):
                    if str(hdr.get("resultCode")) in ("22", "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR"):
                        raise QuotaError(f"{op} {hdr}")
                    raise RuntimeError(f"{op} {hdr}")
                body = j["response"]["body"]
                items = body.get("items") or {}
                items = items.get("item", []) if isinstance(items, dict) else []
                if isinstance(items, dict):
                    items = [items]
                return items, int(body.get("totalCount") or 0)
            raise RuntimeError(f"{op} HTTP {r.status_code}: {r.text[:200]}")
        except QuotaError:
            raise
        except Exception as e:
            if "LIMITED_NUMBER" in str(e) or "EXCEEDS" in str(e):
                raise QuotaError(str(e))
            if attempt == 3:
                raise
            print("  재시도:", e)
            time.sleep(3 * (attempt + 1))


def probe(area):
    for t, nm in TYPES.items():
        _, n = call("areaBasedList2", numOfRows=1, pageNo=1, contentTypeId=t, arrange="A", lDongRegnCd=area)
        print(f"{AREAS.get(area, area)} {t} {nm}: {n:,}건")


def collect(area):
    day = datetime.date.today().strftime("%Y%m%d")
    out = os.path.join(ROOT, "data", "tourapi", "raw", day, area)
    os.makedirs(out, exist_ok=True)
    R = 1000
    for t, nm in TYPES.items():
        fn = os.path.join(out, f"type{t}.json")
        if os.path.exists(fn):
            print(t, nm, "이미 있음"); continue
        part = os.path.join(out, f"type{t}.part.json")
        got = json.load(open(part, encoding="utf8")) if os.path.exists(part) else {"pages": {}, "total": None}
        page = 1
        while True:
            if str(page) not in got["pages"]:
                items, total = call("areaBasedList2", numOfRows=R, pageNo=page, contentTypeId=t, arrange="A", lDongRegnCd=area)
                got["total"] = total
                got["pages"][str(page)] = [{k: it.get(k, "") for k in KEEP} for it in items]
                json.dump(got, open(part, "w", encoding="utf8"), ensure_ascii=False)
                print(f"{t} {nm} p{page}: {len(items)} / 전체 {total:,}")
                time.sleep(0.3)
            if page * R >= (got["total"] or 0):
                break
            page += 1
        rows = [x for k in sorted(got["pages"], key=int) for x in got["pages"][k]]
        json.dump(rows, open(fn, "w", encoding="utf8"), ensure_ascii=False)
        os.remove(part)
        print(t, nm, "완료", len(rows))


HANOK_CODES = {"AC030200"}  # 신분류(lclsSystm3) 한옥
HANOK_CAT3 = {"B02011600"}  # 옛 분류(cat3) 한옥


def is_hanok(it):
    return it.get("lclsSystm3") in HANOK_CODES or it.get("cat3") in HANOK_CAT3


def stay():
    """전국 숙박을 한 번에 받아(1,000건씩) 한옥만 정리해 저장한다. 호출 수 = 전체 건수/1000 (개발계정 하루 한도 안)."""
    day = datetime.date.today().strftime("%Y%m%d")
    raw = os.path.join(ROOT, "data", "tourapi", "raw", day, "all")
    os.makedirs(raw, exist_ok=True)
    part = os.path.join(raw, "type32.part.json")
    fn = os.path.join(raw, "type32.json")
    if os.path.exists(fn):
        rows = json.load(open(fn, encoding="utf8"))
    else:
        got = json.load(open(part, encoding="utf8")) if os.path.exists(part) else {"pages": {}, "total": None}
        R, page = 1000, 1
        while True:
            if str(page) not in got["pages"]:
                items, total = call("areaBasedList2", numOfRows=R, pageNo=page, contentTypeId=32, arrange="A")
                got["total"] = total
                got["pages"][str(page)] = [{k: it.get(k, "") for k in KEEP} for it in items]
                json.dump(got, open(part, "w", encoding="utf8"), ensure_ascii=False)
                print(f"숙박 p{page}: {len(items)} / 전체 {total:,}")
                time.sleep(0.3)
            if page * R >= (got["total"] or 0):
                break
            page += 1
        rows = [x for k in sorted(got["pages"], key=int) for x in got["pages"][k]]
        json.dump(rows, open(fn, "w", encoding="utf8"), ensure_ascii=False)
        os.remove(part)
    from collections import Counter
    print("숙박", len(rows), "건 · 신분류", Counter(r.get("lclsSystm3") for r in rows).most_common(12))
    out = []
    for r in rows:
        if not is_hanok(r) or not r.get("mapx") or not r.get("mapy"):
            continue
        img = (r.get("firstimage") or r.get("firstimage2") or "").replace("http://", "https://")
        out.append({"id": r["contentid"], "name": r["title"].strip(), "lat": round(float(r["mapy"]), 5), "lng": round(float(r["mapx"]), 5),
                    "addr": " ".join(x for x in (r.get("addr1", ""), r.get("addr2", "")) if x).strip(), "tel": (r.get("tel") or "").strip(),
                    "img": img, "mod": r.get("modifiedtime", "")[:8]})
    dst = os.path.join(ROOT, "data", "tourapi", "stay", day)
    os.makedirs(dst, exist_ok=True)
    json.dump({"base": day, "source": "한국관광공사 TourAPI KorService2 areaBasedList2 contentTypeId=32 (한옥)", "rows": out},
              open(os.path.join(dst, "hanok.json"), "w", encoding="utf8"), ensure_ascii=False, indent=0)
    print("한옥", len(out), "곳 →", dst)


def codes():
    out = os.path.join(ROOT, "data", "tourapi", "codes")
    os.makedirs(out, exist_ok=True)
    areas, _ = call("areaCode2", numOfRows=100, pageNo=1)
    sig = {}
    for a in areas:
        s, _ = call("areaCode2", numOfRows=100, pageNo=1, areaCode=a["code"])
        sig[a["code"]] = s
    json.dump({"areas": areas, "sigungu": sig}, open(os.path.join(out, "areacode.json"), "w", encoding="utf8"), ensure_ascii=False)
    for op, fn in [("ldongCode2", "ldong.json"), ("lclsSystmCode2", "lcls.json"), ("categoryCode2", "category.json")]:
        try:
            rows, total = call(op, numOfRows=5000, pageNo=1, **({"lDongListYn": "Y"} if op == "ldongCode2" else {"lclsSystmListYn": "Y"} if op == "lclsSystmCode2" else {}))
            json.dump(rows, open(os.path.join(out, fn), "w", encoding="utf8"), ensure_ascii=False)
            print(op, len(rows), "/", total)
        except Exception as e:
            print(op, "실패:", e)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if cmd == "codes":
        codes()
    elif cmd == "stay":
        stay()
    else:
        area = sys.argv[2] if len(sys.argv) > 2 else "47"
        assert area in AREAS, f"지역 코드는 {AREAS} 중 하나"
        {"probe": probe, "collect": collect}[cmd](area)
