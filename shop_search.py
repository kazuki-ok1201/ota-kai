"""店検索。ホットペッパーAPIでの検索と推薦理由。

担当：E 小林
詳細設計：docs/詳細設計/E_推薦.md
"""

import json
import os
import sys

import requests

# ホットペッパーグルメ WebサービスのURL
API_BASE = "https://webservice.recruit.co.jp/hotpepper"
# APIを呼ぶときに待つ最長の秒数（締め切りから結果まで5秒以内が目標のため）
TIMEOUT_SEC = 5
# .env はこのファイルと同じフォルダ（リポジトリの直下）に置く
ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


class HotpepperError(Exception):
    """ホットペッパーAPIを使えなかったときのエラー。"""


def _load_env(path=ENV_PATH):
    """.env の「名前=値」の行を環境変数に入れる。すでにある環境変数は上書きしない。

    チームで .env の読み方が決まるまでの、標準ライブラリだけを使った読み方。
    """
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(name.strip(), value)


def _api_key():
    """APIキーを環境変数 HOTPEPPER_API_KEY から読む。"""
    _load_env()
    key = os.environ.get("HOTPEPPER_API_KEY", "").strip()
    if not key:
        raise HotpepperError(".env に HOTPEPPER_API_KEY を書いてください")
    return key


def _call_api(path, params=None):
    """ホットペッパーAPIを呼び、返ってきた中身の results を返す。

    HTTPのステータスはエラーのときも200なので、中身の results.error を見る。
    """
    query = {"key": _api_key(), "format": "json"}
    query.update(params or {})
    try:
        response = requests.get(f"{API_BASE}/{path}/v1/", params=query, timeout=TIMEOUT_SEC)
        response.raise_for_status()
        results = response.json()["results"]
    except requests.RequestException as e:
        # 例外の文にはキーを含むURLが入ることがあるので、種類だけを伝える
        raise HotpepperError(f"ホットペッパーAPIにつながりませんでした（{type(e).__name__}）") from None
    except (ValueError, KeyError):
        raise HotpepperError("ホットペッパーAPIの返事を読めませんでした") from None

    error = results.get("error")
    if error:
        first = error[0] if isinstance(error, list) else error
        raise HotpepperError(f"ホットペッパーAPIのエラー {first.get('code')}：{first.get('message')}")
    return results


def fetch_genres():
    """ジャンルマスタAPIから、ジャンルコードと名前の一覧を返す。"""
    results = _call_api("genre")
    return [{"code": g["code"], "name": g["name"]} for g in results["genre"]]


def fetch_budgets():
    """予算マスタAPIから、予算コードと名前（金額の区切り）の一覧を返す。"""
    results = _call_api("budget")
    return [{"code": b["code"], "name": b["name"]} for b in results["budget"]]


def budget_codes(max_budget):
    """全員の予算の上限の最小値を、ホットペッパーの予算コードに変える。"""
    raise NotImplementedError


def search(genre, lat, lng, codes, search_range):
    """店を検索し、おすすめ順の上位10店を返す。"""
    raise NotImplementedError


def recommend(ranking, votes, meeting, max_budget):
    """上位3ジャンルごとに3店と推薦理由を返す。"""
    raise NotImplementedError


if __name__ == "__main__":
    # 単体での確かめ方：python shop_search.py
    # ジャンルと予算の一覧を表示する（ジャンルの一覧はCに渡す）
    try:
        genres = fetch_genres()
        budgets = fetch_budgets()
    except HotpepperError as e:
        print(e)
        sys.exit(1)
    print(f"ジャンル（{len(genres)}件）")
    print(json.dumps(genres, ensure_ascii=False, indent=2))
    print(f"予算（{len(budgets)}件）")
    print(json.dumps(budgets, ensure_ascii=False, indent=2))
