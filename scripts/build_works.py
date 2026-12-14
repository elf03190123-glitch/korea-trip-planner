"""문학 작품 목록 → docs/data/works.json (앱 「문학기행」 아래 작품 고르기용, 2026-12-15 EJ 「작품 10개부터 D 적용」).

data/curated/literature.json의 ok 작품 중, 지역 빌드(docs/data/<코드>.json)에서 실제로 작품 표시(lw)가 붙은 장소가 있는 것만 넣는다.
지역 빌드를 다시 한 뒤에 돌린다:  python scripts/build_works.py
결과: [{id, t 제목, a 작가, g 갈래, at: [[파일 코드, 시·군 이름, 장소 수], …]}]
촬영지 작품(2026-12-15 EJ 시안 v2 승인)도 함께: k "film", id f-<slug>(data/curated/film 조사 기록) 또는 t-<작품>(themes.json 이름 표시만), a 방송·배급, g 드라마·영화·애니메이션.
시청 국가별 인기(2026-12-15 EJ 승인): pop = {나라 코드: 넷플릭스 나라별 주간 Top 10에 든 주 수} — data/netflix-top10/ 가장 최근 tsv + titles.json.
"""
import json, os, glob, collections, csv, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIT = json.load(open(os.path.join(ROOT, "data", "curated", "literature.json"), encoding="utf8"))
cnt = collections.defaultdict(collections.Counter)
fcnt = collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(os.path.join(ROOT, "docs", "data", "*.json"))):
    code = os.path.basename(f)[:-5]
    if code in ("27", "works"):  # 27 = 예전 링크용(27a·31과 겹침)
        continue
    d = json.load(open(f, encoding="utf8"))
    for p in d["places"]:
        w = p[9].get("lw") if isinstance(p[9], dict) else None
        if w:
            cnt[w][(code, d["sgg"][p[6]]["n"])] += 1
        for fw in (p[9].get("fw") or []) if isinstance(p[9], dict) else []:
            fcnt[fw][(code, d["sgg"][p[6]]["n"])] += 1
out = []
for w in LIT["works"]:
    if w["id"] in cnt:
        at = [[c, s, n] for (c, s), n in sorted(cnt[w["id"]].items(), key=lambda kv: -kv[1])]
        out.append({"id": w["id"], "t": w["title"], "a": w["author"], "g": w["genre"], "at": at})
GK = {"drama": "드라마", "film": "영화", "animation": "애니메이션"}
FILM = {}
for ff in sorted(glob.glob(os.path.join(ROOT, "data", "curated", "film", "*.json"))):
    x = json.load(open(ff, encoding="utf8"))
    FILM["f-" + x["slug"]] = (x["work"], x.get("by", ""), GK.get(x.get("type"), ""))
# 시청 국가별 넷플릭스 Top 10 주 수
NAT = ["JP", "TW", "HK", "TH", "VN", "PH", "ID", "MY", "SG", "US"]
POP = {}
tsvs = sorted(glob.glob(os.path.join(ROOT, "data", "netflix-top10", "all-weeks-countries-*.tsv")))
if tsvs:
    TT = json.load(open(os.path.join(ROOT, "data", "netflix-top10", "titles.json"), encoding="utf8"))
    want = collections.defaultdict(list)  # 넷플릭스 제목 → [(slug, 시즌 정규식)]
    for slug, ts in TT.items():
        if slug != "_":
            for t, sre in ts:
                want[t].append((slug, re.compile(sre) if sre else None))
    wk = collections.defaultdict(set)
    for r in csv.DictReader(open(tsvs[-1], encoding="utf-8"), delimiter="	"):
        if r["country_iso2"] in NAT and r["show_title"] in want:
            for slug, sre in want[r["show_title"]]:
                if sre is None or sre.search(r["season_title"]):
                    wk[(slug, r["country_iso2"])].add(r["week"])
    for (slug, c), ws in wk.items():
        POP.setdefault(slug if slug.startswith("t-") else "f-" + slug, {})[c] = len(ws)
    print("넷플릭스 Top 10:", os.path.basename(tsvs[-1]), "· 기록 있는 작품", len(POP))
fl = []
for fid, c in fcnt.items():
    t, a, g = FILM.get(fid) or (fid[2:], "", "")
    at = [[k[0], k[1], n] for k, n in sorted(c.items(), key=lambda kv: -kv[1])]
    w = {"id": fid, "t": t, "a": a, "g": g, "k": "film", "at": at}
    if POP.get(fid):
        w["pop"] = POP[fid]
    fl.append(w)
fl.sort(key=lambda w: (-sum(a[2] for a in w["at"]), not w["id"].startswith("f-"), w["t"]))
out += fl
miss = [w["title"] for w in LIT["works"] if w["id"] not in cnt and any(x["status"] == "ok" for x in w["places"])]
json.dump(out, open(os.path.join(ROOT, "docs", "data", "works.json"), "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
print("문학 작품", len(out) - len(fl), "개 · 촬영지 작품", len(fl), "개", "· 장소 없음:", miss or "없음")
