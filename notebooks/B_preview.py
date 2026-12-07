"""画面（templates/）をダミーの値で表示して確かめるためのアプリ。

担当：B 小出
使い方：python notebooks/B_preview.py → ブラウザで http://127.0.0.1:5001/ を開く
渡す値の名前と形は docs/システム設計.md「1.3 画面に渡す値」に合わせている。
app.py（A）とは別に動く。フォームを送信しても何も保存しない。
"""
import os

from flask import Flask, render_template, request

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
        "stations": ["立川", "国立", "新宿", "大宮", "新木場", "押上"],
        "budgets": [2000, 3000, 4000, 5000],
        "error": "",
    },
    "form_error": {
        "group_name": "ゼミの打ち上げ",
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
    "confirm": {
        "genres": [
            {"code": "G008", "name": "焼肉・ホルモン", "rating": 2, "estimated": False},
            {"code": "G017", "name": "韓国料理", "rating": 1, "estimated": True},
            {"code": "G001", "name": "居酒屋", "rating": 0, "estimated": True},
            {"code": "G004", "name": "和食", "rating": -1, "estimated": True},
            {"code": "G007", "name": "中華", "rating": -2, "estimated": False},
        ],
    },
    "done": {"is_organizer": False, "admin_url": ""},
    "done_organizer": {"is_organizer": True, "admin_url": "/admin/dummy-token"},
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
TEMPLATES = {
    "top": "top.html",
    "form": "form.html",
    "form_error": "form.html",
    "chat": "chat.html",
    "confirm": "confirm.html",
    "done": "done.html",
    "done_organizer": "done.html",
    "admin": "admin.html",
    "admin_empty": "admin.html",
    "result": "result.html",
}


@app.route("/")
def index():
    links = "".join(f'<li><a href="/preview/{name}">{name}</a>（{tpl}）</li>' for name, tpl in TEMPLATES.items())
    return f"<h1>画面のプレビュー</h1><ul>{links}</ul>"


@app.route("/preview/<name>", methods=["GET", "POST"])
def preview(name):
    if request.method == "POST":
        # 送信された値をそのまま表示する（フォームの name が正しいかの確認用）
        return f"<h1>送信された値</h1><pre>{dict(request.form)}</pre><a href='/'>戻る</a>"
    return render_template(TEMPLATES[name], **DUMMY[name])


# app.py（A）のURLに向けて送るフォームの受け皿（プレビューでは中身を表示するだけ）
@app.route("/groups", methods=["POST"])
@app.route("/preview/<name>/close", methods=["POST"])
def dummy_post(name=None):
    return f"<h1>送信された値</h1><pre>{dict(request.form)}</pre><a href='/'>戻る</a>"


if __name__ == "__main__":
    # 全画面がエラーなく表示できるかを一度に確かめる
    with app.test_client() as client:
        for name in TEMPLATES:
            res = client.get(f"/preview/{name}")
            print(f"{name:16} {res.status_code}")
    app.run(port=5001, debug=True)
