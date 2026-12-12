"""全駅から集合駅の候補すべてへの最短時間の表（data/times.csv）を作る。

担当：D 森村
- 行：全駅（data/stations.csv の順）
- 列：集合駅の候補（stations.csv の「候補」が 1 の駅）
- 値：最短の移動時間（分）。乗り換えは place.py の TRANSFER_MINUTES（5分）

使い方（リポジトリのフォルダで）：python notebooks/D_make_times.py
"""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import place  # noqa: E402  place.py を読み込むと、駅グラフも読み込まれる

OUT = os.path.join(ROOT, "data", "times.csv")


def main():
    table = place.times_table()
    candidates = place.CANDIDATES

    # 確かめる：行けない組がないか、候補駅から自分自身は0分か
    unreachable = [(s, c) for s, row in table.items() for c, t in row.items() if t is None]
    not_zero = [c for c in candidates if table[c][c] != 0]
    if unreachable:
        for s, c in unreachable[:10]:
            print(f"  行けない組：{s} → {c}")
        sys.exit(f"行けない組が {len(unreachable)} 組あります。駅グラフを確かめてください")
    if not_zero:
        sys.exit(f"自分自身が0分にならない候補駅があります：{not_zero}")

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["出発駅"] + candidates)
        for station, row in table.items():
            w.writerow([station] + [row[c] for c in candidates])

    values = [t for row in table.values() for t in row.values()]
    print(f"{len(table)} 行 × {len(candidates)} 列を {os.path.relpath(OUT, ROOT)} に書き出しました")
    print(f"行けない組：0、最短：{min(values)}分、最長：{max(values)}分")


if __name__ == "__main__":
    main()
