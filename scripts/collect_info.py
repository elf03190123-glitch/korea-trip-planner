"""관광공사 TourAPI 사진·소개 → docs/data/info/<파일>.json (장소 id → {t, img, ov, ad, tt}).

장소마다 키워드 검색(searchKeyword2) 1번 + 상세(detailCommon2) 1번 = 2회 호출. 개발계정 하루 한도가 있으니 필요한 장소만 받는다.

사용:
  python scripts/collect_info.py 47 n312232380 c47-3 ...     # 앱 데이터 파일 코드 + 장소 id들
  python scripts/collect_info.py 47 @ids.txt                  # id 목록 파일(한 줄에 하나)
이미 받은 id는 건너뛴다(다시 받으려면 --force).
"""
import json, os, re, sys, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_tourapi import call, ROOT

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
nk = lambda n: re.sub(r"\s|\(.*?\)|\[.*?\]|[·.,\-]", "", n or "")


def km(a, b):
    return 6371 * 2 * math.asin(math.sqrt(math.sin(math.radians(b[0] - a[0]) / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2))


def clean(t):
    t = re.sub(r"<br\s*/?>", "\n", t or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"&nbsp;", " ", t).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").replace("&quot;", '"')
    t = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()
    t = EMAIL_RE.sub("", t)
    return t[:900] + ("…" if len(t) > 900 else "")


def keywords(name):
    kw = re.sub(r"\(.*?\)|\[.*?\]", "", name).strip()
    out = [kw]
    out.append(re.sub(r"\s*\S*(본점|지점|점)$", "", kw))            # 교리김밥 경주본점 → 교리김밥
    last = kw.split()[-1]
    out += [last, re.sub(r"지구$", "", last)]                         # 경주역사유적지구 대릉원지구 → 대릉원
    out.append(re.sub(r"^.*?역사유적(지구)?|지구$", "", kw.replace(" ", "")))  # 경주역사유적월성지구 → 월성
    seen = []
    for k in out:
        k = k.strip()
        if len(k) >= 2 and k not in seen:
            seen.append(k)
    return seen


def best_match(p):
    name, la, ln = p[3], p[4], p[5]
    for kw in keywords(name):
        items, _ = call("searchKeyword2", numOfRows=30, pageNo=1, keyword=kw, arrange="A")
        best, bs = None, 0
        for it in items:
            try:
                d = km((la, ln), (float(it["mapy"]), float(it["mapx"])))
            except (KeyError, ValueError):
                continue
            a, b = nk(kw), nk(it.get("title"))
            sim = 3 if a == b else 2 if (a and b and ((a in b and (len(a) >= 3 or b.endswith(a))) or (b in a and len(b) >= 3))) else 0  # 두 글자는 끝이 맞을 때만(월성 ≠ 월성이랑)
            if sim == 0 or d > 2.0:
                continue
            sc = sim - d
            if sc > bs:
                best, bs = it, sc
        if best:
            return best
        time.sleep(0.2)
    return None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    code, ids = args[0], args[1:]
    if len(ids) == 1 and ids[0].startswith("@"):
        ids = [x.strip() for x in open(ids[0][1:], encoding="utf8") if x.strip()]
    data = json.load(open(os.path.join(ROOT, "docs", "data", f"{code}.json"), encoding="utf8"))
    byid = {p[0]: p for p in data["places"]}
    dst = os.path.join(ROOT, "docs", "data", "info", f"{code}.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    info = json.load(open(dst, encoding="utf8")) if os.path.exists(dst) else {}
    hit = miss = 0
    for pid in ids:
        p = byid.get(pid)
        if not p or (pid in info and not force):
            continue
        it = best_match(p)
        time.sleep(0.2)
        if not it:
            miss += 1
            print("  없음:", p[3])
            continue
        d, _ = call("detailCommon2", contentId=it["contentid"])
        d = d[0] if d else {}
        rec = {"t": it["contentid"], "tt": it.get("title", "")}
        img = (d.get("firstimage") or it.get("firstimage") or "").replace("http://", "https://")
        if img:
            rec["img"] = img
        ov = clean(d.get("overview"))
        if ov:
            rec["ov"] = ov
        ad = " ".join(x for x in (d.get("addr1") or it.get("addr1", ""), d.get("addr2") or "") if x).strip()
        if ad:
            rec["ad"] = ad
        info[pid] = rec
        hit += 1
        print("  찾음:", p[3], "→", rec["tt"], "사진" if img else "", "소개" if ov else "")
        time.sleep(0.2)
    txt = json.dumps(info, ensure_ascii=False, separators=(",", ":"))
    assert not EMAIL_RE.search(txt)
    open(dst, "w", encoding="utf8").write(txt)
    print(f"{code}: 찾음 {hit} · 못 찾음 {miss} · 전체 {len(info)} → {dst}")


if __name__ == "__main__":
    main()
