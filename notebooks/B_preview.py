"""画面（templates/）をダミーの値で表示して確かめるためのアプリ。

担当：B 小出
使い方：python notebooks/B_preview.py → ブラウザで http://127.0.0.1:5001/ を開く
- templates/・static/・このファイルを保存すると、開いている画面が自動で読み込み直される
- http://127.0.0.1:5001/phone で、全画面をスマホの幅（375px）で並べて見られる
渡す値の名前と形は docs/システム設計.md「1.3 画面に渡す値」に合わせている。
app.py（A）とは別に動く。フォームを送信しても何も保存しない。
"""
import json
import os
import time

from flask import Flask, abort, render_template, request
from markupsafe import escape

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
app = Flask(
    __name__,
    template_folder=os.path.join(ROOT, "templates"),
    static_folder=os.path.join(ROOT, "static"),
)

# 各画面に渡すダミーの値
DUMMY = {
    "top": {},
    "form": {
        "group_name": "ゼミの打ち上げ",
        "stations": ["立川", "国立", "新宿", "渋谷", "新木場", "押上"],  # 今は東京都内の駅だけ
        "budgets": [2000, 3000, 4000, 5000],
        "error": "",
    },
    "form_error": {
        # コードを入れられても、文字として表示されるか（スクリプトが動かないか）を確かめる
        "group_name": "<script>alert('XSS')</script>",
        "stations": ["立川", "国立", "新宿"],
        "budgets": [2000, 3000, 4000, 5000],
        "error": "この名前はすでに使われています",
    },
    "chat": {
        "messages": [
            {"from": "bot", "text": "こんにちは！今日は何が食べたいですか？"},
            {"from": "user", "text": "焼肉かな、でも中華は無理"},
            {"from": "bot", "text": "「焼肉」が食べたい、「中華」は避けたい、と受け取りました。\nほかに避けたいものはありますか？"},
        ],
        "buttons": ["特にない", "辛いもの", "生もの"],
        "placeholder": "例：お寿司は苦手",
    },
    # チャット（注文メモ帳）：A への提案の値（reply・question・memo・accepted・retry）を渡したとき
    "chat_memo": {
        "messages": [],
        "reply": "なるほど。焼肉・ホルモンが気になって、中華は避けたい気分なんだね。",
        "question": "避けたいものはあるかな。なければ「特にない」を押してね。",
        "buttons": ["特にない", "居酒屋", "和食", "中華", "焼肉・ホルモン", "カフェ・スイーツ"],
        "placeholder": "例：焼肉かな、でも中華は無理",
        "back_url": "/preview/chat_memo",
        "memo": [{"label": "食べたいもの", "text": "焼肉かな、でも中華は無理"}],
        "accepted": True,
    },
    "chat_retry": {
        "messages": [],
        "reply": "ごめんね、うまく読み取れなかったよ。",
        "question": "今日は、どんなごはんにしようか。ボタンでも文章でも大丈夫だよ。",
        "buttons": ["なんでもいい", "居酒屋", "和食", "中華", "焼肉・ホルモン", "カフェ・スイーツ"],
        "placeholder": "例：焼肉かな、でも中華は無理",
        "back_url": "",
        "memo": [],
        "retry": True,
    },
    "confirm": {
        "genres": [
            {"code": "G008", "name": "焼肉・ホルモン", "rating": 2, "estimated": False},
            {"code": "G017", "name": "韓国料理", "rating": 1, "estimated": True},
            {"code": "G001", "name": "居酒屋", "rating": 0, "estimated": True},
            {"code": "G004", "name": "和食", "rating": -1, "estimated": True},
            {"code": "G007", "name": "中華", "rating": -2, "estimated": False},
        ],
    },
    # 評価が文字で届いたとき（"2" など）でも、正しいボタンが選ばれるか
    "confirm_str": {
        "genres": [
            {"code": "G008", "name": "焼肉・ホルモン", "rating": "2", "estimated": False},
            {"code": "G004", "name": "和食", "rating": "-1", "estimated": True},
        ],
    },
    # done は参加者用で、みんなの食卓（members）あり。done_organizer は members が渡されないときの確認用
    "done": {
        "is_organizer": False,
        "admin_url": "",
        "members": [
            {"name": "大森", "done": True},
            {"name": "小出", "done": True},
            {"name": "太田", "done": False},
        ],
    },
    "done_organizer": {"is_organizer": True, "admin_url": "/admin/dummy-token"},
    # 待機画面：A への提案の値（name）を渡したとき。全員の回答がそろったとき
    "done_named": {
        "is_organizer": False,
        "admin_url": "",
        "name": "小出",
        "members": [
            {"name": "大森", "done": True},
            {"name": "小出", "done": True},
            {"name": "太田", "done": True},
        ],
    },
    "admin": {
        "group_name": "ゼミの打ち上げ",
        "answer_url": "https://example.ngrok.app/g/a8Kx2pQz",
        "members": [
            {"name": "大森", "done": True},
            {"name": "小出", "done": True},
            {"name": "太田", "done": False},
        ],
        "can_close": True,
    },
    "admin_empty": {
        "group_name": "ゼミの打ち上げ",
        "answer_url": "https://example.ngrok.app/g/a8Kx2pQz",
        "members": [],
        "can_close": False,
    },
    # 幹事のページ：13人（6席までの卓が3つ）。名前は20字まで
    "admin_many": {
        "group_name": "ゼミの打ち上げ",
        "answer_url": "https://example.ngrok.app/g/a8Kx2pQz",
        "members": [{"name": n, "done": i % 3 != 2} for i, n in enumerate(
            ["大森", "小出", "太田", "佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本", "中村", "小林", "とても長い名前の参加者さんですよ"])],
        "can_close": True,
    },
    "result": {
        "station": "新宿",
        "times": [
            {"name": "大森", "minutes": 30},
            {"name": "小出", "minutes": 25},
            {"name": "太田", "minutes": 28},
            {"name": "森村", "minutes": 34},
        ],
        "genres": [
            {
                "name": "焼肉・ホルモン",
                "votes": {"2": 2, "1": 1, "0": 1},
                "shops": [
                    {"name": "焼肉ダミー亭 新宿店", "url": "https://example.com/1", "distance_m": 160,
                     "budget": "2001～3000円", "photo": "https://placehold.co/176x176?text=photo"},
                    {"name": "ホルモンダミー", "url": "https://example.com/2", "distance_m": 320,
                     "budget": "3001～4000円", "photo": "https://placehold.co/176x176?text=photo"},
                    {"name": "炭火ダミー", "url": "https://example.com/3", "distance_m": 450,
                     "budget": "2001～3000円", "photo": ""},
                ],
            },
            {
                "name": "居酒屋",
                "votes": {"1": 2, "0": 2},
                "shops": [
                    {"name": "ダミー酒場", "url": "https://example.com/4", "distance_m": 200,
                     "budget": "2001～3000円", "photo": "https://placehold.co/176x176?text=photo"},
                ],
            },
        ],
        "note": [
            "ホットペッパーのおすすめ上位10店のうち、駅から近い3店を表示しています。",
            "アレルギーや苦手な食材は、お店に確認してください。",
        ],
    },
}

# ダミーの名前 → 使うテンプレート
# 結果画面：型のずれ・写真の読み込み失敗・店0件のとき
DUMMY["result_edge"] = {
    "station": "新宿",
    "times": [{"name": "とても長い名前のメンバーとても長い名前のメンバー", "minutes": 30}],
    "genres": [
        {
            "name": "焼肉・ホルモン",
            "votes": {2: 3, 0: 1},  # キーが数
            "shops": [
                {"name": "写真が読み込めない店", "url": "https://example.com/1", "distance_m": 160.347,
                 "budget": "2001～3000円", "photo": "https://invalid.invalid/no.jpg"},
            ],
        },
        {"name": "居酒屋", "votes": {"1": 2}, "shops": []},  # 店が0件
    ],
    "note": "アレルギーや苦手な食材は、お店に確認してください。",
}
DUMMY["form_str"] = dict(DUMMY["form"], budgets=["2000", "3000"])  # 予算が文字で届いたとき
# 同じ名前で注文票を出したとき：注文票の上にエラー、「続きから答える」の欄へ移る（app.py と同じ文）
DUMMY["form_dup"] = dict(DUMMY["form"], error="「大森」さんはすでに回答を始めています。"
                         "続きから答えるときは、下の「続きから答える」に名前だけ入れてください")

# 確認画面：本番と同じく17ジャンルすべてを渡す。上の5つ以外は「普通」（推定）にする
with open(os.path.join(ROOT, "data", "genres.json"), encoding="utf-8") as f:
    ALL_GENRES = [(g["code"], g["name"]) for g in json.load(f)]
_given = {g["code"] for g in DUMMY["confirm"]["genres"]}
DUMMY["confirm"]["genres"] += [
    {"code": code, "name": name, "rating": 0, "estimated": True}
    for code, name in ALL_GENRES if code not in _given
]
# 好みが1つも読み取れなかったとき（全部「普通」）
DUMMY["confirm_none"] = {
    "genres": [{"code": code, "name": name, "rating": 0, "estimated": True} for code, name in ALL_GENRES],
}
DUMMY["confirm_plate"] = DUMMY["confirm"]  # 予備案は、本番の確認画面と同じ値で見比べる
DUMMY["result_empty"] = {"station": "新宿", "times": [], "genres": [], "note": ""}

TEMPLATES = {
    "top": "top.html",
    "form": "form.html",
    "form_error": "form.html",
    "chat": "chat.html",
    "chat_memo": "chat.html",
    "chat_retry": "chat.html",
    "confirm": "confirm.html",
    "confirm_str": "confirm.html",
    "confirm_none": "confirm.html",
    "confirm_plate": "confirm_plate.html",  # 確認画面の予備案（案1：お皿を手前・奥に動かす）
    "done": "done.html",
    "done_organizer": "done.html",
    "done_named": "done.html",
    "admin": "admin.html",
    "admin_empty": "admin.html",
    "admin_many": "admin.html",
    "result": "result.html",
    "result_edge": "result.html",
    "result_empty": "result.html",
    "form_str": "form.html",
    "form_dup": "form.html",
}


def show_posted():
    """送信された値を表示する。値は escape して、入力されたコードが動かないようにする"""
    items = "".join(f"<li>{escape(k)} = {escape(v)}</li>" for k, v in request.form.items(multi=True))
    return f"<h1>送信された値</h1><ul>{items}</ul><a href='/'>戻る</a>"


# ---- 保存したら自動で読み込み直す仕組み（追加のライブラリは使わない） ----
WATCH_DIRS = [os.path.join(ROOT, "templates"), os.path.join(ROOT, "static")]


def latest_change():
    """見張っているファイルのうち、一番新しい更新時刻"""
    times = [os.path.getmtime(os.path.abspath(__file__))]
    for d in WATCH_DIRS:
        for folder, _, files in os.walk(d):
            times += [os.path.getmtime(os.path.join(folder, f)) for f in files]
    return max(times)


@app.route("/__changed")
def changed():
    return str(latest_change())


# 1秒ごとに更新時刻を聞き、変わっていたら読み込み直す。
# スマホ幅の一覧（/phone）の中に入っている画面は、外側のページがまとめて読み込み直す
RELOAD_SCRIPT = """<script>
(() => {
  if (window !== window.top) return;
  let last = null;
  setInterval(async () => {
    try {
      const t = await (await fetch("/__changed")).text();
      if (last !== null && t !== last) location.reload();
      last = t;
    } catch (e) { /* 再起動中は無視する */ }
  }, 1000);
})();
</script>"""


def preview_nav(current):
    """画面の右下に出す、ほかの画面へ移るための選択欄。
    ページ移動の演出（style.css の View Transitions）は、アドレス欄に打って移ったときには動かないため、
    ここから移って演出を確かめる"""
    options = "".join(
        f'<option value="/preview/{n}"{" selected" if n == current else ""}>{n}</option>' for n in TEMPLATES
    )
    return (
        '<select aria-label="プレビューの画面を移る" onchange="location.href=this.value" '
        'style="position:fixed;right:8px;bottom:8px;z-index:9999;font-size:12px;opacity:.8">'
        f"{options}</select>"
    )


@app.after_request
def inject_reload(res):
    if res.mimetype == "text/html" and request.method == "GET" and request.path != "/__changed":
        html = res.get_data(as_text=True)
        extra = RELOAD_SCRIPT
        if request.path.startswith("/preview/"):
            extra = preview_nav(request.path.split("/")[2]) + extra
        res.set_data(html.replace("</body>", extra + "</body>") if "</body>" in html else html + extra)
    return res


@app.route("/")
def index():
    links = "".join(
        f'<li><a href="/preview/{name}">{name}</a>（{tpl}）・<a href="/phone/{name}">スマホ幅</a></li>'
        for name, tpl in TEMPLATES.items()
    )
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>画面のプレビュー</title></head><body>"
        "<h1>画面のプレビュー</h1>"
        "<p><a href='/phone'>全画面をスマホの幅で並べて見る</a></p>"
        f"<ul>{links}</ul></body></html>"
    )


@app.route("/phone")
@app.route("/phone/<name>")
def phone(name=None):
    """スマホの幅（375×740）の枠に画面を入れて並べる"""
    if name is not None and name not in TEMPLATES:
        abort(404)
    names = [name] if name else list(TEMPLATES)
    frames = "".join(
        f'<figure><figcaption>{n}</figcaption><iframe src="/preview/{n}" width="375" height="740"></iframe></figure>'
        for n in names
    )
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><title>スマホ幅のプレビュー</title><style>"
        "body{font-family:sans-serif;background:#dee2e6;margin:16px}"
        ".grid{display:flex;flex-wrap:wrap;gap:24px}figure{margin:0}"
        "figcaption{font-weight:bold;margin-bottom:4px}"
        "iframe{border:8px solid #343a40;border-radius:24px;background:#fff}"
        "</style></head><body><p><a href='/'>一覧へ戻る</a></p>"
        f"<div class='grid'>{frames}</div></body></html>"
    )


@app.route("/preview/<name>", methods=["GET", "POST"])
def preview(name):
    if name not in TEMPLATES:
        abort(404)
    if request.method == "POST":
        # 送信された値をそのまま表示する（フォームの name が正しいかの確認用）
        return show_posted()
    return render_template(TEMPLATES[name], **DUMMY[name])


# app.py（A）のURLに向けて送るフォームの受け皿（プレビューでは中身を表示するだけ）
@app.route("/groups", methods=["POST"])
@app.route("/preview/<name>/close", methods=["POST"])
def dummy_post(name=None):
    if name is not None:
        # 締め切り：本番では結果が出るまで最大5秒ほどかかる。「献立を考えています」を確かめられるように少し待つ
        time.sleep(3)
    return show_posted()


if __name__ == "__main__":
    # 全画面がエラーなく表示できるかを一度に確かめる（debug の再起動のたびに2回出ないよう、最初の1回だけ）
    if not os.environ.get("WERKZEUG_RUN_MAIN"):
        with app.test_client() as client:
            for name in TEMPLATES:
                res = client.get(f"/preview/{name}")
                print(f"{name:16} {res.status_code}")
        print("一覧：http://127.0.0.1:5001/　スマホ幅で全画面：http://127.0.0.1:5001/phone")
    # debug=True：テンプレートを保存すると、次に開いたときに新しい中身で表示される
    app.run(port=5001, debug=True)
