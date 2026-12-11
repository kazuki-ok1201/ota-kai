"""対話管理。質問の順番、聞き返し、返事の文面。

担当：C 太田
詳細設計：docs/詳細設計/C_チャット.md
"""

import nlu

# 状態ごとの質問と、最初に出すボタン（app.py の最初の質問と同じにしておく）
LIKE_QUESTION = "今日は何が食べたい気分ですか？ボタンでも文章でもどうぞ"
DISLIKE_QUESTION = "避けたいものはありますか？なければ「特にない」を押してください"
LIKE_BUTTONS = ["焼肉・ホルモン", "イタリアン・フレンチ", "中華", "ラーメン", "なんでもいい"]
DISLIKE_BUTTONS = ["特にない", "和食", "中華", "カフェ・スイーツ"]

ANYTHING_BUTTON = "なんでもいい"
NONE_BUTTON = "特にない"
NOT_LISTED_BUTTON = "どれでもない"
DISLIKE_SUFFIX = "は避けたい"  # 「食べたいもの」を聞いている途中で、避けたい側の聞き返しをするときのボタン

# 「避けたいもの」で「ない」と答えたとみなす言葉
NONE_WORDS = {"特にない", "特になし", "とくにない", "ない", "なし", "無い", "ないです", "ありません", "大丈夫", "だいじょうぶ"}


def _question(step):
    """状態ごとの質問とボタン。"""
    if step == "like":
        return LIKE_QUESTION, LIKE_BUTTONS
    return DISLIKE_QUESTION, DISLIKE_BUTTONS


def _set_rating(state, code, side):
    """明言された評価を付ける（食べたい 2、避けたい -2）。あとから言ったほうを優先する。"""
    state["ratings"][code] = 2 if side == "like" else -2


def _add_words(state, side, words):
    """食べたい言葉・避けたい言葉に足す（同じ言葉は1回だけ）。"""
    key = side + "_words"
    for w in words:
        if w not in state[key]:
            state[key].append(w)


def _received_text(like_codes, dislike_codes):
    """読み取った結果を「受け取りました → 食べたい：焼肉・ホルモン」の形で返す。"""
    parts = []
    if like_codes:
        parts.append("食べたい：" + "、".join(nlu.genre_name(c) for c in like_codes))
    if dislike_codes:
        parts.append("避けたい：" + "、".join(nlu.genre_name(c) for c in dislike_codes))
    return "受け取りました → " + "／".join(parts) + "。" if parts else ""


def _advance(state, reply_head):
    """次の状態へ進め、（返事, ボタン, 状態）を返す。避けたいものも答え済みなら確認へ飛ばす。"""
    if state["step"] == "like" and not any(v == -2 for v in state["ratings"].values()):
        state["step"] = "dislike"
        question, buttons = _question("dislike")
        return f"{reply_head}{question}", buttons, state
    state["step"] = "confirm"
    return f"{reply_head}ありがとうございます！確認画面に進みます", [], state


def _genre_button(user_input, step):
    """ジャンル名のボタンなら（ジャンルコード, 食べたい側か避けたい側か）を返す。違えば None。"""
    side = step
    name = user_input
    if name.endswith(DISLIKE_SUFFIX):
        name = name[: -len(DISLIKE_SUFFIX)]
        side = "dislike"
    code = nlu.genre_code(name)
    return (code, side) if code else None


def next_turn(state, user_input):
    """次の発話を決める。

    入力：今の状態 {"step", "like_words", "dislike_words", "ratings"}、ユーザーの入力（押したボタン、または文章）
    出力：（システムの返事, 表示するボタンのリスト, 更新した状態）。状態の step が "confirm" になったら確認画面へ
    """
    step = state["step"]
    state = {
        "step": step,
        "like_words": list(state.get("like_words") or []),
        "dislike_words": list(state.get("dislike_words") or []),
        "ratings": dict(state.get("ratings") or {}),
    }
    text = (user_input or "").strip()

    # 決まったボタン
    if step == "like" and text == ANYTHING_BUTTON:
        return _advance(state, "なんでもOKですね！")
    if step == "dislike" and (text in NONE_WORDS or text == NONE_BUTTON):
        return _advance(state, "")
    if text == NOT_LISTED_BUTTON:
        if step == "like" and not any(v == 2 for v in state["ratings"].values()):
            question, buttons = _question(step)
            return f"わかりました。ほかに食べたいものがあれば教えてください。{question}", buttons, state
        return _advance(state, "わかりました。")

    # ジャンル名のボタン（最初のボタンと、聞き返しの候補のボタン）
    button = _genre_button(text, step)
    if button:
        code, side = button
        _set_rating(state, code, side)
        _add_words(state, side, [nlu.genre_name(code)])
        return _advance(state, _received_text([code] if side == "like" else [], [code] if side == "dislike" else []))

    # 文章は nlu.parse で読み取る
    r = nlu.parse(text, step)
    if step == "dislike" and r["anything"]:
        return _advance(state, "")  # 避けたいもので「特にない」などと答えた
    for code in r["like"]:
        _set_rating(state, code, "like")
    for code in r["dislike"]:
        _set_rating(state, code, "dislike")
    _add_words(state, "like", r["like_words"])
    _add_words(state, "dislike", r["dislike_words"])
    head = _received_text(r["like"], r["dislike"])

    if r["ask"]:
        # 聞き返す。候補のボタンの文字をジャンル名にするので、候補を状態に残さなくてよい
        ask = r["ask"][0]
        suffix = DISLIKE_SUFFIX if ask["side"] == "dislike" and step == "like" else ""
        buttons = [nlu.genre_name(c) + suffix for c in ask["candidates"]] + [NOT_LISTED_BUTTON]
        verb = "避けたい" if ask["side"] == "dislike" else "食べたい"
        return f"{head}「{ask['word']}」が{verb}んですね。どのジャンルが近いですか？", buttons, state
    if step == "like" and r["anything"]:
        return _advance(state, "なんでもOKですね！")
    if not head:
        question, buttons = _question(step)
        return f"うまく読み取れませんでした。料理の名前か、ボタンで教えてください。{question}", buttons, state
    return _advance(state, head)


if __name__ == "__main__":
    # 単体での確かめ方：python dialogue.py
    # 会話を順に入れて、返事・ボタン・状態の変わり方を見る

    def talk(title, inputs):
        print(f"===== {title} =====")
        state = {"step": "like", "like_words": [], "dislike_words": [], "ratings": {}}
        question, buttons = _question("like")
        print(f"bot：{question}　ボタン{buttons}")
        for user_input in inputs:
            reply, buttons, state = next_turn(state, user_input)
            print(f"あなた：{user_input}")
            print(f"bot：{reply}　ボタン{buttons}")
        named = {nlu.genre_name(c): v for c, v in state["ratings"].items()}
        print(f"→ step={state['step']}　評価={named}")
        print(f"  食べたい言葉={state['like_words']}　避けたい言葉={state['dislike_words']}\n")
        return state

    s = talk("文章で両方答える（避けたいものの質問を飛ばす）", ["焼肉かな、でも中華は無理"])
    assert s["step"] == "confirm" and s["ratings"] == {"G008": 2, "G007": -2}

    s = talk("ボタンで答える", ["ラーメン", "特にない"])
    assert s["step"] == "confirm" and s["ratings"] == {"G013": 2}

    s = talk("聞き返し（辞書に2つある言葉）", ["担々麺", "中華", "和食"])
    assert s["step"] == "confirm" and s["ratings"] == {"G007": 2, "G004": -2}

    s = talk("聞き返し（辞書にない言葉 → 単語ベクトル）", ["ローストビーフの気分", "洋食", "なし"])
    assert s["step"] == "confirm" and s["ratings"] == {"G005": 2}

    s = talk("読み取れない → 答え直す", ["今日は電車で来た", "からあげ食べたい", "辛いのは嫌、韓国料理"])
    assert s["step"] == "confirm" and s["ratings"] == {"G001": 2, "G017": -2}

    s = talk("なんでもいい", ["なんでもいい", "寿司と刺身"])
    assert s["step"] == "confirm" and s["ratings"] == {"G004": -2}

    s = talk("候補にない → どれでもない", ["ローストビーフ", "どれでもない", "パスタ", "特にない"])
    assert s["step"] == "confirm" and s["ratings"] == {"G006": 2}

    s = talk("食べたいものを聞いている途中で、避けたい側の聞き返し", ["焼肉、でもパクチーは苦手"])
    print("すべての会話が期待どおりでした")
