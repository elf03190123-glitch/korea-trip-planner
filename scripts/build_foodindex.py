"""「맛집·카페」 탭 데이터: 관광공사 맛집차트 외지인 순위를 앱 시·군 이름별로 정리한다.

    python scripts/build_foodindex.py          # 모든 지역
    python scripts/build_foodindex.py 47 48    # 일부 지역(앱 파일 코드)

입력  data/foodchart/<가장 최근 기준월>/<차트 코드>.json (collect_foodchart.py 결과)
출력  docs/data/fchart/<앱 파일 코드>.json
      {"base": "202611", "s": {"<앱 시·군 이름>": [["<차트 시·군·구 이름>", 외지인 맛집[], 외지인 카페·빵[], 현지인 맛집[], 현지인 카페·빵[]], ...]}}
      가게 = [이름, 종류, 주소(시·도·시·군 뺀 부분), 구석구석 cotid 또는 ""]

- 외지인(visitor)과 현지인(local) 순위. 프랜차이즈도 관광공사 순위 그대로 둔다(2026-12-26 EJ: 「맛집·카페 두 칸으로, 프랜차이즈 포함, 외지인만」 → 같은 날 「현지인 순위도 추가」).
- 맛집 = 종합(all) TOP10에서 카페·빵을 뺀 순서, 10곳이 안 되면 한식·외국·전문·분식·간식 순위를 1위부터 번갈아 채운다.
- 카페·빵 = 카페·빵(bakery) TOP10 그대로.
- 앱 시·군 하나에 차트 구가 여러 개면(포항시 남구·북구 등) 구마다 따로 둔다.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# 앱 파일 코드 → 맛집차트 파일 코드(27a 대구·31 울산은 차트 27 하나에 함께 있다)
SRC = {"27a": "27", "31": "27"}
APP_FILES = ["11", "28", "41", "51", "44", "30", "43", "52", "46", "47", "27a", "48", "31", "50"]


def short_addr(a):
    t = (a or "").split()
    return " ".join(t[2:]) if len(t) > 2 else (a or "")


def cotid(url):
    m = re.search(r"cotid=([\w-]+)", url or "")
    return m.group(1) if m else ""


def match_app(app_names, sido, sgg):
    """차트의 (시·도, 시·군·구)를 앱 시·군 이름에 맞춘다. 없으면 None."""
    if sgg in app_names:
        return sgg
    if sgg == "세종특별자치시" and "세종시" in app_names:
        return "세종시"
    pre = sido[:2]
    if f"{pre} {sgg}" in app_names:
        return f"{pre} {sgg}"
    # 광역시 구(대구 남구·울산 남구)는 위의 「시·도 앞 두 글자 + 구」로만 맞춘다. 끝말 맞추기는 전남광주통합특별시(광주 ○구)용.
    metro = re.search(r"광역시$", sido) or (sido.endswith("특별시") and "통합" not in sido)
    ends = [] if metro else [a for a in app_names if a.endswith(" " + sgg)]
    if len(ends) == 1:
        return ends[0]
    heads = [a for a in app_names if sgg.startswith(a + " ")]
    if len(heads) == 1:
        return heads[0]
    return None


def build(code):
    src = SRC.get(code, code)
    files = sorted(glob.glob(os.path.join(ROOT, "data", "foodchart", "*", f"{src}.json")))
    if not files:
        print(code, "맛집차트 없음")
        return
    fc = json.load(open(files[-1], encoding="utf8"))
    app = json.load(open(os.path.join(ROOT, "docs", "data", f"{code}.json"), encoding="utf8"))
    names = [s["n"] for s in app["sgg"]]
    lists = {}
    for r in fc["rows"]:
        if r["who"] not in ("visitor", "local") or not r.get("name"):
            continue
        lists.setdefault((r["sido"], r["sgg"]), {}).setdefault((r["who"], r["cat"]), []).append(r)
    out, skipped = {}, []
    for (sido, sgg), cats in lists.items():
        an = match_app(names, sido, sgg)
        if an is None:
            skipped.append(sgg)
            continue
        for v in cats.values():
            v.sort(key=lambda r: r["rank"])
        item = lambda r: [r["name"], r["kind"], short_addr(r["addr"]), cotid(r.get("kto"))]

        def two(who):
            food = [r for r in cats.get((who, "all"), []) if r["ico"] not in ("cafe", "bakery")]
            seen = {r["name"] for r in food}
            fill = [cats.get((who, c), []) for c in ("korean", "country", "etc")]
            for i in range(10):
                for lst in fill:
                    if len(food) >= 10:
                        break
                    if i < len(lst) and lst[i]["name"] not in seen and lst[i]["ico"] not in ("cafe", "bakery"):
                        food.append(lst[i])
                        seen.add(lst[i]["name"])
            return [[item(r) for r in food[:10]], [item(r) for r in cats.get((who, "bakery"), [])[:10]]]

        label = an if sgg == an or an.endswith(" " + sgg) or an == "세종시" else sgg
        out.setdefault(an, []).append([label, *two("visitor"), *two("local")])
    for an in out:
        out[an].sort(key=lambda x: x[0])
    if skipped and code not in ("27a", "31"):
        print(code, "앱 시·군에 못 맞춘 차트 구역:", sorted(set(skipped)))
    data = {"base": fc["base"], "s": {n: out[n] for n in names if n in out}}
    txt = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if EMAIL_RE.search(txt):
        sys.exit(f"{code}: 메일 주소 형식 문자열이 있어 멈춤")
    os.makedirs(os.path.join(ROOT, "docs", "data", "fchart"), exist_ok=True)
    open(os.path.join(ROOT, "docs", "data", "fchart", f"{code}.json"), "w", encoding="utf8").write(txt)
    miss = [n for n in names if n not in out]
    print(code, fc["base"], f"시·군 {len(out)}/{len(names)}", f"{len(txt)//1024}KB", ("차트 없는 시·군: " + ", ".join(miss)) if miss else "")


if __name__ == "__main__":
    for c in sys.argv[1:] or APP_FILES:
        build(c)
