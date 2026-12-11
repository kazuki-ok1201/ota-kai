"""東京メトロと都営地下鉄の駅と、隣の駅への所要時間を、ODPTのデータから作る。

出典：公共交通オープンデータ協議会・東京地下鉄・東京都交通局
  （都営地下鉄のデータは CC BY 4.0）
使い方：
  1. リポジトリの .env に ODPT_ACCESS_TOKEN=（アクセストークン）を書く
  2. python D_odpt_graph.py 出力先フォルダ
  → 出力先に stations.csv と edges.csv を書き出す
"""
import csv
import os
import re
import sys
from statistics import median

import requests

# 都営は登録なしの公開API、メトロはトークンが要るAPIから取る
TOEI_BASE = "https://api-public.odpt.org/api/v4/"
METRO_BASE = "https://api.odpt.org/api/v4/"

OPERATORS = {
    "Toei": ["Asakusa", "Mita", "Shinjuku", "Oedo"],  # 日暮里・舎人ライナーと都電荒川線は入れない
    "TokyoMetro": ["Ginza", "Marunouchi", "MarunouchiBranch", "Hibiya", "Tozai",
                   "Chiyoda", "Yurakucho", "Hanzomon", "Namboku", "Fukutoshin"],
}
LIMIT = 1000  # ODPTが1回で返す件数の上限


def read_env(path=".env"):
    """.env を読んで、環境変数に入れる（ライブラリを使わない簡単な読み方）。"""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def get(operator, kind, **params):
    """ODPTのAPIからデータを取る。メトロのときだけトークンを付ける。"""
    if operator == "TokyoMetro":
        base = METRO_BASE
        params["acl:consumerKey"] = os.environ["ODPT_ACCESS_TOKEN"]
    else:
        base = TOEI_BASE
    r = requests.get(base + kind, params=params, timeout=120)
    if r.status_code != 200:
        # エラーの文面にトークンが入らないよう、URLは表示しない
        raise RuntimeError(f"{operator} の {kind} を取れませんでした（HTTP {r.status_code}）")
    data = r.json()
    if len(data) >= LIMIT:
        print(f"  注意：{kind} {params.get('odpt:railway', '')} が上限の {LIMIT} 件に届きました。欠けている可能性があります")
    return data


def normalize(name):
    """駅名の表記をそろえる。例：押上〈スカイツリー前〉→ 押上、市ヶ谷 → 市ケ谷"""
    name = re.sub(r"[〈（(].*?[〉）)]", "", name)
    return name.replace("ヶ", "ケ").strip()


def to_minutes(hhmm):
    """「05:20」を 320（分）に変える。"""
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m


def build(operator, lines, stations, records, used):
    """1つの事業者の路線について、駅と所要時間を集める。"""
    for s in get(operator, "odpt:Station", **{"odpt:operator": f"odpt.Operator:{operator}"}):
        stations[s["owl:sameAs"]] = (normalize(s["dc:title"]), s.get("geo:lat"), s.get("geo:long"))

    for line in lines:
        railway_id = f"odpt.Railway:{operator}.{line}"
        railway = get(operator, "odpt:Railway", **{"owl:sameAs": railway_id})[0]
        line_name = railway["dc:title"]
        order = sorted(railway["odpt:stationOrder"], key=lambda x: x["odpt:index"])
        ids = [o["odpt:station"] for o in order]
        used.update(ids)
        adjacent = {frozenset(p) for p in zip(ids, ids[1:])}  # 隣どうしの駅の組

        # 上限に届かないよう、方向ごとに分けて取る
        trains = []
        for key in ("odpt:ascendingRailDirection", "odpt:descendingRailDirection"):
            if key in railway:
                trains += get(operator, "odpt:TrainTimetable", **{
                    "odpt:railway": railway_id,
                    "odpt:railDirection": railway[key],
                    "odpt:calendar": "odpt.Calendar:Weekday",
                })

        for train in trains:
            stops = train["odpt:trainTimetableObject"]
            for s1, s2 in zip(stops, stops[1:]):
                a = s1.get("odpt:departureStation")
                b = s2.get("odpt:arrivalStation") or s2.get("odpt:departureStation")
                if frozenset((a, b)) not in adjacent or "odpt:departureTime" not in s1:
                    continue  # 急行が飛ばす組と、乗り入れ先の私鉄の駅は使わない
                t1 = to_minutes(s1["odpt:departureTime"])
                t2 = to_minutes(s2.get("odpt:arrivalTime") or s2["odpt:departureTime"])
                if t2 < t1:
                    t2 += 24 * 60  # 0時をまたぐとき
                na, nb = sorted([stations[a][0], stations[b][0]])
                records.setdefault((na, nb, line_name), []).append(t2 - t1)

        missing = [p for p in adjacent
                   if (*sorted(stations[x][0] for x in p), line_name) not in records]
        print(f"{line_name}：駅 {len(ids)}、隣どうし {len(adjacent)} 組、"
              f"列車 {len(trains)} 本、時間が取れなかった組 {len(missing)} 組")
        for p in missing:
            print("  取れなかった組：", " - ".join(stations[x][0] for x in p))


def main(out_dir):
    read_env()
    if "ODPT_ACCESS_TOKEN" not in os.environ:
        sys.exit(".env に ODPT_ACCESS_TOKEN がありません")

    stations = {}  # 駅のID → (駅名, 緯度, 経度)
    records = {}   # (駅A, 駅B, 路線名) → 所要時間（分）のリスト
    used = set()   # 使う駅のID
    for operator, lines in OPERATORS.items():
        build(operator, lines, stations, records, used)

    # 駅名ごとにまとめる（同じ駅名は、会社や路線が違っても1つの駅とし、緯度経度を平均）
    by_name = {}
    for sid in used:
        name, lat, lng = stations[sid]
        if lat is not None and lng is not None:
            by_name.setdefault(name, []).append((lat, lng))

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "stations.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["駅名", "緯度", "経度"])
        for name, pts in sorted(by_name.items()):
            w.writerow([name,
                        round(sum(p[0] for p in pts) / len(pts), 6),
                        round(sum(p[1] for p in pts) / len(pts), 6)])

    with open(os.path.join(out_dir, "edges.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["駅", "駅", "所要時間", "路線"])
        for (a, b, line_name), v in sorted(records.items(), key=lambda x: (x[0][2], x[0][0])):
            w.writerow([a, b, max(1, round(median(v))), line_name])

    long_edges = [(k, round(median(v))) for k, v in records.items() if median(v) > 6]
    print(f"駅名の数：{len(by_name)}、辺の数：{len(records)}")
    for (a, b, line_name), m in long_edges:
        print(f"  6分より長い区間（確認してください）：{line_name} {a} - {b} {m}分")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
