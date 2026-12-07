"""관광공사 TourAPI 사진·소개 → docs/data/info/<파일>/<시·군 이름>.json ({장소 이름: {t, tt, img, ov, ad}}).

장소마다 키워드 검색(searchKeyword2) 1~4번 + 상세(detailCommon2) 1번. 개발계정 하루 한도(약 1,000회) 안에서 매일 조금씩 채운다.
시·군별로 나눠 두어 앱은 일정에 나온 시·군 파일만 받는다. 열쇠는 장소 이름(빌드를 다시 해도 바뀌지 않음).

사용:
  python scripts/collect_info.py daily [--budget 900] [--push]   # 우선순위대로 한도까지 받고(--push면 커밋·푸시)
  python scripts/collect_info.py check                            # 남은 곳이 있으면 0, 다 끝났으면 1 (자동화 사전 점검)
  python scripts/collect_info.py status                           # 단계·지역별 진행 현황
  python scripts/collect_info.py ids 47 <장소 id…>                # 특정 장소만

우선순위 (2026-12-08 EJ: 「대표 명소·맛집차트 식당부터 지역 순서대로 매일 조금씩」):
  1단계 대표 명소(점수 5 이상·세계유산) — 지역 순서대로 전국
  2단계 맛집차트 식당·카페 — 지역 순서대로, 지역 안에서는 순위 높은 곳부터
  3단계 그 밖의 관광지(점수 3 이상)·관광공사 한옥 숙소
못 찾은 곳은 data/tourapi/info-miss.json에 적어 다시 묻지 않는다.
"""
import json, os, re, sys, math, time, datetime, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect_tourapi as T

ROOT = T.ROOT
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
REGIONS = ["47", "27a", "46", "41", "11", "48", "31", "51", "44", "30", "43", "52", "28", "50"]  # 경북→대구→전남·광주→경기→서울→부산·경남→울산→강원→충남→대전·세종→충북→전북→인천→제주
INFO_DIR = os.path.join(ROOT, "docs", "data", "info")
MISS_FN = os.path.join(ROOT, "data", "tourapi", "info-miss.json")
nk = lambda n: re.sub(r"\s|\(.*?\)|\[.*?\]|[·.,\-]", "", n or "")
safe = lambda n: re.sub(r'[\\/:*?"<>|]', "_", n)


def km(a, b):
    return 6371 * 2 * math.asin(math.sqrt(math.sin(math.radians(b[0] - a[0]) / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2))


def clean(t):
    t = re.sub(r"<br\s*/?>", "\n", t or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"&nbsp;", " ", t).replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").replace("&quot;", '"')
    t = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()
    t = EMAIL_RE.sub("", t)
    return t[:700] + ("…" if len(t) > 700 else "")


def keywords(name):
    kw = re.sub(r"\(.*?\)|\[.*?\]", "", name).strip()
    out = [kw]
    out.append(re.sub(r"\s*\S*(본점|지점|점)$", "", kw))            # 교리김밥 경주본점 → 교리김밥
    last = kw.split()[-1] if kw.split() else kw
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
        items, _ = T.call("searchKeyword2", numOfRows=30, pageNo=1, keyword=kw, arrange="A")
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
        time.sleep(0.15)
    return None


def fetch(p):
    """장소 하나 → 기록(dict) 또는 None(못 찾음)."""
    it = best_match(p)
    if not it:
        return None
    time.sleep(0.15)
    d, _ = T.call("detailCommon2", contentId=it["contentid"])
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
    return rec


# ---------- 저장소 ----------
class Store:
    def __init__(self):
        self.cache = {}
        self.miss = json.load(open(MISS_FN, encoding="utf8")) if os.path.exists(MISS_FN) else {}
        self.dirty = set()

    def path(self, code, sgg):
        return os.path.join(INFO_DIR, code, safe(sgg) + ".json")

    def shard(self, code, sgg):
        k = (code, sgg)
        if k not in self.cache:
            fn = self.path(code, sgg)
            self.cache[k] = json.load(open(fn, encoding="utf8")) if os.path.exists(fn) else {}
        return self.cache[k]

    def has(self, code, sgg, name):
        return name in self.shard(code, sgg) or f"{code}|{sgg}|{name}" in self.miss

    def put(self, code, sgg, name, rec):
        if rec:
            self.shard(code, sgg)[name] = rec
            self.dirty.add((code, sgg))
        else:
            self.miss[f"{code}|{sgg}|{name}"] = datetime.date.today().isoformat()

    def save(self):
        for code, sgg in self.dirty:
            fn = self.path(code, sgg)
            os.makedirs(os.path.dirname(fn), exist_ok=True)
            txt = json.dumps(self.cache[(code, sgg)], ensure_ascii=False, separators=(",", ":"))
            assert not EMAIL_RE.search(txt), "메일 주소 형식 문자열"
            open(fn, "w", encoding="utf8").write(txt)
        os.makedirs(os.path.dirname(MISS_FN), exist_ok=True)
        json.dump(self.miss, open(MISS_FN, "w", encoding="utf8"), ensure_ascii=False, indent=0, sort_keys=True)
        self.dirty.clear()


def load(code):
    return json.load(open(os.path.join(ROOT, "docs", "data", f"{code}.json"), encoding="utf8"))


def queue():
    """(단계, 지역, 시·군 이름, 장소) 우선순위 순서. 같은 이름은 시·군마다 한 번."""
    data = {c: load(c) for c in REGIONS}
    phases = [
        ("대표 명소", lambda p: p[1] in ("sight", "culture") and (p[7] >= 5 or p[9].get("wh")), lambda p: -p[7]),
        ("맛집차트", lambda p: bool(p[9].get("fc")), lambda p: -p[7]),
        ("관광지·한옥", lambda p: (p[1] in ("sight", "culture") and p[7] >= 3) or p[2] == "hanok", lambda p: -p[7]),
    ]
    seen = set()
    for ph, ok, key in phases:
        for c in REGIONS:
            d = data[c]
            for p in sorted((p for p in d["places"] if ok(p)), key=key):
                sgg = d["sgg"][p[6]]["n"]
                k = (c, sgg, p[3])
                if k in seen:
                    continue
                seen.add(k)
                yield ph, c, sgg, p


def daily(budget, push):
    st = Store()
    got = miss = 0
    stop = ""
    start = time.time()
    try:
        for ph, c, sgg, p in queue():
            if st.has(c, sgg, p[3]):
                continue
            if T.CALLS + 6 > budget:
                stop = f"오늘 한도({budget}회) 도달"
                break
            rec = fetch(p)
            st.put(c, sgg, p[3], rec)
            got += bool(rec)
            miss += not rec
            if (got + miss) % 25 == 0:
                st.save()
                print(f"  {ph} {c} {sgg} … 찾음 {got} · 못 찾음 {miss} · 호출 {T.CALLS}")
            time.sleep(0.15)
        else:
            stop = "모든 대상 완료"
    except T.QuotaError as e:
        stop = f"관광공사 하루 한도 초과: {e}"
    finally:
        st.save()
    print(f"오늘: 찾음 {got} · 못 찾음 {miss} · 호출 {T.CALLS} · {int(time.time() - start)}초 · 멈춘 이유: {stop}")
    status()
    if push and (got or miss):
        git_push(got, miss)


def git_push(got, miss):
    os.chdir(ROOT)
    run = lambda *a: subprocess.run(a, check=True)
    run("git", "pull", "--ff-only", "-q")
    run("git", "add", "docs/data/info", "data/tourapi/info-miss.json")
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        print("바뀐 것 없음")
        return
    msg = f"사진·소개 자동 보강 {datetime.date.today().isoformat()}: {got}곳 추가, 못 찾음 {miss}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    run("git", "commit", "-q", "-m", msg)
    run("git", "push", "-q")
    print("푸시 완료")


def status():
    st = Store()
    rows = {}
    left = 0
    for ph, c, sgg, p in queue():
        r = rows.setdefault((ph, c), [0, 0])
        r[1] += 1
        if st.has(c, sgg, p[3]):
            r[0] += 1
        else:
            left += 1
    cur = None
    for (ph, c), (d, n) in rows.items():
        if ph != cur:
            print(f"[{ph}]")
            cur = ph
        print(f"  {c:>3}: {d}/{n}")
    print("남은 곳", left)
    return left


def ids(code, pids):
    st = Store()
    d = load(code)
    byid = {p[0]: p for p in d["places"]}
    for pid in pids:
        p = byid.get(pid)
        if not p:
            continue
        sgg = d["sgg"][p[6]]["n"]
        rec = fetch(p)
        st.put(code, sgg, p[3], rec)
        print("  ", "찾음" if rec else "없음", p[3], "→", rec and rec["tt"])
    st.save()


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "daily":
        b = int(a[a.index("--budget") + 1]) if "--budget" in a else 900
        daily(b, "--push" in a)
    elif cmd == "check":
        st = Store()
        sys.exit(0 if any(not st.has(c, s, p[3]) for _, c, s, p in queue()) else 1)
    elif cmd == "status":
        status()
    elif cmd == "ids":
        ids(a[1], a[2:])
