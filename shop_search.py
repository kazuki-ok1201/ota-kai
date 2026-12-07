"""店検索。ホットペッパーAPIでの検索と推薦理由。

担当：E 小林
詳細設計：docs/詳細設計/E_推薦.md
"""


def budget_codes(max_budget):
    """全員の予算の上限の最小値を、ホットペッパーの予算コードに変える。"""
    raise NotImplementedError


def search(genre, lat, lng, codes, search_range):
    """店を検索し、おすすめ順の上位10店を返す。"""
    raise NotImplementedError


def recommend(ranking, votes, meeting, max_budget):
    """上位3ジャンルごとに3店と推薦理由を返す。"""
    raise NotImplementedError
