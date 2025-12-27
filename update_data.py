# -*- coding: utf-8 -*-
import json
from pathlib import Path
import sys

try:
    import requests
except Exception:
    print("requests がないみたい。いったんこれを実行してからやり直して： py -m pip install requests")
    raise

ROOT = Path(__file__).resolve().parent
STATIONS_PATH = ROOT / "stations.json"
EDGES_PATH    = ROOT / "edges.json"

def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def save_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# ---- HeartRails Express で駅の緯度経度を拾う ----
API = "https://express.heartrails.com/api/json"
PREF_HINT = {
    "甲府":"山梨県","塩尻":"長野県","辰野":"長野県","富士":"静岡県","豊橋":"愛知県",
    "亀山":"三重県","奈良":"奈良県","新宮":"和歌山県","和歌山":"和歌山県",
    "京都":"京都府","近江塩津":"滋賀県","敦賀":"福井県",
    "相生":"兵庫県","播州赤穂":"兵庫県","東岡山":"岡山県","新見":"岡山県",
    "米子":"鳥取県","和田山":"兵庫県","綾部":"京都府","東舞鶴":"京都府",
    "宍道":"島根県","備後落合":"広島県",
    "新山口":"山口県","益田":"島根県","下関":"山口県",
    "高松":"香川県","多度津":"香川県","高知":"高知県","窪川":"高知県",
    "松山":"愛媛県","宇和島":"愛媛県","八幡浜":"愛媛県",
    "別府":"大分県","臼杵":"大分県",
    "久留米":"福岡県","由布院":"大分県",
    "熊本":"熊本県","阿蘇":"熊本県",
}

def fetch_station_latlon(name: str):
    # prefecture 指定→だめなら指定なし、の順で試す
    trials = []
    if name in PREF_HINT:
        trials.append({"method":"getStations","name":name,"prefecture":PREF_HINT[name]})
    trials.append({"method":"getStations","name":name})

    for params in trials:
        r = requests.get(API, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
        st = (data.get("response") or {}).get("station") or []
        if st:
            s0 = st[0]
            # x=経度, y=緯度
            return float(s0["y"]), float(s0["x"])
    raise RuntimeError(f"駅が見つからない: {name}")

def normalize_edges(raw):
    out = []
    for x in raw:
        if isinstance(x, dict) and "value" in x:
            x = x["value"]
        if isinstance(x, list) and len(x) >= 4:
            out.append(x[:4])
    return out

def edge_key(a,b,op,line):
    return (a,b,op,line)

def has_edge(existing, a,b,op,line):
    return edge_key(a,b,op,line) in existing or edge_key(b,a,op,line) in existing

# ---- load ----
stations = load_json(STATIONS_PATH)  # {name:[lat,lon]}
edges = normalize_edges(load_json(EDGES_PATH))  # [[a,b,op,line],...]

# ---- remove old "ざっくり" wording & direct Hakata-Oita if it exists ----
edges = [e for e in edges if "ざっくり" not in str(e[3])]
edges = [e for e in edges if not (set(e[:2])=={"博多","大分"})]

# ---- edges to add (4要素固定) ----
ADD = [
    # 中央本線（東京→甲府→塩尻→名古屋）
    ["東京","甲府","JR","中央本線"],
    ["甲府","塩尻","JR","中央本線"],
    ["塩尻","名古屋","JR","中央本線"],

    # 飯田線（豊橋→辰野）＋接続
    ["東京","豊橋","JR","東海道新幹線"],
    ["豊橋","名古屋","JR","東海道本線"],
    ["豊橋","辰野","JR","飯田線"],
    ["辰野","塩尻","JR","中央本線"],

    # 身延線（富士→甲府）＋東京→富士
    ["東京","富士","JR","東海道本線"],
    ["富士","甲府","JR","身延線"],

    # 関西本線（名古屋→亀山→奈良→大阪）
    ["名古屋","亀山","JR","関西本線"],
    ["亀山","奈良","JR","関西本線"],
    ["奈良","大阪","JR","関西本線"],

    # 紀勢本線（亀山→新宮→和歌山）＋阪和線
    ["亀山","新宮","JR","紀勢本線"],
    ["新宮","和歌山","JR","紀勢本線"],
    ["和歌山","大阪","JR","阪和線"],

    # 湖西線（京都→近江塩津）＋敦賀
    ["大阪","京都","JR","東海道本線"],
    ["京都","近江塩津","JR","湖西線"],
    ["近江塩津","敦賀","JR","北陸本線"],

    # 赤穂線（相生→播州赤穂→東岡山）
    ["姫路","相生","JR","山陽本線"],
    ["相生","播州赤穂","JR","赤穂線"],
    ["播州赤穂","東岡山","JR","赤穂線"],
    ["東岡山","岡山","JR","山陽本線"],

    # 姫新線（姫路→新見）
    ["姫路","新見","JR","姫新線"],

    # 伯備線（岡山→新見→米子）
    ["岡山","新見","JR","伯備線"],
    ["新見","米子","JR","伯備線"],

    # 山陰（米子→松江→益田→下関）＋下関→小倉
    ["米子","松江","JR","山陰本線"],
    ["松江","益田","JR","山陰本線"],
    ["益田","下関","JR","山陰本線"],
    ["下関","小倉","JR","山陽本線/鹿児島本線"],

    # 播但線（姫路→和田山）＋和田山→綾部→京都
    ["姫路","和田山","JR","播但線"],
    ["和田山","綾部","JR","山陰本線"],
    ["綾部","京都","JR","山陰本線"],

    # 舞鶴線＋小浜線（綾部→東舞鶴→敦賀）
    ["綾部","東舞鶴","JR","舞鶴線"],
    ["東舞鶴","敦賀","JR","小浜線"],

    # 木次線（宍道→備後落合）＋芸備線（備後落合→広島）
    ["松江","宍道","JR","山陰本線"],
    ["宍道","備後落合","JR","木次線"],
    ["備後落合","広島","JR","芸備線"],

    # 山口線（新山口→益田）＋新山口接続
    ["広島","新山口","JR","山陽本線"],
    ["新山口","下関","JR","山陽本線"],
    ["新山口","益田","JR","山口線"],

    # 四国（岡山→高松→多度津→…）＋フェリー→大分
    ["岡山","高松","JR","瀬戸大橋線"],
    ["高松","多度津","JR","予讃線"],
    ["多度津","松山","JR","予讃線"],
    ["松山","八幡浜","JR","予讃線"],
    ["八幡浜","宇和島","JR","予讃線"],
    ["多度津","高知","JR","土讃線"],
    ["高知","窪川","JR","土讃線"],
    ["窪川","宇和島","JR","予土線"],
    ["八幡浜","別府","FERRY","八幡浜-別府"],
    ["八幡浜","臼杵","FERRY","八幡浜-臼杵"],
    ["別府","大分","JR","日豊本線"],
    ["臼杵","大分","JR","日豊本線"],

    # 九州：久大本線（博多→久留米→由布院→大分）
    ["博多","久留米","JR","鹿児島本線"],
    ["久留米","由布院","JR","久大本線"],
    ["由布院","大分","JR","久大本線"],

    # 九州：豊肥本線（熊本→阿蘇→大分）
    ["博多","熊本","JR","九州新幹線"],
    ["熊本","阿蘇","JR","豊肥本線"],
    ["阿蘇","大分","JR","豊肥本線"],
]

# ---- ensure stations ----
need = set()
for a,b,_,_ in ADD:
    need.add(a); need.add(b)

missing = []
for name in sorted(need):
    if name in stations:
        continue
    try:
        lat, lon = fetch_station_latlon(name)
        stations[name] = [lat, lon]
        print(f"ADD station: {name} ({lat}, {lon})")
    except Exception as e:
        missing.append(name)
        print(f"MISS station: {name} -> {e}")

# ---- add edges (only if both endpoints exist) ----
existing = set()
for a,b,op,line in edges:
    existing.add(edge_key(a,b,op,line))
    existing.add(edge_key(b,a,op,line))

added = 0
skipped = 0
for a,b,op,line in ADD:
    if a not in stations or b not in stations:
        skipped += 1
        continue
    if has_edge(existing, a,b,op,line):
        continue
    edges.append([a,b,op,line])
    existing.add(edge_key(a,b,op,line))
    existing.add(edge_key(b,a,op,line))
    added += 1

save_json(STATIONS_PATH, stations)
save_json(EDGES_PATH, edges)

print(f"DONE: edges now = {len(edges)} (added {added}, skipped {skipped})")
if missing:
    print("---- station name not found (you may need to rename) ----")
    print("\n".join(missing))
