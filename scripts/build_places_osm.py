"""OpenStreetMap 원자료(data/osm/<날짜>-<시도>/) → 앱 데이터(docs/data/<시도>.json).

사용: python scripts/build_places_osm.py 20261206-47
원자료 받는 법: README 「데이터 갱신」 참고(Overpass API 쿼리 4개: pois, sigungu, transit, nature).
TourAPI 인증키가 생기면 같은 형식으로 TourAPI 빌더를 추가해 장소를 보강·교체한다.
"""
import json, os, sys, re, math, glob
from shapely.geometry import shape, Point, Polygon, MultiPolygon, LineString
from shapely.ops import polygonize, unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = sys.argv[1] if len(sys.argv) > 1 else "20261206-47"
SRC = os.path.join(ROOT, "data", "osm", TAG)
AREA = TAG.split("-")[1]
AREA_NAME = {"47": "경상북도", "46": "전라남도·광주", "41": "경기도", "11": "서울", "48": "부산·경상남도", "51": "강원도", "44": "충청남도", "43": "충청북도", "52": "전라북도", "27": "대구·울산", "30": "대전·세종", "28": "인천", "50": "제주"}[AREA]
load = lambda n: json.load(open(os.path.join(SRC, n), encoding="utf8"))["elements"]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

BUSAN = {"중구", "서구", "동구", "영도구", "부산진구", "동래구", "남구", "북구", "해운대구", "사하구", "금정구", "강서구", "연제구", "수영구", "사상구", "기장군"}
# ---------- 시군구 경계 ----------
sgg = []
for rel in load("sigungu.json"):
    lines = []
    for m in rel.get("members", []):
        if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("geometry"):
            lines.append(LineString([(p["lon"], p["lat"]) for p in m["geometry"]]))
    polys = list(polygonize(unary_union(lines)))
    if not polys:
        continue
    geom = unary_union(polys)
    c = geom.representative_point()
    nm = rel["tags"]["name"]
    if AREA == "46" and nm in ("동구", "서구", "남구", "북구", "광산구"):
        nm = "광주 " + nm  # OSM은 전남·광주를 「전남광주통합특별시」 하나로 묶음
    if AREA == "48" and nm in BUSAN:
        nm = "부산 " + nm  # 부산광역시와 경상남도를 한 지역으로 묶어 보여 줌
    if AREA == "27":
        nm = ("울산 " if c.x > 129.0 else "대구 ") + nm  # 대구·울산 모두 중구·남구·동구·북구가 있음
    if AREA == "30":
        nm = "세종시" if nm.startswith("세종") else "대전 " + nm
    sgg.append({"name": nm, "geom": geom, "c": [round(c.y, 4), round(c.x, 4)]})
sgg.sort(key=lambda s: s["name"])
print("시군", len(sgg))


def sgg_of(lat, lng):
    p = Point(lng, lat)
    for i, s in enumerate(sgg):
        if s["geom"].contains(p):
            return i
    best = min(range(len(sgg)), key=lambda i: s_dist(sgg[i]["geom"], p))
    return best if s_dist(sgg[best]["geom"], p) < 0.03 else -1


def s_dist(g, p):
    return g.distance(p)


# ---------- 장소 ----------
TEMPLE_MINOR = re.compile(r"(암|굴|선원|포교당|법당)$")


def classify(t):
    """returns (cat, sub, dwellMin) or None. cat: sight/culture/food/cafe/stay/shop"""
    tour, am, hist, nat, leis, shop = (t.get(k, "") for k in ("tourism", "amenity", "historic", "natural", "leisure", "shop"))
    if tour in ("hotel",):
        return ("stay", "hotel", 0)
    if tour == "resort" or leis == "resort":
        return ("stay", "resort", 0)
    if tour in ("guest_house", "hostel", "chalet", "apartment"):
        return ("stay", "guest", 0)
    if tour == "motel":
        return None
    if am == "restaurant":
        return ("food", "restaurant", 60)
    if am == "cafe":
        return ("cafe", "cafe", 45)
    if am == "marketplace":
        return ("shop", "market", 60)
    if shop in ("mall", "department_store"):
        return ("shop", "mall", 90)
    if shop in ("supermarket", "wholesale", "hypermarket"):
        return ("shop", "mart", 60)  # 대형마트 체인만 남긴다(아래 MART_RE, shopping.json)
    if tour in ("museum",):
        return ("culture", "museum", 75)
    if tour == "gallery":
        return ("culture", "gallery", 60)
    if tour in ("theme_park",):
        return ("sight", "theme", 180)
    if tour in ("zoo", "aquarium"):
        return ("sight", "theme", 120)
    if tour == "viewpoint":
        return ("sight", "view", 40)
    if nat == "beach":
        return ("sight", "beach", 60)
    if nat == "waterfall":
        return ("sight", "nature", 50)
    if nat == "peak":
        return ("sight", "nature", 120)
    if leis in ("park", "nature_reserve", "garden"):
        return ("sight", "nature", 60)
    if am == "place_of_worship":
        return ("sight", "temple", 70)
    if hist:
        return ("sight", "history", 60)
    if tour == "attraction":
        return ("sight", "attraction", 60)
    return None


def score(t, cat, sub, name):
    s = 1.0
    if t.get("wikidata"):
        s += 4
    if t.get("wikipedia"):
        s += 2
    if t.get("heritage"):
        s += 2
    if t.get("website") or t.get("contact:website"):
        s += 0.5
    if t.get("name:en"):
        s += 1
    if sub == "temple" and TEMPLE_MINOR.search(name):
        s -= 1.5
    if sub == "history" and t.get("historic") in ("memorial",):
        s -= 0.8
    if sub == "history" and t.get("historic") == "tomb" and not re.search(r"릉|총|고분", name):
        s -= 1.5
    if cat == "food" and t.get("cuisine"):
        s += 0.5
    if cat == "stay" and t.get("stars"):
        try:
            s += float(t["stars"]) / 2
        except ValueError:
            pass
    return round(s, 2)


HANGUL = re.compile(r"[가-힣]")
# 쇼핑(2026-12-29 EJ: 「백화점·아울렛·대형쇼핑몰·이마트·홈플러스 등 비회원제로 방문 가능한 곳」)
MART_RE = re.compile(r"(^|\s)(농협\s*)?이마트|홈플러스|롯데마트|트레이더스|메가마트|하나로클럽")  # 「이마트」는 앞이 글자면 안 됨(케이마트·오케이마트)
SHOP_NO = re.compile(r"24|에브리데이|익스프레스|슈퍼|하이마트|코스트코|빅마켓|면세|폐점|\(폐|농기계|자재|중고|철물|공구|가전|가구|출입구|출구|휴대폰|다이소|아파트|프레지던스|^상가$|식품관|별관|Gate|게이트")
SHOP_BIG = re.compile(r"백화점|아울렛|아웃렛|스타필드|쇼핑몰|월드몰|더현대|타임스퀘어|IFC|코엑스몰|롯데몰|현대시티몰|AK플라자|갤러리아|신세계")
SHOP_EN = [(re.compile(r"^(E-?Mart|Emart|emart)\s*", re.I), "이마트 "), (re.compile(r"^Homeplus\s*", re.I), "홈플러스 "), (re.compile(r"^Lotte\s*Mart\s*", re.I), "롯데마트 ")]
places, seen = [], set()
for fn in ("pois.json", "nature.json", "shopping.json"):
    if not os.path.exists(os.path.join(SRC, fn)):
        continue
    for e in load(fn):
        t = e.get("tags", {})
        name = (t.get("name") or "").strip()
        if not HANGUL.search(name) and HANGUL.search(t.get("name:ko") or ""):
            name = t["name:ko"].strip()  # 영문 이름만 있으면 한국어 이름으로
        name = re.sub(r"\s*\([A-Za-z][^)]*\)$", "", name)  # 「무릉계곡 (Mureung Valley)」 → 「무릉계곡」
        if not name:
            continue
        c = e.get("center") or e
        if "lat" not in c:
            continue
        k = classify(t)
        if not k:
            continue
        cat, sub, dwell = k
        if cat == "shop" and sub in ("mall", "mart"):
            if not HANGUL.search(name):
                for rx, ko in SHOP_EN:
                    name = rx.sub(ko, name).strip()
            if not HANGUL.search(name) or SHOP_NO.search(name):
                continue
            if re.fullmatch(r"현대|신세계|롯데|갤러리아", name):
                name += "백화점"  # 상호만 적힌 백화점(「현대」 → 「현대백화점」)
            if MART_RE.search(name):
                sub, dwell = "mart", 60
            elif sub == "mart" or re.search(r"마트(\s*\S+점)?$", name):
                continue  # 체인이 아닌 동네 슈퍼마켓·하나로마트(하나로클럽만 남김)
            elif re.search(r"아울렛|아웃렛", name):
                dwell = 120
        if cat in ("sight", "culture") and not HANGUL.search(name):
            continue  # 한국어 이름이 없는 관광지(대개 영문 중복 항목)는 뺀다
        if cat in ("sight", "culture") and re.search(r"주차장|화장실|매표소|관리사무소|안내소|관리소$|공영주차|수련원|연수원|청소년수련", name):
            continue  # 편의 시설은 관광지가 아님
        if cat == "sight" and re.search(r"축구|야구|체육|운동장|경기장|골프|테니스|게이트볼|족구|풋살|인조잔디", name):
            continue  # 운동 시설은 관광지에서 뺀다
        if cat == "stay" and re.search(r"출장|뷔페|예식|웨딩|컨벤션|연수원|사우나|찜질", name):
            continue
        if cat == "sight" and sub == "temple" and t.get("religion") not in (None, "buddhist"):
            continue
        key = (name, round(c["lat"], 3), round(c["lon"], 3))
        if key in seen:
            continue
        seen.add(key)
        si = sgg_of(c["lat"], c["lon"])
        if si < 0:
            continue
        web = t.get("website") or t.get("contact:website") or ""
        if web and not web.startswith("http"):
            web = "http://" + web
        extra = {}
        if t.get("cuisine"):
            extra["cu"] = t["cuisine"].split(";")[0]
        if t.get("name:en"):
            extra["en"] = t["name:en"]
        if web and not EMAIL_RE.search(web):
            extra["w"] = web
        if t.get("wikipedia"):
            extra["wp"] = t["wikipedia"]
        if t.get("opening_hours"):
            extra["oh"] = t["opening_hours"][:60]
        sc = score(t, cat, sub, name) + (2 if cat == "shop" and sub == "mall" and SHOP_BIG.search(name) else 0)
        places.append([f"{e['type'][0]}{e['id']}", cat, sub, name, round(c["lat"], 5), round(c["lon"], 5), si, sc, dwell, extra])

# 같은 백화점·마트가 node·건물로 두 번 들어온 것 지우기(같은 종류, 앞 4글자 같고 200m 안 — 마리오아울렛 2관·3관, 아이파크몰 ○○파크 등)
_shops = []
for p in places:
    if p[1] == "shop" and p[2] in ("mall", "mart"):
        if any(q[2] == p[2] and q[3][:4] == p[3][:4] and abs(q[4] - p[4]) < 0.0018 and abs(q[5] - p[5]) < 0.0022 for q in _shops):
            p[1] = "_dup"
        else:
            _shops.append(p)
places = [p for p in places if p[1] != "_dup"]

# ---------- 큐레이션 보강 (data/curated/<시도>.json) ----------
cur_fn = os.path.join(ROOT, "data", "curated", f"{AREA}.json")
CHAIN = re.compile(r"(?i)starbucks|tom ?n ?toms|ediya|twosome|hollys|angel-?in-?us|paris ?baguette|mcdonald|lotteria|burger ?king|mega ?(mgc )?coffee|paik|compose ?coffee|스타벅스|이디야|투썸|메가(MGC)?커피|빽다방|컴포즈|파스쿠찌|할리스|엔제리너스|탐앤탐스|커피빈|맥도날드|롯데리아|버거킹|KFC|맘스터치|서브웨이|파리바게뜨|뚜레쥬르|배스킨|던킨|김밥천국|교촌|BBQ|BHC")
for p in places:
    if p[1] in ("food", "cafe") and CHAIN.search(p[3]):
        p[7] = round(p[7] - 2.5, 2)
        p[9]["ch"] = 1
if os.path.exists(cur_fn):
    cur = json.load(open(cur_fn, encoding="utf8"))
    BOOST = sorted(cur.get("boost", {}).items(), key=lambda kv: -len(kv[0]))
    SUFFIX = re.compile(r"역사관|박물관|전시관|기념관|매표소|주차장|안내소|입구|휴게소|식당|카페")
    for p in places:
        if p[1] not in ("sight", "culture", "shop"):
            continue
        for nm, bonus in BOOST:  # 가장 긴 키 하나만, '○○역사관' 같은 부속 시설은 제외
            if nm in p[3] and not (SUFFIX.search(p[3]) and not SUFFIX.search(nm)):
                p[7] = round(p[7] + bonus, 2)
                break
    for i, (nm, cat, sub, la, ln, sc, dwell, _note) in enumerate(cur.get("add", [])):
        si = sgg_of(la, ln)
        if si >= 0:
            places.append([f"c{AREA}-{i}", cat, sub, nm, la, ln, si, sc, dwell, {"cur": 1}])
# ---------- 유네스코 세계유산 (data/curated/world-heritage.json, EJ 네이버 지도 폴더 기준) ----------
whf = os.path.join(ROOT, "data", "curated", "world-heritage.json")
if os.path.exists(whf):
    WH = json.load(open(whf, encoding="utf8"))
    props = {p["id"]: p for p in WH["props"]}
    DW = {"tombs": 50, "villages": 120, "sansa": 80, "seowon": 60, "dolmen": 50, "getbol": 60}
    nk2 = lambda n: re.sub(r"\s|\(.*?\)", "", n)
    n_add = n_mark = 0
    ANNEX = re.compile(r"박물관|전시관|기념관|문화관|역사관|뮤지엄|미술관|아트|비$|좌상|입상|석등|석탑|철솥|석련지|당간|승탑|부도|대종|안내소|매표소|주차장|휴게소|식당")
    ALIAS = {"seokguram": ["불국사"], "gyeongju": ["첨성대", "대릉원", "동궁과 월지", "황룡사지", "분황사", "남산"]}
    ALIAS_BY = {"47": ALIAS, "50": {"jeju": ["성산일출봉", "만장굴", "거문오름", "한라산국립공원", "한라산"]}}  # 제주 화산섬과 용암동굴
    for pid, names in ALIAS_BY.get(AREA, {}).items():
        for p in places:
            if p[1] in ("sight", "culture") and any(nk2(p[3]) == nk2(n) or nk2(p[3]).startswith(nk2("경주 " + n)) or nk2(p[3]) == nk2("경주 " + n) for n in names) and not ANNEX.search(p[3]):
                pr = props[pid]
                p[9].update({"wh": pr["kr"], "wy": pr["y"]})
                p[7] = max(p[7], 12)
    for i, x in enumerate(WH["sites"]):
        si = sgg_of(x["lat"], x["lng"])
        if si < 0 or not Point(x["lng"], x["lat"]).within(unary_union([g["geom"] for g in sgg]).buffer(0.005)):
            continue
        pr = props[x["p"]]
        info = {"wh": pr["kr"], "wy": pr["y"]}
        if x.get("sid"):
            info["sid"] = x["sid"]
        ko = nk2(x["ko"])
        sim = lambda n: (len(n) >= 3 and len(ko) >= 3) and (n[:3] in ko or ko[:3] in n or n in ko or ko in n)
        near = [p for p in places if p[1] in ("sight", "culture") and abs(p[4] - x["lat"]) < 0.008 and abs(p[5] - x["lng"]) < 0.01
                and sim(nk2(p[3])) and not ANNEX.search(p[3])]
        if near:
            for p in near:
                p[9].update(info)
                p[7] = max(p[7], 12)
            n_mark += 1
        else:
            places.append([f"w{AREA}-{i}", "sight", "heritage", x["ko"], round(x["lat"], 5), round(x["lng"], 5), si, 12, DW.get(x["p"], 90), {**info, "cur": 1}])
            n_add += 1
    print("세계유산", n_mark, "곳 표시 ·", n_add, "곳 추가")

# ---------- 문학 작품 배경지 (data/curated/literature.json, 작품 중심, 2026-12-15 EJ 「ABC로」) ----------
# 작품마다 장소 목록. status "ok"만 빌드에 넣는다("review" = EJ 확인 대기, "no" = 뺌).
# 장소에 add([위도, 경도, 분류, 세부, 점수, 머무는 분])가 있으면 새로 넣고, 없으면 key(기본 = name)가 이름에 든 기존 장소에 표시.
LIT_TAGS = []  # [key, 표시 글, [지역], 작품 id] — themes.json 작가 키보다 먼저 맞춘다
lf = os.path.join(ROOT, "data", "curated", "literature.json")
if os.path.exists(lf):
    LIT = json.load(open(lf, encoding="utf8"))
    n_la = n_lt = 0
    for w in LIT["works"]:
        for j, x in enumerate(w["places"]):
            if x.get("status") != "ok" or x["area"] != AREA:
                continue
            note = f"{w['genre'] if w['author'] == '작자 미상' else w['author']} 「{w['title']}」" + (f" · {x['tag']}" if x.get("tag") else "")
            if x.get("add"):
                la, ln, cat, sub, sc, dwell = x["add"]
                si = sgg_of(la, ln)
                if si >= 0:
                    places.append([f"l{AREA}-{w['id']}-{j}", cat, sub, x["name"], la, ln, si, sc, dwell, {"cur": 1}])
                    n_la += 1
            LIT_TAGS.append([x.get("key", x["name"]), note, [AREA], w["id"]])
            if x.get("boost"):
                for p in places:
                    if p[1] in ("sight", "culture") and x.get("key", x["name"]) in p[3]:
                        p[7] = round(p[7] + x["boost"], 2)
            n_lt += 1
    print("작품 배경지", n_lt, "곳 (새로", n_la, ")")

# ---------- 작품별 촬영지 (data/curated/film/*.json, 작품마다 파일 하나, 2026-12-15 EJ 시안 v2 승인) ----------
# grade "A"이고 skip이 없는 장소만 넣는다(B = 출처 1곳·장면 불명, 기록만). match = 이미 있는 장소 이름(그 장소에 표시),
# 없으면 at([위도, 경도, 분류, 세부, 점수, 머무는 분, 좌표 출처])로 새로 넣는다. also = [[지역 코드, 시·군 이름]] 다른 지역 일정에도 같은 id로.
# 장소에 붙는 값: fw 작품 id 목록(f-<slug>), fx [[작품, 종류 film/model/related, 장면, (아이콘)]], fz 방문 주의(fc는 맛집차트 순위라 다른 이름).
FILM_IDS = {}  # 작품 제목 → id. themes.json 촬영지 표시(이름만)도 같은 작품이면 같은 id로 묶는다.
FILM_GENERIC = re.compile(r"세트장|촬영소|영화제")  # 작품이 아닌 표시는 작품 고르기에 넣지 않는다
n_fa = n_ft = 0
for ff in sorted(glob.glob(os.path.join(ROOT, "data", "curated", "film", "*.json"))):
    FW = json.load(open(ff, encoding="utf8"))
    wid = "f-" + FW["slug"]
    FILM_IDS[FW["work"]] = wid
    for j, x in enumerate(FW["places"]):
        if x.get("grade") != "A" or x.get("skip"):
            continue
        for reg, sgn in [(x["region"], None)] + [tuple(a) for a in x.get("also", [])]:
            if {"27a": "27", "31": "27"}.get(reg, reg) != AREA:
                continue
            nm = x.get("display", x["name"])
            tgt = None
            if x.get("match") and sgn is None:
                # 이름이 같은 식당·카페(서울 식당 「경복궁」 등)보다 관광지·숙소를 먼저, 같으면 점수 높은 곳 (2026-12-15)
                cand = sorted((p for p in places if p[3] == x["match"]), key=lambda p: (p[1] in ("food", "cafe"), -p[7]))
                tgt = cand[0] if cand else None
                if tgt is None:
                    print("  촬영지 연결 실패:", FW["work"], x["match"])
                    continue
                if "촬영" in tgt[3]:  # 「주문진 방사제 (도깨비 촬영지)」 같은 이름은 실제 이름으로
                    tgt[3] = nm
            elif x.get("at"):
                la, ln, cat, sub, sc, dwell = x["at"][:6]
                tgt = next((p for p in places if p[3] == nm and abs(p[4] - la) < 0.003 and abs(p[5] - ln) < 0.003), None)
                if tgt is None:
                    si = next((i for i, g in enumerate(sgg) if g["name"] == sgn), -1) if sgn else sgg_of(la, ln)
                    if si < 0:
                        print("  촬영지 지역 밖:", nm)
                        continue
                    tgt = [x.get("id") or f"f{AREA}-{FW['slug']}-{j}", cat, sub, nm, la, ln, si, sc, dwell, {"cur": 1}]
                    places.append(tgt)
                    n_fa += 1
            if tgt is None:
                continue
            fx = tgt[9].setdefault("fx", [])
            if not any(e[0] == FW["work"] for e in fx):
                fx.append([FW["work"], x.get("kind", "film"), x.get("scene", "")] + ([x["icon"]] if x.get("icon") else []))
            fwl = tgt[9].setdefault("fw", [])
            if wid not in fwl:
                fwl.append(wid)
            if x.get("caution"):
                tgt[9]["fz"] = x["caution"]
            tgt[9]["th"], tgt[9]["tn"] = "film", "·".join(e[0] for e in fx)
            tgt[7] = max(tgt[7], 4.5)
            n_ft += 1
print("작품 촬영지", n_ft, "곳 (새로", n_fa, ")")

# ---------- 테마: 영화·드라마 촬영지, 문학기행 (data/curated/themes.json) ----------
thf = os.path.join(ROOT, "data", "curated", "themes.json")
if os.path.exists(thf):
    TH = json.load(open(thf, encoding="utf8"))
    nth = {"film": 0, "lit": 0}
    for p in places:  # OSM에 카페로 올라간 문학관(경남문학관·추리문학관 등)은 문화시설로 (2026-12-13)
        if p[1] in ("cafe", "food") and re.search(r"문학관$|문학기념관$", p[3]):
            p[1], p[2] = "culture", "museum"
            p[9].pop("ch", None)
    for p in places:
        if p[1] not in ("sight", "culture"):
            continue
        if p[9].get("fw"):  # 작품별 촬영지 기록(data/curated/film)이 먼저
            continue
        for k in ("film", "lit"):
            # 항목 = [key, 작품·작가] 또는 [key, 작품·작가, [지역 코드…]] (흔한 이름은 지역을 묶음, 2026-12-15)
            cand = (sorted(LIT_TAGS, key=lambda x: -len(x[0])) if k == "lit" else []) + sorted(TH[k], key=lambda x: -len(x[0]))
            hit = next((e for e in cand if e[0] in p[3] and (len(e) < 3 or AREA in e[2])), None)
            note = hit[1] if hit else None
            if note is None and re.search(TH[k + "_re"], p[3]) and not re.search(TH[k + "_not"], p[3]):
                note = ""
            if note is not None and not re.search(TH[k + "_not"], p[3]):
                p[9]["th"] = k
                if note:
                    p[9]["tn"] = note
                if k == "film" and note and not FILM_GENERIC.search(note):
                    p[9]["fw"] = [FILM_IDS.get(note, "t-" + note)]  # 이름만으로 표시한 작품도 작품 고르기에(조사 전)
                if hit and len(hit) > 3:
                    p[9]["lw"] = hit[3]  # 작품 id → 앱 「문학 작품」 고르기(docs/data/works.json, build_works.py)
                nth[k] += 1
                break
    print("테마 촬영지", nth["film"], "· 문학", nth["lit"])

# ---------- 관광공사 한옥 숙소 (data/tourapi/stay/<날짜>/hanok.json, 가장 최근 것, collect_tourapi.py stay) ----------
hk_files = sorted(glob.glob(os.path.join(ROOT, "data", "tourapi", "stay", "*", "hanok.json")))
if hk_files:
    HK = json.load(open(hk_files[-1], encoding="utf8"))
    region = unary_union([g["geom"] for g in sgg]).buffer(0.003)
    nkh = lambda n: re.sub(r"\s|\(.*?\)|\[.*?\]|한옥스테이|한옥|펜션|게스트하우스", "", n)
    n_h = 0
    for r in HK["rows"]:
        la, ln = r["lat"], r["lng"]
        if not region.contains(Point(ln, la)):
            continue
        si = sgg_of(la, ln)
        if si < 0:
            continue
        # 같은 숙소의 OSM 항목은 지운다(200m 안, 이름이 겹치면)
        places[:] = [p for p in places if not (p[1] == "stay" and abs(p[4] - la) < 0.002 and abs(p[5] - ln) < 0.0024
                                                 and nkh(p[3]) and nkh(r["name"]) and (nkh(p[3]) in nkh(r["name"]) or nkh(r["name"]) in nkh(p[3])))]
        ex = {"ad": r["addr"], "tid": r["id"]}
        if r.get("tel"):
            ex["tel"] = r["tel"][:40]
        if r.get("img"):
            ex["img"] = r["img"]
        sc = 3 + (1 if r.get("img") else 0) + (0.5 if r.get("tel") else 0) + (0.5 if (r.get("mod") or "") >= "2024" else 0)
        places.append([f"h{AREA}-{n_h}", "stay", "hanok", r["name"], la, ln, si, sc, 0, ex])
        n_h += 1
    print("관광공사 한옥", HK["base"], n_h, "곳")

# ---------- 관광공사 맛집차트 (data/foodchart/<기준월>/<시도>.json, 가장 최근 것) ----------
import glob
fc_files = sorted(glob.glob(os.path.join(ROOT, "data", "foodchart", "*", f"{AREA}.json")))
food_base = ""
if fc_files:
    fc = json.load(open(fc_files[-1], encoding="utf8"))
    food_base = fc["base"]
    agg = {}
    for r in fc["rows"]:
        if not r.get("lat") or not r.get("name") or CHAIN.search(r["name"]) or re.search(r"DT점|드라이브", r["name"]):
            continue
        k = (r["name"], r["addr"])
        a = agg.setdefault(k, {"r": r, "v": 99, "l": 99})
        a[r["who"][0]] = min(a[r["who"][0]], r["rank"])
    nk = lambda n: re.sub(r"\s|\(.*?\)|본점|지점", "", n)
    added = 0
    for (nm, addr), a in agg.items():
        r = a["r"]
        la, ln = round(float(r["lat"]), 5), round(float(r["lng"]), 5)
        si = sgg_of(la, ln)
        if si < 0:
            continue
        cat = "cafe" if r["ico"] in ("cafe", "bakery") else "food"
        # 같은 가게의 OSM 항목은 지운다(150m 안, 이름 포함 관계)
        places[:] = [p for p in places if not (p[1] in ("food", "cafe") and abs(p[4] - la) < 0.0015 and abs(p[5] - ln) < 0.0018
                                                 and (nk(p[3]) in nk(nm) or nk(nm) in nk(p[3])))]
        sc = 6 + max(0, 11 - a["v"]) * 0.35 + max(0, 11 - a["l"]) * 0.15
        ex = {"fc": [a["v"] if a["v"] < 99 else 0, a["l"] if a["l"] < 99 else 0], "k": r["kind"], "ad": addr}
        if r.get("kto"):
            ex["kto"] = r["kto"]
        places.append([f"f{AREA}-{added}", cat, "restaurant" if cat == "food" else "cafe", nm, la, ln, si, round(sc, 2), 60 if cat == "food" else 45, ex])
        added += 1
    print("맛집차트", food_base, added, "곳")
print("장소", len(places))
from collections import Counter
print(Counter((p[1], p[2]) for p in places))

# ---------- 교통 거점 ----------
STATIONS_BY_AREA = {"52": {"익산": "k", "전주": "k", "정읍": "k", "남원": "k", "김제": "k", "군산": "i", "임실": "i", "오수": "i", "삼례": "i", "신태인": "i", "함열": "i", "대야": "i"},
  "27": {"동대구": "k", "서대구": "k", "대구": "i", "울산(통도사)": "k", "울산": "k", "태화강": "e", "북울산": "e", "남창": "i", "덕하": "i", "화본": "i"},
  "30": {"대전": "k", "서대전": "k", "신탄진": "i", "조치원": "i", "전의": "i"},
  "28": {"인천": "i", "주안": "i", "부평": "i", "검암": "i"},
  "50": {},
  "51": {"강릉": "k", "진부": "k", "진부(오대산)": "k", "평창": "k", "둔내": "k", "횡성": "k", "만종": "k", "서원주": "k", "원주": "e", "정동진": "k", "묵호": "k", "동해": "k",
    "춘천": "i", "남춘천": "i", "강촌": "i", "김유정": "i", "삼척": "i", "정선": "i", "민둥산": "i", "사북": "i", "고한": "i", "태백": "i", "철암": "i", "도계": "i", "영월": "i"},
  "44": {"천안아산": "k", "공주": "k", "논산": "k", "계룡": "k", "천안": "i", "아산": "i", "온양온천": "i", "신창": "i", "예산": "i", "삽교": "i", "홍성": "i", "광천": "i", "대천": "i", "웅천": "i", "서천": "i", "장항": "i", "합덕": "i", "연산": "i", "강경": "i"},
  "43": {"오송": "k", "영동": "k", "충주": "e", "앙성온천": "e", "주덕": "e", "살미": "e", "수안보온천": "e", "제천": "e", "단양": "e", "청주": "i", "청주공항": "i", "오근장": "i", "증평": "i", "옥천": "i", "심천": "i", "황간": "i", "음성": "i"},
  "48": {"부산": "k", "구포": "k", "부전": "e", "센텀": "e", "신해운대": "e", "기장": "e", "사상": "i",
    "밀양": "k", "진영": "k", "창원중앙": "k", "창원": "k", "마산": "k", "진주": "k", "물금": "k", "삼랑진": "i", "하동": "i", "북천": "i", "함안": "i"}, "11": {"서울": "k", "용산": "k", "수서": "k", "청량리": "e", "영등포": "i", "상봉": "e"}, "41": {
    "광명": "k", "수원": "k", "행신": "k", "평택지제": "k", "동탄": "k", "양평": "e", "용문": "e",
    "평택": "i", "오산": "i", "가평": "i", "청평": "i", "지평": "i", "연천": "i", "안성": "i",
}, "46": {
    "광주송정": "k", "나주": "k", "목포": "k", "장성": "k", "순천": "k", "여천": "k", "여수엑스포": "k", "곡성": "k", "구례구": "k",
    "광주": "i", "광양": "i", "보성": "i", "벌교": "i", "화순": "i", "함평": "i", "무안": "i", "백양사": "i", "영암": "i", "강진": "i", "해남": "i", "전남장흥": "i",
}}
STATIONS = STATIONS_BY_AREA.get(AREA) or {  # 역: 정차 열차 등급 (k=KTX/SRT, e=KTX-이음, i=ITX·무궁화)
    "김천(구미)": "k", "동대구": "k", "서대구": "k", "경주": "k", "포항": "k", "안동": "e", "영주": "e", "영천": "e", "의성": "e",
    "문경": "e", "영덕": "i", "울진": "i", "후포": "i", "구미": "i", "경산": "i", "점촌": "i", "상주": "i", "예천": "i", "봉화": "i", "청도": "i",
}
# ---------- 식당·카페가 너무 많은 시·군·구는 OSM 항목을 점수 순으로 줄인다(맛집차트는 모두 유지) ----------
CAP = {"food": 250, "cafe": 80}
from collections import defaultdict
grp = defaultdict(list)
for p in places:
    if p[1] in CAP and not p[9].get("fc"):
        grp[(p[6], p[1])].append(p)
drop = set()
for (si, cat), ls in grp.items():
    if len(ls) > CAP[cat]:
        ls.sort(key=lambda p: (-p[7], -len(p[9]), p[0]))
        drop.update(p[0] for p in ls[CAP[cat]:])
if drop:
    places[:] = [p for p in places if p[0] not in drop]
    print("OSM 식당·카페 줄임", len(drop), "→ 장소", len(places))

st, tm = [], []
for e in load("transit.json"):
    t = e.get("tags", {})
    c = e.get("center") or e
    nm = t.get("name") or ""
    if t.get("railway") == "station" and nm in STATIONS and (t.get("operator") in ("한국철도공사", "SR", "에스알", "주식회사 에스알", "(주)에스알") or t.get("train") == "yes") and not any(s[0] == nm for s in st):
        st.append([nm, STATIONS[nm], round(c["lat"], 4), round(c["lon"], 4)])
    if t.get("amenity") == "bus_station" and "터미널" in nm and "예정" not in nm and "시내" not in nm and not any(x[0] == nm.replace(" ", "") for x in tm):
        tm.append([nm.replace(" ", ""), round(c["lat"], 4), round(c["lon"], 4), 1 if "고속" in nm else 0])
print("역", len(st), "터미널", len(tm))

import watermark
print("표식", watermark.mark(places), "곳")
out = {"area": AREA, "name": AREA_NAME, "source": "OpenStreetMap", "built": TAG.split("-")[0], "foodBase": food_base,
       "sgg": [{"n": s["name"], "c": s["c"]} for s in sgg], "stations": st, "terminals": tm,
       "places": places}
dst = os.path.join(ROOT, "docs", "data", f"{AREA}.json")
os.makedirs(os.path.dirname(dst), exist_ok=True)
txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
assert not EMAIL_RE.search(txt), "메일 주소 형식 문자열이 있습니다"
open(dst, "w", encoding="utf8").write(txt)
print(dst, len(txt) // 1024, "KB")

# 대구·울산(27)은 앱에서 대구→「대구·경북」, 울산→「부산·울산·경남」으로 묶으므로 따로도 저장한다(27a 대구, 31 울산). 27.json은 예전 링크용으로 둔다.
if AREA == "27":
    for pre, code, nm in (("대구 ", "27a", "대구"), ("울산 ", "31", "울산")):
        keep = [i for i, s in enumerate(sgg) if s["name"].startswith(pre)]
        remap = {o: n for n, o in enumerate(keep)}
        sub = dict(out, area=code, name=nm, sgg=[out["sgg"][i] for i in keep],
                   places=[p[:6] + [remap[p[6]]] + p[7:] for p in places if p[6] in remap],
                   stations=[x for x in st if sgg_of(x[2], x[3]) in remap], terminals=[x for x in tm if sgg_of(x[1], x[2]) in remap])
        t2 = json.dumps(sub, ensure_ascii=False, separators=(",", ":"))
        assert not EMAIL_RE.search(t2)
        open(os.path.join(ROOT, "docs", "data", f"{code}.json"), "w", encoding="utf8").write(t2)
        print(code, nm, len(sub["sgg"]), "시군구", len(sub["places"]), "곳", "역", [x[0] for x in sub["stations"]])
