"""국립박물관 14곳(국립중앙박물관 + 소속 국립박물관 13곳) 누리집의 특별전·테마전 목록을 읽는다.

문화포털(문화데이터광장)에 박물관이 등록하지 않은 전시가 많아(2026-12-26 대조: 25건 중 11건 없음) build_exhibits.py가
이 결과를 문화포털 원자료와 같은 모양({title, eventPeriod, eventSite, url, imageObject, description})으로 받아 합친다.
문화포털에 같은 전시가 있으면 그쪽(포스터·소개 있음)을 쓴다.

  python scripts/museum_exhibits.py   # 읽기만 해서 박물관별 결과를 보여 준다

박물관마다 누리집 구조가 달라 「기간」 날짜를 기준으로 앞쪽 제목·포스터를 찾는 공통 규칙으로 읽는다.
누리집이 바뀌어 0건이 되면 그 박물관 이름을 경고로 보여 준다(지금 특별전이 없는 곳 — 광주·부여 — 은 0건이 정상일 수 있음).
"""
import html
import re
import ssl
import sys
import urllib.parse
import urllib.request

# (박물관 이름 = 전시 장소, 목록 주소들)
MUSEUMS = [
    ("국립중앙박물관", ["https://www.museum.go.kr/MUSEUM/contents/M0202010000.do?menuId=current"]),
    ("국립경주박물관", ["https://gyeongju.museum.go.kr/kor/html/sub02/0202.html"]),
    ("국립광주박물관", ["https://gwangju.museum.go.kr/prog/specialDisplay/kor/sub02_02/s/new/list.do"]),
    ("국립전주박물관", ["https://jeonju.museum.go.kr/menu.es?mid=a10201010000"]),
    ("국립대구박물관", ["https://daegu.museum.go.kr/prog/speclDspy/01/kor/sub03_02_01/list.do"]),
    ("국립부여박물관", ["https://buyeo.museum.go.kr/speclExhibit/list.do?key=2301110005"]),
    ("국립공주박물관", ["https://gongju.museum.go.kr/prog/speclDspy/kor/sub02_02_01/list.do"]),
    ("국립진주박물관", ["https://jinju.museum.go.kr/kor/html/sub02/0202.html"]),
    ("국립청주박물관", ["https://cheongju.museum.go.kr/www/selectSpeclExbiList.do?key=453"]),
    ("국립김해박물관", ["https://gimhae.museum.go.kr/kr/html/sub02/020201.html", "https://gimhae.museum.go.kr/kr/html/sub02/0203.html"]),
    ("국립제주박물관", ["https://jeju.museum.go.kr/_prog/special_exhibit/index.php?site_dvs_cd=kr"]),
    ("국립춘천박물관", ["https://chuncheon.museum.go.kr/prog/spclExht/kor/sub02_03/list.do"]),
    ("국립나주박물관", ["https://naju.museum.go.kr/prog/spclexht/A/kor/sub02_02_01/list.do"]),
    ("국립익산박물관", ["https://iksan.museum.go.kr/kor/html/sub02/0202.html"]),
]
# 날짜 사이에 쉼표·요일이 들어가는 꼴까지: 2026.12.15 ~ 2027.03.16 / 2026-06-16~2027-03-01 / 2026. 6. 16.(화) ~ 3. 1.
DR = re.compile(r"(20\d\d)[.\-]\s?(\d{1,2})[.\-]\s?(\d{1,2})\.?\s*(?:\([^)]*\))?\s*[~∼\-–]\s*(?:(20\d\d)[.\-]\s?)?(\d{1,2})[.\-]\s?(\d{1,2})")
LABEL = re.compile(r"^(현재 전시|지난 전시|예정 전시|기간|전시기간|전시 기간|장소|전시장소|전시 장소|전시중|진행|진행전시|현재전시|지난전시|예정|예정전시|종료|마감|자세히보기|자세히 보기|전시|특별전시|테마전시|기획전시|상설전시|담당부서|전시내용|더보기|바로가기|관람료|무료|유료)$")
PREFIX = re.compile(r"^(특별전시|테마전시|기획전시|현재전시|진행전시|전시중|진행)\s+")
IMG_OK = re.compile(r"upload|/Upl/|/DATA/|thumbnail|atch|fileMng|file_|getImg|special|display_mgr|download", re.I)
IMG_NO = re.compile(r"common|header|flag|svisual|/program/|icon|noimg|no_img|blank|btn|ico_", re.I)
DETAIL = re.compile(r"view|mode=V|seq=|mng_no|mngNo|exhiSpThemId|cntNo|nttId", re.I)
_CTX = ssl.create_default_context()
_CTX.check_hostname = False  # 소속 박물관 몇 곳이 중간 인증서를 빠뜨려 보내 검증이 실패한다(읽기만 함)
_CTX.verify_mode = ssl.CERT_NONE


def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (korea-trip-planner exhibit list)"})
    return urllib.request.urlopen(req, timeout=30, context=_CTX).read().decode("utf8", "ignore")


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse(page, list_url):
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->|<head.*?</head>", "", page, flags=re.S)
    anchors = [(m.group(1), m.group(2)) for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', t, re.S)]
    out, prev = [], 0
    for m in DR.finditer(t):
        if t.rfind("<", 0, m.start()) > t.rfind(">", 0, m.start()):
            continue  # 태그 속성 안의 날짜
        w, prev = t[prev:m.start()], m.end()
        y1, m1, d1, y2, m2, d2 = m.groups()
        st, en = f"{y1}{int(m1):02}{int(d1):02}", f"{y2 or y1}{int(m2):02}{int(d2):02}"
        head, other = [], []
        for mm in re.finditer(r'<(h[2-5]|strong|li|p|a|span|div|dd|b)\b([^>]*)>(.*?)</\1>', w, re.S):
            x = PREFIX.sub("", clean(mm.group(3)))
            if not (4 <= len(x) <= 90) or not re.search("[가-힣]", x) or LABEL.match(x) or DR.search(x) or re.search(r"게시물|담당|문의|\d{2,4}\)?-?\d{3,4}-\d{4}", x):
                continue
            if mm.group(1)[0] == "h" or "tit" in mm.group(2):
                if len(w) - mm.start() < 1500:  # 머리말 메뉴의 제목 꼴 글은 빼고, 전시 칸 안의 것만
                    head.append(x)
            else:
                other.append(x)
        imgs = [(i.group(1), (re.search(r'alt=["\']([^"\']*)', i.group(0)) or [None, ""])[1]) for i in re.finditer(r'<img\b[^>]*?\ssrc=["\']([^"\']+)["\'][^>]*>', w)]
        imgs = [i for i in imgs if IMG_OK.search(i[0]) and not IMG_NO.search(i[0])]
        alt = re.sub(r"\s*(이미지|포스터)$", "", html.unescape(imgs[-1][1])).strip() if imgs else ""
        title = head[-1] if head else (alt if len(alt) >= 4 and re.search("[가-힣]", alt) else (other[-1] if other else ""))
        if not title or title.startswith("상설") or "상설전시" in clean(w).rsplit(title, 1)[0][-20:]:
            continue  # 상설전시(춘천 목록에 섞여 나옴)는 뺀다
        img = urllib.parse.urljoin(list_url, html.unescape(imgs[-1][0])) if imgs else ""
        link = list_url
        for href, inner in anchors:  # 제목이나 같은 포스터를 감싼 링크만 받는다(앞 전시의 링크를 잘못 붙이지 않게)
            if title[:12] in clean(inner) or (alt and alt[:12] in inner):
                if DETAIL.search(href) and not href.startswith(("#", "javascript")):
                    link = urllib.parse.urljoin(list_url, html.unescape(href))
                    break
        out.append({"title": title, "st": st, "en": en, "img": img, "url": link})
    return out


def collect(today, log=print):
    """[{title, eventPeriod, eventSite, url, imageObject, description}] — 끝나지 않은 것만, 박물관 안에서 겹치는 것 하나로."""
    items, warn = [], []
    for name, urls in MUSEUMS:
        got = []
        for u in urls:
            try:
                got += parse(get(u), u)
            except Exception as e:  # 한 곳이 막혀도 나머지는 계속
                warn.append(f"{name}({e.__class__.__name__})")
        seen, live = set(), []
        for x in got:
            k = (x["st"], x["en"])  # 같은 기간이 소개 글에 한 번 더 나오면(제주) 첫 번째만
            if x["en"] >= today and k not in seen:
                seen.add(k)
                live.append(x)
        if not got:
            warn.append(name + "(0건 — 지금 특별전이 없거나 누리집이 바뀜)")
        log(f"  {name}: 진행·예정 {len(live)}건")
        for x in live:
            items.append({"title": x["title"], "eventPeriod": f"{x['st']} ~ {x['en']}", "eventSite": name, "url": x["url"],
                          "imageObject": x["img"], "description": "", "_src": "museum"})
    if warn:
        log("  ⚠ 확인 필요: " + ", ".join(warn))
    return items


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    from datetime import date
    for x in collect(date.today().strftime("%Y%m%d")):
        print(" ", x["eventSite"], "|", x["title"], "|", x["eventPeriod"], "|", x["imageObject"][-40:], "|", x["url"][-50:])
