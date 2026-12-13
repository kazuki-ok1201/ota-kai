"""対話管理。質問の順番、聞き返し、返事の文面。

担当：C 太田
詳細設計：docs/詳細設計/C_チャット.md

質問の順番：食べたいもの → 気分 → 主食 → 雰囲気 → 避けたいもの → 確認画面
状態（step）は app.py に合わせて like／dislike／confirm の3つだけを使う。
食べたいもの〜雰囲気は step が like のまま進め、どこまで答えたかは like_words の印つきの言葉
（「食べたいもの:済」「気分:ガッツリ」）で分かるようにする。こうすると app.py とDBを変えずに質問を増やせる。
"""

import json

import nlu

# 返事の文面は、キャラクター「ポム」の話し方に合わせる（docs/進捗/キャラ＿ポム.md の10章。Issue #39）
# 穏やかな友達口調で短く、「！」は使わない、推定したことを言い切らない
# 最初の質問も、app.py が current_question で出すので、ここの文面がそのまま使われる
LIKE_QUESTION = "今日は、どんなごはんにしようか。ボタンでも文章でも大丈夫だよ。"
DISLIKE_QUESTION = "避けたいものはあるかな。なければ「特にない」を押してね。"

ANYTHING_BUTTON = "なんでもいい"
NONE_BUTTON = "特にない"

# ボタンに出すジャンル：genres.json の料理のジャンル全部（料理名の当てはめ先から外すジャンルは除く）
# 一部のジャンルだけを出すと、ボタンにあるジャンルに答えが偏るため（12/12、A）
GENRE_BUTTONS = [g["name"]
                 for g in json.loads((nlu.DATA_DIR / "genres.json").read_text(encoding="utf-8"))
                 if g["code"] not in nlu.EXCLUDED_GENRES]
LIKE_BUTTONS = GENRE_BUTTONS + [ANYTHING_BUTTON]
DISLIKE_BUTTONS = [NONE_BUTTON] + GENRE_BUTTONS

NOT_LISTED_BUTTON = "どれでもない"
DISLIKE_SUFFIX = "は避けたい"  # 「食べたいもの」を聞いている途中で、避けたい側の聞き返しをするときのボタン

# 答えを受け取ったときのあいづち
ACK = "わかった。"
ACK_ANYTHING = "なんでも大丈夫なんだね。"
ACK_NOT_LISTED = "そっか、わかった。"
UNREADABLE_TEXT = "ごめんね、うまく読み取れなかったよ。"
DONE_TEXT = "ありがとう。まとめてみたから、確認画面で見てみてね。"

# 食べたいものの質問に答え終わった印
FOOD_DONE = nlu.extra_answer("食べたいもの", "済")

# 「避けたいもの」で「ない」と答えたとみなす言葉
NONE_WORDS = {"特にない", "特になし", "とくにない", "ない", "なし", "無い", "ないです", "ありません", "大丈夫", "だいじょうぶ"}

EXTRA = {q["key"]: q for q in nlu.EXTRA_QUESTIONS}


def _phase(state):
    """今どの質問をしているか。"food"、追加の質問の key（"気分" など）、"dislike"、"confirm"、"done"。"""
    if state["step"] != "like":
        return state["step"]
    if FOOD_DONE not in state["like_words"]:
        return "food"
    for q in nlu.EXTRA_QUESTIONS:
        if not any(w.startswith(q["key"] + nlu.MARK) for w in state["like_words"]):
            return q["key"]
    return "dislike"


def _question(phase):
    """質問の文とボタン。"""
    if phase == "food":
        return LIKE_QUESTION, LIKE_BUTTONS
    if phase in EXTRA:
        q = EXTRA[phase]
        return f"{q['text']}ボタンで選んでね。", list(q["options"]) + [nlu.SKIP_OPTION]
    if phase == "dislike":
        return DISLIKE_QUESTION, DISLIKE_BUTTONS
    return "", []


def current_question(state):
    """今の状態で出す質問の文とボタン。チャット画面を開いたとき（開き直したとき）に使う。

    app.py がチャット画面を開くたびに呼ぶので、追加の質問の途中で開き直しても、その質問が出る。
    """
    return _question(_phase(state))


def question_kind(state):
    """今の質問の種類。app.py が answer_mode を作って、チャット画面の答え方を変えるのに使う（Issue #56）。

    "food"：食べたいもの（ジャンルを複数選べる・文章でも答えられる。聞き返しの途中もここ）
    "pick_one"：気分・主食・雰囲気（ボタンを1つ選ぶ）
    "dislike"：避けたいもの（ジャンルを複数選べる・文章でも答えられる）
    None：チャットが終わっている（確認画面へ進んだあと）
    """
    phase = _phase(state)
    if phase == "food":
        return "food"
    if phase in EXTRA:
        return "pick_one"
    if phase == "dislike":
        return "dislike"
    return None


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
    """読み取った結果を、ポムの話し方で返す（例：「なるほど。焼肉・ホルモンが気になるんだね。」）。"""
    like = "と".join(nlu.genre_name(c) for c in like_codes)
    dislike = "と".join(nlu.genre_name(c) for c in dislike_codes)
    if like and dislike:
        return f"なるほど。{like}が気になって、{dislike}は避けたい気分なんだね。"
    if like:
        return f"なるほど。{like}が気になるんだね。"
    if dislike:
        return f"そっか、{dislike}は避けたい気分なんだね。"
    return ""


def _advance(state, reply_head):
    """今の質問に答え終わったので、次の質問へ進め、（返事, ボタン, 状態）を返す。"""
    if state["step"] == "like":
        _add_words(state, "like", [FOOD_DONE])
        phase = _phase(state)
        if phase != "dislike":
            question, buttons = _question(phase)
            return f"{reply_head}{question}", buttons, state
        # 追加の質問も答え終わった。避けたいものも答え済みなら、その質問は飛ばす
        if not any(v == -2 for v in state["ratings"].values()):
            state["step"] = "dislike"
            question, buttons = _question("dislike")
            return f"{reply_head}{question}", buttons, state
    state["step"] = "confirm"
    return f"{reply_head}{DONE_TEXT}", [], state


def _genre_button(user_input, step):
    """ジャンル名のボタンなら（ジャンルコード, 食べたい側か避けたい側か）を返す。違えば None。"""
    side = step
    name = user_input
    if name.endswith(DISLIKE_SUFFIX):
        name = name[: -len(DISLIKE_SUFFIX)]
        side = "dislike"
    code = nlu.genre_code(name)
    return (code, side) if code else None


def _apply_parsed(state, r):
    """nlu.parse の結果を、状態の評価と言葉に反映する。"""
    for code in r["like"]:
        _set_rating(state, code, "like")
    for code in r["dislike"]:
        _set_rating(state, code, "dislike")
    _add_words(state, "like", r["like_words"])
    _add_words(state, "dislike", r["dislike_words"])


def _ask_back(ask, step):
    """聞き返しの文とボタン。候補のボタンの文字をジャンル名にするので、候補を状態に残さなくてよい。"""
    suffix = DISLIKE_SUFFIX if ask["side"] == "dislike" and step == "like" else ""
    buttons = [nlu.genre_name(c) + suffix for c in ask["candidates"]] + [NOT_LISTED_BUTTON]
    which = "避けたい" if ask["side"] == "dislike" else ""
    return f"{which}「{ask['word']}」は、どれに近いかな？", buttons


def _merge_head(reply, like_codes, dislike_codes, button_head):
    """ボタンへの返事の最初のあいづちを、ボタンの分と文章の分をまとめた1つの文に置きかえる。
    （例：「なるほど。中華が気になるんだね。」＋文章の「ラーメン」→「なるほど。中華とラーメンが気になるんだね。」）"""
    head = _received_text(like_codes, dislike_codes)
    if not head:
        return reply
    for lead in (button_head, ACK, ACK_ANYTHING, ACK_NOT_LISTED):
        if lead and reply.startswith(lead):
            return head + reply[len(lead):]
    return head + reply


def _button_with_text(state, button, extra):
    """ボタンと文章が一緒に送られたとき（app.py が「ボタン\\n文章」の形で渡す）。

    文章を先に読んで状態に入れてから、ボタンを押したときと同じように進める。
    文章に聞き返しが要る言葉があれば、ボタンの答えは受け取ったうえで聞き返す。
    """
    step = state["step"]
    r = nlu.parse(extra, step)
    _apply_parsed(state, r)
    like_codes, dislike_codes = list(r["like"]), list(r["dislike"])
    button_head = ""
    genre = _genre_button(button, step)
    if genre:  # ジャンル名のボタンなら、返事に文章の分と一緒に並べる
        code, side = genre
        button_head = _received_text([code] if side == "like" else [], [code] if side == "dislike" else [])
        codes = like_codes if side == "like" else dislike_codes
        if code not in codes:
            codes.insert(0, code)
    reply, buttons, state = next_turn(state, button)
    if r["ask"]:
        if state["step"] == "confirm":
            state["step"] = step  # 聞き返しに答えてもらってから確認画面へ
        ask_text, buttons = _ask_back(r["ask"][0], state["step"])
        head = _received_text(like_codes, dislike_codes) or f"「{button}」だね。"
        return f"{head}{ask_text}", buttons, state
    return _merge_head(reply, like_codes, dislike_codes, button_head), buttons, state


def next_turn(state, user_input):
    """次の発話を決める。

    入力：今の状態 {"step", "like_words", "dislike_words", "ratings"}、ユーザーの入力（押したボタン、または文章）
          ボタンと文章を一緒に送ったときは「ボタン\\n文章」の形（1行目がボタン、2行目からが文章）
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
    if "\n" in text:
        button, extra = text.split("\n", 1)
        if button.strip() and extra.strip():
            return _button_with_text(state, button.strip(), extra.strip())
        text = (button + extra).strip()
    phase = _phase(state)

    # 追加の質問（気分・主食・雰囲気）のボタン
    if phase in EXTRA and (text in EXTRA[phase]["options"] or text == nlu.SKIP_OPTION):
        _add_words(state, "like", [nlu.extra_answer(phase, text)])
        return _advance(state, ACK if text != nlu.SKIP_OPTION else "")

    # 決まったボタン
    if phase == "food" and text == ANYTHING_BUTTON:
        return _advance(state, ACK_ANYTHING)
    if step == "dislike" and (text in NONE_WORDS or text == NONE_BUTTON):
        return _advance(state, "")
    if text == NOT_LISTED_BUTTON:
        return _advance(state, ACK_NOT_LISTED)

    # ジャンル名のボタン（最初のボタンと、聞き返しの候補のボタン）
    button = _genre_button(text, step)
    if button:
        code, side = button
        _set_rating(state, code, side)
        _add_words(state, side, [nlu.genre_name(code)])
        head = _received_text([code] if side == "like" else [], [code] if side == "dislike" else [])
        if phase in EXTRA:  # 追加の質問の途中でジャンルを言われたら、受け取ってから同じ質問をもう一度
            question, buttons = _question(phase)
            return f"{head}{question}", buttons, state
        return _advance(state, head)

    # 文章は nlu.parse で読み取る
    r = nlu.parse(text, step)
    if step == "dislike" and r["anything"]:
        return _advance(state, "")  # 避けたいもので「特にない」などと答えた
    _apply_parsed(state, r)
    head = _received_text(r["like"], r["dislike"])

    if r["ask"]:
        ask_text, buttons = _ask_back(r["ask"][0], step)
        return f"{head or 'なるほど。'}{ask_text}", buttons, state
    if phase == "food" and r["anything"]:
        return _advance(state, ACK_ANYTHING)
    if not head:
        question, buttons = _question(phase)
        return f"{UNREADABLE_TEXT}{question}", buttons, state
    if phase in EXTRA:  # 追加の質問の途中で料理を言われたら、受け取ってから同じ質問をもう一度
        question, buttons = _question(phase)
        return f"{head}{question}", buttons, state
    return _advance(state, head)


if __name__ == "__main__":
    # 単体での確かめ方：python dialogue.py
    # 会話を順に入れて、返事・ボタン・状態の変わり方と、最後の推定を見る
    SKIP3 = [nlu.SKIP_OPTION] * 3

    def talk(title, inputs):
        print(f"===== {title} =====")
        state = {"step": "like", "like_words": [], "dislike_words": [], "ratings": {}}
        question, buttons = current_question(state)
        print(f"bot：{question}　ボタン{buttons}")
        for user_input in inputs:
            reply, buttons, state = next_turn(state, user_input)
            print(f"あなた：{user_input}")
            print(f"bot：{reply}　ボタン{buttons}")
        named = {nlu.genre_name(c): v for c, v in state["ratings"].items()}
        print(f"→ step={state['step']}　明言した評価={named}")
        print(f"  食べたい言葉={state['like_words']}　避けたい言葉={state['dislike_words']}")
        if state["step"] == "confirm":
            est = nlu.estimate(state["like_words"], state["dislike_words"], state["ratings"])
            print("  推定：" + "、".join(f"{nlu.genre_name(c)} {v:+d}" for c, v in est.items()
                                       if v != 0 and c not in state["ratings"]))
        print()
        return state

    s = talk("全部答える（文章 → 追加の質問 → 避けたいもの）",
             ["焼肉かな", "ガッツリ", "ご飯", "ワイワイ", "寿司は苦手"])
    assert s["step"] == "confirm" and s["ratings"] == {"G008": 2, "G004": -2}

    s = talk("最初の文章で両方答える（避けたいものの質問だけ飛ばす）",
             ["焼肉かな、でも中華は無理"] + SKIP3)
    assert s["step"] == "confirm" and s["ratings"] == {"G008": 2, "G007": -2}

    s = talk("ボタンで答える", ["ラーメン", "さっぱり・ヘルシー", "麺", "新しい味に挑戦", "特にない"])
    assert s["step"] == "confirm" and s["ratings"] == {"G013": 2}

    s = talk("聞き返し（辞書に2つある言葉）", ["担々麺", "中華"] + SKIP3 + ["和食"])
    assert s["step"] == "confirm" and s["ratings"] == {"G007": 2, "G004": -2}

    s = talk("聞き返し（辞書にない言葉 → どれでもない）", ["ローストビーフの気分", "どれでもない"] + SKIP3 + ["なし"])
    assert s["step"] == "confirm" and s["ratings"] == {}

    s = talk("読み取れない → 答え直す", ["今日は電車で来た", "からあげ食べたい"] + SKIP3 + ["辛いのは嫌、韓国料理"])
    assert s["step"] == "confirm" and s["ratings"] == {"G001": 2, "G017": -2}

    s = talk("なんでもいい", ["なんでもいい", "甘いもの・軽め", "粉もの・パン", "落ち着いて・おしゃれに", "寿司と刺身"])
    assert s["step"] == "confirm" and s["ratings"] == {"G004": -2}

    s = talk("追加の質問の途中で料理を言う（受け取って、同じ質問をもう一度）",
             ["パスタ", "あとピザも", "甘いもの・軽め", "麺", "ワイワイ", "特にない"])
    assert s["step"] == "confirm" and s["ratings"] == {"G006": 2}

    s = talk("食べたいものを聞いている途中で、避けたい側の聞き返し", ["焼肉、でもパクチーは苦手"])
    assert s["step"] == "like"

    # ボタンと文章を一緒に送る（app.py が「ボタン\n文章」の形で渡す）
    s = talk("ボタン＋文章（気分のボタンと一緒に、避けたいものを書く）",
             ["焼肉・ホルモン", "ガッツリ\nでも韓国料理は無理", "ご飯", "ワイワイ"])
    assert s["step"] == "confirm" and s["ratings"] == {"G008": 2, "G017": -2}

    s = talk("ボタン＋文章（食べたいもののボタンと一緒に、料理を書き足す）",
             ["中華\nあと餃子とラーメンも"] + SKIP3 + ["特にない\nでも寿司は苦手"])
    assert s["step"] == "confirm" and s["ratings"] == {"G007": 2, "G013": 2, "G004": -2}

    s = talk("ボタン＋文章（文章に聞き返しが要る言葉がある）",
             ["ラーメン", "ガッツリ\nパクチーは苦手"])
    assert s["step"] == "like" and any(w == nlu.extra_answer("気分", "ガッツリ") for w in s["like_words"])  # ガッツリは受け取り、聞き返しの途中

    s = talk("ボタン＋文章（最後の質問で聞き返し → 答えてから確認画面へ）",
             ["焼肉かな、でも中華は無理", nlu.SKIP_OPTION, nlu.SKIP_OPTION, "ワイワイ\nハンバーガーも食べたい", "洋食"])
    assert s["step"] == "confirm" and s["ratings"] == {"G008": 2, "G007": -2, "G005": 2}

    s = talk("ボタン＋文章（読み取れない文章は気にせず進む）", ["ラーメン\nよろしく！"])
    assert s["ratings"] == {"G013": 2} and _phase(s) == "気分"

    # 開き直したときの質問（current_question）
    mid = {"step": "like", "like_words": ["焼肉", FOOD_DONE, nlu.extra_answer("気分", "ガッツリ")],
           "dislike_words": [], "ratings": {"G008": 2}}
    assert current_question(mid)[0].startswith("主食はどれがいい？")

    # 今の質問の種類（question_kind）。会話を進めながら、毎回の種類を確かめる
    print("===== 質問の種類（question_kind） =====")
    state = {"step": "like", "like_words": [], "dislike_words": [], "ratings": {}}
    kinds = [question_kind(state)]
    for user_input in ["担々麺", "中華", "ガッツリ", "ご飯", "新しい味に挑戦", "特にない"]:
        _, _, state = next_turn(state, user_input)
        kinds.append(question_kind(state))
    print(kinds)
    # 担々麺 → 聞き返し（food のまま）→ 中華 → 気分・主食・雰囲気（pick_one）→ 避けたいもの → 終わり
    assert kinds == ["food", "food", "pick_one", "pick_one", "pick_one", "dislike", None]
    # 最初の文章で両方答えたら、避けたいものは飛ばすので、雰囲気のあとは終わり
    state = {"step": "like", "like_words": [], "dislike_words": [], "ratings": {}}
    for user_input in ["焼肉かな、でも中華は無理"] + SKIP3:
        _, _, state = next_turn(state, user_input)
    assert question_kind(state) is None
    print("すべての会話が期待どおりでした")
