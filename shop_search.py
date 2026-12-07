"""店検索。ホットペッパーAPIでの検索と推薦理由。

担当：E 小林
詳細設計：docs/詳細設計/E_推薦.md
"""

import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta

import requests

# ホットペッパーグルメ WebサービスのURL
API_BASE = "https://webservice.recruit.co.jp/hotpepper"
# APIを呼ぶときに待つ最長の秒数（締め切りから結果まで5秒以内が目標のため）
TIMEOUT_SEC = 5
# このファイルのあるフォルダ（リポジトリの直下）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# .env はリポジトリの直下に置く
ENV_PATH = os.path.join(BASE_DIR, ".env")

# 店を探す範囲。3 は1000m以内（1：300m、2：500m、3：1000m、4：2000m、5：3000m）
SEARCH_RANGE = 3
# 店の並べ方。4 はおすすめ順
ORDER_RECOMMENDED = 4
# 1回で取る店の数（APIの上限は100）
SEARCH_COUNT = 100

# 検索結果を保存するフォルダ。中身はコミットしない（data/cache/.gitignore）
CACHE_DIR = os.path.join(BASE_DIR, "data", "cache")
# 保存した検索結果を使ってよい時間。ホットペッパーの規約で、24時間以内に取り直すため
CACHE_HOURS = 24

# 地球の半径（メートル）。距離の計算に使う
EARTH_RADIUS_M = 6371000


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


def _distance_m(lat1, lng1, lat2, lng2):
    """2点の緯度経度から、直線距離をメートル（整数）で返す。ハバーサインの公式を使う。"""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * EARTH_RADIUS_M * math.asin(math.sqrt(a)))


def _to_shop(raw):
    """APIが返した店の情報から、推薦に使う項目だけを取り出す。

    サブのジャンルがない店は、APIの返事に sub_genre がないので None にする。
    id・名前・緯度経度・ジャンルのない店は KeyError などを出す（呼ぶ側で外す）。
    """
    sub_genre = raw.get("sub_genre") or {}
    budget = raw.get("budget") or {}
    return {
        "id": raw["id"],
        "name": raw["name"],
        "url": raw.get("urls", {}).get("pc", ""),
        "photo": raw.get("photo", {}).get("pc", {}).get("l", ""),
        "lat": float(raw["lat"]),
        "lng": float(raw["lng"]),
        "genre": raw["genre"]["code"],
        "sub_genre": sub_genre.get("code") or None,
        "budget_code": budget.get("code", ""),
        "budget": budget.get("name", ""),
    }


def _cache_path(station, genre):
    """検索結果の保存先。駅名とジャンルコードごとに1つのファイルにする。

    ファイル名に使えない文字（/ や : など）は _ に置きかえる。
    """
    name = re.sub(r'[\\/:*?"<>|]', "_", f"{station}_{genre}")
    return os.path.join(CACHE_DIR, f"{name}.json")


def _save_cache(station, genre, shops):
    """検索結果を、取った時刻と一緒に保存する。保存できなくても、検索は続ける。"""
    data = {
        "station": station,
        "genre": genre,
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "shops": shops,
    }
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(_cache_path(station, genre), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except OSError as e:
        print(f"検索結果を保存できませんでした（{type(e).__name__}）", file=sys.stderr)


def _load_cache(station, genre):
    """24時間以内に保存した検索結果を、(店のリスト, 取った時刻) で返す。なければ None。"""
    try:
        with open(_cache_path(station, genre), encoding="utf-8") as f:
            data = json.load(f)
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        shops = data["shops"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if datetime.now() - fetched_at > timedelta(hours=CACHE_HOURS):
        return None
    return shops, fetched_at


def search(genre, meeting):
    """集合駅から1000m以内の、そのジャンルの店を、おすすめ順に返す（最大100店）。

    入力：ジャンルコード（"G008" など）、集合駅（システム設計1.7の形。station・lat・lng を使う）
    出力：店のリスト。1店は次の項目を持つ
      id・name・url・photo、lat・lng、distance_m（集合駅からの直線距離、メートル）、
      genre（メインのジャンル）・sub_genre（サブのジャンル。なければ None）、
      budget_code・budget（"2001～3000円" のような予算の区切り）
    APIのジャンルの指定はサブのジャンルにも当たるので、メインのジャンルが違う店も入る。
    500m以内かどうかは、使う側が distance_m で分ける（APIを呼ぶのを1回にするため）。

    取れた結果は data/cache/ に保存する。APIを使えないとき（キーがない、エラー、
    つながらない）は、24時間以内に保存した結果を使う。それもなければ HotpepperError を出す。
    """
    # ジャンル名などが渡されたら、すぐ気づけるように止める（ファイル名にも使うため）
    if not isinstance(genre, str) or not re.fullmatch(r"G\d{3}", genre):
        raise ValueError(f"ジャンルはジャンルコード（G と数字3桁）で渡してください（{genre!r}）")
    station, lat, lng = meeting["station"], meeting["lat"], meeting["lng"]

    try:
        results = _call_api("gourmet", {
            "lat": lat,
            "lng": lng,
            "range": SEARCH_RANGE,
            "genre": genre,
            "order": ORDER_RECOMMENDED,
            "count": SEARCH_COUNT,
        })
        shops = []
        for raw in results.get("shop", []):
            try:
                shops.append(_to_shop(raw))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue  # 緯度経度などがない店は、距離を計算できないので外す
        _save_cache(station, genre, shops)
    except HotpepperError as e:
        cached = _load_cache(station, genre)
        if cached is None:
            raise HotpepperError(f"{e}（24時間以内に保存した検索結果もありません）") from None
        shops, fetched_at = cached
        print(f"{e}。{station}・{genre} は {fetched_at:%m/%d %H:%M} に保存した検索結果を使います",
              file=sys.stderr)

    for shop in shops:
        shop["distance_m"] = _distance_m(lat, lng, shop["lat"], shop["lng"])
    return shops


def recommend(ranking, votes, meeting, max_budget):
    """上位3ジャンルごとに3店と推薦理由を返す。"""
    raise NotImplementedError


if __name__ == "__main__":
    # 単体での確かめ方
    #   python shop_search.py         新宿駅で焼肉を検索し、保存した結果が使われるかも確かめる
    #   python shop_search.py master  ジャンルと予算の一覧を表示する（ジャンルの一覧はCに渡す）
    if sys.argv[1:] == ["master"]:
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
        sys.exit(0)

    # 距離の計算：緯度が1度違うと約111km。東京駅から新宿駅までは直線で約6.1km
    assert _distance_m(35.0, 139.0, 36.0, 139.0) == 111195
    tokyo_shinjuku = _distance_m(35.6812, 139.7671, 35.6896, 139.7006)
    assert 6000 < tokyo_shinjuku < 6200, tokyo_shinjuku
    print(f"東京駅から新宿駅まで：{tokyo_shinjuku}m")

    # ジャンル名など、ジャンルコードでないものはエラーで止まる
    meeting = {"station": "新宿", "lat": 35.6896, "lng": 139.7006}  # システム設計1.7の例
    try:
        search("焼肉", meeting)
    except ValueError as e:
        print(f"ジャンルコードでないものは止まる：{e}")
    else:
        raise AssertionError("ジャンル名でエラーにならなかった")

    # 新宿駅で焼肉（G008）を検索する
    start = time.perf_counter()
    try:
        shops = search("G008", meeting)
    except HotpepperError as e:
        print(e)
        sys.exit(1)
    seconds = time.perf_counter() - start
    print(f"新宿・焼肉（G008）：1000m以内のおすすめ順で{len(shops)}店（{seconds:.1f}秒）")
    for shop in shops[:5]:
        print(f"  {shop['name']}：メイン {shop['genre']}・サブ {shop['sub_genre'] or 'なし'}・"
              f"{shop['distance_m']}m・{shop['budget'] or '予算の区切りなし'}")
    near = sum(1 for shop in shops if shop["distance_m"] <= 500)
    print(f"  500m以内：{near}店、いちばん遠い店：{max(s['distance_m'] for s in shops)}m")
    assert shops, "店が1つも取れなかった"
    # APIのジャンルの指定は、メインかサブのジャンルに当たる
    assert all("G008" in (s["genre"], s["sub_genre"]) for s in shops)
    # APIの距離の計算と少しずれることがあるので、少し余裕をみる
    assert all(s["distance_m"] <= 1050 for s in shops)
    assert os.path.exists(_cache_path("新宿", "G008"))
    print(f"保存しました：{os.path.relpath(_cache_path('新宿', 'G008'), BASE_DIR)}")

    # APIを使えない状態をまねて、保存した検索結果が使われるかを確かめる
    def _api_stopped(path, params=None):
        raise HotpepperError("確かめのためにAPIを止めています")

    _call_api = _api_stopped
    cached = search("G008", meeting)
    assert [s["id"] for s in cached] == [s["id"] for s in shops]
    assert [s["distance_m"] for s in cached] == [s["distance_m"] for s in shops]
    print(f"APIを使えないときは、保存した検索結果（{len(cached)}店）を使いました")

    # 保存した検索結果もない駅では、HotpepperError で止まる
    try:
        search("G008", {"station": "保存なし", "lat": 35.6896, "lng": 139.7006})
    except HotpepperError as e:
        print(f"保存した結果もないときは止まる：{e}")
    else:
        raise AssertionError("保存した結果がないのにエラーにならなかった")

    print("すべての確かめが通りました")
