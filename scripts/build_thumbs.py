"""관광공사 사진의 작은 사진(서버가 원래 제공하는 image3)을 docs/data/thumb/에 그대로 받아 둔다.

왜: 관광공사 사진 서버(tong.visitkorea.or.kr)는 다른 사이트에서 사진 파일을 내려받는 것을 막아(CORS 없음)
앱이 Word(.docx)에 사진을 넣을 수 없다. 같은 사이트(GitHub Pages)에 사본을 두면 넣을 수 있다(2026-12-20 EJ: Word 일정표에도 사진).

이용 조건: 관광공사 사진은 공공누리 제1유형·제3유형(변경 금지)이 섞여 있다(표본 40장 중 제3유형 26장).
그래서 크기를 줄이거나 다시 저장하지 않고, 서버가 주는 작은 사진(…_image3_1.jpg, 150~300px) 파일을 바이트 그대로 둔다.
Word 일정표 아래에 출처(한국관광공사, 공공누리)를 적는다.

이름: …/cms/resource/28/4151828_image2_1.jpg → docs/data/thumb/4151828.jpg
      …/cms/resource_photo/99/3580599_image2_1.jpg → docs/data/thumb/p3580599.jpg
앱(index.html thumbOf)도 같은 규칙으로 경로를 만든다.

사용:
  python scripts/build_thumbs.py          # 없는 것만 받음(collect_info daily --push가 푸시 전에 부름)
"""
import glob, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "data", "thumb")
MISS_FN = os.path.join(ROOT, "data", "tourapi", "thumb-miss.json")
PAT = re.compile(r"^https?://tong\.visitkorea\.or\.kr/cms/(resource|resource_photo)/(\d+)/(\d+)_image2_1\.(\w+)$", re.I)


def thumb(url):
    """원본 주소 → (작은 사진 주소, 저장 파일 이름) 또는 None"""
    m = PAT.match(url or "")
    if not m:
        return None
    kind, d, n, ext = m.groups()
    name = ("p" if kind == "resource_photo" else "") + n + "." + ext.lower()
    return f"https://tong.visitkorea.or.kr/cms/{kind}/{d}/{n}_image3_1.{ext}", name


def urls():
    out = set()
    for f in glob.glob(os.path.join(ROOT, "docs", "data", "info", "*", "*.json")):
        for v in json.load(open(f, encoding="utf8")).values():
            if v.get("img"):
                out.add(v["img"])
    for f in glob.glob(os.path.join(ROOT, "docs", "data", "*.json")):
        try:
            ps = json.load(open(f, encoding="utf8")).get("places", [])
        except (AttributeError, ValueError):
            continue
        for p in ps:
            if len(p) > 9 and isinstance(p[9], dict) and p[9].get("img"):
                out.add(p[9]["img"])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    miss = json.load(open(MISS_FN, encoding="utf8")) if os.path.exists(MISS_FN) else {}
    got = skip = 0
    for u in sorted(urls()):
        t = thumb(u)
        if not t:
            continue
        src, name = t
        fn = os.path.join(OUT, name)
        if os.path.exists(fn) or name in miss:
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "korea-trip-planner"}), timeout=20) as r:
                b = r.read()
                ok = r.status == 200 and r.headers.get("Content-Type", "").startswith("image") and len(b) > 500
        except Exception:
            ok = False
        if ok:
            open(fn, "wb").write(b)
            got += 1
        else:
            miss[name] = time.strftime("%Y-%m-%d")
            skip += 1
        time.sleep(0.05)
    os.makedirs(os.path.dirname(MISS_FN), exist_ok=True)
    json.dump(miss, open(MISS_FN, "w", encoding="utf8"), ensure_ascii=False, indent=0)
    print(f"작은 사진 {got}장 받음, 없음 {skip}장, 모두 {len(os.listdir(OUT))}장")
    return got


if __name__ == "__main__":
    main()
