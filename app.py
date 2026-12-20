"""Flaskの起動、URLごとの処理、部品の結合。

担当：A 大森
詳細設計：docs/詳細設計/A_結合とデータベース.md
URLの一覧：docs/システム設計.md「1.3 画面とURL」

動かし方：python app.py（PostgreSQL を起動し、sql/schema.sql を実行しておく）

まだできていない部品（dialogue.next_turn、nlu.estimate、place.choose_meeting_station）は、
呼んで NotImplementedError が出たら、このファイルの「仮の部品」を代わりに使う。
担当者が部品を作れば、app.py を直さなくても本物に切り替わる。
"""

import base64
import csv
import json
import os
import re

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from pyngrok import ngrok

# QRコードを作るライブラリ（#79）。入っていなくてもアプリは動くように、なければ QR を出さない
try:
    import segno
except ImportError:
    segno = None

import aggregate
import db
import dialogue
import nlu
import place
import shop_search

app = Flask(__name__)

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 5001  # Mac では 5000 を AirPlay が使っているため

# ngrok で公開したURL（起動時に入れる）。回答用リンクを https の完全なURLにするため
PUBLIC_URL = ""

# ジャンルの一覧（ジャンルコード → 名前）。確認画面と結果画面で使う
with open(os.path.join(ROOT, "data", "genres.json"), encoding="utf-8") as f:
    GENRES = [(g["code"], g["name"]) for g in json.load(f)]
GENRE_NAMES = dict(GENRES)

# 駅の一覧（回答フォームの候補と、入力のチェックに使う）。D の駅グラフの全駅（data/stations.csv）
# ファイルがなければ、仮の駅で動かす
STATIONS_CSV = os.path.join(ROOT, "data", "stations.csv")
if os.path.exists(STATIONS_CSV):
    with open(STATIONS_CSV, encoding="utf-8", newline="") as f:
        STATIONS = [row["駅名"] for row in csv.DictReader(f)]
else:
    STATIONS = ["新宿", "渋谷", "池袋", "大手町", "押上", "三田"]

# 駅名の読みがな（回答フォームで、ひらがなで打っても候補が出るように。12/13、A が作った）。
# D の stations.csv は変えず、別のファイルにした。ない駅は読みなしで、漢字で打てば候補に出る
STATION_KANA = {}
READINGS_CSV = os.path.join(ROOT, "data", "station_readings.csv")
if os.path.exists(READINGS_CSV):
    with open(READINGS_CSV, encoding="utf-8", newline="") as f:
        STATION_KANA = {row["駅名"]: row["読み"] for row in csv.DictReader(f)}
app.jinja_env.globals["station_kana"] = STATION_KANA

# 予算の選択肢（1人あたりの夕食の上限）。ホットペッパーの予算の区切りの境目（Issue #14）
BUDGETS = [2000, 3000, 4000, 5000]

GROUP_NAME_MAX = 30
MEMBER_NAME_MAX = 20


# ---------- 仮の部品（担当者の部品ができるまで使う） ----------

def dummy_next_turn(state, user_input):
    """【仮】C の dialogue.next_turn の代わり。入力をそのまま言葉として受け取り、次へ進む。"""
    state = dict(state)
    code = next((c for c, n in GENRES if n == user_input), None)
    if state["step"] == "like":
        if user_input != "なんでもいい":
            state["like_words"] = state["like_words"] + [user_input]
            if code:
                state["ratings"] = dict(state["ratings"], **{code: 2})
        state["step"] = "dislike"
        reply = f"「{user_input}」と受け取りました。避けたいものはありますか？"
        buttons = ["特にない", "和食", "中華", "カフェ・スイーツ"]
    else:
        if user_input != "特にない":
            state["dislike_words"] = state["dislike_words"] + [user_input]
            if code:
                state["ratings"] = dict(state["ratings"], **{code: -2})
        state["step"] = "confirm"
        reply = "ありがとうございます。確認画面に進みます。"
        buttons = []
    return reply, buttons, state


def dummy_current_question(state):
    """【仮】C の dialogue.current_question の代わり。チャットを開いたときの質問。"""
    if state["step"] == "like":
        return "今日は何が食べたい気分ですか？ボタンでも文章でもどうぞ", \
               ["焼肉・ホルモン", "イタリアン・フレンチ", "中華", "ラーメン", "なんでもいい"]
    return "避けたいものはありますか？", ["特にない", "和食", "中華", "カフェ・スイーツ"]


def dummy_estimate(like_words, dislike_words, ratings):
    """【仮】C の nlu.estimate の代わり。答えなかったジャンルはすべて「普通」にする。"""
    return {code: ratings.get(code, 0) for code, _ in GENRES}


def dummy_estimate_basis(like_words, dislike_words, ratings):
    """【仮】C の nlu.estimate_basis の代わり。根拠は出さない。"""
    return {}


def dummy_meeting_station(stations):
    """【仮】D の place.choose_meeting_station の代わり。いつも新宿にする。
    times は、最寄り駅 → 移動時間（分）。名前ごとへの変換は close で行う。"""
    return {"station": "新宿", "lat": 35.6896, "lng": 139.7006,
            "times": {name: 30 for name in stations}}


def call_part(func, dummy, *args):
    """担当者の部品を呼ぶ。まだできていなければ（NotImplementedError）仮の部品を使う。"""
    try:
        return func(*args)
    except NotImplementedError:
        return dummy(*args)


# ---------- 共通 ----------

def find_member(group_id, member_id):
    """グループとメンバーを読む。どちらかがない、または組み合わせが違えば 404。"""
    group = db.get_group(group_id)
    member = db.get_member(member_id)
    if group is None or member is None or member["group_id"] != group_id:
        abort(404)
    return group, member


def member_state(member):
    """C の部品に渡す「今の状態」。"""
    return {key: member[key] for key in ["step", "like_words", "dislike_words", "ratings"]}


def next_page(member, group_id, redo=False):
    """メンバーの進み具合から、続きの画面のURLを返す。
    redo が True なら、回答済みの人も確認画面に戻す（締め切り前なら答えを直せる）。"""
    if member["step"] in ["like", "dislike"]:
        page = "chat"
    elif member["step"] == "confirm" or redo:
        page = "confirm"
    else:
        page = "done"
    return url_for(page, group_id=group_id, member_id=member["id"])


def go_on(member, group_id, redo=False):
    """続きの画面へ移る。"""
    return redirect(next_page(member, group_id, redo))


def full_url(path):
    """回答用リンクを、ngrok の https の完全なURLにする。"""
    base = PUBLIC_URL or request.url_root.rstrip("/")
    return base + path


def qr_svg(url):
    """リンクのQRコードを、画面にそのまま埋め込める <svg>…</svg> の文字列にする（#79）。
    大きさは画面（CSS）で決められるように、幅と高さは書かない（viewBox だけ）。
    まわりの白い余白（4マス）は QR の決まりなので付けておく。segno がないときは空の文字列。"""
    if segno is None:
        return ""
    return segno.make(url, error="m").svg_inline(
        border=4, dark="#000", light="#fff", omitsize=True, title="回答用リンクのQRコード")


# ---------- ngrok 無料版への対策 ----------

STATIC_DIR = os.path.join(ROOT, "static")


def read_static(filename):
    with open(os.path.join(STATIC_DIR, filename), encoding="utf-8") as f:
        return f.read()


IMAGE_TYPES = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


def image_data_url(path):
    """static/ の画像を、data: のURL（画像の中身をそのまま書いたURL）にする。"""
    with open(os.path.join(STATIC_DIR, path), "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    return f"data:{IMAGE_TYPES[path.rsplit('.', 1)[1].lower()]};base64,{data}"


def image_size(path):
    """画像の縦横（PNG は先頭のヘッダから読む。それ以外は正方形とみなす）。縦横比を保つために使う。"""
    if path.lower().endswith(".png"):
        with open(os.path.join(STATIC_DIR, path), "rb") as f:
            head = f.read(24)
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    return 1, 1


@app.after_request
def inline_static(res):
    """CSS・JavaScript・画像を、HTMLの中に埋め込んで返す。

    ngrok 無料版では、スマホから開くと HTML は届くのに、/static/ の CSS などの取得が
    ngrok の確認ページに止められて、見た目が崩れることがあった（12/10、ログで /static/ の行が出ない）。
    HTML に埋め込めば、ページ1回の取得で全部届く。templates/・static/ のファイルは変えない。
    """
    if res.mimetype != "text/html" or res.direct_passthrough:
        return res
    html = res.get_data(as_text=True)

    # <link rel="stylesheet" href="/static/style.css"> → <style>…</style>
    html = re.sub(r'<link rel="stylesheet" href="/static/([\w.-]+\.css)">',
                  lambda m: "<style>\n" + read_static(m.group(1)) + "\n</style>", html)

    # <script src="/static/form.js" defer></script> は消して、同じ順番で </body> の直前に埋め込む
    # （defer と同じく、ページの中身を読み終えてから動く）
    scripts = re.findall(r'<script src="/static/([\w.-]+\.js)" defer></script>', html)
    html = re.sub(r'\s*<script src="/static/[\w.-]+\.js" defer></script>', "", html)
    inline = "".join("<script>\n" + read_static(name) + "\n</script>\n" for name in scripts)
    html = html.replace("</body>", inline + "</body>", 1)

    # defer の付かない <script src="/static/vt.js"></script> は、その場所に埋め込む（すぐ動く順番を変えない）
    html = re.sub(r'<script src="/static/([\w.-]+\.js)"></script>',
                  lambda m: "<script>\n" + read_static(m.group(1)) + "\n</script>", html)

    # タブのアイコン（ポムの顔）も、data: のURLにする（スマホで /static/ が止められても出るように）
    html = re.sub(r'(<link rel="(?:icon|apple-touch-icon)" href=")/static/([\w./-]+\.png)"',
                  lambda m: m.group(1) + image_data_url(m.group(2)) + '"', html)

    # 画像は、同じ画像が何度も出る（確認画面の表情は約90個、CSS の紙の背景も何か所も）ので、
    # 1つの画像につき1回だけ CSS の変数に埋め込み、そこを指すようにする
    images = []

    def image_var(path):
        if path not in images:
            images.append(path)
        return f"var(--img-{images.index(path)})"

    # CSS の中の url(/static/…) → 変数（埋め込んだ CSS と、style 属性の両方）
    html = re.sub(r'url\(\s*["\']?/static/([\w./-]+\.(?:png|svg|jpg|jpeg))["\']?\s*\)',
                  lambda m: image_var(m.group(1)), html)

    # <img src="/static/…"> → 同じ縦横比の透明な画像にして、変数を背景として見せる
    def image_tag(m):
        path = m.group(2)
        variable = image_var(path)
        width, height = image_size(path)
        placeholder = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
                       f"viewBox='0 0 {width} {height}'%3E%3C/svg%3E")
        return (f'<img{m.group(1)} src="{placeholder}" '
                f'style="background: {variable} center / contain no-repeat"')
    html = re.sub(r'<img\b([^>]*?)\ssrc="/static/([\w./-]+\.(?:png|svg|jpg|jpeg))"', image_tag, html)
    if images:
        css = "".join(f'--img-{i}: url("{image_data_url(path)}");' for i, path in enumerate(images))
        html = html.replace("</head>", f"<style>:root {{ {css} }}</style>\n</head>", 1)

    res.set_data(html)
    return res


# ---------- 幹事トップ・グループ作成 ----------

@app.route("/")
def top():
    return render_template("top.html")


@app.route("/groups", methods=["POST"])
def create_group():
    group_name = request.form.get("group_name", "").strip()
    if not group_name or len(group_name) > GROUP_NAME_MAX:
        return redirect(url_for("top"))

    group_id, admin_token = db.create_group(group_name)
    # 幹事の回答フォームへ。admin を付けて、幹事だと分かるようにする
    return redirect(url_for("answer_form", group_id=group_id, admin=admin_token))


# ---------- 回答フォーム ----------

@app.route("/g/<group_id>", methods=["GET", "POST"])
def answer_form(group_id):
    group = db.get_group(group_id)
    if group is None:
        abort(404)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))

    if request.method == "GET":
        # 開くたびに新しいフォームを出す（1台のPCの複数タブでも、別の人として回答できるように。要件定義4.4）
        # 続きから答えるときは、「続きから答える」欄に名前を入れる
        return render_template("form.html", group_name=group["name"],
                               stations=STATIONS, budgets=BUDGETS, error="")

    # 画面側のチェックは外せるので、ここでも確かめる
    name = request.form.get("name", "").strip()
    station = request.form.get("station", "").strip()
    budget = request.form.get("budget", "")

    error = ""
    if not name or len(name) > MEMBER_NAME_MAX:
        error = f"名前は1〜{MEMBER_NAME_MAX}文字で入力してください"
    elif station not in STATIONS:
        error = "東京メトロ・都営地下鉄の駅から選んでください"
    elif not budget.isdigit() or int(budget) not in BUDGETS:
        error = "予算を選んでください"

    if error:
        return render_template("form.html", group_name=group["name"],
                               stations=STATIONS, budgets=BUDGETS, error=error)

    is_organizer = request.args.get("admin") == group["admin_token"]
    member_id = db.add_member(group_id, name, station, int(budget), is_organizer)
    if member_id is None:
        # 同じ名前の人がいる（要件定義4.3）。続きからは「続きから答える」欄で名前だけ入れて戻る
        return render_template(
            "form.html", group_name=group["name"], stations=STATIONS, budgets=BUDGETS,
            error=f"「{name}」さんはすでに回答を始めています。"
                  "続きから答えるときは、下の「続きから答える」に名前だけ入れてください")
    return go_on(db.get_member(member_id), group_id)


@app.route("/g/<group_id>/resume", methods=["POST"])
def resume(group_id):
    """名前だけで、回答の続きに戻る（別のスマホやブラウザから開いたとき）。"""
    group = db.get_group(group_id)
    if group is None:
        abort(404)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))

    name = request.form.get("name", "").strip()
    member = db.get_member_by_name(group_id, name) if name else None
    if member is None:
        return render_template("form.html", group_name=group["name"], stations=STATIONS,
                               budgets=BUDGETS, error="その名前の回答はまだありません")
    # 回答済みの人は確認画面に戻し、締め切り前なら答えを直せるようにする
    return go_on(member, group_id, redo=True)


# ---------- チャット ----------

@app.route("/g/<group_id>/m/<int:member_id>/chat", methods=["GET", "POST"])
def chat(group_id, member_id):
    group, member = find_member(group_id, member_id)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))
    if member["step"] == "confirm":
        return redirect(url_for("confirm", group_id=group_id, member_id=member_id))
    if member["step"] == "done":
        return redirect(url_for("done", group_id=group_id, member_id=member_id))

    # 今の質問（追加の質問の途中で開き直しても、その質問が出る）
    before = member_state(member)
    question, buttons = call_part(dialogue.current_question, dummy_current_question, before)
    messages = [{"from": "bot", "text": question}]
    retry = False      # 読み取れなかったか（Issue #56）
    accepted = False   # 今の答えを受け取れたか

    if request.method == "POST":
        # ボタンと文章を一緒に送ったときは「ボタン\n文章」の形で渡す（詳細設計C）
        button = joined_buttons(request.form.getlist("button"))
        text = request.form.get("text", "").strip()
        user_input = "\n".join(x for x in [button, text] if x)
        if not user_input:
            return redirect(url_for("chat", group_id=group_id, member_id=member_id))

        reply, buttons, state = call_part(dialogue.next_turn, dummy_next_turn, before, user_input)
        # 状態が変わらず、いつものボタンのまま同じ質問が出たら、読み取れなかった
        # （聞き返しのときも状態は変わらないが、候補のボタンが出るので見分けられる）
        asking = answer_mode(state, buttons) == "ask_back"
        retry = state == before and not asking
        accepted = state != before
        if accepted:
            # 答える前の状態を積んでおく（「ひとつ戻る」で取り出す）。読み取れなかったときは積まない
            history = member["history"] + [before]
            db.save_member_state(member_id, state["step"], state["like_words"],
                                 state["dislike_words"], state["ratings"], False, history)
            member["history"] = history
            member.update(state)
        if state["step"] == "confirm":
            return redirect(url_for("confirm", group_id=group_id, member_id=member_id))
        messages += [{"from": "user", "text": t} for t in [button, text] if t]
        messages.append({"from": "bot", "text": reply})

    return render_template("chat.html", messages=messages, buttons=buttons,
                           answer_mode=answer_mode(member_state(member), buttons),
                           retry=retry, accepted=accepted,
                           back_url=back_url(group_id, member))


def answer_mode(state, buttons):
    """チャット画面の答え方（Issue #56）。
    "food"（食べたいもの）／"pick_one"（気分・主食・雰囲気）／"dislike"（避けたいもの）は C の question_kind で決め、
    出ているボタンがその質問のいつものボタンと違えば "ask_back"（聞き返しの候補）にする。"""
    usual_buttons = call_part(dialogue.current_question, dummy_current_question, state)[1]
    if buttons != usual_buttons:
        return "ask_back"
    try:
        return dialogue.question_kind(state)
    except (AttributeError, NotImplementedError):
        return ""


def joined_buttons(buttons):
    """押されたボタンをまとめる。複数選ばれたら（食べたいもの・避けたいもの）「、」でつなぎ、文章として C の部品に渡す。
    「なんでもいい」「特にない」がほかのジャンルと一緒に選ばれたら、そちらは使わない。"""
    buttons = [b.strip() for b in buttons if b.strip()]
    if len(buttons) > 1:
        buttons = [b for b in buttons if b not in [dialogue.ANYTHING_BUTTON, dialogue.NONE_BUTTON]]
    return "、".join(buttons)


def back_url(group_id, member):
    """「ひとつ戻る」の送り先。戻れる答えがなければ空（ボタンを出さない）。"""
    if not member["history"]:
        return ""
    return url_for("back", group_id=group_id, member_id=member["id"])


@app.route("/g/<group_id>/m/<int:member_id>/back", methods=["POST"])
def back(group_id, member_id):
    """直前の答えを取り消して、1つ前の質問に戻る（チャットの「ひとつ戻る」、確認画面の「チャットに戻る」）。"""
    group, member = find_member(group_id, member_id)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))
    if member["history"]:
        last = member["history"][-1]
        db.save_member_state(member_id, last["step"], last["like_words"],
                             last["dislike_words"], last["ratings"], False, member["history"][:-1])
    return redirect(url_for("chat", group_id=group_id, member_id=member_id))


# ---------- 確認画面 ----------

@app.route("/g/<group_id>/m/<int:member_id>/confirm", methods=["GET", "POST"])
def confirm(group_id, member_id):
    group, member = find_member(group_id, member_id)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))

    if request.method == "GET":
        estimated = call_part(nlu.estimate, dummy_estimate,
                              member["like_words"], member["dislike_words"], member["ratings"])
        basis = call_part(nlu.estimate_basis, dummy_estimate_basis,
                          member["like_words"], member["dislike_words"], member["ratings"])
        genres = [{"code": code, "name": name,
                   "rating": estimated.get(code, 0),
                   "estimated": code not in member["ratings"],  # チャットで明言していなければ推定
                   "basis": basis.get(code, "")}                # 推定の根拠の文（Issue #29 案B。なければ空）
                  for code, name in GENRES]
        return render_template("confirm.html", genres=genres, back_url=back_url(group_id, member))

    # 送られた評価（rating_G008 の形）を読む。おかしな値は「普通」にする
    ratings = {}
    for code, _ in GENRES:
        value = request.form.get(f"rating_{code}", "0")
        ratings[code] = int(value) if value in ["2", "1", "0", "-1", "-2"] else 0

    db.save_member_state(member_id, "done", member["like_words"],
                         member["dislike_words"], ratings, True)
    return redirect(url_for("done", group_id=group_id, member_id=member_id))


# ---------- 完了画面 ----------

@app.route("/g/<group_id>/m/<int:member_id>/done")
def done(group_id, member_id):
    group, member = find_member(group_id, member_id)
    if group["closed"]:
        return redirect(url_for("result", group_id=group_id))
    # 幹事は、回答し終えたら幹事のページへ（同じ食卓を見るので、ページを分けない）
    if member["is_organizer"]:
        return redirect(url_for("admin", admin_token=group["admin_token"]))
    admin_url = ""
    # みんなの回答状況（幹事画面と同じ形）。B の「みんなの食卓」に使う
    members = [{"name": m["name"], "done": m["done"]} for m in db.list_members(group_id)]
    answer_url = full_url(url_for("answer_form", group_id=group_id))
    return render_template("done.html", is_organizer=member["is_organizer"],
                           admin_url=admin_url, members=members,
                           group_name=group["name"], name=member["name"],
                           answer_url=answer_url,
                           answer_qr_svg=qr_svg(answer_url),  # 参加者も、その場の人を誘えるように（#79）
                           my_edit_url=url_for("confirm", group_id=group_id, member_id=member_id),
                           status_url=url_for("status", group_id=group_id),
                           result_url=url_for("result", group_id=group_id))


@app.route("/g/<group_id>/status")
def status(group_id):
    """グループの今の状況を返す（static/live.js が5秒ごとに見に来る）。
    人数が変わったら画面を読み込み直し、締め切られたら結果画面へ移るのに使う。"""
    group = db.get_group(group_id)
    if group is None:
        abort(404)
    members = db.list_members(group_id)
    return jsonify(closed=group["closed"],
                   answered=sum(1 for m in members if m["done"]),
                   total=len(members))


# ---------- 幹事画面・締め切り ----------

@app.route("/admin/<admin_token>")
def admin(admin_token):
    group = db.get_group_by_admin_token(admin_token)
    if group is None:
        abort(404)
    if group["closed"]:
        return redirect(url_for("result", group_id=group["id"]))

    members = db.list_members(group["id"])
    # 幹事が回答し終えていれば、自分の回答を直せるように（確認画面へ）
    me = next((m for m in members if m["is_organizer"] and m["done"]), None)
    my_edit_url = url_for("confirm", group_id=group["id"], member_id=me["id"]) if me else ""
    answer_url = full_url(url_for("answer_form", group_id=group["id"]))
    return render_template(
        "admin.html", my_edit_url=my_edit_url,
        group_name=group["name"],
        answer_url=answer_url,
        answer_qr_svg=qr_svg(answer_url),
        members=[{"name": m["name"], "done": m["done"]} for m in members],
        can_close=any(m["done"] for m in members),
        status_url=url_for("status", group_id=group["id"]),
        result_url=url_for("result", group_id=group["id"]),
    )


@app.route("/admin/<admin_token>/close", methods=["POST"])
def close(admin_token):
    group = db.get_group_by_admin_token(admin_token)
    if group is None:
        abort(404)
    if group["closed"]:
        return redirect(url_for("result", group_id=group["id"]))

    answered = [m for m in db.list_members(group["id"]) if m["done"]]
    if not answered:
        return redirect(url_for("admin", admin_token=admin_token))

    # 集合駅（D）→ ジャンルの順位（E）→ 店（E）の順に計算する
    meeting = call_part(place.choose_meeting_station, dummy_meeting_station,
                        [m["station"] for m in answered])
    # D は駅ごとの移動時間を返すので、人の名前ごとに直す（1.7「集合駅」の times は名前 → 分）
    meeting["times"] = {m["name"]: meeting["times"][m["station"]] for m in answered}
    ranking, votes = aggregate.rank_genres([m["ratings"] for m in answered])
    error = ""
    try:
        shops = shop_search.recommend(ranking, votes, meeting, min(m["budget"] for m in answered))
    except shop_search.HotpepperError as e:
        shops = []
        error = str(e)

    db.save_result(group["id"], {"meeting": meeting, "genres": shops, "error": error})
    db.close_group(group["id"])
    return redirect(url_for("result", group_id=group["id"]))


# ---------- 結果画面 ----------

@app.route("/groups/<group_id>/result")
def result(group_id):
    group = db.get_group(group_id)
    if group is None:
        abort(404)
    saved = db.get_result(group_id)
    if saved is None:
        # まだ締め切られていない
        return render_template("result.html", station="まだ締め切られていません",
                               times=[], genres=[], note="")

    meeting = saved["meeting"]
    # 画面に渡す形に変える（times は辞書 → リスト、ジャンルはコード → 名前）
    times = [{"name": name, "minutes": minutes} for name, minutes in meeting["times"].items()]
    genres = [{"name": GENRE_NAMES.get(g["genre"], g["genre"]), "votes": g["votes"],
               "reason": g["reason"], "shops": g["shops"]} for g in saved["genres"]]
    note = list(shop_search.NOTES)
    # おすすめが3ジャンルに満たないときの説明（#31）。0ジャンルのときは、結果画面がもともと説明を出す
    if 0 < len(genres) < shop_search.GENRES_TO_SHOW:
        note.insert(0, shop_search.FEW_GENRES_NOTE.format(n=len(genres)))
    if saved["error"]:
        note.insert(0, "お店を検索できませんでした：" + saved["error"])
    return render_template("result.html", station=meeting["station"],
                           times=times, genres=genres, note=note)


if __name__ == "__main__":
    # ngrok トンネルを開く（授業のノートブックと同じ）
    PUBLIC_URL = ngrok.connect(PORT).public_url
    print(f"ngrokで公開されたURL: {PUBLIC_URL}")

    # ngrok で公開するので debug は付けない
    app.run(port=PORT)