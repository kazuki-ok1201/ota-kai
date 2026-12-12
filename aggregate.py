"""好みの集約。マジョリティ・ジャッジメント。

担当：E 小林
詳細設計：docs/詳細設計/E_推薦.md
"""

import json

# 評価の5段階（システム設計1.7）。票の内訳はこの順に並べる
GRADES = [2, 1, 0, -1, -2]
# 「避けたい」の評価。だれか1人でもこれを選んだジャンルは、順位の後ろに回す（システム設計0章、12/12 #35）
AVOID_GRADE = -2


def _majority_values(grades):
    """評価のリストから、中央値を1つずつ取り除いていった順の並びを返す。

    中央値は、人数が偶数なら真ん中の2つの低いほうを使う。
    この並びを前から比べることが、「中央値が同じなら、中央値の票を1つずつ
    取り除いて比べ直す」ことにあたる。
    """
    rest = sorted(grades)
    values = []
    while rest:
        values.append(rest.pop((len(rest) - 1) // 2))
    return values


def majority_grade(grades):
    """評価のリスト（1つ以上）の真ん中（中央値）を返す。人数が偶数なら、真ん中の2つの低いほう。

    マジョリティ・ジャッジメントで最初に比べる値。推薦理由の文にも使う（shop_search.py）。
    中央値の決め方を1か所にするため、_majority_values の最初の値を返す。
    """
    return _majority_values(grades)[0]


def majority_judgment(candidates):
    """候補 → 全員の評価のリスト を受け取り、順位の高い順に並べた候補のリストを返す。

    候補はジャンルコードでも店でもよい。評価の数は、候補どうしでそろっている前提。
    票がまったく同じ候補どうしは、渡された順のまま並べる。
    """
    # sorted は reverse=True でも、同じ値どうしの順番を変えない
    return sorted(candidates, key=lambda c: _majority_values(candidates[c]), reverse=True)


def _to_grade(value):
    """評価を整数にそろえる。確認画面から文字（"2" など）で届くこともあるため。

    -2〜2 の整数でなければエラーにする（結合のときに、まちがいにすぐ気づけるように）。
    """
    if isinstance(value, str):
        try:
            value = int(value)
        except ValueError:
            pass
    if isinstance(value, bool) or not isinstance(value, int) or value not in GRADES:
        raise ValueError(f"評価は -2〜2 の整数にしてください（{value!r}）")
    return value


def _count_votes(grades):
    """評価のリストを、{"2": 人数, ...} の形の票の内訳にする。0人の段階は書かない。"""
    return {str(g): grades.count(g) for g in GRADES if g in grades}


def rank_genres(ratings_list):
    """全員の評価から、ジャンルコードの順位と、ジャンルごとの票の内訳を返す。

    入力：回答が終わった人の評価のリスト。1人分は {ジャンルコード: 評価} の辞書
    出力：(順位, 票の内訳)
      順位：評価に出てくるすべてのジャンルコードを、順位の高い順に並べたリスト
      票の内訳：{ジャンルコード: {"2": 人数, ...}}。0人の段階は書かない
    ある人の評価にないジャンルは「普通（0）」として数える。
    票がまったく同じジャンルどうしは、ジャンルコードの順にする。
    だれか1人でも「避けたい」（-2）を選んだジャンルは、順位の後ろに回す（つらい人を出さないため。
    システム設計0章、12/12 #35）。前と後ろの中は、マジョリティ・ジャッジメントの順のまま。
    「やや避けたい」（-1）では回さない（-2 は本人が選んだときだけ付き、推定では付かない）。
    """
    genres = sorted({code for ratings in ratings_list for code in ratings})
    candidates = {
        code: [_to_grade(ratings.get(code, 0)) for ratings in ratings_list]
        for code in genres
    }
    ranking = majority_judgment(candidates)
    # sorted は同じ値どうしの順番を変えないので、「避けたい」のいないジャンル（False）が前に、
    # いるジャンル（True）が後ろに分かれ、それぞれの中はマジョリティ・ジャッジメントの順のまま
    ranking = sorted(ranking, key=lambda code: AVOID_GRADE in candidates[code])
    votes = {code: _count_votes(candidates[code]) for code in ranking}
    return ranking, votes


if __name__ == "__main__":
    # 単体での確かめ方：python aggregate.py
    # 4人分の仮の評価（G004 は3人目の評価にないので「普通」として数える）
    ratings_list = [
        {"G007": 2, "G008": 2, "G017": 1, "G001": 0, "G004": 0},
        {"G007": 2, "G008": 2, "G017": 1, "G001": 0, "G004": 0},
        {"G007": -2, "G008": 1, "G017": 1, "G001": 0},
        {"G007": 2, "G008": 0, "G017": 1, "G001": 0, "G004": 0},
    ]
    ranking, votes = rank_genres(ratings_list)
    print("順位：" + ", ".join(ranking))
    for code in ranking:
        print(f"  {code}：{json.dumps(votes[code])}")

    # 中華（G007）は中央値が「食べたい」だが、1人が「避けたい」を選んだので、順位の後ろに回す
    # 焼肉（G008）と韓国料理（G017）は中央値がどちらも1。中央値を1つ取り除くと焼肉が上
    # 居酒屋（G001）と和食（G004）は票がまったく同じなので、ジャンルコードの順
    assert ranking == ["G008", "G017", "G001", "G004", "G007"], ranking
    assert votes["G008"] == {"2": 2, "1": 1, "0": 1}  # システム設計1.7の例と同じ
    assert votes["G004"] == {"0": 4}
    assert votes["G007"] == {"2": 3, "-2": 1}  # 後ろに回しても、票の内訳は変わらない

    # 後ろに回したジャンルどうしは、マジョリティ・ジャッジメントの順（中央値が「食べたい」の G001 が先）
    ranking, _ = rank_genres([{"G001": 2, "G004": 1, "G008": 0}, {"G001": 2, "G004": 1, "G008": 0},
                              {"G001": -2, "G004": -2, "G008": 0}])
    assert ranking == ["G008", "G001", "G004"], ranking
    # 「やや避けたい」（-1）だけなら、後ろに回さない
    ranking, _ = rank_genres([{"G001": 2, "G008": 1}, {"G001": 2, "G008": 1}, {"G001": -1, "G008": 1}])
    assert ranking == ["G001", "G008"], ranking
    # すべてのジャンルに「避けたい」の人がいれば、マジョリティ・ジャッジメントの順のまま
    ranking, _ = rank_genres([{"G001": 2, "G008": -2}, {"G001": -2, "G008": 2}, {"G001": 2, "G008": 1}])
    assert ranking == ["G001", "G008"], ranking
    print("「避けたい」を選んだ人がいるジャンルを、順位の後ろに回す確かめが通りました")

    # 人数が偶数のときは、真ん中の2つの低いほうを中央値にする
    assert _majority_values([2, 2, -2, -2]) == [-2, 2, -2, 2]
    # 評価の真ん中（推薦理由に使う）。渡す順番によらない
    assert majority_grade([2, 2, 1, 0]) == 1
    assert majority_grade([2, 2, -2, -2]) == -2
    assert majority_grade([2, -2, 2, 2]) == 2

    # 候補は店などでもよい
    assert majority_judgment({"店A": [1, 0, 0], "店B": [2, 1, -1]}) == ["店B", "店A"]

    # 確認画面から文字で届いた評価も数えられる。-2〜2 以外はエラーで止まる
    assert rank_genres([{"G008": "2"}, {"G008": "-1"}])[1] == {"G008": {"2": 1, "-1": 1}}
    try:
        rank_genres([{"G008": 3}])
    except ValueError as e:
        print(f"範囲外の評価は止まる：{e}")
    else:
        raise AssertionError("範囲外の評価でエラーにならなかった")

    # 回答が0人なら空
    assert rank_genres([]) == ([], {})
    print("すべての確かめが通りました")
