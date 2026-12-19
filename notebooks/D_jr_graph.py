"""JR山手線・中央線（快速・各停）の駅と区間を、data/stations.csv と data/edges.csv に足す。

担当：D 森村
- 隣の駅への時間：手で打ち込んだ時刻表（Excel）の、1本の電車の時刻の差（分）
  山手線は1周目（池袋 → … → 大塚 → 池袋）だけを使う
- 駅の座標：駅の座標のCSV（列：路線,駅名,緯度,経度）
- 駅名の「ヶ」は「ケ」に直して、メトロ・都営の駅名（市ケ谷など）とそろえる
- メトロ・都営にもある駅は、もとの座標と「候補」をそのまま使う
- JRで増える駅のうち、JR_CANDIDATES の駅を集合駅の候補にする

使い方（リポジトリのフォルダで）：
  python notebooks/D_jr_graph.py 時刻表のExcel 駅の座標のCSV data
  → data/stations.csv と data/edges.csv を書きかえる。そのあと times.csv を作り直す：
  python notebooks/D_make_times.py

何回動かしても、JRの分が二重に足されることはない（先にJRの分を消してから足す）。
D_odpt_graph.py で stations.csv と edges.csv を作り直したときは、このスクリプトをもう一度動かす。
Excel は Python の標準の zipfile で読む（新しいライブラリは使わない）。
"""
import csv
import os
import sys
import xml.etree.ElementTree as ET
import zipfile

# Excel のシートの順番と路線名（シート1：山手線、シート2：中央線(快速)、シート3：中央線(各停)）
LINES = ["山手線", "中央線(快速)", "中央線(各停)"]
LOOP_LINES = {"山手線"}  # 環状線：出発した駅に戻ったところで止める（1周目だけ使う）
# JRで増える駅のうち、集合駅の候補にする駅（西側から出発する人のため）
JR_CANDIDATES = {"吉祥寺", "三鷹", "国分寺", "立川"}

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def normalize(name):
    """メトロ・都営のデータと表記をそろえる（ヶ → ケ）。"""
    return name.strip().replace("ヶ", "ケ")


def read_sheets(path):
    """Excel の各シートを、[[セルの値, ...], ...]（行のリスト）にして、シートの順に返す。"""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(NS + "si"):
            # 読みがな（rPh）は入れず、本文の文字だけをつなぐ
            text = "".join(t.text or "" for t in si.findall(NS + "t"))
            text += "".join(t.text or "" for r in si.findall(NS + "r") for t in r.findall(NS + "t"))
            shared.append(text)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    sheets = []
    for sheet in ET.fromstring(z.read("xl/workbook.xml")).find(NS + "sheets"):
        part = target[sheet.get(REL)].lstrip("/")
        if not part.startswith("xl/"):
            part = "xl/" + part
        rows = []
        for row in ET.fromstring(z.read(part)).iter(NS + "row"):
            values = []
            for c in row.findall(NS + "c"):
                v = c.find(NS + "v")
                if c.get("t") == "s" and v is not None:
                    values.append(shared[int(v.text)])
                elif c.get("t") == "inlineStr":
                    values.append("".join(t.text or "" for t in c.iter(NS + "t")))
                else:
                    values.append(v.text if v is not None else "")
            rows.append(values)
        sheets.append(rows)
    return sheets


def to_minutes(value):
    """Excel の時刻（1日を1とした数、または「5:34」の文字）を、0時からの分にする。"""
    if ":" in value:
        h, m = value.split(":")[:2]
        return int(h) * 60 + int(m)
    return round(float(value) * 24 * 60)


def jr_edges(xlsx_path):
    """時刻表から、隣の駅への時間を [(駅, 駅, 分, 路線), ...] で返す。"""
    sheets = read_sheets(xlsx_path)
    if len(sheets) < len(LINES):
        sys.exit(f"Excel のシートが {len(sheets)} 枚しかありません（{len(LINES)} 枚いります）")
    edges = []
    for line, rows in zip(LINES, sheets):
        # 1行目：路線名、2行目：駅名、3行目：時刻
        names = [normalize(x) for x in rows[1]]
        minutes = [to_minutes(x) for x in rows[2]]
        if len(names) != len(minutes):
            sys.exit(f"{line}：駅名 {len(names)} 個と時刻 {len(minutes)} 個の数が合いません")
        for i in range(len(names) - 1):
            a, b, m = names[i], names[i + 1], minutes[i + 1] - minutes[i]
            if m <= 0:
                sys.exit(f"{line}：{a} → {b} が {m} 分になっています。時刻を確かめてください")
            edges.append((a, b, m, line))
            if line in LOOP_LINES and b == names[0]:
                break
        print(f"{line}：{sum(1 for e in edges if e[3] == line)} 区間")
    return edges


def main(xlsx_path, coord_path, data_dir):
    stations_path = os.path.join(data_dir, "stations.csv")
    edges_path = os.path.join(data_dir, "edges.csv")

    # 今のデータを読む（JRの区間は消しておく）
    with open(stations_path, encoding="utf-8") as f:
        stations = {r["駅名"]: r for r in csv.DictReader(f)}
    with open(edges_path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    header, old_edges = rows[0], [r for r in rows[1:] if r[3] not in LINES]
    # どのメトロ・都営の区間にも出てこない駅は、前にJRで足した駅なので消しておく
    used = {s for r in old_edges for s in r[:2]}
    stations = {name: r for name, r in stations.items() if name in used}
    print(f"メトロ・都営：駅 {len(stations)}、区間 {len(old_edges)}")

    edges = jr_edges(xlsx_path)

    # JRで増える駅を足す（座標は座標のCSVから）
    coords = {}
    with open(coord_path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            coords[normalize(r["駅名"])] = (r["緯度"], r["経度"])
    jr_names = {s for e in edges for s in e[:2]}
    no_coord = sorted(jr_names - set(coords))
    if no_coord:
        sys.exit("座標のCSVにない駅があります：" + "、".join(no_coord))
    added = sorted(jr_names - set(stations))
    for name in added:
        lat, lng = coords[name]
        stations[name] = {"駅名": name, "緯度": lat, "経度": lng,
                          "候補": "1" if name in JR_CANDIDATES else "0"}
    not_added = sorted(JR_CANDIDATES - set(added))
    if not_added:
        sys.exit("JR_CANDIDATES に、JRで増える駅ではない駅があります：" + "、".join(not_added))

    # 書き出す（stations.csv は D_odpt_graph.py と同じく駅名の順）
    with open(stations_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["駅名", "緯度", "経度", "候補"])
        for name in sorted(stations):
            r = stations[name]
            w.writerow([name, r["緯度"], r["経度"], r["候補"]])
    with open(edges_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(old_edges)
        w.writerows(edges)

    candidates = sum(1 for r in stations.values() if r["候補"] == "1")
    print(f"メトロ・都営とつながる駅：{len(jr_names) - len(added)} 駅、JRで増える駅：{len(added)} 駅")
    print(f"合計：駅 {len(stations)}、区間 {len(old_edges) + len(edges)}、候補 {candidates} 駅")
    print("次に python notebooks/D_make_times.py で times.csv を作り直してください")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("使い方：python notebooks/D_jr_graph.py 時刻表のExcel 駅の座標のCSV data")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
