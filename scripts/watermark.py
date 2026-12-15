"""직접 만든 장소 좌표 표식 (2026-12-15 EJ 승인). 설정 파일이 없으면 아무것도 하지 않는다."""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_F = os.path.join(ROOT, ".watermark.json")
_W = json.load(open(_F, encoding="utf8")) if os.path.exists(_F) else None


def _set(v, d):
    return round(math.floor(round(v, 6) * 1e5) / 1e5 + d * 1e-6, 6)


def mark(places):
    """places 목록을 그대로 고친다. 고친 수를 돌려준다."""
    if not _W:
        return 0
    n = 0
    for p in places:
        x = p[9] if isinstance(p[9], dict) else {}
        if x.get("cur") or x.get("fw") or x.get("lw"):
            p[4], p[5] = _set(p[4], _W["lat"]), _set(p[5], _W["lng"])
            n += 1
    return n
