"""集まりやすい場所。駅グラフと集合駅の計算。

担当：D 森村
詳細設計：docs/詳細設計/D_集合駅.md

駅グラフは、このファイルを import したときに data/ から1回だけ読み込む。
- data/stations.csv：駅名、緯度、経度、候補（集合駅の候補なら 1）
- data/edges.csv：駅、駅、所要時間（分）、路線（同じ路線で隣どうしの駅）

乗り換えを数えるため、ダイクストラ法では「駅名と路線の組」を1つの点として扱う。
同じ駅名の別の路線に移るときは、乗り換えの時間（TRANSFER_MINUTES）を足す。
"""
import csv
import heapq
import os

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TRANSFER_MINUTES = 5  # 乗り換え1回あたりの時間（分）

STATIONS = {}      # 駅名 → {"lat": 緯度, "lng": 経度}
CANDIDATES = []    # 集合駅の候補の駅名（stations.csv の順）
LINES_OF = {}      # 駅名 → その駅を通る路線の集合
NEIGHBORS = {}     # (駅名, 路線) → [((隣の駅名, 路線), 分), ...]


def load_graph(data_dir=DATA_DIR):
    """data/ の2つのCSVを読み込み、駅グラフを作る。"""
    STATIONS.clear()
    CANDIDATES.clear()
    LINES_OF.clear()
    NEIGHBORS.clear()

    with open(os.path.join(data_dir, "stations.csv"), encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            name = row["駅名"]
            STATIONS[name] = {"lat": float(row["緯度"]), "lng": float(row["経度"])}
            if row.get("候補") == "1":
                CANDIDATES.append(name)

    # 見出しに「駅」が2つあるので、DictReader ではなく列の順番で読む
    with open(os.path.join(data_dir, "edges.csv"), encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # 見出しの行を飛ばす
        for a, b, minutes, line in reader:
            _add_edge(a, b, line, int(minutes))


def _add_edge(a, b, line, minutes):
    """同じ路線で隣どうしの2駅を、両方向につなぐ。"""
    for name in (a, b):
        if name not in STATIONS:
            raise ValueError(f"edges.csv の駅「{name}」が stations.csv にありません")
        LINES_OF.setdefault(name, set()).add(line)
    NEIGHBORS.setdefault((a, line), []).append(((b, line), minutes))
    NEIGHBORS.setdefault((b, line), []).append(((a, line), minutes))


def shortest_times(origin):
    """出発駅から全駅への最短の移動時間（分）を返す。{駅名: 分}

    ダイクストラ法：まだ確定していない点のうち、一番近い点から順に確定していく。
    出発駅では、どの路線にも0分で乗れる（最初の乗車は乗り換えに数えない）。
    """
    if origin not in LINES_OF:
        raise ValueError(f"駅グラフにない駅です：{origin}")

    best = {}     # (駅名, 路線) → 今わかっている最短の時間
    queue = []    # (時間, 駅名, 路線) を入れる。小さい順に取り出せる
    for line in LINES_OF[origin]:
        best[(origin, line)] = 0
        heapq.heappush(queue, (0, origin, line))

    while queue:
        t, name, line = heapq.heappop(queue)
        if t > best[(name, line)]:
            continue  # もっと速い行き方で、すでに確定している

        # 同じ路線の隣の駅へ進む
        nexts = list(NEIGHBORS.get((name, line), []))
        # 同じ駅で別の路線に乗り換える
        nexts += [((name, other), TRANSFER_MINUTES) for other in LINES_OF[name] if other != line]

        for node, minutes in nexts:
            new_t = t + minutes
            if new_t < best.get(node, float("inf")):
                best[node] = new_t
                heapq.heappush(queue, (new_t, node[0], node[1]))

    # 駅ごとに、どの路線で着いたかに関係なく一番短い時間をとる
    times = {}
    for (name, _line), t in best.items():
        if t < times.get(name, float("inf")):
            times[name] = t
    return times


def times_table():
    """全駅から、集合駅の候補すべてへの最短時間の表を返す。{出発駅: {候補駅: 分}}

    線路は行きも帰りも同じ時間なので、候補駅から出発して求めた時間を、
    逆向き（各駅 → 候補駅）の時間として使う。ダイクストラ法は候補の数だけ回せばよい。
    """
    from_candidate = {c: shortest_times(c) for c in CANDIDATES}
    return {s: {c: from_candidate[c].get(s) for c in CANDIDATES} for s in STATIONS}


TIMES = {}  # 出発駅 → {候補駅: 分}（data/times.csv の中身）


def load_times(data_dir=DATA_DIR):
    """data/times.csv（全駅 → 候補駅の最短時間の表）を読み込む。

    ファイルがないとき、または今の駅のデータ（stations.csv）と合わないときは、
    ダイクストラ法でその場で表を作る（times_table）。
    """
    TIMES.clear()
    path = os.path.join(data_dir, "times.csv")
    if not os.path.exists(path):
        TIMES.update(times_table())
        return
    table = {}
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        columns = header[1:]  # 1列目は「出発駅」、2列目からが候補駅
        for row in reader:
            table[row[0]] = {c: int(t) for c, t in zip(columns, row[1:])}
    # 候補駅の列と、出発駅の行が、今の駅のデータとそろっているか確かめる
    if columns != CANDIDATES or set(table) != set(STATIONS):
        print("注意：times.csv が stations.csv と合わないので、その場で計算します。"
              "python notebooks/D_make_times.py で作り直してください")
        table = times_table()
    TIMES.update(table)


def choose_meeting_station(stations):
    """全員の最寄り駅から、集合駅・緯度経度・各自の移動時間を返す。

    入力：回答した人の最寄り駅のリスト。同じ駅が重なってもよい（例：["中野", "押上", "押上"]）
    出力：{"station": 集合駅, "lat": 緯度, "lng": 経度, "times": {最寄り駅: 分}}
          times は「駅 → 分」。名前ごとへの置き換えは app.py で行う（詳細設計A）
    選び方：候補駅ごとに、全員の移動時間の最大値（一番遠い人の時間）を出し、
            最大値が最も小さい駅を選ぶ。同じなら合計が小さい駅、それでも同じなら
            stations.csv で先に並ぶ駅。同じ駅の人が2人いれば、合計には2回数える
    """
    if not stations:
        raise ValueError("最寄り駅が1つもありません")
    for s in stations:
        if s not in TIMES:
            raise ValueError(f"駅グラフにない駅です：{s}")

    best = None  # (一番遠い人の時間, 合計, 並び順, 候補駅)
    for order, candidate in enumerate(CANDIDATES):
        minutes = [TIMES[s][candidate] for s in stations]
        key = (max(minutes), sum(minutes), order, candidate)
        if best is None or key < best:
            best = key

    station = best[3]
    return {"station": station,
            "lat": STATIONS[station]["lat"],
            "lng": STATIONS[station]["lng"],
            "times": {s: TIMES[s][station] for s in stations}}


load_graph()
load_times()


if __name__ == "__main__":
    # 単体での確かめ方：python place.py
    print(f"駅：{len(STATIONS)}、候補：{len(CANDIDATES)}、乗り換え：{TRANSFER_MINUTES}分")
    for origin, dest in [("中野", "大手町"), ("押上", "大手町"), ("北千住", "新宿"),
                         ("中野", "押上"), ("西馬込", "赤羽岩淵")]:
        print(f"{origin} → {dest}：{shortest_times(origin)[dest]}分")

    # 集合駅を決める例（4人。押上の人が2人）
    for members in [["中野", "北千住", "押上", "押上"],
                    ["西馬込", "赤羽岩淵", "西船橋", "荻窪"],
                    ["大手町"]]:
        result = choose_meeting_station(members)
        print(f"{members} → 集合駅：{result['station']}"
              f"（{result['lat']}, {result['lng']}）、移動時間：{result['times']}")
