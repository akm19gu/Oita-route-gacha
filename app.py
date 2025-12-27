import json
import random
from pathlib import Path

import networkx as nx
from geopy.distance import geodesic
import streamlit as st
import folium
from streamlit_folium import st_folium

ROOT = Path(__file__).parent
STATIONS_PATH = ROOT / "stations.json"
EDGES_PATH = ROOT / "edges.json"
BLOCKED_PATH = ROOT / "blocked_edges.json"


# ====== JSON ======
def load_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"見つからない: {path.name}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalize_edges(raw):
    """
    edges.json が万一変な形でも耐える
    - {"value":[...], "Count":4} -> value を採用
    - [a,b] -> [a,b,"JR",""] に補完
    - [a,b,op,line,...] -> 先頭4つだけ
    """
    out = []
    for x in raw:
        if isinstance(x, dict) and "value" in x:
            x = x["value"]
        if isinstance(x, list) and len(x) == 2:
            out.append([x[0], x[1], "JR", ""])
        elif isinstance(x, list) and len(x) >= 4:
            out.append([x[0], x[1], x[2], x[3]])
    return out


# ====== グラフ生成 ======
def build_graph(jr_bias: float = 0.75, private_bias: float = 1.25):
    stations = load_json(STATIONS_PATH)  # {name: [lat, lon]}
    edges_raw = load_json(EDGES_PATH)
    edges = normalize_edges(edges_raw)  # [[a,b,op,line], ...]
    blocked = set(tuple(x) for x in load_json(BLOCKED_PATH))  # [[a,b], ...]

    G = nx.Graph()

    for name, (lat, lon) in stations.items():
        G.add_node(name, lat=float(lat), lon=float(lon))

    for a, b, op, line in edges:
        if a not in stations or b not in stations:
            continue
        if (a, b) in blocked or (b, a) in blocked:
            continue

        dist_km = geodesic((stations[a][0], stations[a][1]),
                           (stations[b][0], stations[b][1])).km
        base = float(dist_km)
        bias = jr_bias if op == "JR" else private_bias
        G.add_edge(a, b, base=base, op=op, line=line, weight=base * bias)

    return G, stations


# ====== ランダム経路 ======
def random_route(G, src="東京", dst="大分", noise=0.35, tries=160, via_k=0, via_candidates=None):
    if via_candidates is None:
        via_candidates = [n for n in G.nodes if n not in (src, dst)]

    def shortest_rand(a, b):
        for u, v, d in G.edges(data=True):
            jitter = 1.0 + random.uniform(-noise, noise)
            d["w_rand"] = max(0.001, d["weight"] * jitter)
        return nx.shortest_path(G, a, b, weight="w_rand")

    for _ in range(tries):
        points = [src]
        if via_k > 0 and len(via_candidates) >= via_k:
            points += random.sample(via_candidates, k=via_k)
        points += [dst]

        try:
            path = []
            for i in range(len(points) - 1):
                seg = shortest_rand(points[i], points[i + 1])
                path += seg if i == 0 else seg[1:]
        except Exception:
            continue

        if len(path) == len(set(path)):
            return path

    return nx.shortest_path(G, src, dst, weight="weight")


# ====== 表示圧縮（終着区間ベース） ======

# 新幹線判定のための駅名寄せ（必要なら増やせる）
STATION_ALIAS = {"大阪": "新大阪"}


def canon_station(name: str) -> str:
    return STATION_ALIAS.get(name, name)


# 「東海道・山陽新幹線」にまとめたい対象
TOKAIDO_SANYO_SHINKANSEN_KEYS = ("東海道新幹線", "山陽新幹線")
TOKAIDO_SANYO_SHINKANSEN_DISPLAY = "東海道・山陽新幹線"

# 新幹線ゾーン（並走在来線を新幹線表示に寄せるため）
SHINKANSEN_ZONE = {
    "東京", "名古屋", "京都", "新大阪", "大阪", "姫路", "岡山", "広島", "新山口", "小倉", "博多"
}

# 新幹線と並走する在来線（ゾーン内なら表示を新幹線に寄せる）
PARALLEL_TO_SHINKANSEN = ("東海道本線", "山陽本線", "鹿児島本線", "山陽本線/鹿児島本線")

# 終着区間の「強制分割点」：この駅をまたいで同一路線でもまとめない
# いまはあなたの要望で中央本線だけ確実に入れてるわ
FORCED_BREAKS_BY_LINEKEY = {
    "中央本線": {"塩尻"},
}

# “一本で行ける扱い”で長くまとめていい路線（最低限）
ALLOW_LONG_MERGE_LINEKEY = {
    "日豊本線",  # ソニック想定（小倉〜大分）
}

# 在来線はむやみに長距離まとめない（乱雑なまとめ防止）
DEFAULT_MAX_HOPS_PER_SEG = 2  # 例：東京→甲府→塩尻（2ホップ）まで


def line_forced_breaks(line: str) -> set[str]:
    s = set()
    for key, breaks in FORCED_BREAKS_BY_LINEKEY.items():
        if key in str(line):
            s |= set(breaks)
    return s


def allow_long_merge(line: str) -> bool:
    if "新幹線" in str(line):
        return True
    for key in ALLOW_LONG_MERGE_LINEKEY:
        if key in str(line):
            return True
    return False


def build_edge_lookup_from_graph(G):
    lookup = {}
    for a, b, d in G.edges(data=True):
        lookup[(a, b)] = (d.get("op", "?"), d.get("line", "?"))
        lookup[(b, a)] = (d.get("op", "?"), d.get("line", "?"))
    return lookup


def path_to_legs(path_nodes, edge_lookup):
    legs = []
    for u, v in zip(path_nodes, path_nodes[1:]):
        op, line = edge_lookup.get((u, v), ("?", "?"))
        legs.append({"from": u, "to": v, "op": op, "line": line, "stations": [u, v]})
    return legs


def upgrade_to_shinkansen_for_display(legs):
    """
    東京〜小倉の新幹線区間に“被る”在来線は表示を新幹線寄りにする
    ※九州新幹線などは名前を変えない
    """
    out = []
    for leg in legs:
        a = canon_station(leg["from"])
        b = canon_station(leg["to"])
        line = str(leg["line"])

        # 東海道/山陽新幹線は表示名を統一
        if leg["op"] == "JR" and any(k in line for k in TOKAIDO_SANYO_SHINKANSEN_KEYS):
            new_leg = dict(leg)
            new_leg["line"] = TOKAIDO_SANYO_SHINKANSEN_DISPLAY
            out.append(new_leg)
            continue

        # 並走在来線で、両端がゾーン内なら新幹線表示に寄せる
        if leg["op"] == "JR" and any(k in line for k in PARALLEL_TO_SHINKANSEN):
            if a in SHINKANSEN_ZONE and b in SHINKANSEN_ZONE:
                new_leg = dict(leg)
                new_leg["line"] = TOKAIDO_SANYO_SHINKANSEN_DISPLAY
                out.append(new_leg)
                continue

        out.append(leg)
    return out


def merge_by_terminal_rules(legs):
    """
    終着区間ベースでまとめる：
    - 強制分割点をまたがない
    - 在来線は最大2ホップまで（乱雑な長距離圧縮を抑止）
    - 新幹線と日豊本線は長距離まとめOK
    """
    if not legs:
        return []

    merged = []
    cur = dict(legs[0])

    for nxt in legs[1:]:
        same = (cur["op"] == nxt["op"] and cur["line"] == nxt["line"])

        # 強制分割点（終着）で切る
        breaks = line_forced_breaks(cur["line"])
        if canon_station(cur["to"]) in breaks:
            merged.append(cur)
            cur = dict(nxt)
            continue

        if not same:
            merged.append(cur)
            cur = dict(nxt)
            continue

        # hop 制限（在来線の乱雑圧縮を抑える）
        cur_hops = len(cur["stations"]) - 1
        nxt_hops = len(nxt["stations"]) - 1  # 基本1
        new_hops = cur_hops + nxt_hops

        if allow_long_merge(cur["line"]) or new_hops <= DEFAULT_MAX_HOPS_PER_SEG:
            cur["to"] = nxt["to"]
            cur["stations"] += nxt["stations"][1:]
        else:
            merged.append(cur)
            cur = dict(nxt)

    merged.append(cur)
    return merged


def compress_legs_for_display(path_nodes, edge_lookup):
    legs = path_to_legs(path_nodes, edge_lookup)
    legs = upgrade_to_shinkansen_for_display(legs)
    legs = merge_by_terminal_rules(legs)
    return legs


# ====== 地図 ======
def draw_map(path, stations, show_all_markers=False):
    m = folium.Map(location=[36.2, 138.2], zoom_start=5, tiles="OpenStreetMap")

    if show_all_markers:
        for name, (lat, lon) in stations.items():
            folium.CircleMarker([lat, lon], radius=3, popup=name).add_to(m)
    else:
        for name in path:
            lat, lon = stations[name]
            folium.CircleMarker([lat, lon], radius=4, popup=name).add_to(m)

    coords = [stations[s] for s in path]
    folium.PolyLine(coords, weight=5).add_to(m)
    return m


# ====== UI ======
st.set_page_config(page_title="東京→大分 乗り鉄ルートガチャ", layout="wide")
st.title("東京→大分 乗り鉄ルートガチャ")

with st.sidebar:
    st.subheader("条件")
    jr_bias = st.slider("JR優先度（小さいほどJR寄り）", 0.3, 1.2, 0.75, 0.05)
    private_bias = st.slider("3セク/私鉄の重み（大きいほど避ける）", 0.8, 2.0, 1.25, 0.05)
    noise = st.slider("ランダム度（大きいほど寄り道しやすい）", 0.0, 0.9, 0.35, 0.05)

    st.divider()
    via_mode = st.checkbox("経由駅をランダムに挟む", value=False)
    via_k = st.slider("経由駅数", 0, 2, 1)
    st.divider()
    show_all_markers = st.checkbox("地図に全駅マーカーを出す", value=False)
    reroll = st.button("ルートを引き直す")

try:
    G, stations = build_graph(jr_bias=jr_bias, private_bias=private_bias)
except Exception as e:
    st.error(f"データ読み込みで止まったわ：{e}")
    st.stop()

edge_lookup = build_edge_lookup_from_graph(G)

if "path" not in st.session_state or reroll:
    via_candidates = [n for n in stations.keys() if n not in ("東京", "大分")]
    st.session_state["path"] = random_route(
        G,
        noise=noise,
        via_k=(via_k if via_mode else 0),
        via_candidates=via_candidates,
    )

path = st.session_state["path"]
legs_display = compress_legs_for_display(path, edge_lookup)
m = draw_map(path, stations, show_all_markers=show_all_markers)

left, right = st.columns([1, 2])

with left:
    st.subheader("今回のルート（終着区間ベースで表示）")
    for leg in legs_display:
        st.write(f"- {leg['from']} → {leg['to']}（{leg['op']} / {leg['line']}）")

    with st.expander("生の区間（デバッグ用）"):
        for i in range(len(path) - 1):
            a, b = path[i], path[i + 1]
            e = G[a][b]
            st.write(f"- {a} → {b}（{e['op']} / {e['line']}）")

with right:
    st.subheader("地図（ルートは未圧縮のまま描画）")
    st_folium(m, width=900, height=600)
