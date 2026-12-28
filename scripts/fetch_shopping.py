"""쇼핑(대형마트) 원자료 받기 — Overpass API.

백화점·아울렛·쇼핑몰(shop=department_store/mall)은 nature.json 쿼리에 이미 들어 있다.
여기서는 그 쿼리에 없던 대형마트(shop=supermarket/wholesale 중 체인 이름)를 지역마다 받아
data/osm/<태그>/shopping.json 으로 저장한다. 성공했을 때만 파일을 바꾼다.

    python scripts/fetch_shopping.py            # 13개 지역 전부
    python scripts/fetch_shopping.py 47 48      # 일부 지역만 (원자료 폴더 태그의 지역 코드)
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OSM = os.path.join(ROOT, "data", "osm")

# 지역 코드 → Overpass area 지정 (CLAUDE.md 「지역별 메모」와 같음)
AREAS = {
    "11": ["area(id:3602297418)"],
    "28": ["area(id:3602297419)"],
    "41": ["area(id:3602306392)"],
    "46": ["area(id:3621039457)"],
    "47": ['area["name"="경상북도"]["admin_level"="4"]'],
    "48": ["area(id:3602396450)", "area(id:3602393403)"],
    "27": ["area(id:3602395674)", "area(id:3602395867)"],
    "30": ["area(id:3602349984)", "area(id:3602349795)"],
    "43": ["area(id:3602327258)"],
    "44": ["area(id:3602327259)"],
    "50": ["area(id:3602398560)"],
    "51": ["area(id:3602308426)"],
    "52": ["area(id:3602355168)"],
}
CHAINS = "이마트|홈플러스|롯데마트|트레이더스|메가마트|하나로클럽|코스트코|빅마켓|E-?MART|emart|Homeplus|LOTTE ?Mart"
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]


def query(code):
    areas = "".join(f"{a}->.a{i};" for i, a in enumerate(AREAS[code]))
    body = ""
    for i in range(len(AREAS[code])):
        body += f'nwr["shop"~"^(supermarket|wholesale|hypermarket)$"]["name"~"{CHAINS}",i](area.a{i});'
        body += f'nwr["shop"~"^(supermarket|wholesale|hypermarket)$"]["brand"~"{CHAINS}",i](area.a{i});'
    return f"[out:json][timeout:180];{areas}({body});out center tags;"


def fetch(q):
    for n in range(6):
        url = ENDPOINTS[n % len(ENDPOINTS)]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers={"User-Agent": "korea-trip-planner-build"})
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read().decode("utf8"))
        except Exception as e:  # 502·504·429 → 잠시 뒤 다른 서버로
            print(f"   {url.split('/')[2]} 실패({e}), 30초 뒤 다시", flush=True)
            time.sleep(30)
    raise RuntimeError("Overpass 응답 없음")


def main():
    codes = sys.argv[1:] or list(AREAS)
    tags = {d.split("-")[1]: d for d in os.listdir(OSM) if "-" in d}
    for code in codes:
        d = os.path.join(OSM, tags[code])
        j = fetch(query(code))
        n = len(j.get("elements", []))
        with open(os.path.join(d, "shopping.json"), "w", encoding="utf8") as f:
            json.dump(j, f, ensure_ascii=False)
        print(f"{code} {tags[code]}: 대형마트 {n}곳", flush=True)
        time.sleep(5)


if __name__ == "__main__":
    main()
