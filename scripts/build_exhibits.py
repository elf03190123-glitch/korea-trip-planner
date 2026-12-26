"""전시 탭 데이터: 문화데이터광장 「문화체육관광부_문화예술공연(통합)」(CNV_060, 분류 전시)에서
지금 열리고 있거나 곧 열릴 전시를 받아, 전시 장소를 앱의 시·군·구에 맞춰 docs/data/exhibit.json으로 쓴다.

  python scripts/build_exhibits.py            # 받기 + 만들기
  python scripts/build_exhibits.py --offline  # 마지막으로 받은 원자료(data/exhibit/raw-latest.json)로 다시 만들기

- 키: .env KCISA_KEY(문화데이터광장, 개발계정 하루 1,000건, 10초에 1건) — 저장소에 올리지 않는다.
- 장소 → 시·군·구: ① data/exhibit/sites.json 캐시 ② TourAPI searchKeyword2(.env TOURAPI_KEY)로 좌표를 찾고
  가장 가까운 앱 장소(5km 안)의 시·군·구 ③ 없으면 앱 장소 이름과 똑같을 때만. 못 찾은 장소는 빼고 sites.json에 null로 남긴다
  (다시 안 찾음 — 잘못 붙은 곳은 sites.json에서 손으로 고친다).
- 출력: {"upd":"YYYY-MM-DD","x":[[제목, 장소, 시작, 끝, 포스터, 링크, 소개, 파일코드, 시군구], ...]}
"""
import html
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import museum_exhibits
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "data")
OUTD = os.path.join(ROOT, "data", "exhibit")
APP_FILES = ["11", "28", "41", "51", "44", "30", "43", "52", "46", "47", "27a", "48", "31", "50"]
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
API = "https://api.kcisa.kr/openapi/CNV_060/request"
AHEAD = 180  # 오늘부터 180일 안에 시작하는 전시까지(업데이트는 EJ가 원할 때 단추로 — 사이 기간에도 여행 날짜로 걸러 보여 줌)
GENERIC_LAST = re.compile(r"^(아트|미술)?(갤러리|미술관|박물관|전시실|전시관|전시장|기념관|아트홀|홀|센터|본관|별관|\d+관|\d+층)$")  # 「이천아트홀 아트갤러리」의 「아트갤러리」만으로는 찾지 않는다
GENERIC_DESC = re.compile(r"자세한 정보는.{0,10}바로가기")


def env():
    out = {}
    with open(os.path.join(ROOT, ".env"), encoding="utf8") as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                out[k] = v
    return out


def fetch_all(key, today):
    """등록 최신순으로 500건씩. 한 쪽에 아직 끝나지 않은 전시가 3건 미만이면 멈춘다(최대 8쪽)."""
    items = []
    for pg in range(1, 9):
        body = None
        for attempt in range(6):
            time.sleep(31 if attempt == 0 else 40)  # 「10초에 1건」이라지만 12·20초 간격도 매번 429였다(12-26) — 31초면 다시 시도 없이 더 빠름
            q = urllib.parse.urlencode(dict(serviceKey=key, numOfRows=500, pageNo=pg, dtype="전시", title=""))
            try:
                req = urllib.request.Request(API + "?" + q, headers={"Accept": "application/json"})
                body = json.loads(urllib.request.urlopen(req, timeout=90).read())["response"]["body"]
                break
            except urllib.error.HTTPError as e:
                print("  다시 시도", e.code, flush=True)
        if body is None:
            raise SystemExit("문화데이터광장 응답 없음")
        it = body["items"]["item"] if body.get("items") else []
        if isinstance(it, dict):
            it = [it]
        live = [x for x in it if end_of(x) and end_of(x) >= today]
        print(f"  {pg}쪽 {len(it)}건, 진행·예정 {len(live)}건", flush=True)
        items += it
        if len(live) < 3 or not it:
            break
    return items


def end_of(x):
    m = re.findall(r"\d{8}", x.get("eventPeriod") or x.get("period") or "")
    return m[-1] if m else None


def start_of(x):
    m = re.findall(r"\d{8}", x.get("eventPeriod") or x.get("period") or "")
    return m[0] if m else None


norm = lambda s: re.sub(r"[\s()\[\]·\-_,.&'\"]", "", s or "").lower()


def load_places():
    pl = []  # (정규화 이름, 파일, 시군구, 위도, 경도, 원래 이름)
    for f in APP_FILES:
        d = json.load(open(os.path.join(DATA, f + ".json"), encoding="utf8"))
        for p in d["places"]:
            if p[1] in ("sight", "culture", "shop"):
                pl.append((norm(p[3]), f, d["sgg"][p[6]]["n"], p[4], p[5], p[3]))
    return pl


def km(a, b, c, d):
    dl, dn = math.radians(c - a), math.radians(d - b)
    x = math.sin(dl / 2) ** 2 + math.cos(math.radians(a)) * math.cos(math.radians(c)) * math.sin(dn / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def nearest(pl, lat, lng, lim=5):
    best = None
    for q in pl:
        d = km(lat, lng, q[3], q[4])
        if d < lim and (best is None or d < best[0]):
            best = (d, q)
    return best[1] if best else None


def by_name(pl, idx, site):
    s = norm(site)
    if s in idx:
        return idx[s]
    core = norm(re.sub(r"\[.*?\]|\(.*?\)", "", site))
    if core in idx:
        return idx[core]
    # 띄어쓰기·괄호로 나뉜 앞·뒤 낱말이 장소 이름과 똑같을 때(「소마미술관 1관」, 「예술의전당(한가람디자인미술관)」)
    parts = [t for t in re.split(r"[\s()\[\]]+", site) if t]
    for t in ([parts[0], parts[-1]] if len(parts) > 1 else []) + re.findall(r"\((.*?)\)", site):
        if len(norm(t)) >= 4 and norm(t) in idx:
            return idx[norm(t)]
    return None  # 일부만 겹치는 이름(「양구인문학박물관」→ 서울 「인문학박물관」)은 맞추지 않는다


def tour_lookup(tkey, site):
    hint = re.findall(r"\[(.*?)\]|\((.*?)\)", site)
    hint = [h for t in hint for h in t if h]
    base = re.sub(r"\[.*?\]|\(.*?\)", "", site).strip()
    variants = [base]
    last = base.split()[-1] if " " in base else ""
    if len(last) >= 4 and not GENERIC_LAST.match(last):
        variants.append(last)  # 「서울시립미술관 남서울미술관」→ 남서울미술관
    v2 = re.sub(r"\s*(아트갤러리|갤러리|전시실|전시장|본관|별관|\d+층).*$", "", base).strip()
    if v2 and v2 != base and len(v2) >= 3:
        variants.append(v2)
    for kw in variants:
        q = urllib.parse.urlencode(dict(MobileOS="ETC", MobileApp="ktp", _type="json", keyword=kw, numOfRows=5, pageNo=1))
        q += "&serviceKey=" + urllib.parse.quote(tkey, safe="")
        try:
            b = json.loads(urllib.request.urlopen("https://apis.data.go.kr/B551011/KorService2/searchKeyword2?" + q, timeout=30).read())
        except Exception as e:  # noqa: BLE001
            print("  TourAPI 오류", e, flush=True)
            return "err"
        time.sleep(0.3)
        it = b["response"]["body"]["items"]
        it = it["item"] if it else []
        for i in it:
            t, k2 = norm(i["title"]), norm(kw)
            if not (t == k2 or (len(k2) >= 4 and (k2 in t or t in k2))):
                continue
            if hint and not any(h in i["title"] or h in i.get("addr1", "") for h in hint):
                continue
            if i.get("mapy") and i.get("mapx"):
                return [float(i["mapy"]), float(i["mapx"]), i["title"]]
    return None


MUS_WORDS = re.compile(r"특별전시|특별전|테마전시|테마전|기획전|특별공개|주제전시|\(가제\)|\[[^\]]*\]")


def ex_norm(t, site=""):
    t = html.unescape(html.unescape(t or ""))
    if site:
        t = t.replace(site, "")
    return re.sub(r"[^\w]|_", "", MUS_WORDS.sub("", t))


def same_exhibit(m, x):
    """누리집 전시 m이 문화포털 항목 x와 같은 전시인지: 같은 박물관 + 제목(박물관 이름·「특별전」·괄호 꼬리표 뺀 것)이 서로 포함."""
    site = m["eventSite"]
    if site not in (x.get("eventSite") or "") or "_src" in x:
        return False
    a, b = ex_norm(m["title"], site), ex_norm(x.get("title"), site)
    return len(a) >= 4 and len(b) >= 4 and (a in b or b in a)


def clean_desc(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    s = EMAIL_RE.sub("", s)
    if GENERIC_DESC.search(s) or len(s) < 8:
        return ""
    return s[:220] + ("…" if len(s) > 220 else "")


def main():
    today_d = date.today()
    today, until = today_d.strftime("%Y%m%d"), (today_d + timedelta(days=AHEAD)).strftime("%Y%m%d")
    os.makedirs(OUTD, exist_ok=True)
    rawp = os.path.join(OUTD, "raw-latest.json")
    e = env()
    if "--offline" in sys.argv:
        raw = json.load(open(rawp, encoding="utf8"))
    else:
        print("문화데이터광장에서 전시 받는 중(10초에 1건 제한)…", flush=True)
        raw = fetch_all(e["KCISA_KEY"], today)
        json.dump(raw, open(rawp, "w", encoding="utf8"), ensure_ascii=False)
    # 국립박물관 14곳 누리집(문화포털에 안 올린 전시가 많음, 2026-12-26 EJ 「1번」) — 문화포털에 같은 전시가 있으면 그쪽을 쓴다
    musp = os.path.join(OUTD, "museum-latest.json")
    if "--offline" in sys.argv:
        mus = json.load(open(musp, encoding="utf8")) if os.path.exists(musp) else []
    else:
        print("국립박물관 14곳 누리집 읽는 중…", flush=True)
        mus = museum_exhibits.collect(today)
        json.dump(mus, open(musp, "w", encoding="utf8"), ensure_ascii=False, indent=0)
    added = 0
    for m in mus:
        if not any(same_exhibit(m, x) for x in raw if (end_of(x) or "") >= today):  # 문화포털엔 기간이 끝난 걸로 남았는데 연장된 전시(경주 월성 비석)도 받게
            raw.append(m)
            added += 1
    print(f"  누리집 전시 {len(mus)}건 중 문화포털에 없는 {added}건 더함", flush=True)
    seen, cur = set(), []
    for x in raw:
        st, en = start_of(x), end_of(x)
        if not st or not en or en < today or st > until or not (x.get("title") or "").strip():
            continue
        k = (x["title"] + x["eventSite"]) if "_src" in x else (x.get("url") or (x["title"] + (x.get("eventSite") or "")))  # 누리집 전시는 링크가 목록 주소로 같을 수 있음
        if k in seen:
            continue
        seen.add(k)
        cur.append(x)
    pl = load_places()
    idx = {}
    for q in pl:
        if len(q[0]) >= 3:
            idx.setdefault(q[0], q)
    sitep = os.path.join(OUTD, "sites.json")
    sites = json.load(open(sitep, encoding="utf8")) if os.path.exists(sitep) else {}
    tkey = urllib.parse.unquote(e.get("TOURAPI_KEY", ""))
    out, miss, looked = [], [], 0
    for x in cur:
        site = (x.get("eventSite") or "").strip()
        if not site:
            continue
        # 관광공사 장소 검색(주소·좌표)이 먼저, 못 찾으면 앱 장소 이름과 똑같을 때만. 결과는 sites.json에 남겨 다시 찾지 않는다
        if site in sites:
            loc = sites[site]
            if not loc:  # 예전에 못 찾은 곳은 이름 규칙만 다시(관광공사 검색은 다시 안 함)
                m = by_name(pl, idx, site)
                loc = [m[1], m[2]] if m else None
        else:
            loc, r = None, (tour_lookup(tkey, site) if tkey else None)
            looked += 1 if tkey else 0
            if r != "err":
                near = nearest(pl, r[0], r[1]) if r else None
                if near:
                    loc = [near[1], near[2]]
                else:
                    m = by_name(pl, idx, site)
                    loc = [m[1], m[2]] if m else None
                sites[site] = loc
        if not loc:
            miss.append(site)
            continue
        img = (x.get("imageObject") or "").replace("http://www.culture.go.kr/", "https://www.culture.go.kr/")
        url = (x.get("url") or "").replace("http://", "https://")
        title = html.unescape(html.unescape(re.sub(r"\s+", " ", x["title"]))).strip()  # 원자료에 &amp;#39; 처럼 두 번 감싼 것이 있음
        out.append([title, site, start_of(x), end_of(x), img, url, clean_desc(x.get("description")), loc[0], loc[1]])
    json.dump(sites, open(sitep, "w", encoding="utf8"), ensure_ascii=False, indent=0, sort_keys=True)
    out.sort(key=lambda r: (r[7], r[8], r[2]))
    js = json.dumps({"upd": today_d.isoformat(), "x": out}, ensure_ascii=False, separators=(",", ":"))
    if EMAIL_RE.search(js):
        raise SystemExit("메일 주소 형식 문자열이 들어 있어 멈춥니다: " + EMAIL_RE.search(js).group(0)[:3] + "…")
    open(os.path.join(DATA, "exhibit.json"), "w", encoding="utf8").write(js)
    print(f"전시 {len(cur)}건 중 {len(out)}건 지역 확인, {len(set(miss))}곳 못 찾음(TourAPI 조회 {looked}회) → docs/data/exhibit.json {len(js)//1024}KB")


if __name__ == "__main__":
    main()
