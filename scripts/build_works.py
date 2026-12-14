"""문학 작품 목록 → docs/data/works.json (앱 「문학기행」 아래 작품 고르기용, 2026-12-15 EJ 「작품 10개부터 D 적용」).

data/curated/literature.json의 ok 작품 중, 지역 빌드(docs/data/<코드>.json)에서 실제로 작품 표시(lw)가 붙은 장소가 있는 것만 넣는다.
지역 빌드를 다시 한 뒤에 돌린다:  python scripts/build_works.py
결과: [{id, t 제목, a 작가, g 갈래, at: [[파일 코드, 시·군 이름, 장소 수], …]}]
"""
import json, os, glob, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIT = json.load(open(os.path.join(ROOT, "data", "curated", "literature.json"), encoding="utf8"))
cnt = collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(os.path.join(ROOT, "docs", "data", "*.json"))):
    code = os.path.basename(f)[:-5]
    if code in ("27", "works"):  # 27 = 예전 링크용(27a·31과 겹침)
        continue
    d = json.load(open(f, encoding="utf8"))
    for p in d["places"]:
        w = p[9].get("lw") if isinstance(p[9], dict) else None
        if w:
            cnt[w][(code, d["sgg"][p[6]]["n"])] += 1
out = []
for w in LIT["works"]:
    if w["id"] in cnt:
        at = [[c, s, n] for (c, s), n in sorted(cnt[w["id"]].items(), key=lambda kv: -kv[1])]
        out.append({"id": w["id"], "t": w["title"], "a": w["author"], "g": w["genre"], "at": at})
miss = [w["title"] for w in LIT["works"] if w["id"] not in cnt and any(x["status"] == "ok" for x in w["places"])]
json.dump(out, open(os.path.join(ROOT, "docs", "data", "works.json"), "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
print("작품", len(out), "개", "· 장소 없음:", miss or "없음")
