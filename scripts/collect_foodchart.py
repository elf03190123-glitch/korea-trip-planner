"""대한민국 구석구석 「운전자 음식점 검색 순위(맛집차트)」 수집.

- 출처: https://korean.visitkorea.or.kr/main/area_chart.do (한국관광공사, 티맵 내비게이션 데이터, 매월 8일쯤 직전월 기준 갱신)
- 화면이 쓰는 POST /call (cmd=AREA_CHART_SGG_INFO, AREA_CHART_LIST)을 시·군·구마다 조용히(0.6초 간격) 부른다.
- type 1 = 현지인 TOP10, type 2 = 외지인 TOP10. categories: [] 전체, korean 한식, country 외국식, bakery 카페·베이커리, etc 기타.

사용: python scripts/collect_foodchart.py 47      (46 = 전라남도+광주광역시)
결과: data/foodchart/<기준월 YYYYMM>/<시도>.json
"""
import json, os, re, sys, time, datetime
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://korean.visitkorea.or.kr/call"
H = {"User-Agent": "Mozilla/5.0 (korea-trip-planner; monthly refresh)", "Referer": "https://korean.visitkorea.or.kr/main/area_chart.do",
     "X-Requested-With": "XMLHttpRequest"}
CTPV = {"11": ["서울특별시"], "47": ["경상북도"], "46": ["전남광주통합특별시"], "41": ["경기도"], "48": ["부산광역시", "경상남도"], "51": ["강원특별자치도"], "44": ["충청남도"], "43": ["충청북도"], "52": ["전북특별자치도"], "27": ["대구광역시", "울산광역시"], "30": ["대전광역시", "세종특별자치시"], "28": ["인천광역시"], "50": ["제주특별자치도"]}  # 관광공사도 전남·광주를 통합특별시(시도코드 12)로 바꿈
CATS = [[], ["korean"], ["country"], ["bakery"], ["etc"]]


def call(**d):
    for i in range(4):
        try:
            r = requests.post(URL, data=d, headers=H, timeout=30)
            j = r.json()
            if j.get("header", {}).get("process") == "success":
                return j["body"]
        except Exception as e:
            print("  재시도", e)
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"실패: {d}")


def main(area):
    app = json.load(open(os.path.join(ROOT, "docs", "data", f"{area}.json"), encoding="utf8"))
    names = [s["n"] for s in app["sgg"]]
    today = datetime.date.today()
    base = (today.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y%m")  # 직전월
    out_dir = os.path.join(ROOT, "data", "foodchart", base)
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for ctpv in CTPV[area]:
        want = ["세종특별자치시" if n == "세종시" else re.sub(r"^(광주|부산|대구|울산|대전) ", "", n) for n in names]
        sgg = call(cmd="AREA_CHART_SGG_INFO", ctpvNm=ctpv, sggNmList=json.dumps(want, ensure_ascii=False))["sggList"]
        if ctpv == "전남광주통합특별시":
            sgg = [x for x in sgg if x["CTPV_CD"] == "12"]
        print(ctpv, len(sgg), "/", len(want))
        for s in sgg:
            for t in (1, 2):
                for cat in CATS:
                    L = call(cmd="AREA_CHART_LIST", ctpvNm=ctpv, sggCds=json.dumps([s["SGG_CD"]]), categories=json.dumps(cat), type=t).get("chartList", [])
                    for rank, x in enumerate(L, 1):
                        rows.append({"sido": ctpv, "sgg": s["SGG_NM"], "sggCd": s["SGG_CD"], "who": "local" if t == 1 else "visitor",
                                     "cat": cat[0] if cat else "all", "rank": rank, "name": x.get("ENT_NM1", ""), "kind": x.get("SE_CD", ""),
                                     "ico": x.get("SE_ICO", ""), "addr": x.get("ROAD_NM_ADDR", ""), "lat": x.get("LAT"), "lng": x.get("LON"),
                                     "kto": x.get("INFO_URL_ADDR", "")})
                    time.sleep(0.6)
            print(" ", s["SGG_NM"], "누적", len(rows))
    fn = os.path.join(out_dir, f"{area}.json")
    json.dump({"base": base, "source": "한국관광공사 대한민국 구석구석 맛집차트(티맵 내비게이션 데이터)", "rows": rows},
              open(fn, "w", encoding="utf8"), ensure_ascii=False, indent=0)
    print(fn, len(rows))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "47")
