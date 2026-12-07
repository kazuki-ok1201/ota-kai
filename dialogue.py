"""対話管理。質問の順番、聞き返し、返事の文面。

担当：C 太田
詳細設計：docs/詳細設計/C_チャット.md
"""


def next_turn(state, user_input):
    """次の発話を決める。

    入力：今の状態、ユーザーの入力（押したボタン、または文章）
    出力：システムの返事、表示するボタン、更新した状態
    """
    raise NotImplementedError
