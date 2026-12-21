"""외국어 장소 이름 파일 만들기(2026-12-22 EJ: 언어 선택 C안 — 화면 글자 + 장소 이름 + 소개 글).

OpenStreetMap 원자료(data/osm/<날짜>-<시도>/)의 name:en·name:ja·name:zh(-Hans/-Hant)·name:es를
앱 데이터(docs/data/<파일>.json)의 장소 id에 이어 docs/data/names/<파일>.json 으로 만든다.
  {"p": {장소 id: [en, ja, zhs, zht, es]}, "s": {시·군 이름: [...]}, "t": {역·터미널 이름: [...]}}
빈 칸은 ""(앱이 영어 → 로마자 순서로 대신 쓴다). OSM이 아닌 장소(c·f·h·l 등)는 같은 지역 OSM에 같은 한국어
이름이 있으면 그 이름을 쓴다.

사용: python scripts/build_names.py            # 모든 지역
      python scripts/build_names.py 47 11      # 일부만
"""
import json, os, re, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 앱 데이터 파일 → OSM 원자료 폴더(CLAUDE.md 「작품 추가 순서」의 빌드 태그와 같다)
RAW = {"11": "20261206-11", "41": "20261206-41", "46": "20261206-46", "47": "20261206-47", "48": "20261206-48",
       "27": "20261207-27", "27a": "20261207-27", "31": "20261207-27", "28": "20261207-28", "30": "20261207-30",
       "43": "20261207-43", "44": "20261207-44", "50": "20261207-50", "51": "20261207-51", "52": "20261207-52"}
# 앱이 시·군 이름 앞에 붙이는 시 이름(부산 해운대구 등)
PREFIX = {"부산": ["Busan", "釜山", "釜山", "釜山", "Busan"], "대구": ["Daegu", "大邱", "大邱", "大邱", "Daegu"],
          "울산": ["Ulsan", "蔚山", "蔚山", "蔚山", "Ulsan"], "광주": ["Gwangju", "光州", "光州", "光州", "Gwangju"],
          "대전": ["Daejeon", "大田", "大田", "大田", "Daejeon"]}
LATIN = re.compile(r"^[\x20-\x7e\u00c0-\u024f’]+$")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


# name:zh 하나만 있을 때 간체·번체를 맞추는 글자표(장소 이름에 자주 나오는 글자만, 번체 → 간체)
_T = "國園館灣島濟漢書門東長廣華鐘樓臺溫灘嶺寶歷場廳區鄉縣陽陰龍鳳鶴龜蘭葉橋觀體築紀念興會廟訪衛隊鐵車站驛號學醫藥倉庫壩灣湖滿灣盧羅聖蓮靈義豐顯顏鮮麗黃齋澤濱瀑嶼嵐巖峽禪寺禮傳統藝術劇戲畫電視聽語說話詩詞報讀賣買貿貨費資質財錢銀錦鎮關閣陣陳陸隱雞雲飛養餐館飯飲魚鯨鳥鴨齊齒馬駐騎驗"
_S = "国园馆湾岛济汉书门东长广华钟楼台温滩岭宝历场厅区乡县阳阴龙凤鹤龟兰叶桥观体筑纪念兴会庙访卫队铁车站驿号学医药仓库坝湾湖满湾卢罗圣莲灵义丰显颜鲜丽黄斋泽滨瀑屿岚岩峡禅寺礼传统艺术剧戏画电视听语说话诗词报读卖买贸货费资质财钱银锦镇关阁阵陈陆隐鸡云飞养餐馆饭饮鱼鲸鸟鸭齐齿马驻骑验"
T2S = {a: b for a, b in zip(_T, _S) if a != b}
T2S.update({p[1]: p[0] for p in "头頭 现現 实實 际際 发發 开開 万萬 与與 为為 乐樂 从從 们們 优優 农農 冈岡 处處 务務 动動 双雙 员員 围圍 圆圓 坛壇 复復 夹夾 宁寧 宾賓 对對 寻尋 将將 尔爾 层層 岁歲 庄莊 应應 庐廬 张張 弯彎 归歸 当當 录錄 忆憶 总總 恋戀 愿願 战戰 户戶 扬揚 担擔 拥擁 择擇 无無 旧舊 时時 晋晉 机機 杂雜 权權 条條 来來 杨楊 极極 构構 树樹 样樣 梦夢 检檢 气氣 汤湯 沟溝 泪淚 洁潔 浅淺 测測 浓濃 涛濤 涧澗 润潤 渊淵 渔漁 渐漸 灯燈 炉爐 点點 炼煉 热熱 烟煙 爱愛 牵牽 猎獵 环環 玛瑪 珑瓏 畅暢 疗療 盐鹽 监監 盖蓋 盘盤 硕碩 确確 离離 种種 积積 称稱 稳穩 窑窯 竞競 笔筆 签簽 简簡 类類 粮糧 紧緊 红紅 约約 级級 纯純 纳納 纸紙 线線 练練 组組 细細 织織 终終 经經 结結 绘繪 给給 络絡 绝絕 绿綠 缘緣 网網 联聯 肃肅 胜勝 脑腦 舰艦 节節 芦蘆 苏蘇 荣榮 获獲 营營 萧蕭 蓝藍 虾蝦 补補 装裝 见見 览覽 觉覺 计計 订訂 认認 让讓 训訓 记記 讲講 设設 证證 识識 评評 试試 询詢 详詳 谈談 谊誼 贝貝 贡貢 贵貴 赏賞 赛賽 赵趙 跃躍 轩軒 转轉 轮輪 软軟 轻輕 载載 辉輝 边邊 达達 过過 运運 还還 这這 进進 远遠 连連 选選 遗遺 邮郵 邻鄰 郑鄭 酱醬 释釋 鉴鑒 针針 钓釣 钢鋼 铜銅 链鏈 销銷 锁鎖 锅鍋 镜鏡 闪閃 问問 间間 闸閘 阅閱 险險 随隨 难難 雾霧 静靜 韩韓 页頁 顶頂 项項 顺順 领領 题題 风風 驾駕 骏駿 鲁魯 鸣鳴 鸿鴻 鹅鵝 鹰鷹 岩巖 汉漢 乡鄉".split()})
T2S.pop("巖", None)  # 岩·巖 둘 다 번체에서 쓰인다
S2T = {b: a for a, b in T2S.items()}


def conv(s, m):
    return "".join(m.get(c, c) for c in s)


def langs(t):
    nm = t.get("name", "")
    en = t.get("name:en") or (nm if nm and LATIN.match(nm) and re.search(r"[A-Za-z]", nm) else "")
    zh = t.get("name:zh", "").strip().rstrip("。")
    v = [en, t.get("name:ja", ""), t.get("name:zh-Hans") or conv(zh, T2S), t.get("name:zh-Hant") or conv(zh, S2T), t.get("name:es", "")]
    v = [x.strip().rstrip("。") for x in v]
    return v if any(v) else None


def ko_name(t):
    nm = t.get("name", "")
    return t.get("name:ko") or nm


def load(d, f):
    p = os.path.join(ROOT, "data", "osm", d, f)
    if not os.path.exists(p):
        return []
    return json.load(open(p, encoding="utf8")).get("elements", [])


def build(code):
    d = RAW[code]
    app = json.load(open(os.path.join(ROOT, "docs", "data", code + ".json"), encoding="utf8"))
    byid, byname = {}, {}
    for f in ("pois.json", "nature.json", "extra.json", "transit.json"):
        for e in load(d, f):
            t = e.get("tags") or {}
            v = langs(t)
            if not v:
                continue
            byid[e["type"][0] + str(e["id"])] = v
            k = re.sub(r"\s", "", ko_name(t))
            if k and k not in byname:
                byname[k] = v
    out = {"p": {}, "s": {}, "t": {}}
    for p in app["places"]:
        v = byid.get(p[0]) or byname.get(re.sub(r"\s", "", p[3]))
        if v:
            out["p"][p[0]] = v
    # 시·군: 이름이 같은 구(중구·동구 등)는 중심점이 가장 가까운 경계로
    rels = []
    for e in load(d, "sigungu.json"):
        t = e.get("tags") or {}
        b = e.get("bounds")
        if b and langs(t):
            rels.append((ko_name(t), ((b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2), langs(t)))
    for s in app["sgg"]:
        n = s["n"]
        pre, base = (n.split(" ", 1) if " " in n and n.split(" ", 1)[0] in PREFIX else (None, n))
        c = [x for x in rels if x[0] == base]
        if not c and base.endswith("시"):
            c = [x for x in rels if x[0] == base]
        if not c:
            continue
        v = min(c, key=lambda x: (x[1][0] - s["c"][0]) ** 2 + (x[1][1] - s["c"][1]) ** 2)[2]
        if pre:
            v = [(PREFIX[pre][i] + (" " if i in (0, 4) else "") + v[i]) if v[i] else "" for i in range(5)]
        out["s"][n] = v
    for e in load(d, "transit.json"):
        t = e.get("tags") or {}
        v = langs(t)
        if v:
            out["t"].setdefault(ko_name(t), v)
    txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    if EMAIL_RE.search(txt):
        sys.exit(f"{code}: 메일 주소 형식 문자열이 있어 멈춥니다")
    os.makedirs(os.path.join(ROOT, "docs", "data", "names"), exist_ok=True)
    open(os.path.join(ROOT, "docs", "data", "names", code + ".json"), "w", encoding="utf8").write(txt)
    print(f"{code}: 장소 {len(out['p'])}/{len(app['places'])} · 시·군 {len(out['s'])}/{len(app['sgg'])} · 역·터미널 {len(out['t'])} · {len(txt)//1024}KB")


if __name__ == "__main__":
    for c in (sys.argv[1:] or [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(ROOT, "docs", "data", "*.json"))
                               if os.path.basename(f)[:-5] in RAW]):
        build(c)
