# -*- coding: utf-8 -*-
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
STATIONS_PATH = ROOT / "stations.json"
EDGES_PATH    = ROOT / "edges.json"

API = "https://express.heartrails.com/api/json"

# 取り違えが起きやすい駅だけ都道府県ヒント
PREF_HINT = {
    "泊":"富山県",
    "草津":"滋賀県",
    "王寺":"奈良県",
    "国府津":"神奈川県",
    "沼津":"静岡県",
    "静岡":"静岡県",
    "岡谷":"長野県",
    "松本":"長野県",
    "糸魚川":"新潟県",
    "直江津":"新潟県",
    "越後湯沢":"新潟県",
    "妙高高原":"新潟県",
    "軽井沢":"長野県",
    "篠ノ井":"長野県",
    "富山":"富山県",
    "高岡":"富山県",
    "倶利伽羅":"石川県",
    "金沢":"石川県",
    "大聖寺":"石川県",
    "福井":"福井県",
    "米原":"滋賀県",
    "岐阜":"岐阜県",
    "高山":"岐阜県",
    "福知山":"京都府",
    "尼崎":"兵庫県",
    "加古川":"兵庫県",
    "谷川":"兵庫県",
    "上郡":"兵庫県",
    "智頭":"鳥取県",
    "鳥取":"鳥取県",
    "津山":"岡山県",
    "福山":"広島県",
    "三次":"広島県",
    "新大阪":"大阪府",
    "中津":"大分県",
    "日田":"大分県",
    "豊後竹田":"大分県",
    "鹿児島中央":"鹿児島県",
    "宮崎":"宮崎県",
    "八代":"熊本県",
    "川内":"鹿児島県",
}

def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def save_json(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def normalize_edges(raw):
    out = []
    for x in raw:
        if isinstance(x, dict) and "value" in x:
            x = x["value"]
        if isinstance(x, list) and len(x) >= 4:
            out.append(x[:4])
    return out

def fetch_station_latlon(name: str):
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
            return float(s0["y"]), float(s0["x"])  # lat, lon
    raise RuntimeError(f"駅が見つからない: {name}")

def edge_key(a,b,op,line): return (a,b,op,line)

def has_edge(existing, a,b,op,line):
    return edge_key(a,b,op,line) in existing or edge_key(b,a,op,line) in existing

stations = load_json(STATIONS_PATH)         # {name:[lat,lon]}
edges    = normalize_edges(load_json(EDGES_PATH))

# --- 追加する辺（4要素固定） ---
ADD = [
    # 東海道本線（太い骨格）
    ["東京","静岡","JR","東海道本線"],
    ["静岡","名古屋","JR","東海道本線"],
    ["名古屋","米原","JR","東海道本線"],
    ["米原","京都","JR","東海道本線"],
    ["京都","大阪","JR","東海道本線"],

    # 御殿場線
    ["東京","国府津","JR","東海道本線"],
    ["国府津","沼津","JR","御殿場線"],
    ["沼津","静岡","JR","東海道本線"],

    # 飯田線（岡谷→豊橋）＋中央への接続
    ["塩尻","岡谷","JR","中央本線"],
    ["岡谷","豊橋","JR","飯田線"],

    # 高山本線（名古屋→岐阜→高山→富山）
    ["名古屋","岐阜","JR","東海道本線"],
    ["岐阜","高山","JR","高山本線"],
    ["高山","富山","JR","高山本線"],

    # 大糸線（松本→糸魚川）
    ["塩尻","松本","JR","中央本線"],
    ["松本","糸魚川","JR","大糸線"],

    # 北越急行ほくほく線（越後湯沢→直江津）
    ["東京","越後湯沢","JR","上越新幹線"],
    ["越後湯沢","直江津","3RD","ほくほく線"],

    # えちごトキめき（妙高はねうま / 日本海ひすい）
    ["妙高高原","直江津","3RD","妙高はねうまライン"],
    ["直江津","糸魚川","3RD","日本海ひすいライン"],
    ["糸魚川","泊","3RD","日本海ひすいライン"],

    # しなの鉄道／北しなの
    ["東京","軽井沢","JR","北陸新幹線"],
    ["軽井沢","篠ノ井","3RD","しなの鉄道線"],
    ["篠ノ井","妙高高原","3RD","北しなの線"],

    # あいの風 と IR と ハピライン
    ["泊","富山","3RD","あいの風とやま鉄道線"],
    ["富山","高岡","3RD","あいの風とやま鉄道線"],
    ["高岡","倶利伽羅","3RD","あいの風とやま鉄道線"],
    ["倶利伽羅","金沢","3RD","IRいしかわ鉄道線"],
    ["金沢","大聖寺","3RD","IRいしかわ鉄道線"],
    ["大聖寺","福井","3RD","ハピラインふくい線"],
    ["福井","敦賀","3RD","ハピラインふくい線"],

    # 北陸本線（米原〜敦賀）
    ["米原","敦賀","JR","北陸本線"],

    # 福知山線
    ["綾部","福知山","JR","福知山線"],
    ["福知山","尼崎","JR","福知山線"],
    ["尼崎","大阪","JR","東海道本線"],

    # 草津線（柘植→草津→京都）＋関西本線接続
    ["亀山","柘植","JR","関西本線"],
    ["柘植","草津","JR","草津線"],
    ["草津","京都","JR","東海道本線"],

    # 阪和線／和歌山線（王寺→和歌山→天王寺→大阪）
    ["奈良","王寺","JR","関西本線"],
    ["王寺","和歌山","JR","和歌山線"],
    ["和歌山","天王寺","JR","阪和線"],
    ["天王寺","大阪","JR","大阪環状線"],

    # 加古川線（加古川→谷川）＋福知山線へ
    ["姫路","加古川","JR","山陽本線"],
    ["加古川","谷川","JR","加古川線"],
    ["谷川","福知山","JR","福知山線"],

    # 智頭線＋因美線＋津山線（上郡→智頭→鳥取／津山）
    ["相生","上郡","JR","山陽本線"],
    ["上郡","智頭","3RD","智頭線"],
    ["智頭","鳥取","JR","因美線"],
    ["鳥取","米子","JR","山陰本線"],
    ["智頭","津山","JR","因美線"],
    ["岡山","津山","JR","津山線"],
    ["津山","新見","JR","姫新線"],

    # 福塩線／芸備線の結節（福山→三次→広島）
    ["広島","福山","JR","山陽本線"],
    ["福山","三次","JR","福塩線"],
    ["三次","広島","JR","芸備線"],
    ["備後落合","三次","JR","芸備線"],

    # 山陽新幹線（新大阪→岡山→広島→小倉）
    ["大阪","新大阪","JR","東海道本線"],
    ["新大阪","岡山","JR","山陽新幹線"],
    ["岡山","広島","JR","山陽新幹線"],
    ["広島","小倉","JR","山陽新幹線"],

    # 日豊本線（細分）
    ["小倉","中津","JR","日豊本線"],
    ["中津","別府","JR","日豊本線"],
    ["別府","大分","JR","日豊本線"],
    ["大分","宮崎","JR","日豊本線"],
    ["宮崎","鹿児島中央","JR","日豊本線"],

    # 久大本線（細分）
    ["久留米","日田","JR","久大本線"],
    ["日田","由布院","JR","久大本線"],

    # 豊肥本線（細分）
    ["阿蘇","豊後竹田","JR","豊肥本線"],
    ["豊後竹田","大分","JR","豊肥本線"],

    # 肥薩おれんじ鉄道（接続用）
    ["熊本","八代","JR","鹿児島本線"],
    ["八代","川内","3RD","肥薩おれんじ鉄道線"],
    ["川内","鹿児島中央","JR","鹿児島本線"],
]

# --- 駅の追加（座標自動取得） ---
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

# --- 辺の追加（重複は追加しない） ---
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
    print("---- station name not found (rename needed) ----")
    print("\n".join(missing))
