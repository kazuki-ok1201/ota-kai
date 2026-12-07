"""データベース（PostgreSQL）の読み書き。

担当：A 大森
詳細設計：docs/詳細設計/A_結合とデータベース.md
テーブル定義：docs/システム設計.md「1.5 データベース」
"""


def create_group(name):
    """グループを作り、グループIDと幹事用の合言葉を返す。"""
    raise NotImplementedError


def add_member(group_id, name, station, budget, is_organizer=False):
    """メンバーを登録し、IDを返す。同じ名前があれば知らせる。"""
    raise NotImplementedError


def save_member_state(member_id, step, like_words, dislike_words, ratings, done):
    """チャットの進み具合、言葉、評価を保存する。"""
    raise NotImplementedError


def list_members(group_id):
    """グループのメンバー一覧と、回答が終わったかを返す。"""
    raise NotImplementedError


def close_group(group_id):
    """締め切る。回答が0人なら締め切らない。"""
    raise NotImplementedError


def save_result(group_id, result):
    """結果を保存する。"""
    raise NotImplementedError


def get_result(group_id):
    """結果を読み出す。"""
    raise NotImplementedError
