"""店検索。ホットペッパーAPIでの検索と推薦理由。

担当：E 小林
詳細設計：docs/詳細設計/E_推薦.md
"""

import contextlib
import csv
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import requests

from aggregate import majority_grade

# ホットペッパーグルメ WebサービスのURL
API_BASE = "https://webservice.recruit.co.jp/hotpepper"
# APIを呼ぶときに待つ最長の秒数（締め切りから結果まで5秒以内が目標のため）
TIMEOUT_SEC = 5
# 24時間以内に保存した結果があるときに待つ最長の秒数。待ちきれなければ、保存した結果を使う
# （会場のネットが遅くても、デモの朝に保存した駅なら長く待たせないため。12/14）
CACHED_TIMEOUT_SEC = 2
# 一度つながらなかったら、この秒数のあいだはAPIを呼ばずに、すぐ「つながりませんでした」にする
# （ジャンルごとに同じ待ちをくり返さないため。12/14）
API_RETRY_SEC = 30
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
# デモの朝に検索結果を保存する（prefetch）ときに読む、駅の一覧（D の担当）とジャンルの一覧（C の担当）。
# どちらも読むだけで、変えない
STATIONS_PATH = os.path.join(BASE_DIR, "data", "stations.csv")
GENRES_PATH = os.path.join(BASE_DIR, "data", "genres.json")
# prefetch で一度に書ける駅の数の上限（APIの呼びすぎを防ぐため。1駅で17回、5駅で85回呼ぶ）
MAX_PREFETCH_STATIONS = 5

# 地球の半径（メートル）。距離の計算に使う
EARTH_RADIUS_M = 6371000

# 推薦するジャンルの数と、1ジャンルあたりの店の数
GENRES_TO_SHOW = 3
SHOPS_PER_GENRE = 3
# おすすめ順の上位何店の中から、駅に近い店を選ぶか
TOP_RECOMMENDED = 10
# 段階1で「駅から近い」とする距離（メートル）
NEAR_M = 500
# 同じチェーンを見分けるとき、「短いほうの名前が、長いほうの名前に含まれる」を使う最短の文字数。
# 3文字以下だと、「ちから」と「海のちから」のように、別の店を同じと見なしやすい（12/11、4駅×8ジャンルで試した）
CHAIN_NAME_MIN_LEN = 4
# 順位どおりに試すジャンルの数（締め切りから5秒以内に収めるため）。ここまでで3ジャンルそろわなければ、
# 7位より下の、みんなが避けていないジャンルをまとめて試す（予算が低くてもおすすめが出るように。12/14）
MAX_TRIED_GENRES = 6
# 推薦の結果に入れる店の項目（システム設計1.7「おすすめの店」）。このほかに推薦理由の reason を付ける。
# rank は、選んだ範囲（500m以内か1km以内）の中での、ホットペッパーのおすすめ順の順位（1〜10。#63、12/18）
SHOP_KEYS = ("name", "url", "distance_m", "budget", "photo", "rank")
# 写真のない店に、ホットペッパーが入れる「NO IMAGE」の画像のURLに含まれる文字（例：…/m30_img_noimage.gif）
NO_IMAGE_MARK = "noimage"
# 評価の5段階の名前（システム設計1.7「評価の5段階」）。ジャンルの推薦理由に使う
GRADE_NAMES = {"2": "食べたい", "1": "やや食べたい", "0": "普通", "-1": "やや避けたい", "-2": "避けたい"}

# 予算の区切りの上の端（円）。予算マスタAPI（12/7に取得）の名前から書いた。
# 「30001円～」は上の端がないので、どの上限でも候補にしない。
# 予算マスタと合っているかは、python shop_search.py master で確かめられる
BUDGET_UPPER_YEN = {
    "B009": 500,  # ～500円
    "B010": 1000,  # 501～1000円
    "B011": 1500,  # 1001～1500円
    "B001": 2000,  # 1501～2000円
    "B002": 3000,  # 2001～3000円
    "B003": 4000,  # 3001～4000円
    "B008": 5000,  # 4001～5000円
    "B015": 6000,  # 5001～6000円
    "B016": 7000,  # 6001～7000円
    "B017": 8000,  # 7001～8000円
    "B018": 9000,  # 8001～9000円
    "B019": 10000,  # 9001～10000円
    "B020": 12000,  # 10001～12000円
    "B021": 15000,  # 12001～15000円
    "B012": 20000,  # 15001～20000円
    "B013": 30000,  # 20001～30000円
    "B014": None,  # 30001円～
}

# 結果画面に出す注意書き（A が画面の note に渡す）。注意書きは短いほうが読まれるので、1つにした（12/11）。
# 消した「おすすめ上位10店のうち、駅から近い3店を表示」「そのジャンルも扱う店（居酒屋など）も出す」は、
# 店の推薦理由（「ホットペッパーのおすすめ3位」「焼肉・ホルモンも扱う居酒屋。」）で伝わる
NOTES = [
    "アレルギーや苦手な食材は、お店に確認してください",
]

# 推薦が3ジャンルに満たない（1〜2ジャンル）ときに、A が note に足す説明の文（Issue #31）。
# {n} にジャンルの数を入れて使う：FEW_GENRES_NOTE.format(n=len(genres))
# 0ジャンルのときは、結果画面がもともと「お店が少ない」と出すので使わない。
# 予算だけでなく、みんなが避けていないジャンルに店が少ないこともあるので「予算と好み」と書く
FEW_GENRES_NOTE = "予算と好みに合うお店が近くに少なかったため、おすすめが{n}ジャンルになりました"

# 結果画面を開いたときに、締め切ってから24時間を過ぎていて、A が検索し直したときに note に足す文（#35、12/18）。
# ホットペッパーの規約で、保存した検索結果は24時間以内に取り直すため
RESEARCHED_NOTE = "前の検索から24時間たったので、お店を検索し直しました"
# 検索し直せなかったときの文（#35）。24時間を過ぎた店は出せないので、A は店を出さずに、この文を note に出す
RESEARCH_FAILED_NOTE = "前の検索から24時間たったので、お店を検索し直そうとしましたが、できませんでした。少し時間をおいて、このページを開き直してください"

# 繰り下げで飛ばしたジャンルを、次に出すジャンルの推薦理由のうしろに足す文（12/15）。{names} にジャンルの名前を入れる。
# 「焼肉がいちばん人気なのに、なぜ出ないの？」が、口頭で補足しなくても分かるように（評価基準「直感的なインターフェース」）
SKIPPED_GENRES_TEXT = "{names}は、予算に合うお店が近くに少なかったため、飛ばしました"
# 飛ばしたジャンルの名前を書く数。これより多ければ「など○ジャンル」にする（推薦理由が長くなりすぎないように）
SKIPPED_NAMES_MAX = 2

# お店を検索できなかったときの文。HotpepperError の文になり、A が結果画面に「お店を検索できませんでした：」に
# 続けて出す。使う人に向けた文にするので、「API」や例外の名前は入れない（くわしい原因はログに出す。12/14）
ERROR_CONNECT = "ホットペッパーグルメにつながりませんでした"
ERROR_RESPONSE = "ホットペッパーグルメから、お店の情報をもらえませんでした"
ERROR_SETUP = "お店を探すための設定が足りません"


class HotpepperError(Exception):
    """ホットペッパーAPIを使えなかったときのエラー。

    文（str(e)）は、A が結果画面に「お店を検索できませんでした：」に続けて出すので、使う人に向けた
    文（ERROR_CONNECT など）にする。くわしい原因は、_hotpepper_error がログ（stderr）に出す。
    """


def _hotpepper_error(message, detail):
    """使う人に向けた文の HotpepperError を作る。くわしい原因 detail は、開発する人のためにログに出す。"""
    print(f"ホットペッパーAPIを使えませんでした：{detail}", file=sys.stderr)
    return HotpepperError(message)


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
        raise _hotpepper_error(ERROR_SETUP, ".env に HOTPEPPER_API_KEY を書いてください")
    return key


# 次にAPIを呼んでよい時刻（time.monotonic() の値）。つながらなかったときに、API_RETRY_SEC 秒後にする
_api_retry_at = 0.0


def _call_api(path, params=None, timeout=TIMEOUT_SEC):
    """ホットペッパーAPIを呼び、返ってきた中身の results を返す。timeout は返事を待つ最長の秒数。

    HTTPのステータスはエラーのときも200なので、中身の results.error を見る。
    使えなかったときは、使う人に向けた文の HotpepperError を出す（くわしい原因はログに出す）。
    つながらなかったら、そのあと API_RETRY_SEC 秒は、APIを呼ばずにすぐ HotpepperError を出す。
    """
    global _api_retry_at
    wait = _api_retry_at - time.monotonic()
    if wait > 0:
        raise _hotpepper_error(ERROR_CONNECT, f"さっきつながらなかったので、あと{wait:.0f}秒はAPIを呼びません")
    query = {"key": _api_key(), "format": "json"}
    query.update(params or {})
    try:
        response = requests.get(f"{API_BASE}/{path}/v1/", params=query, timeout=timeout)
        response.raise_for_status()
        results = response.json()["results"]
    except requests.RequestException as e:
        _api_retry_at = time.monotonic() + API_RETRY_SEC
        # 例外の文にはキーを含むURLが入ることがあるので、ログにも種類だけを出す
        raise _hotpepper_error(ERROR_CONNECT, f"つながりませんでした（{type(e).__name__}）") from None
    except (ValueError, KeyError, TypeError):
        raise _hotpepper_error(ERROR_RESPONSE, "返事を読めませんでした") from None
    # 返事の形がちがっても HotpepperError にする（app.py は HotpepperError だけを受け取るので、
    # ほかの例外だと、締め切りの画面がエラーになるため。12/14）
    if not isinstance(results, dict):
        raise _hotpepper_error(ERROR_RESPONSE, "返事の形がちがいます（results が辞書ではありません）")

    error = results.get("error")
    if error:
        first = error[0] if isinstance(error, list) else error
        if not isinstance(first, dict):
            first = {"message": first}
        raise _hotpepper_error(ERROR_RESPONSE, f"エラー {first.get('code')}：{first.get('message')}")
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
    """全員の予算の上限の最小値から、候補にする店の予算コードを安い順に返す。

    予算の区切りの上の端が、上限以下の予算コードをすべて返す。
    例：3000円なら「～500円」から「2001～3000円」までの5つ。
    APIでは予算コードを2つまでしか指定できないので、取れた店をこのコードで絞る。
    """
    if isinstance(max_budget, bool) or not isinstance(max_budget, int):
        raise ValueError(f"予算の上限は円の整数で渡してください（{max_budget!r}）")
    return [code for code, upper in BUDGET_UPPER_YEN.items()
            if upper is not None and upper <= max_budget]


def _distance_m(lat1, lng1, lat2, lng2):
    """2点の緯度経度から、直線距離をメートル（整数）で返す。ハバーサインの公式を使う。"""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return round(2 * EARTH_RADIUS_M * math.asin(math.sqrt(a)))


def _to_shop(raw):
    """APIが返した店の情報から、推薦に使う項目だけを取り出す。

    サブのジャンルがない店は、APIの返事に sub_genre がないので None にする（名前は空）。
    ジャンルの名前（genre_name・sub_genre_name）は、推薦理由の文に使う。
    id・名前・緯度経度・ジャンルのない店は KeyError などを出す（呼ぶ側で外す）。
    """
    sub_genre = raw.get("sub_genre") or {}
    budget = raw.get("budget") or {}
    photo = raw.get("photo", {}).get("pc", {}).get("l") or ""
    return {
        "id": raw["id"],
        "name": raw["name"],
        "url": raw.get("urls", {}).get("pc", ""),
        # 「NO IMAGE」の画像は出さない（結果画面は、写真が空なら写真の枠を出さない。12/14）
        "photo": "" if NO_IMAGE_MARK in photo.lower() else photo,
        "lat": float(raw["lat"]),
        "lng": float(raw["lng"]),
        "genre": raw["genre"]["code"],
        "genre_name": raw["genre"].get("name", ""),
        "sub_genre": sub_genre.get("code") or None,
        "sub_genre_name": sub_genre.get("name", ""),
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
        # 一時ファイルに書いてから置きかえる（同じ駅・ジャンルを同時に保存しても、書きかけのファイルを
        # 読まないため。12/14）。名前が .json で終わるので、もし残っても delete_old_cache が消す
        fd, tmp_path = tempfile.mkstemp(dir=CACHE_DIR, prefix=".tmp_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp_path, _cache_path(station, genre))
        except BaseException:
            with contextlib.suppress(OSError):
                os.remove(tmp_path)
            raise
    except OSError as e:
        print(f"検索結果を保存できませんでした（{type(e).__name__}）", file=sys.stderr)


def _is_saved_shop(shop):
    """保存した結果の店が、推薦に使える形か（_to_shop が作る項目がそろい、型が合うか）を返す。"""
    return (isinstance(shop, dict)
            and all(isinstance(shop.get(key), str)
                    for key in ("id", "name", "url", "photo", "genre", "budget_code", "budget"))
            and all(isinstance(shop.get(key), (int, float)) for key in ("lat", "lng"))
            and "sub_genre" in shop and (shop["sub_genre"] is None or isinstance(shop["sub_genre"], str)))


def _load_cache(station, genre):
    """24時間以内に保存した検索結果を、(店のリスト, 取った時刻) で返す。なければ None。

    形のおかしいファイル（店がリストでない、店の項目がない・型がちがう）も None にする
    （推薦の途中で、HotpepperError でない例外で止まらないように。12/14）。
    """
    try:
        with open(_cache_path(station, genre), encoding="utf-8") as f:
            data = json.load(f)
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        shops = data["shops"]
        too_old = datetime.now() - fetched_at > timedelta(hours=CACHE_HOURS)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if too_old or not isinstance(shops, list) or not all(_is_saved_shop(shop) for shop in shops):
        return None
    return shops, fetched_at


def delete_old_cache(cache_dir=None, now=None):
    """保存した検索結果のうち、取ってから24時間を過ぎたものを消す。

    入力：保存先のフォルダ（省略すると data/cache/）、今の時刻（省略すると今。確かめに使う）
    出力：消したファイルの数
    ホットペッパーの規約で、保存した結果は24時間以内に取り直すか消すため（24時間を過ぎた
    結果は _load_cache でも使わない）。recommend のはじめに呼ぶので、締め切るたびに消える。
    - 見るのは、保存先のフォルダの直下の .json だけ（.gitignore などは消さない）
    - 取ってからの時間は、ファイルの中の fetched_at で測る。中身が読めないファイルは、
      ファイルの更新時刻で測る（ほかの検索が書いている途中のファイルを消さないため）
    - ちょうど24時間までは _load_cache と同じく使えるので残す
    - 消せないファイル（ほかで開いているなど）は飛ばす。消せなくても、推薦は止めない
    """
    cache_dir = cache_dir or CACHE_DIR
    now = now or datetime.now()
    try:
        names = os.listdir(cache_dir)
    except OSError:
        return 0  # フォルダがまだない（一度も保存していない）
    deleted = 0
    for name in names:
        path = os.path.join(cache_dir, name)
        if not name.endswith(".json") or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                age = now - datetime.fromisoformat(json.load(f)["fetched_at"])
        except (OSError, ValueError, KeyError, TypeError):
            try:
                age = now - datetime.fromtimestamp(os.path.getmtime(path))
            except OSError:
                continue  # 見ている間に、ほかで消された
        if age <= timedelta(hours=CACHE_HOURS):
            continue
        try:
            os.remove(path)
        except OSError:
            continue
        deleted += 1
    if deleted:
        # どのフォルダかも出す（確かめの一時フォルダと、本物の data/cache を見分けられるように）
        print(f"24時間を過ぎた検索結果を{deleted}ファイル消しました（{cache_dir}）", file=sys.stderr)
    return deleted


def search(genre, meeting, use_cache=True):
    """集合駅から1000m以内の、そのジャンルの店を、おすすめ順に返す（最大100店）。

    入力：ジャンルコード（"G008" など）、集合駅（システム設計1.7の形。station・lat・lng を使う）
    出力：店のリスト。1店は次の項目を持つ
      id・name・url・photo、lat・lng、distance_m（集合駅からの直線距離、メートル）、
      genre（メインのジャンル）・sub_genre（サブのジャンル。なければ None）、
      genre_name・sub_genre_name（それぞれの名前。サブのジャンルがなければ空）、
      budget_code・budget（"2001～3000円" のような予算の区切り）
    APIのジャンルの指定はサブのジャンルにも当たるので、メインのジャンルが違う店も入る。
    500m以内かどうかは、使う側が distance_m で分ける（APIを呼ぶのを1回にするため）。

    取れた結果は data/cache/ に保存する。APIを使えないとき（キーがない、エラー、
    つながらない）は、24時間以内に保存した結果を使う。それもなければ HotpepperError を出す。
    保存した結果があるときは、APIの返事を待つのを CACHED_TIMEOUT_SEC 秒までにする。
    use_cache=False のときは、保存した結果を使わずに HotpepperError を出す
    （prefetch で、APIから取り直せたかを確かめるため）。
    """
    # ジャンル名などが渡されたら、すぐ気づけるように止める（ファイル名にも使うため）
    if not isinstance(genre, str) or not re.fullmatch(r"G\d{3}", genre):
        raise ValueError(f"ジャンルはジャンルコード（G と数字3桁）で渡してください（{genre!r}）")
    station, lat, lng = meeting["station"], meeting["lat"], meeting["lng"]
    # 保存した結果があれば、APIを待つのを短くする（待ちきれなければ、保存した結果を使う）
    cached = _load_cache(station, genre) if use_cache else None

    try:
        results = _call_api("gourmet", {
            "lat": lat,
            "lng": lng,
            "range": SEARCH_RANGE,
            "genre": genre,
            "order": ORDER_RECOMMENDED,
            "count": SEARCH_COUNT,
        }, timeout=CACHED_TIMEOUT_SEC if cached else TIMEOUT_SEC)
        raw_shops = results.get("shop") or []
        if not isinstance(raw_shops, list):
            raise _hotpepper_error(ERROR_RESPONSE, "返事の形がちがいます（shop がリストではありません）")
        shops = []
        for raw in raw_shops:
            try:
                shops.append(_to_shop(raw))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue  # 緯度経度などがない店は、距離を計算できないので外す
        _save_cache(station, genre, shops)
    except HotpepperError as e:
        if not use_cache:
            raise
        if cached is None:
            # 結果画面に出る文は、使う人に向けた文のままにする。保存した結果もないことはログに出す
            print(f"{station}・{genre} は、24時間以内に保存した検索結果もありません", file=sys.stderr)
            raise
        shops, fetched_at = cached
        print(f"{e}。{station}・{genre} は {fetched_at:%m/%d %H:%M} に保存した検索結果を使います",
              file=sys.stderr)

    for shop in shops:
        shop["distance_m"] = _distance_m(lat, lng, shop["lat"], shop["lng"])
    return shops


def _chain_name(name):
    """店名から、チェーンを見分けるための名前を作る（例：「ときわ亭 新宿三丁目店」→「ときわ亭」）。

    全角と半角、大文字と小文字をそろえ（NFKC と lower）、最後の支店名を除いて、空白を詰める。
    支店名として除くのは、空白で区切った最後の語か、最後のかっこの中で、「店」で終わるもの
    （「新宿三丁目店」「（新宿東口店）」）。空白もかっこもなく続けて書いた支店名（「赤から新宿西口店」）は、
    どこからが支店名か分からないので除かない。
    """
    text = unicodedata.normalize("NFKC", name).lower().strip()
    # NFKC で、全角のかっこと空白は半角になる
    text = re.sub(r"\([^()]*店\)$", "", text)
    words = text.split()
    if len(words) >= 2 and words[-1].endswith("店"):
        words = words[:-1]
    return "".join(words)


def _same_chain(name1, name2):
    """2つの店名が、同じチェーンの店かを返す（_chain_name で作った名前で比べる）。

    名前がまったく同じか、短いほうの名前（CHAIN_NAME_MIN_LEN 文字以上）が長いほうの名前に含まれれば、
    同じチェーンと見なす（例：「ときわ亭」と「0秒レモンサワー仙台ホルモン焼肉酒場ときわ亭」）。
    """
    shorter, longer = sorted((_chain_name(name1), _chain_name(name2)), key=len)
    if shorter == longer:
        return shorter != ""
    return len(shorter) >= CHAIN_NAME_MIN_LEN and shorter in longer


def _pick_shops(shops, genre, codes, used_ids):
    """1ジャンル分の店から、推薦する3店を選ぶ。

    入力：search の出力（おすすめ順）、ジャンルコード、候補にする予算コード、
          上の順位のジャンルで選んだ店の id
    出力：(選んだ3店（駅に近い順）, 段階の番号)。3店に満たなければ (None, None)
      選んだ店は写しで、その段階の候補の中での、おすすめ順の順位 rank（1〜10）を付ける
    予算に合わない店と、上の順位のジャンルで選んだ店を外したあと、条件を次の段階の
    順に広げる。各段階で、合う店のおすすめ順の上位10店を駅に近い順に見て、選んだ店と
    同じチェーンの店（_same_chain）は飛ばし、3店そろった段階の3店を選ぶ。
      段階1：メインのジャンル・500m以内
      段階2：メインのジャンル・1000m以内（search の結果はすべて1000m以内）
      段階3：メインかサブのジャンル・1000m以内
    同じチェーンは、駅にいちばん近い1店だけになる（料理が同じなら、近いほうが便利なため）。
    順位は、飛ばす前の上位10店の中で数えたまま。
    """
    candidates = [s for s in shops if s["budget_code"] in codes and s["id"] not in used_ids]
    steps = [
        lambda s: s["genre"] == genre and s["distance_m"] <= NEAR_M,
        lambda s: s["genre"] == genre,
        lambda s: genre in (s["genre"], s["sub_genre"]),
    ]
    for step, matches in enumerate(steps, start=1):
        matched = [s for s in candidates if matches(s)]
        # 推薦理由に使うので、おすすめ順の順位を付ける（元の店は変えない）
        top = [{**s, "rank": rank} for rank, s in enumerate(matched[:TOP_RECOMMENDED], start=1)]
        picked = []
        # sorted は、距離が同じ店どうしの順番（おすすめ順）を変えない
        for shop in sorted(top, key=lambda s: s["distance_m"]):
            if not any(_same_chain(shop["name"], p["name"]) for p in picked):
                picked.append(shop)
        if len(picked) >= SHOPS_PER_GENRE:
            return picked[:SHOPS_PER_GENRE], step
    return None, None


def _search_or_error(genre, meeting, use_cache=True):
    """search と同じ。ただし HotpepperError は出さずに返す（同時に検索するときに使う）。"""
    try:
        return search(genre, meeting, use_cache=use_cache)
    except HotpepperError as e:
        return e


def _search_many(genres, meeting, use_cache=True):
    """いくつかのジャンルを同時に検索し、ジャンルの順に結果を返す。

    検索できなかったジャンルは、店のリストの代わりに HotpepperError が入る。
    use_cache は search と同じ（False なら、保存した結果を使わない）。
    """
    with ThreadPoolExecutor(max_workers=len(genres)) as pool:
        return list(pool.map(lambda genre: _search_or_error(genre, meeting, use_cache), genres))


def _not_avoided(genre_votes):
    """みんなが避けていないジャンル（評価の真ん中が「普通」以上）かを、票の内訳から返す。票がなければ False。"""
    grades = [int(grade) for grade, count in genre_votes.items() for _ in range(count)]
    return bool(grades) and majority_grade(grades) >= 0


def _genre_reason(votes):
    """ジャンルの推薦理由の文を作る。例：4人中3人が「やや食べたい」以上

    票の内訳（{"2": 2, "1": 1, "0": 1} の形）から、評価の真ん中 m（中央値。人数が偶数なら
    低いほう）を出す。m は「過半数が少なくともつけた評価」なので、ジャンルの順位を決めた
    基準（システム設計0の公平さの基準）を「何人中何人が m 以上か」の形で書く。
    「評価の真ん中」と書くより、具体的で分かりやすいため（12/11 に変えた）。
    - m が「普通」以上なら、m 以上をつけた人数で「…以上」と書く（m が「食べたい」なら「以上」は付けない）
    - m が「やや避けたい」以下なら、m 以下をつけた人数で「…以下」と書く（m が「避けたい」なら「以下」は付けない）
    - その人数が全員なら「全員が…」と書く
    「避けたい」（-2）と答えた人がいれば、その人数を続けて書く（例：4人中3人が「食べたい」。
    「避けたい」と答えた人が1人います）。結果画面の票の行は灰色の小さい字で、見落としやすいため
    （12/11 に決めた。順位は変えず、事実だけを見せる）。「やや避けたい」（-1）は推定でも付くので
    数えない。m が「避けたい」なら最初の文と同じことになるので付けない。
    票がなければ空の文を返す。
    """
    grades = [int(grade) for grade, count in votes.items() for _ in range(count)]
    if not grades:
        return ""
    m = majority_grade(grades)
    if m >= 0:
        agree = sum(1 for g in grades if g >= m)
        suffix = "" if m == 2 else "以上"
    else:
        agree = sum(1 for g in grades if g <= m)
        suffix = "" if m == -2 else "以下"
    who = "全員" if agree == len(grades) else f"{len(grades)}人中{agree}人"
    reason = f"{who}が「{GRADE_NAMES[str(m)]}」{suffix}"
    avoid = grades.count(-2)
    if avoid and m != -2:
        reason += f"。「{GRADE_NAMES['-2']}」と答えた人が{avoid}人います"
    return reason


def _shop_reason(shop, genre, step):
    """店の推薦理由の文を作る。例：駅から500m以内で、ホットペッパーのおすすめ3位

    入力：_pick_shops が選んだ店（rank 付き）、ジャンルコード、選んだ段階の番号
    選んだ段階の範囲（段階1は500m以内、段階2・3は1km以内）の店の中での、おすすめ順の
    順位を書く。駅からの距離と予算の区切りは結果画面に出るので入れない。
    メインのジャンルが違う店（段階3で、サブのジャンルが合って選んだ店）は、前に
    「和食も扱う居酒屋。」のように、どんな店かを付ける。
    「おすすめ」がホットペッパーの順位だと分かるように「ホットペッパーの」を付ける
    （12/11 に、注意書きの「ホットペッパーのおすすめ上位10店のうち…」を消したため）。
    """
    area = f"{NEAR_M}m" if step == 1 else "1km"  # search は1000m以内を探す
    reason = f"駅から{area}以内で、ホットペッパーのおすすめ{shop['rank']}位"
    if shop["genre"] != genre:
        # この変更の前に保存した検索結果には、ジャンルの名前がない
        sub_name = shop.get("sub_genre_name") or "このジャンル"
        main_name = shop.get("genre_name") or "別のジャンルの店"
        reason = f"{sub_name}も扱う{main_name}。{reason}"
    return reason


def _skipped_text(genres, names):
    """繰り下げで飛ばしたジャンルを伝える文を作る。例：焼肉・ホルモン、韓国料理は、予算に合うお店が近くに少なかったため、飛ばしました

    名前は SKIPPED_NAMES_MAX 個まで書き、それより多ければ「など○ジャンル」を付ける。
    names（{ジャンルコード: 名前}）にないジャンルは、ジャンルコードのまま書く。
    """
    shown = "、".join(names.get(genre, genre) for genre in genres[:SKIPPED_NAMES_MAX])
    if len(genres) > SKIPPED_NAMES_MAX:
        shown += f"など{len(genres)}ジャンル"
    return SKIPPED_GENRES_TEXT.format(names=shown)


def recommend(ranking, votes, meeting, max_budget):
    """ジャンルの順位の上から、ジャンルごとに3店を選んで返す（最大3ジャンル）。

    入力：ジャンルの順位と票の内訳（aggregate.rank_genres の出力）、
          集合駅（システム設計1.7の形）、全員の予算の上限の最小値（円）
    出力：システム設計1.7「おすすめの店」の形のリスト。ジャンルの順位の順に並べる
      [{"genre": "G008", "votes": {"2": 2, ...}, "reason": "4人中3人が「やや食べたい」以上",
        "shops": [{"name", "url", "distance_m", "budget", "photo", "rank", "reason"}, ...]}, ...]
      店は駅に近い順。reason は推薦理由の文（ジャンルは何人中何人がその評価以上かと
      「避けたい」の人数、繰り下げたときは上位6ジャンルで飛ばしたジャンル、店は選んだ範囲の中での
      ホットペッパーのおすすめ順の順位）。
    上位3ジャンルを同時に検索し、3店そろわないジャンルがあれば、次の3ジャンルを
    同時に検索して繰り下げる。上位6ジャンルでそろわなければ、7位より下のジャンルのうち、
    みんなが避けていない（評価の真ん中が「普通」以上）ものをまとめて同時に検索し、順位の順に
    繰り下げる（予算が低くても、おすすめが出るように。12/14）。それでもそろわなければ、
    見つかったジャンルだけを返す（0〜2個）。
    選ぶ途中で、検索できなかったジャンルに当たったら HotpepperError を出す
    （上の順位のジャンルが、知らないうちに抜けるのを防ぐため）。
    はじめに、24時間を過ぎた保存結果を消す（delete_old_cache）。
    """
    # 締め切るたびに、24時間を過ぎた保存結果を消す（ホットペッパーの規約。app.py は変えなくてよい）
    delete_old_cache()
    codes = set(budget_codes(max_budget))
    top = ranking[:MAX_TRIED_GENRES]
    batches = [top[start:start + GENRES_TO_SHOW] for start in range(0, len(top), GENRES_TO_SHOW)]
    # 7位より下は、みんなが避けていないジャンルだけを、上位6ジャンルでそろわなかったときにまとめて検索する
    rest = [genre for genre in ranking[MAX_TRIED_GENRES:] if _not_avoided(votes.get(genre, {}))]
    if rest:
        batches.append(rest)
    result = []
    used_ids = set()
    # 上位6ジャンルのうち、3店そろわずに飛ばしたジャンル。次に出すジャンルの推薦理由に書く
    # （7位より下は、もともと穴埋めのジャンルなので、飛ばしても書かない）
    skipped = []
    # 飛ばしたジャンルを、推薦理由に名前で書くため（読めなければ、ジャンルコードのまま書く）
    try:
        names = _load_genre_names()
    except (OSError, ValueError, KeyError, TypeError):
        names = {}
    for batch in batches:
        for genre, shops in zip(batch, _search_many(batch, meeting)):
            if isinstance(shops, HotpepperError):
                raise shops
            picked, step = _pick_shops(shops, genre, codes, used_ids)
            if picked is None:
                if genre in top:
                    skipped.append(genre)
                continue  # 3店そろわないジャンルは出さずに、次の順位へ
            used_ids.update(s["id"] for s in picked)
            genre_votes = votes.get(genre, {})
            reason = _genre_reason(genre_votes)
            if skipped:
                # 上の順位で飛ばしたジャンルを、ここに書く（書いたら空にして、同じジャンルを2回書かない）
                reason = "。".join(text for text in (reason, _skipped_text(skipped, names)) if text)
                skipped = []
            result.append({
                "genre": genre,
                "votes": genre_votes,
                "reason": reason,
                "shops": [{**{key: s[key] for key in SHOP_KEYS},
                           "reason": _shop_reason(s, genre, step)} for s in picked],
            })
            if len(result) == GENRES_TO_SHOW:
                return result
    return result


def _load_stations(path=None):
    """駅の一覧（data/stations.csv。D の担当）を {駅名: {"station", "lat", "lng", "candidate"}} で返す。

    candidate は、集合駅の候補か（「候補」の列が 1）。
    """
    with open(path or STATIONS_PATH, encoding="utf-8-sig") as f:
        return {row["駅名"].strip(): {"station": row["駅名"].strip(), "lat": float(row["緯度"]),
                                      "lng": float(row["経度"]), "candidate": row["候補"].strip() == "1"}
                for row in csv.DictReader(f)}


def _load_genre_names(path=None):
    """ジャンルの一覧（data/genres.json。C の担当）を、{ジャンルコード: 名前} で並んでいる順に返す。"""
    with open(path or GENRES_PATH, encoding="utf-8") as f:
        return {genre["code"]: genre["name"] for genre in json.load(f)}


def _load_genre_codes(path=None):
    """ジャンルの一覧（data/genres.json。C の担当）のジャンルコードを、並んでいる順に返す。"""
    return list(_load_genre_names(path))


def prefetch(stations):
    """デモの朝に、集合駅の全ジャンルを検索して保存する（デモでAPIを使えないときに使う）。

    入力：集合駅の名前のリスト（data/stations.csv の駅名。例：["新宿"]）
    出力：駅ごとの結果のリスト [{"station": 駅名, "saved": 保存できたジャンルの数,
          "failed": {保存できなかったジャンルコード: エラーの文}}, ...]
    デモでどのジャンルが上位になるかは、その場の回答で変わるので、data/genres.json の
    全ジャンルを検索する。recommend と同じく3ジャンルずつ同時に検索し、保存は search がする。
    保存した結果を使わずに検索する（use_cache=False）ので、APIから取り直せたジャンルだけを数える。
    次のときは、APIを呼ばずに ValueError を出す
    - 駅がない、または MAX_PREFETCH_STATIONS より多い（APIの呼びすぎを防ぐため）
    - data/stations.csv にない駅名（「新宿駅」のように「駅」を付けたなど）
    - 集合駅の候補でない駅（集合駅に選ばれないので、保存しても使われない）
    同じ駅を2回書いても、検索は1回だけ。
    """
    if isinstance(stations, str):
        stations = [stations]  # 駅名を1つだけ、リストにせずに渡したとき
    stations = list(dict.fromkeys(s.strip() for s in stations))
    if not stations:
        raise ValueError("保存する集合駅を書いてください（例：python shop_search.py prefetch 新宿）")
    if len(stations) > MAX_PREFETCH_STATIONS:
        raise ValueError(f"駅は{MAX_PREFETCH_STATIONS}つまでにしてください（{len(stations)}駅。APIを呼びすぎないため）")
    known = _load_stations()
    unknown = [s for s in stations if s not in known]
    if unknown:
        raise ValueError(f"data/stations.csv にない駅です：{'、'.join(unknown)}"
                         "（「新宿駅」ではなく「新宿」のように、駅名だけを書いてください）")
    not_candidates = [s for s in stations if not known[s]["candidate"]]
    if not_candidates:
        raise ValueError(f"集合駅の候補でない駅です：{'、'.join(not_candidates)}"
                         "（集合駅に選ばれないので、保存しても使われません）")
    genres = _load_genre_codes()
    results = []
    for station in stations:
        meeting = {key: known[station][key] for key in ("station", "lat", "lng")}
        failed = {}
        for start in range(0, len(genres), GENRES_TO_SHOW):
            batch = genres[start:start + GENRES_TO_SHOW]
            for genre, shops in zip(batch, _search_many(batch, meeting, use_cache=False)):
                if isinstance(shops, HotpepperError):
                    failed[genre] = str(shops)
        results.append({"station": station, "saved": len(genres) - len(failed), "failed": failed})
    return results


if __name__ == "__main__":
    # 単体での確かめ方
    #   python shop_search.py         APIを使わない確かめのあと、新宿駅で検索と推薦を実際に試す
    #   python shop_search.py master  ジャンルと予算の一覧を表示し、予算の区切りの表と合うかを確かめる
    #   python shop_search.py prefetch 新宿  デモの朝に、集合駅の全ジャンルを検索して保存する（駅は5つまで）
    if sys.argv[1:2] == ["prefetch"]:
        started = datetime.now()
        try:
            prefetched_results = prefetch(sys.argv[2:])
        except (ValueError, OSError) as e:
            print(e)
            sys.exit(1)
        for r in prefetched_results:
            total = r["saved"] + len(r["failed"])
            print(f"{r['station']}：{total}ジャンル中{r['saved']}ジャンルを保存しました（{started:%m/%d %H:%M}）")
            # 保存できなかったジャンルは、エラーの文ごとにまとめて出す
            by_message = {}
            for genre, message in r["failed"].items():
                by_message.setdefault(message, []).append(genre)
            for message, codes in by_message.items():
                print(f"  保存できなかったジャンル：{'、'.join(codes)}（{message}）")
        if any(r["saved"] for r in prefetched_results):
            print(f"保存した結果は、{started + timedelta(hours=CACHE_HOURS):%m/%d %H:%M} まで使えます")
        else:
            print("保存できたジャンルがありません。ネットと、.env の APIキーを確かめてください")
        sys.exit(1 if any(r["failed"] for r in prefetched_results) else 0)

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
        # 予算の区切りの表（BUDGET_UPPER_YEN）が、予算マスタと合っているかを確かめる
        for b in budgets:
            m = re.fullmatch(r"(?:\d+)?[～〜](\d+)円", b["name"])
            assert BUDGET_UPPER_YEN.get(b["code"], "表にない") == (int(m.group(1)) if m else None), b
        assert len(budgets) == len(BUDGET_UPPER_YEN)
        print("予算の区切りの表は、予算マスタと合っています")
        sys.exit(0)

    # ===== APIを使わない確かめ =====
    # 距離の計算：緯度が1度違うと約111km。東京駅から新宿駅までは直線で約6.1km
    assert _distance_m(35.0, 139.0, 36.0, 139.0) == 111195
    tokyo_shinjuku = _distance_m(35.6812, 139.7671, 35.6896, 139.7006)
    assert 6000 < tokyo_shinjuku < 6200, tokyo_shinjuku
    print(f"東京駅から新宿駅まで：{tokyo_shinjuku}m")

    # 予算コード：区切りの上の端が上限以下のものを、すべて安い順に返す
    assert budget_codes(3000) == ["B009", "B010", "B011", "B001", "B002"]
    assert budget_codes(2500) == ["B009", "B010", "B011", "B001"]
    assert "B014" not in budget_codes(1000000)  # 「30001円～」は上の端がない
    try:
        budget_codes("3000")
    except ValueError as e:
        print(f"予算の上限が整数でなければ止まる：{e}")
    else:
        raise AssertionError("文字の予算でエラーにならなかった")

    # ジャンル名など、ジャンルコードでないものは止まる
    meeting = {"station": "新宿", "lat": 35.6896, "lng": 139.7006}  # システム設計1.7の例
    try:
        search("焼肉", meeting)
    except ValueError as e:
        print(f"ジャンルコードでないものは止まる：{e}")
    else:
        raise AssertionError("ジャンル名でエラーにならなかった")

    # 店を選ぶ段階を、作った店で確かめる（リストの並びは、おすすめ順のつもり）
    test_genre_names = {"G001": "居酒屋", "G004": "和食", "G007": "中華", "G008": "焼肉・ホルモン",
                        "G013": "ラーメン", "G014": "カフェ・スイーツ", "G016": "お好み焼き・もんじゃ",
                        "G017": "韓国料理"}

    def _shop(name, genre, distance_m, sub_genre=None, budget_code="B002"):
        budget = {"B002": "2001～3000円", "B003": "3001～4000円"}[budget_code]
        return {"id": name, "name": name, "url": f"https://example.com/{name}", "photo": "",
                "lat": 0.0, "lng": 0.0, "genre": genre, "genre_name": test_genre_names[genre],
                "sub_genre": sub_genre, "sub_genre_name": test_genre_names.get(sub_genre, ""),
                "budget_code": budget_code, "budget": budget, "distance_m": distance_m}

    def _names(shops):
        return [s["name"] for s in shops]

    codes = set(budget_codes(3000))
    # 段階1：メインのジャンルで500m以内が3店以上あれば、その中から駅に近い3店
    shops = [_shop("A", "G008", 400), _shop("B", "G008", 100), _shop("C", "G001", 50, "G008"),
             _shop("D", "G008", 300), _shop("E", "G008", 800)]
    picked, step = _pick_shops(shops, "G008", codes, set())
    assert step == 1 and _names(picked) == ["B", "D", "A"], (step, _names(picked))
    # 順位は、その段階の候補（500m以内の A・B・D）の中での、おすすめ順。元の店には付けない
    assert [s["rank"] for s in picked] == [2, 3, 1]
    assert "rank" not in shops[0]
    # 段階2：500m以内が2店しかなければ、1000m以内に広げる
    shops = [_shop("A", "G008", 400), _shop("B", "G008", 900), _shop("C", "G008", 100),
             _shop("D", "G001", 50, "G008")]
    picked, step = _pick_shops(shops, "G008", codes, set())
    assert step == 2 and _names(picked) == ["C", "A", "B"], (step, _names(picked))
    # 段階3：メインのジャンルが2店しかなければ、サブのジャンルの店も入れる
    shops = [_shop("A", "G008", 400), _shop("B", "G001", 300, "G008"), _shop("C", "G008", 900)]
    picked, step = _pick_shops(shops, "G008", codes, set())
    assert step == 3 and _names(picked) == ["B", "A", "C"], (step, _names(picked))
    # 予算に合わない店（3001～4000円）と、上の順位のジャンルで選んだ店は外す
    shops = [_shop("A", "G008", 100, budget_code="B003"), _shop("B", "G008", 200),
             _shop("C", "G008", 300), _shop("D", "G008", 400)]
    assert _pick_shops(shops, "G008", codes, {"B"}) == (None, None)
    # おすすめ順の上位10店の中から選ぶ（11番目の店は、駅に近くても選ばない）
    shops = [_shop(f"店{i}", "G008", 500 - i * 10) for i in range(1, 11)] + [_shop("店11", "G008", 10)]
    picked, step = _pick_shops(shops, "G008", codes, set())
    assert _names(picked) == ["店10", "店9", "店8"], _names(picked)
    assert [s["rank"] for s in picked] == [10, 9, 8]
    print("店を選ぶ段階（500m → 1000m → サブのジャンル）、予算、上位10店、おすすめ順の順位の確かめが通りました")

    # チェーンを見分ける名前：全角と半角、大文字と小文字をそろえ、最後の支店名を除いて、空白を詰める
    assert _chain_name("ときわ亭 新宿三丁目店") == "ときわ亭"
    assert _chain_name("ＰＲＯＮＴＯ　プロント　西新宿店") == "prontoプロント"
    assert _chain_name("日高屋（新宿東口店）") == "日高屋"
    assert _chain_name("赤から新宿西口店") == "赤から新宿西口店"  # 続けて書いた支店名は分けられない
    # 名前がまったく同じか、4文字以上の名前がもう一方の名前に含まれれば、同じチェーン
    assert _same_chain("日高屋 新宿中央店", "日高屋 新宿東口店")
    assert _same_chain("ときわ亭 新宿三丁目店", "0秒レモンサワー 仙台ホルモン焼肉酒場 ときわ亭 新宿西口店")
    assert _same_chain("イタリアンバル CONA コナ 新宿東南口店", "ＣＯＮＡ コナ 西新宿一丁目店")
    # 3文字以下の名前は、含まれるだけでは同じとしない。名前の違う店も同じとしない
    assert not _same_chain("ちから 新宿東口店", "海のちから 新宿店")
    assert not _same_chain("日高屋 新宿中央店", "ばんから 新宿店")
    # 同じチェーンの2店目からは飛ばす（駅にいちばん近い1店だけ残る）。順位は飛ばす前のまま
    shops = [_shop("日高屋 西口店", "G013", 300), _shop("日高屋 東口店", "G013", 100),
             _shop("ばんから 本店", "G013", 200), _shop("一蘭 新宿店", "G013", 400)]
    picked, step = _pick_shops(shops, "G013", codes, set())
    assert step == 1 and _names(picked) == ["日高屋 東口店", "ばんから 本店", "一蘭 新宿店"], (step, _names(picked))
    assert [s["rank"] for s in picked] == [2, 3, 4]
    # 飛ばして3店に満たなければ、次の段階に広げる
    shops = [_shop("日高屋 西口店", "G013", 100), _shop("日高屋 東口店", "G013", 200),
             _shop("ばんから 本店", "G013", 300), _shop("一蘭 新宿店", "G013", 800)]
    picked, step = _pick_shops(shops, "G013", codes, set())
    assert step == 2 and _names(picked) == ["日高屋 西口店", "ばんから 本店", "一蘭 新宿店"], (step, _names(picked))
    # どの段階でも3店そろわなければ、そのジャンルは出さない
    shops = [_shop("日高屋 西口店", "G013", 100), _shop("日高屋 東口店", "G013", 200),
             _shop("一蘭 新宿店", "G013", 300)]
    assert _pick_shops(shops, "G013", codes, set()) == (None, None)
    print("同じチェーンの見分け方と、同じチェーンを2回出さないこと（飛ばして足りなければ次の段階）の確かめが通りました")

    # ジャンルの推薦理由：評価の真ん中 m（人数が偶数なら低いほう）を、「何人中何人が m 以上か」で書く
    assert _genre_reason({"2": 2, "1": 1, "0": 1}) == "4人中3人が「やや食べたい」以上"
    assert _genre_reason({"2": 4}) == "全員が「食べたい」"
    assert _genre_reason({"0": 4, "1": 0}) == "全員が「普通」以上"
    assert _genre_reason({}) == ""
    # m が「やや避けたい」以下なら、m 以下をつけた人数で書く
    assert _genre_reason({"-1": 2, "0": 1}) == "3人中2人が「やや避けたい」以下"
    # 「避けたい」と答えた人がいれば、その人数を続けて書く（順位は変えず、事実だけを見せる）
    assert _genre_reason({"-2": 1, "2": 3}) == "4人中3人が「食べたい」。「避けたい」と答えた人が1人います"
    # m が「避けたい」なら、最初の文と同じことになるので付けない
    assert _genre_reason({"2": 2, "-2": 2}) == "4人中2人が「避けたい」"
    # 「やや避けたい」は推定でも付くので数えない
    assert _genre_reason({"-1": 2, "2": 2}) == "4人中2人が「やや避けたい」以下"
    # 店の推薦理由：選んだ段階の範囲（段階1は500m、段階2・3は1km）の中での、おすすめ順の順位
    near = {**_shop("A", "G008", 160), "rank": 3}
    assert _shop_reason(near, "G008", 1) == "駅から500m以内で、ホットペッパーのおすすめ3位"
    assert _shop_reason({**near, "rank": 1}, "G008", 2) == "駅から1km以内で、ホットペッパーのおすすめ1位"
    # 段階3で、サブのジャンルが合って選んだ店は、どんな店かを前に付ける
    shops = [_shop("A", "G008", 400), _shop("B", "G001", 300, "G008"), _shop("C", "G008", 900)]
    picked, step = _pick_shops(shops, "G008", codes, set())
    assert [_shop_reason(s, "G008", step) for s in picked] == [
        "焼肉・ホルモンも扱う居酒屋。駅から1km以内で、ホットペッパーのおすすめ2位",
        "駅から1km以内で、ホットペッパーのおすすめ1位",
        "駅から1km以内で、ホットペッパーのおすすめ3位",
    ], [_shop_reason(s, "G008", step) for s in picked]
    # この変更の前に保存した検索結果（ジャンルの名前がない）でも、文を作れる
    old = {k: v for k, v in picked[0].items() if k not in ("genre_name", "sub_genre_name")}
    assert _shop_reason(old, "G008", 3) == "このジャンルも扱う別のジャンルの店。駅から1km以内で、ホットペッパーのおすすめ2位"
    print("推薦理由の文（何人中何人がその評価以上か、「避けたい」の人数、選んだ範囲の中でのおすすめ順の順位、"
          "別のジャンルの店）の確かめが通りました")

    # 24時間を過ぎた保存結果を消す：一時フォルダに、取った時刻の違うファイルを作って確かめる
    # （本物の data/cache は使わない）
    with tempfile.TemporaryDirectory() as tmp:
        now = datetime(2026, 12, 14, 21, 0)

        def _put(name, content, hours_ago):
            """一時フォルダにファイルを作り、ファイルの更新時刻を hours_ago 時間前にする"""
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            t = (now - timedelta(hours=hours_ago)).timestamp()
            os.utime(path, (t, t))

        def _saved(hours_ago):
            """取った時刻が hours_ago 時間前の、保存結果の中身"""
            fetched_at = (now - timedelta(hours=hours_ago)).isoformat(timespec="seconds")
            return json.dumps({"station": "新宿", "genre": "G008", "fetched_at": fetched_at, "shops": []})

        _put("新しい.json", _saved(1), 1)
        _put("ちょうど24時間.json", _saved(24), 24)  # ちょうど24時間までは使えるので残す
        _put("古い.json", _saved(25), 25)
        _put("古いが更新時刻は新しい.json", _saved(25), 0)  # 中の取った時刻で測る（コピーで更新時刻が変わっても消す）
        _put("書いている途中.json", '{"station": "新宿", "fetch', 0)  # 読めなければ、更新時刻で測る
        _put("壊れて古い.json", "{", 25)
        _put(".gitignore", "*", 100)  # .json 以外は消さない
        assert delete_old_cache(tmp, now) == 3
        assert sorted(os.listdir(tmp)) == sorted(
            [".gitignore", "ちょうど24時間.json", "新しい.json", "書いている途中.json"]), os.listdir(tmp)
        # もう一度呼んでも、消すものはない。フォルダがなければ何もしない
        assert delete_old_cache(tmp, now) == 0
        assert delete_old_cache(os.path.join(tmp, "ない"), now) == 0
    print("24時間を過ぎた保存結果だけを消す確かめ（中の取った時刻で測る、読めないファイルは更新時刻で測る、"
          ".json 以外は残す）が通りました")

    # 推薦の流れを、search の代わりに作った店を返す関数で確かめる
    fake_ranking = ["G007", "G008", "G017", "G001", "G004", "G013", "G014"]
    fake_shops = {
        "G007": [_shop("中1", "G007", 100), _shop("中2", "G007", 200), _shop("中3", "G007", 300)],
        # 焼肉は2店しかないので出さない
        "G008": [_shop("焼1", "G008", 100), _shop("焼2", "G008", 200)],
        # 韓国料理は、中1（中華で選んだ店）を外すと2店になるので出さない
        "G017": [_shop("中1", "G007", 50, "G017"), _shop("韓1", "G017", 100), _shop("韓2", "G017", 200)],
        "G001": [_shop("居1", "G001", 100), _shop("居2", "G001", 200), _shop("居3", "G001", 300)],
        "G004": [_shop("和1", "G004", 100), _shop("和2", "G004", 200), _shop("和3", "G004", 300)],
        "G014": [_shop("カ1", "G014", 100), _shop("カ2", "G014", 200), _shop("カ3", "G014", 300)],
    }
    fake_errors = set()
    called = []

    def _fake_search(genre, meeting, use_cache=True):
        called.append(genre)
        if genre in fake_errors:
            raise HotpepperError("確かめのためのエラー")
        return [dict(s) for s in fake_shops.get(genre, [])]

    real_search = search
    search = _fake_search
    # 古い保存結果を消す処理は、呼ばれたかだけを記録する（作った店での確かめで、data/cache を触らないため）
    real_delete_old_cache = delete_old_cache
    delete_calls = []

    def _fake_delete_old_cache():
        delete_calls.append(True)
        return 0

    delete_old_cache = _fake_delete_old_cache
    fake_votes = {code: {"0": 4} for code in fake_ranking}
    fake_votes["G007"] = {"2": 3, "-2": 1}

    # 焼肉と韓国料理を飛ばして、居酒屋と和食に繰り下げる。7番目のジャンルは検索しない。
    # 6番目（G013）のエラーは、3ジャンルそろったあとなので関係ない
    fake_errors = {"G013"}
    result = recommend(fake_ranking, fake_votes, meeting, 3000)
    assert delete_calls, "recommend のはじめに、24時間を過ぎた保存結果を消していない"
    assert [e["genre"] for e in result] == ["G007", "G001", "G004"], result
    assert _names(result[0]["shops"]) == ["中1", "中2", "中3"]
    assert result[0]["votes"] == {"2": 3, "-2": 1}
    # 推薦理由は、ジャンルにも店にも付く。中華は1人が「避けたい」なので、その人数も付く（順位は1位のまま）
    assert result[0]["reason"] == "4人中3人が「食べたい」。「避けたい」と答えた人が1人います"
    # 居酒屋の理由には、上の順位で飛ばした焼肉と韓国料理を書く。和食には書かない（同じジャンルを2回書かない）
    assert result[1]["reason"] == ("全員が「普通」以上。焼肉・ホルモン、韓国料理は、"
                                   "予算に合うお店が近くに少なかったため、飛ばしました"), result[1]["reason"]
    assert result[2]["reason"] == "全員が「普通」以上", result[2]["reason"]
    assert [s["reason"] for s in result[0]["shops"]] == [
        "駅から500m以内で、ホットペッパーのおすすめ1位", "駅から500m以内で、ホットペッパーのおすすめ2位",
        "駅から500m以内で、ホットペッパーのおすすめ3位"], result[0]["shops"]
    assert [s["rank"] for s in result[0]["shops"]] == [1, 2, 3]  # 推薦理由の「おすすめN位」の N（#63）
    assert sorted(called) == sorted(fake_ranking[:MAX_TRIED_GENRES]), called
    assert all(set(e) == {"genre", "votes", "reason", "shops"} for e in result)
    assert all(set(s) == set(SHOP_KEYS) | {"reason"} for e in result for s in e["shops"])

    # 3店そろうジャンルがなければ、上位6ジャンルのあと、7位より下のみんなが避けていないジャンル（G014）も
    # 試して、空のリストを返す
    called.clear()
    fake_errors = set()
    full_shops, fake_shops = fake_shops, {}
    assert recommend(fake_ranking, fake_votes, meeting, 3000) == []
    assert sorted(called) == sorted(fake_ranking), called

    # 上位6ジャンルで1ジャンルしかそろわなければ（予算が低いときなど）、7位より下のジャンルで埋める。
    # みんなが避けている（評価の真ん中が「やや避けたい」以下の）G016 は、店があっても検索しない
    called.clear()
    fake_shops = {genre: full_shops[genre] for genre in ("G007", "G008", "G017", "G014")}
    fake_shops["G016"] = [_shop("お1", "G016", 100), _shop("お2", "G016", 200), _shop("お3", "G016", 300)]
    result = recommend(fake_ranking + ["G016"], {**fake_votes, "G016": {"-1": 3, "2": 1}}, meeting, 3000)
    assert [e["genre"] for e in result] == ["G007", "G014"], result
    # 飛ばした5ジャンルは、名前を2つまで書いて「など5ジャンル」にする
    assert result[1]["reason"] == ("全員が「普通」以上。焼肉・ホルモン、韓国料理など5ジャンルは、"
                                   "予算に合うお店が近くに少なかったため、飛ばしました"), result[1]["reason"]
    test_names = {"G008": "焼肉・ホルモン", "G017": "韓国料理", "G001": "居酒屋"}
    assert _skipped_text(["G008"], test_names) == "焼肉・ホルモンは、予算に合うお店が近くに少なかったため、飛ばしました"
    assert _skipped_text(["G008", "G017", "G001"], test_names).startswith("焼肉・ホルモン、韓国料理など3ジャンルは、")
    assert _skipped_text(["G999"], {}).startswith("G999は、")  # 名前がなければ、ジャンルコードのまま
    assert "G016" not in called, called
    # 7位より下で飛ばしたジャンル（G014）は書かない（上位6ジャンルで飛ばした5ジャンルだけを数える）
    fake_shops = {"G007": full_shops["G007"], "G016": fake_shops["G016"]}
    result = recommend(fake_ranking + ["G016"], fake_votes | {"G016": {"0": 4}}, meeting, 3000)
    assert [e["genre"] for e in result] == ["G007", "G016"], result
    assert "など5ジャンルは、" in result[1]["reason"], result[1]["reason"]
    assert not _not_avoided({"-1": 2, "0": 2}) and _not_avoided({"0": 2, "-2": 1}) and not _not_avoided({})

    # 3ジャンルに満たなければ、見つかったジャンルだけを返す（焼肉は2店なので、出せるのは中華と居酒屋）。
    # A は FEW_GENRES_NOTE にジャンルの数を入れて、note に足す
    fake_shops = {genre: full_shops[genre] for genre in ("G007", "G008", "G001")}
    result = recommend(fake_ranking, fake_votes, meeting, 3000)
    assert [e["genre"] for e in result] == ["G007", "G001"], result
    assert FEW_GENRES_NOTE.format(n=len(result)) == \
        "予算と好みに合うお店が近くに少なかったため、おすすめが2ジャンルになりました"
    fake_shops = full_shops

    # 選ぶ途中で、検索できなかったジャンルに当たったら止まる
    fake_errors = {"G017"}
    try:
        recommend(fake_ranking, fake_votes, meeting, 3000)
    except HotpepperError as e:
        print(f"選ぶ途中で検索できないジャンルがあれば止まる：{e}")
    else:
        raise AssertionError("検索できないジャンルがあったのにエラーにならなかった")
    search = real_search
    delete_old_cache = real_delete_old_cache
    print("推薦の流れ（はじめに古い保存結果を消す、繰り下げ、同じ店を2回出さない、7位より下はみんなが"
          "避けていないジャンルだけ、3ジャンルに満たないときの説明の文、エラー、推薦理由、飛ばしたジャンルの説明）"
          "の確かめが通りました")

    # デモの朝の保存（prefetch）を、search の代わりに作った関数で確かめる（APIは呼ばない）
    # 駅の一覧（D）とジャンルの一覧（C）は、本物のファイルを読む
    known = _load_stations()
    genre_codes = _load_genre_codes()
    assert _load_genre_names()["G008"] == "焼肉・ホルモン"
    assert known["新宿"]["candidate"] and 35 < known["新宿"]["lat"] < 36, known["新宿"]
    assert any(not s["candidate"] for s in known.values())  # 候補でない駅もある
    assert genre_codes and len(set(genre_codes)) == len(genre_codes)
    assert all(re.fullmatch(r"G\d{3}", code) for code in genre_codes), genre_codes
    prefetched = []

    def _fake_prefetch_search(genre, meeting, use_cache=True):
        prefetched.append((meeting["station"], genre, use_cache))
        if genre == genre_codes[-1]:
            raise HotpepperError("確かめのためのエラー")
        return []

    search = _fake_prefetch_search
    results = prefetch(["新宿", "新宿"])  # 同じ駅を2回書いても、検索は1回だけ
    assert [r["station"] for r in results] == ["新宿"], results
    assert sorted(genre for _, genre, _ in prefetched) == sorted(genre_codes)  # 全ジャンルを1回ずつ
    # 保存した結果は使わない（APIから取り直せたジャンルだけを数えるため）
    assert all(station == "新宿" and use_cache is False for station, _, use_cache in prefetched), prefetched
    assert results[0]["saved"] == len(genre_codes) - 1
    assert results[0]["failed"] == {genre_codes[-1]: "確かめのためのエラー"}
    # 次のときは、APIを呼ばずに止まる
    prefetched.clear()
    not_candidate = next(name for name, s in known.items() if not s["candidate"])
    candidates = [name for name, s in known.items() if s["candidate"]]
    for stations, why in [([], "駅がない"), (["新宿駅"], "stations.csv にない駅名"),
                          ([not_candidate], "集合駅の候補でない駅"),
                          (candidates[:MAX_PREFETCH_STATIONS + 1], "駅が多すぎる")]:
        try:
            prefetch(stations)
        except ValueError as e:
            print(f"保存しないで止まる（{why}）：{e}")
        else:
            raise AssertionError(f"{why}のに止まらなかった")
    assert not prefetched, prefetched
    search = real_search
    print("デモの朝の保存（全ジャンルを、保存した結果を使わずに検索する、同じ駅は1回、"
          "ない駅・候補でない駅・多すぎる駅では止まる）の確かめが通りました")

    # お店を検索できなかったときの文：画面に出る文は使う人に向けた文（英字・数字なし）にして、
    # くわしい原因はログ（stderr）に出す。requests.get などを、まねる関数に入れ替えて確かめる
    class _FakeResponse:
        """requests.get の返事のまね。json() で data を返す（data が例外なら、それを出す）。"""

        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            if isinstance(self.data, Exception):
                raise self.data
            return self.data

    def _fake_get(result):
        """requests.get のまねを作る。result が例外なら出し、そうでなければ返事として返す。"""
        def get(*args, **kwargs):
            if isinstance(result, Exception):
                raise result
            return result
        return get

    def _check_error(action, message, detail):
        """action が message の HotpepperError を出し、ログに detail が出て、キーはどちらにも出ないことを確かめる。"""
        log = io.StringIO()
        with contextlib.redirect_stderr(log):
            try:
                action()
            except HotpepperError as e:
                error = str(e)
            else:
                raise AssertionError(f"HotpepperError にならなかった（{detail}）")
        assert error == message, error
        assert re.fullmatch(r"[^A-Za-z0-9]+", error), error  # 「API」や例外の名前、エラーの番号を入れない
        assert detail in log.getvalue(), log.getvalue()
        assert "確かめ用のキー" not in error + log.getvalue()
        print(f"  ログ「{detail}」→ 画面「お店を検索できませんでした：{error}」")

    print("お店を検索できなかったときの文：")
    real_get, real_api_key, real_load_env = requests.get, _api_key, _load_env
    _api_key = lambda: "確かめ用のキー"  # .env がない人でも確かめられるように
    try:
        for result, message, detail in [
            (requests.ConnectionError("https://example.com/?key=確かめ用のキー"), ERROR_CONNECT,
             "つながりませんでした（ConnectionError）"),
            (requests.Timeout("確かめ用のキー"), ERROR_CONNECT, "つながりませんでした（Timeout）"),
            (_FakeResponse(ValueError("JSONではない")), ERROR_RESPONSE, "返事を読めませんでした"),
            (_FakeResponse({"results": {"error": [{"code": "3000", "message": "パラメータが不正です"}]}}),
             ERROR_RESPONSE, "エラー 3000：パラメータが不正です"),
            # 返事の形がちがうときも、HotpepperError にする（ほかの例外で締め切りの画面を止めない）
            (_FakeResponse([1, 2]), ERROR_RESPONSE, "返事を読めませんでした"),
            (_FakeResponse({"results": "文字"}), ERROR_RESPONSE, "返事の形がちがいます（results が辞書ではありません）"),
            (_FakeResponse({"results": {"error": "文字だけのエラー"}}), ERROR_RESPONSE, "エラー None：文字だけのエラー"),
        ]:
            # つながらなかったあとの「30秒はAPIを呼ばない」を、毎回なくしてから確かめる
            requests.get, _api_retry_at = _fake_get(result), 0.0
            _check_error(lambda: _call_api("gourmet"), message, detail)
        # 保存した検索結果もないときも、画面の文は同じ。保存した結果もないことはログに出す
        requests.get, _api_retry_at = _fake_get(requests.ConnectionError("確かめ用のキー")), 0.0
        _check_error(lambda: search("G008", {"station": "保存なし", "lat": 35.6896, "lng": 139.7006}),
                     ERROR_CONNECT, "保存なし・G008 は、24時間以内に保存した検索結果もありません")
        # 店の一覧がリストでない返事も、保存した結果がなければ、使う人に向けた文で止まる
        requests.get, _api_retry_at = _fake_get(_FakeResponse({"results": {"shop": {"id": "x"}}})), 0.0
        _check_error(lambda: search("G008", {"station": "保存なし", "lat": 35.6896, "lng": 139.7006}),
                     ERROR_RESPONSE, "返事の形がちがいます（shop がリストではありません）")
        # APIキーがないとき（.env を読まない、環境変数もない状態をまねる）
        _api_key, _load_env = real_api_key, (lambda path=ENV_PATH: None)
        saved_key = os.environ.pop("HOTPEPPER_API_KEY", None)
        try:
            _check_error(_api_key, ERROR_SETUP, ".env に HOTPEPPER_API_KEY を書いてください")
        finally:
            if saved_key is not None:
                os.environ["HOTPEPPER_API_KEY"] = saved_key
    finally:
        requests.get, _api_key, _load_env, _api_retry_at = real_get, real_api_key, real_load_env, 0.0
    print("お店を検索できなかったときの文（画面には使う人に向けた文、くわしい原因はログ、キーはどちらにも出ない）"
          "の確かめが通りました")

    # 24時間たった結果を検索し直したとき・できなかったときの文（#35。A が note に出す）。使う人に向けた文（英字なし）
    for note_text in (RESEARCHED_NOTE, RESEARCH_FAILED_NOTE):
        assert note_text.startswith("前の検索から24時間たったので、") and not re.search(r"[A-Za-z]", note_text), note_text
    print(f"検索し直したときの文：{RESEARCHED_NOTE}")
    print(f"検索し直せなかったときの文：{RESEARCH_FAILED_NOTE}")

    # ネットが遅い・止まっているとき：保存した結果があれば、APIを待つのは CACHED_TIMEOUT_SEC 秒まで。
    # 一度つながらなかったら、API_RETRY_SEC 秒のあいだはAPIを呼ばない。一時フォルダに保存して確かめる
    waits = []

    def _slow_get(*args, timeout=None, **kwargs):
        waits.append(timeout)
        raise requests.ConnectTimeout("確かめ用のキー")

    real_get, real_api_key, real_cache_dir = requests.get, _api_key, CACHE_DIR
    requests.get, _api_key, _api_retry_at = _slow_get, (lambda: "確かめ用のキー"), 0.0
    test_meeting = {"station": "確かめ駅", "lat": 35.0, "lng": 139.0}
    log = io.StringIO()
    try:
        with tempfile.TemporaryDirectory() as CACHE_DIR, contextlib.redirect_stderr(log):
            _save_cache("確かめ駅", "G001", [_shop("保1", "G001", 0)])
            # 保存した結果があるので、待つのは2秒まで。待ちきれなければ、保存した結果を使う
            assert _names(search("G001", test_meeting)) == ["保1"]
            assert waits == [CACHED_TIMEOUT_SEC], waits
            # つながらなかったので、30秒のあいだはAPIを呼ばずに止まる（G002 は保存した結果もない）
            try:
                search("G002", test_meeting)
            except HotpepperError as e:
                assert str(e) == ERROR_CONNECT
            else:
                raise AssertionError("つながらなかったあとなのにエラーにならなかった")
            assert waits == [CACHED_TIMEOUT_SEC], waits
            # 30秒たったら、またAPIを呼ぶ。保存した結果がなければ5秒まで待つ。
            # prefetch（use_cache=False）は、保存した結果があっても5秒まで待つ
            for genre, use_cache in [("G002", True), ("G001", False)]:
                _api_retry_at = 0.0
                try:
                    search(genre, test_meeting, use_cache=use_cache)
                except HotpepperError:
                    pass
            assert waits == [CACHED_TIMEOUT_SEC, TIMEOUT_SEC, TIMEOUT_SEC], waits
        assert "あと30秒はAPIを呼びません" in log.getvalue(), log.getvalue()
    finally:
        requests.get, _api_key, CACHE_DIR, _api_retry_at = real_get, real_api_key, real_cache_dir, 0.0
    print(f"ネットが遅いときの確かめ（保存した結果があれば{CACHED_TIMEOUT_SEC}秒まで待つ、"
          f"つながらなければ{API_RETRY_SEC}秒はAPIを呼ばない）が通りました")

    # 保存した結果のファイルの形がおかしいときは、保存した結果がないものとみなす（締め切りの画面を止めない）。
    # 保存は一時ファイルに書いてから置きかえるので、書きかけのファイルは残らない
    real_cache_dir = CACHE_DIR
    try:
        with tempfile.TemporaryDirectory() as CACHE_DIR:
            good = _shop("保1", "G001", 0)
            _save_cache("確かめ駅", "G001", [good])
            assert os.listdir(CACHE_DIR) == [os.path.basename(_cache_path("確かめ駅", "G001"))], os.listdir(CACHE_DIR)
            assert _names(_load_cache("確かめ駅", "G001")[0]) == ["保1"]
            now_text = datetime.now().isoformat(timespec="seconds")
            for why, data in [
                ("店がリストでない", {"fetched_at": now_text, "shops": {"保1": good}}),
                ("店に緯度がない", {"fetched_at": now_text, "shops": [{k: v for k, v in good.items() if k != "lat"}]}),
                ("緯度が文字", {"fetched_at": now_text, "shops": [{**good, "lat": "35.0"}]}),
                ("名前がない", {"fetched_at": now_text, "shops": [{**good, "name": None}]}),
                ("取った時刻にタイムゾーンが付いている", {"fetched_at": now_text + "+09:00", "shops": [good]}),
                ("中身がリスト", [good]),
            ]:
                with open(_cache_path("確かめ駅", "G002"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
                assert _load_cache("確かめ駅", "G002") is None, why
    finally:
        CACHE_DIR = real_cache_dir
    print("保存した結果の形がおかしいときの確かめ（店がリストでない・項目がない・型がちがう・時刻の形がちがう"
          "ファイルは使わない、保存のあとに一時ファイルが残らない）が通りました")

    # 写真のない店の「NO IMAGE」の画像は、空にする（結果画面は、写真の枠を出さない）
    raw_shop = {"id": "J1", "name": "写真なし", "lat": "35.0", "lng": "139.0",
                "genre": {"code": "G001", "name": "居酒屋"},
                "photo": {"pc": {"l": "https://imgfp.hotp.jp/SYS/cmn/images/common/diary/custom/m30_img_noimage.gif"}}}
    assert _to_shop(raw_shop)["photo"] == ""
    raw_shop["photo"]["pc"]["l"] = "https://imgfp.hotp.jp/IMGH/00/00/P000000000/P000000000_238.jpg"
    assert _to_shop(raw_shop)["photo"] == raw_shop["photo"]["pc"]["l"]
    raw_shop["photo"]["pc"]["l"] = None
    assert _to_shop(raw_shop)["photo"] == ""
    print("「NO IMAGE」の画像を出さない確かめ（写真のある店はそのまま、写真が空の店も空）が通りました")

    # ===== 実際のAPIで確かめる =====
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
        print(f"  {shop['name']}：メイン {shop['genre_name']}・サブ {shop['sub_genre_name'] or 'なし'}・"
              f"{shop['distance_m']}m・{shop['budget'] or '予算の区切りなし'}")
    near = sum(1 for shop in shops if shop["distance_m"] <= NEAR_M)
    print(f"  500m以内：{near}店、いちばん遠い店：{max(s['distance_m'] for s in shops)}m")
    assert shops, "店が1つも取れなかった"
    # APIのジャンルの指定は、メインかサブのジャンルに当たる
    assert all("G008" in (s["genre"], s["sub_genre"]) for s in shops)
    # 推薦理由に使うジャンルの名前が、APIの返事から取れている
    assert all(s["genre_name"] for s in shops), "ジャンルの名前が取れなかった"
    # APIの距離の計算と少しずれることがあるので、少し余裕をみる
    assert all(s["distance_m"] <= 1050 for s in shops)
    assert os.path.exists(_cache_path("新宿", "G008"))
    print(f"保存しました：{os.path.relpath(_cache_path('新宿', 'G008'), BASE_DIR)}")

    # 新宿駅・予算の上限3000円で推薦する（順位と票は、aggregate.py の例の結果）
    ranking = ["G007", "G008", "G017", "G001", "G004"]
    votes = {"G007": {"2": 3, "-2": 1}, "G008": {"2": 2, "1": 1, "0": 1}, "G017": {"1": 4},
             "G001": {"0": 4}, "G004": {"0": 4}}
    start = time.perf_counter()
    try:
        result = recommend(ranking, votes, meeting, 3000)
    except HotpepperError as e:
        print(e)
        sys.exit(1)
    seconds = time.perf_counter() - start
    print(f"新宿駅・予算の上限3000円の推薦：{len(result)}ジャンル（{seconds:.1f}秒）")
    for entry in result:
        print(f"  {entry['genre']}　{entry['reason']}")
        for s in entry["shops"]:
            print(f"    {s['name']}（駅から{s['distance_m']}m・{s['budget']}）：{s['reason']}")
    assert len(result) == GENRES_TO_SHOW
    # ジャンルの推薦理由は、票の文で始まる（繰り下げたときは、そのうしろに飛ばしたジャンルを書く）
    assert all(e["reason"].startswith(_genre_reason(votes[e["genre"]])) for e in result)
    # 店の推薦理由は「（○○も扱う△△。）駅から500m以内か1km以内で、ホットペッパーのおすすめ1〜10位」の形
    shop_reason_form = re.compile(r"(.+も扱う.+。)?駅から(500m|1km)以内で、ホットペッパーのおすすめ([1-9]|10)位")
    assert all(shop_reason_form.fullmatch(s["reason"]) for e in result for s in e["shops"]), result
    assert all(s["reason"].endswith(f"おすすめ{s['rank']}位") for e in result for s in e["shops"]), result
    assert all(len(e["shops"]) == SHOPS_PER_GENRE for e in result)
    urls = [s["url"] for e in result for s in e["shops"]]
    assert len(set(urls)) == len(urls), "同じ店が2回出ている"
    for e in result:
        distances = [s["distance_m"] for s in e["shops"]]
        assert distances == sorted(distances), "駅に近い順になっていない"
        names = [s["name"] for s in e["shops"]]
        assert not any(_same_chain(a, b) for i, a in enumerate(names) for b in names[i + 1:]), \
            f"同じジャンルに同じチェーンが2回出ている：{names}"
        for s in e["shops"]:
            upper = re.search(r"(\d+)円$", s["budget"])
            assert upper and int(upper.group(1)) <= 3000, s["budget"]
    # recommend のはじめに、24時間を過ぎた保存結果は消えている（もう一度消しても0ファイル）
    assert delete_old_cache() == 0
    print("推薦のあと、data/cache に24時間を過ぎた検索結果は残っていません")

    # APIを使えない状態をまねて、保存した検索結果が使われるかを確かめる
    def _api_stopped(path, params=None, timeout=None):
        raise HotpepperError("確かめのためにAPIを止めています")

    _call_api = _api_stopped
    cached = search("G008", meeting)
    assert [s["id"] for s in cached] == [s["id"] for s in shops]
    assert [s["distance_m"] for s in cached] == [s["distance_m"] for s in shops]
    print(f"APIを使えないときは、保存した検索結果（{len(cached)}店）を使いました")
    # 推薦も、保存した検索結果で同じものが出る（デモでネットが切れたとき）
    assert recommend(ranking, votes, meeting, 3000) == result
    print("APIを使えないときも、保存した検索結果で同じ推薦が出ました")

    # 保存した検索結果もない駅では、HotpepperError で止まる
    try:
        search("G008", {"station": "保存なし", "lat": 35.6896, "lng": 139.7006})
    except HotpepperError as e:
        print(f"保存した結果もないときは止まる：{e}")
    else:
        raise AssertionError("保存した結果がないのにエラーにならなかった")

    print("すべての確かめが通りました")
