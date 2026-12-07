"""好みの推定。文章の読み取りと、答えなかったジャンルの推定。

担当：C 太田
詳細設計：docs/詳細設計/C_チャット.md
"""


def parse(text, step):
    """発話から好みを取り出す。

    入力：発話の文章、今の状態（食べたいもの／避けたいもの）
    出力：食べたいジャンル、避けたいジャンル、食べたい言葉、避けたい言葉、
          「なんでもいい」か、聞き返しが必要な言葉とその候補
    """
    raise NotImplementedError


def estimate(like_words, dislike_words, ratings):
    """答えなかったジャンルの好みを推定する。

    入力：食べたい言葉、避けたい言葉、今の評価
    出力：全ジャンルの5段階の評価
    """
    raise NotImplementedError
