"""관광공사 TourAPI 사진·소개 → docs/data/info/<파일>/<시·군 이름>.json ({장소 이름: {t, tt, img, ov, ad}}).

장소마다 키워드 검색(searchKeyword2) 1~4번 + 상세(detailCommon2) 1번. 개발계정 하루 한도(약 1,000회) 안에서 매일 조금씩 채운다.
시·군별로 나눠 두어 앱은 일정에 나온 시·군 파일만 받는다. 열쇠는 장소 이름(빌드를 다시 해도 바뀌지 않음).

사용:
  python scripts/collect_info.py daily [--budget 500] [--push]   # 우선순위대로 한도까지 받고(--push면 커밋·푸시)
  python scripts/collect_info.py check                            # 오늘 아직 안 돌았고 남은 곳이 있으면 0, 아니면 1 (자동화 사전 점검)
  python scripts/collect_info.py status                           # 단계·지역별 진행 현황
  python scripts/collect_info.py ids 47 <장소 id…>                # 특정 장소만

우선순위 (2026-12-08 EJ: 「대표 명소·맛집차트 식당부터 지역 순서대로 매일 조금씩」):
  0단계 문학기행·촬영지 장소(테마 th) — 2026-12-13 EJ: 문학기행 정보가 적어 먼저 받음
  1단계 대표 명소(점수 5 이상·세계유산) — 지역 순서대로 전국
  2단계 맛집차트 식당·카페 — 지역 순서대로, 지역 안에서는 순위 높은 곳부터
  3단계 그 밖의 관광지(점수 3 이상)·관광공사 한옥 숙소
못 찾은 곳은 data/tourapi/info-miss.json에 적어 다시 묻지 않는다.

범위 (2026-12-08 EJ: 「한도 다 쓰면 곤란해. 경남, 경북, 전라 지역만 우선. 나머지는 물어보면 그때 결정」):
  SCOPE(부산·경남 → 경북 → 대구 → 광주·전남 → 전북, EJ: 「부산도 경남에, 대구는 경북에」)만 받는다. 그 밖의 지역은 EJ 결정 전까지 받지 않는다.
  2026-12-24 EJ 「범위 밖 전 지역 추가」 → 서울·인천·경기·강원·충남·대전세종·충북·울산·제주도 SCOPE 뒤에 붙임(13개 지역 전부).
  하루 호출은 기본 500회(관광공사 한도 약 1,000회의 절반)로 다른 작업 몫을 남긴다.
  SCOPE를 다 채우면 그 실행이 「선택 지역 모두 완료」로 멈추고 결과 보고에서 다음 지역을 EJ에게 묻는다.
"""
import json, os, re, sys, math, time, datetime, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collect_tourapi as T

ROOT = T.ROOT
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
REGIONS = ["47", "27a", "46", "41", "11", "48", "31", "51", "44", "30", "43", "52", "28", "50"]  # 경북→대구→전남·광주→경기→서울→부산·경남→울산→강원→충남→대전·세종→충북→전북→인천→제주
# 지금 받는 범위: (파일 코드, 시·군 이름 조건). 지역을 늘릴 때는 EJ 결정 뒤 여기만 고친다.
SCOPE = [
    ("48", lambda n: True),   # 부산·경남
    ("47", lambda n: True),   # 경북
    ("27a", lambda n: True),  # 대구
    ("46", lambda n: True),   # 광주·전남
    ("52", lambda n: True),   # 전북
    # 2026-12-24 EJ: 「범위 밖 전 지역 추가」 — 단계 순서는 그대로라 새 지역도 대표 명소부터, 맛집·기타는 그 뒤
    ("11", lambda n: True),   # 서울
    ("28", lambda n: True),   # 인천
    ("41", lambda n: True),   # 경기
    ("51", lambda n: True),   # 강원
    ("44", lambda n: True),   # 충남
    ("30", lambda n: True),   # 대전·세종
    ("43", lambda n: True),   # 충북
    ("31", lambda n: True),   # 울산
    ("50", lambda n: True),   # 제주
]
DEFAULT_BUDGET = 500
INFO_DIR = os.path.join(ROOT, "docs", "data", "info")
MISS_FN = os.path.join(ROOT, "data", "tourapi", "info-miss.json")
LAST_FN = os.path.join(ROOT, "data", "tourapi", "info-last.json")  # 마지막 실행 날짜(하루 한 번만)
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


NATURE = re.compile(r"(산|봉|섬|도|습지|계곡|해변|해수욕장|폭포|공원|숲|호수|저수지|댐|오름|굴)$")


def keywords(name, sgg=""):
    kw = re.sub(r"\(.*?\)|\[.*?\]", "", name).strip()
    out = [kw]
    first = kw.split()[0] if kw.split() else kw
    if first not in sgg and first not in ("서울", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"):
        out.append(first)                                            # 순천만습지 갈대밭 → 순천만습지, 선릉 성종왕릉 → 선릉
    base = re.sub(r"^(대구|울산|부산|광주|대전|인천) ", "", sgg)
    base = re.sub(r"(특별자치)?(시|군|구)$", "", base) if len(base) > 2 else base
    if base and kw.startswith(base) and len(kw) > len(base) + 1:
        out.append(kw[len(base):].strip())                           # 김포장릉 → 장릉 (관광공사 「김포 장릉」)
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


REG_WORDS = ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주")
# 이름 일부만으로 다시 찾을 때 이 낱말 하나만으로는 짝짓지 않는다(떡 박물관 → 가회민화박물관 같은 오류)
GENERIC = {"박물관", "미술관", "갤러리", "거리", "길", "문학관", "기념관", "전시관", "체험관", "공원", "국립공원", "마을", "성당", "교회",
           "식당", "카페", "커피", "방앗간", "방사제", "방파제", "사랑채", "요사채", "지터", "별서", "떡볶이", "커피로스터스", "시장",
           "해변", "해수욕장", "전망대", "테마존", "광장"}


def strict_ok(kw, title, sgg=""):
    """이름 일부(앞 단어·끝 단어·지점명 뺀 이름)로 찾았을 때만 쓰는 엄격한 짝짓기 (2026-12-24).
    관광공사 제목 = [지역명] + 낱말 + [과·와·및… / ○○본점 / 본관 / 일원] 꼴일 때만 받는다.
    「샤브20 성주점」이 끝 단어 「성주점」으로 「올리브영 경북성주점」을 잡던 오류(약 300곳)를 막는다."""
    a, b = nk(kw), nk(title)
    if not a:
        return False
    if a == b:
        return True
    if a.endswith("점") or a in GENERIC:
        return False
    m = b.find(a)
    if m < 0:
        return False
    pre, post = b[:m], b[m + len(a):]
    base = nk(re.sub(r"^(대구|울산|부산|광주|대전|인천) ", "", sgg))
    base = re.sub(r"(특별자치)?(시|군|구)$", "", base) if len(base) > 2 else base
    pre_ok = pre == "" or pre in REG_WORDS or (base and pre.startswith(base) and len(pre) <= len(base) + 1) or pre in nk(sgg)
    post_ok = post == "" or re.match(r"(과|와|및)", post) is not None or re.fullmatch(r".{0,4}본점|본관|일원", post) is not None
    return pre_ok and post_ok


def best_match(p, sgg=""):
    name, la, ln = p[3], p[4], p[5]
    lim = 5.0 if NATURE.search(re.sub(r"\(.*?\)", "", name).strip()) else 2.0  # 산·섬 등은 관광공사 좌표가 입구라 멀 수 있음
    for i, kw in enumerate(keywords(name, sgg)):
        items, _ = T.call("searchKeyword2", numOfRows=30, pageNo=1, keyword=kw, arrange="A")
        best, bs = None, 0
        for it in items:
            try:
                d = km((la, ln), (float(it["mapy"]), float(it["mapx"])))
            except (KeyError, ValueError):
                continue
            a, b = nk(kw), nk(it.get("title"))
            short_ok = b.endswith(a) or re.search(re.escape(a) + "(과|와|및)", b)  # 두 글자는 끝이 맞거나 「선릉과 정릉」처럼 이어질 때만(월성 ≠ 월성이랑)
            if i == 0:  # 이름 전체로 찾을 때는 예전 규칙
                sim = 3 if a == b else 2 if (a and b and ((a in b and (len(a) >= 3 or short_ok)) or (b in a and len(b) >= 3))) else 0
            else:       # 이름 일부로 찾을 때는 엄격하게
                sim = 3 if a == b else 2 if strict_ok(kw, it.get("title"), sgg) else 0
            if sim == 0 or d > lim:
                continue
            sc = sim - d
            if sc > bs:
                best, bs = it, sc
        if best:
            return best
        time.sleep(0.15)
    return None


def fetch(p, sgg=""):
    """장소 하나 → 기록(dict) 또는 None(못 찾음)."""
    it = best_match(p, sgg)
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
    data = {c: load(c) for c, _ in SCOPE}
    phases = [
        ("문학·촬영지", lambda p: p[1] in ("sight", "culture") and p[9].get("th") in ("lit", "film"), lambda p: -p[7]),  # 2026-12-13 EJ
        ("대표 명소", lambda p: p[1] in ("sight", "culture") and (p[7] >= 5 or p[9].get("wh")), lambda p: -p[7]),
        ("맛집차트", lambda p: bool(p[9].get("fc")), lambda p: -p[7]),
        ("관광지·한옥", lambda p: (p[1] in ("sight", "culture") and p[7] >= 3) or p[2] == "hanok", lambda p: -p[7]),
    ]
    seen = set()
    for ph, ok, key in phases:
        for c, inside in SCOPE:
            d = data[c]
            for p in sorted((p for p in d["places"] if ok(p)), key=key):
                sgg = d["sgg"][p[6]]["n"]
                if not inside(sgg):
                    continue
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
            rec = fetch(p, sgg)
            st.put(c, sgg, p[3], rec)
            got += bool(rec)
            miss += not rec
            if (got + miss) % 25 == 0:
                st.save()
                print(f"  {ph} {c} {sgg} … 찾음 {got} · 못 찾음 {miss} · 호출 {T.CALLS}")
            time.sleep(0.15)
        else:
            stop = "선택 지역 모두 완료 — 다음 지역은 EJ 결정 필요"
    except T.QuotaError as e:
        stop = f"관광공사 하루 한도 초과: {e}"
    finally:
        st.save()
        json.dump({"date": datetime.date.today().isoformat(), "got": got, "miss": miss, "calls": T.CALLS, "stop": stop},
                  open(LAST_FN, "w", encoding="utf8"), ensure_ascii=False)
    print(f"오늘: 찾음 {got} · 못 찾음 {miss} · 호출 {T.CALLS} · {int(time.time() - start)}초 · 멈춘 이유: {stop}")
    status()
    if push and (got or miss):
        git_push(got, miss)


def git_push(got, miss):
    os.chdir(ROOT)
    run = lambda *a: subprocess.run(a, check=True)
    run("git", "pull", "--ff-only", "-q")
    import build_thumbs  # Word 일정표용 작은 사진(관광공사 image3 그대로) — 새 사진만 받음(2026-12-20 EJ)
    build_thumbs.main()
    run("git", "add", "docs/data/info", "docs/data/thumb", "data/tourapi/info-miss.json", "data/tourapi/info-last.json", "data/tourapi/thumb-miss.json")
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
        rec = fetch(p, sgg)
        st.put(code, sgg, p[3], rec)
        print("  ", "찾음" if rec else "없음", p[3], "→", rec and rec["tt"])
    st.save()


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "daily":
        b = int(a[a.index("--budget") + 1]) if "--budget" in a else DEFAULT_BUDGET
        daily(b, "--push" in a)
    elif cmd == "check":
        last = json.load(open(LAST_FN, encoding="utf8")) if os.path.exists(LAST_FN) else {}
        if last.get("date") == datetime.date.today().isoformat():
            print("오늘은 이미 받았습니다(한도는 매일 0시에 초기화)")
            sys.exit(1)
        st = Store()
        if any(not st.has(c, s, p[3]) for _, c, s, p in queue()):
            sys.exit(0)
        # 다 채웠지만 아직 「완료」를 보고하지 않았으면 한 번 더 돌려 보고하게 한다(호출 0회).
        sys.exit(0 if "완료" not in last.get("stop", "") else 1)
    elif cmd == "status":
        status()
    elif cmd == "ids":
        ids(a[1], a[2:])
