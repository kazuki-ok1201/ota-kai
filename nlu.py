"""好みの推定。文章の読み取りと、答えなかったジャンルの推定。

担当：C 太田
詳細設計：docs/詳細設計/C_チャット.md
"""

import csv
import json
import re
import unicodedata
import warnings
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
MODEL_PATH = ROOT / "models" / "jawiki_20180420_100d.pkl"

# 料理名の当てはめ先から外すジャンル（料理名と結びつかないため。Aの了承済み 12/8）
EXCLUDED_GENRES = {"G011", "G015"}

# 単語ベクトルの近さがこれ未満なら「読み取れない」、以上なら上位の候補で聞き返す
# （notebooks/C_vector_check.ipynb の検証で決めた値）
VECTOR_THRESHOLD = 0.50
CANDIDATE_COUNT = 3

# 「なんでもいい」を表す言葉（数が少ないので、ファイルにせずここに書く）
ANYTHING_WORDS = [
    "なんでも", "何でも", "どれでも", "どこでも", "おまかせ", "お任せ",
    "特にない", "特になし", "とくにない", "こだわりない", "こだわりはない", "まかせる", "任せる",
]

# 文章を区切る言葉。「なんでも」「何でも」の「でも」では区切らない
SPLIT_PATTERN = re.compile(r"[、。,.!?！？\s]+|(?<!なん)(?<!何)(?<!どれ)(?<!どこ)(?:でも|けど|けれど|しかし|ただし)")

# 単語ベクトルで調べない名詞の種類（MeCabの品詞の細分類）
SKIP_NOUN_TYPES = {"非自立", "代名詞", "数", "副詞可能", "形容動詞語幹", "サ変接続", "接尾", "ナイ形容詞語幹"}

# 単語ベクトルで調べない、よく出るけれど料理ではない名詞
STOP_NOUNS = {
    "気分", "感じ", "もの", "物", "料理", "食べ物", "ご飯", "ごはん", "店", "お店", "味", "量",
    "お腹", "おなか", "腹", "今日", "今夜", "夜", "昼", "系", "やつ", "の", "こと", "方",
}

# 食べたいもののあとに、ボタンで聞く追加の質問（Aの了承済み 12/11）
# 答えは like_words に「気分:ガッツリ」の形で残す（状態を増やさず、app.py とDBを変えないため）
# ボタンごとに、＋1するジャンルと −1するジャンル
# 雰囲気の質問の文は「どんな感じで」にする。「新しい味に挑戦」は雰囲気ではないので、3つの答えが全部合う文に（12/13、Issue #33）
# key は「雰囲気」のまま（like_words の印と、推定の根拠の文に使っているため）
EXTRA_QUESTIONS = [
    {"key": "気分", "text": "今日の気分は？", "options": {
        "ガッツリ": (["G008", "G013", "G017", "G005", "G007"], ["G014"]),
        "さっぱり・ヘルシー": (["G004", "G009"], ["G008", "G013"]),
        "ピリ辛・スパイシー": (["G017", "G009", "G007", "G010"], []),
        "甘いもの・軽め": (["G014", "G006"], ["G008", "G013"]),
    }},
    {"key": "主食", "text": "主食はどれがいい？", "options": {
        "麺": (["G013", "G006", "G004", "G009"], []),
        "ご飯": (["G004", "G007", "G017", "G005", "G008"], []),
        "粉もの・パン": (["G016", "G006", "G014"], []),
    }},
    {"key": "雰囲気", "text": "どんな感じで食べたい？", "options": {
        "ワイワイ": (["G001", "G008", "G017", "G016", "G002"], []),
        "落ち着いて・おしゃれに": (["G006", "G002", "G003", "G012", "G014"], []),
        "新しい味に挑戦": (["G010", "G009", "G003"], []),
    }},
]
SKIP_OPTION = "どれでもいい"
MARK = ":"  # 印つきの言葉の区切り（「気分:ガッツリ」）

# 推定：答えなかったジャンルの根拠を数え、＋2以上なら「やや食べたい」、−2以下なら「やや避けたい」
# （食べたい側は、根拠が2つそろったときだけ付ける。単語ベクトルだけ、表の1つだけでは付けない）
ESTIMATE_MIN_POINTS = 2
# 表の −（例：「ガッツリ」の気分ならカフェ・スイーツ）は、本人が選んだ答えとはっきり逆なので、1つで「やや避けたい」にする
TABLE_MINUS_POINTS = 2
# 言葉1つにつき、単語ベクトルで一番近いジャンル1つだけに根拠を足す（12/12 に 2 → 1）
# 2位まで取ると、和食・洋食・居酒屋（互いに近すぎる）が意味もなく入り、「スンドゥブが好き → 和食もやや食べたい」
# のような変な推定が出た。100人分のシミュレーションで、当たりは100人で8件減るだけで、はずれが20件減った。
# 変な推定は「このアプリは分かっていない」と思われて信頼を落とすので、推定の数より正確さを優先した
NEAR_GENRES_PER_WORD = 1

# load() で読み込むもの
_genres = []          # [{"code", "name", "words"}, ...]
_dishes = {}          # 言葉 → ジャンルコードのリスト
_dish_words = []      # 辞書の言葉（長い順）
_negations = []       # 否定表現
_genre_vecs = {}      # ジャンルコード → ジャンルのベクトル（当てはめ先のジャンルだけ）
_model = None         # wikipedia2vec のモデル
_tagger = None        # MeCab


def _normalize(text):
    """全角の英数字を半角に、半角カナを全角にそろえる。"""
    return unicodedata.normalize("NFKC", text).strip()


def _make_tagger():
    """MeCabを用意する。Windows（pipの辞書 ipadic）でもMac（brewの辞書）でも動くようにする。"""
    import MeCab
    try:
        import ipadic
        return MeCab.Tagger(ipadic.MECAB_ARGS)
    except ImportError:
        return MeCab.Tagger()


def load(model_path=MODEL_PATH):
    """辞書と単語ベクトルのモデルを読み込む。アプリの起動時に1回だけ呼ぶ。

    モデルのファイルがなければ、単語ベクトルを使わずに辞書だけで動く。
    """
    global _genres, _dishes, _dish_words, _negations, _genre_vecs, _model, _tagger

    _genres = json.loads((DATA_DIR / "genres.json").read_text(encoding="utf-8"))

    _dishes = {}
    with open(DATA_DIR / "dishes.csv", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # 1行目は見出し
        for word, code in reader:
            _dishes.setdefault(_normalize(word), []).append(code)
    # ジャンル名そのもの（「カフェ・スイーツ」など）も辞書の言葉にする。MeCab は「カフェ・スイーツ」
    # 「ダイニングバー・バル」を1語として区切るので、中の「カフェ」「バル」が見つからないため（12/12、Aからの報告）。
    # ボタンを複数選ぶと、app.py がジャンル名を「、」でつないだ文章にして渡すので、全部のジャンル名が読めないと困る
    for g in _genres:
        if g["code"] not in EXCLUDED_GENRES:
            _dishes.setdefault(_normalize(g["name"]), [g["code"]])
    _dish_words = sorted(_dishes, key=len, reverse=True)

    lines = (DATA_DIR / "negations.txt").read_text(encoding="utf-8").splitlines()
    _negations = [_normalize(l) for l in lines if l.strip() and not l.startswith("#")]

    _tagger = _make_tagger()

    _model = None
    _genre_vecs = {}
    if not Path(model_path).exists():
        print(f"注意：単語ベクトルのモデルがありません（{model_path}）。辞書だけで動きます")
        return
    from wikipedia2vec import Wikipedia2Vec
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # 「not byte aligned」の警告は問題ないので出さない
        _model = Wikipedia2Vec.load(str(model_path))
    # ジャンルのベクトル＝代表の単語のベクトルの平均（検証で決めた方法A）
    for g in _genres:
        if g["code"] in EXCLUDED_GENRES:
            continue
        vecs = [v for v in (_word_vector(w) for w in g["words"]) if v is not None]
        if vecs:
            _genre_vecs[g["code"]] = np.mean(vecs, axis=0)


def _ensure_loaded():
    """まだ読み込んでいなければ読み込む。app.py が load() を呼ばなくても、最初に使うときに読み込まれる。"""
    if _tagger is None:
        load()


def genre_name(code):
    """ジャンルコードからジャンル名を返す。"""
    _ensure_loaded()
    for g in _genres:
        if g["code"] == code:
            return g["name"]
    return code


def genre_code(name):
    """ジャンル名からジャンルコードを返す。なければ None。"""
    _ensure_loaded()
    for g in _genres:
        if g["name"] == name:
            return g["code"]
    return None


def _word_vector(text):
    """言葉のベクトルを返す。普通の単語 → エンティティの順で探し、なければ None。"""
    if _model is None:
        return None
    item = _model.get_word(text)
    if item is None:
        item = _model.get_entity(text)
    if item is None:
        return None
    return np.array(_model.get_vector(item))


def _vector_candidates(text):
    """単語ベクトルで近いジャンルを探す。近さがしきい値未満なら空のリストを返す。"""
    v = _word_vector(text)
    if v is None or not _genre_vecs:
        return []
    scores = []
    for code, gv in _genre_vecs.items():
        scores.append((code, float(np.dot(v, gv) / (np.linalg.norm(v) * np.linalg.norm(gv)))))
    scores.sort(key=lambda x: x[1], reverse=True)
    if scores[0][1] < VECTOR_THRESHOLD:
        return []
    return [code for code, _ in scores[:CANDIDATE_COUNT]]


def _tokens(text):
    """MeCabで区切る。[(表層形, 品詞, 品詞の細分類), ...]"""
    out = []
    for line in _tagger.parse(text).splitlines():
        if line == "EOS" or "\t" not in line:
            continue
        surface, feature = line.split("\t", 1)
        parts = feature.split(",")
        out.append((surface, parts[0], parts[1] if len(parts) > 1 else ""))
    return out


def _find_dish_words(chunk, tokens):
    """辞書の言葉を、文章から直接探す（長い言葉から先に）。

    MeCabで区切ってから探すと「からあげ」が「から／あげ」に分かれて見つからないため、文章のまま探す。
    ただし「ハンバーガー」の中の「バー」のように、言葉の途中に当たったものは使わない
    （MeCabの区切りの位置と、見つけた言葉の始まりと終わりがそろっているものだけ使う）。
    見つけた言葉のリスト（文章に出てきた順）と、見つけた部分を空白にした文章を返す。
    """
    rest = chunk
    found = []
    for word in _dish_words:
        start = 0
        while (i := rest.find(word, start)) != -1:
            j = i + len(word)
            if _on_bounds(chunk, tokens, i, j):
                found.append((i, word))
                rest = rest[:i] + " " * len(word) + rest[j:]
            start = j
    found.sort()
    return [w for _, w in found], rest


def _on_bounds(chunk, tokens, i, j):
    """文章の i 文字目から j 文字目までが、MeCabの区切りの位置で始まり、区切りの位置で終わっているか。"""
    bounds = {0}
    pos = 0
    for surface, _, _ in tokens:
        pos += len(surface)
        bounds.add(pos)
    if pos != len(chunk):
        return True  # MeCabが文字を落とした場合は、区切りの確認をしない
    return i in bounds and j in bounds


def _has_negation(chunk, tokens):
    """否定表現があるか。「パスタ」の中の「パス」のように、言葉の途中に当たったものは数えない。"""
    for neg in _negations:
        start = 0
        while (i := chunk.find(neg, start)) != -1:
            if _on_bounds(chunk, tokens, i, i + len(neg)):
                return True
            start = i + 1
    return False


def _leftover_nouns(rest, tokens):
    """辞書で見つからなかった部分から、名詞を取り出す。隣り合う名詞はつなげる（「牛」「タン」→「牛タン」）。"""
    nouns = []
    current = ""
    pos = 0
    for surface, pos1, pos2 in tokens:
        covered = rest[pos:pos + len(surface)].strip() == ""  # 辞書で見つけた部分
        pos += len(surface)
        joinable = (
            (pos1 == "名詞" and pos2 not in SKIP_NOUN_TYPES)
            or pos1 == "接頭詞"
            or surface == "々"
        )
        if joinable and not covered:
            current += surface
        else:
            if current:
                nouns.append(current)
            current = ""
    if current:
        nouns.append(current)
    # 1文字の名詞（「豚」など）と、料理ではない名詞は調べない
    return [n for n in nouns if len(n) >= 2 and n not in STOP_NOUNS]


def parse(text, step):
    """発話から好みを取り出す。

    入力：発話の文章、今の状態（"like"：食べたいもの／"dislike"：避けたいもの）
    出力：次の辞書
        like / dislike：食べたいジャンル・避けたいジャンル（ジャンルコードのリスト）
        like_words / dislike_words：食べたい言葉・避けたい言葉
        anything：「なんでもいい」か
        ask：聞き返しが必要な言葉 [{"word", "side"（"like" か "dislike"）, "candidates"（ジャンルコード）}, ...]
    """
    _ensure_loaded()

    result = {"like": [], "dislike": [], "like_words": [], "dislike_words": [], "anything": False, "ask": []}
    text = _normalize(text)

    for chunk in SPLIT_PATTERN.split(text):
        if not chunk:
            continue
        # 否定表現があるか、「避けたいもの」を聞いているときは「避けたい」側にする
        tokens = _tokens(chunk)
        side = "dislike" if step == "dislike" or _has_negation(chunk, tokens) else "like"

        words, rest = _find_dish_words(chunk, tokens)
        for word in words:
            codes = _dishes[word]
            result[side + "_words"].append(word)
            if len(codes) == 1:
                result[side].append(codes[0])
            else:
                result["ask"].append({"word": word, "side": side, "candidates": list(codes)})

        for noun in _leftover_nouns(rest, tokens):
            candidates = _vector_candidates(noun)
            if candidates:
                result[side + "_words"].append(noun)
                result["ask"].append({"word": noun, "side": side, "candidates": candidates})

    # 同じジャンルが両方に入ったら「食べたい」を優先する（例：「焼肉は好きだけどホルモンは無理」）
    result["like"] = list(dict.fromkeys(result["like"]))
    result["dislike"] = [c for c in dict.fromkeys(result["dislike"]) if c not in result["like"]]

    found_any = result["like"] or result["dislike"] or result["ask"]
    result["anything"] = not found_any and any(w in text for w in ANYTHING_WORDS)
    return result


def extra_answer(key, option):
    """追加の質問の答えを、like_words に入れる印つきの言葉にする（例：「気分:ガッツリ」）。"""
    return f"{key}{MARK}{option}"


def _evidence(like_words, dislike_words, ratings):
    """答えなかったジャンルごとに、根拠の点数（＋・−）と、根拠の説明を集める。

    根拠は2種類：
    - 追加の質問の答え（表で決まったジャンルに ±1）
    - 食べたい言葉・避けたい言葉に、単語ベクトルで近いジャンル（言葉1つにつき一番近い1つに ±1）
    """
    _ensure_loaded()
    answered = {code for code in ratings}
    points, reasons = {}, {}

    def add(code, point, reason):
        if code in answered or code in EXCLUDED_GENRES:
            return
        points[code] = points.get(code, 0) + point
        reasons.setdefault(code, []).append((point, reason))

    tables = {q["key"]: q["options"] for q in EXTRA_QUESTIONS}
    for side, words, sign in [("like", like_words, 1), ("dislike", dislike_words, -1)]:
        for word in words:
            # 追加の質問の答え
            if MARK in word:
                key, option = word.split(MARK, 1)
                if key in tables and option in tables[key]:
                    plus, minus = tables[key][option]
                    for code in plus:
                        add(code, 1, f"{key}が「{option}」")
                    for code in minus:
                        add(code, -TABLE_MINUS_POINTS, f"{key}が「{option}」")
                continue
            # 単語ベクトルで近いジャンル。ジャンル名（ボタン）なら、そのジャンルのベクトルを使う
            own = set(_dishes.get(_normalize(word), []))
            code = genre_code(word)
            if code:
                own.add(code)
                v = _genre_vecs.get(code)
            else:
                v = _word_vector(word)
            if v is None:
                continue
            scores = []
            for c, gv in _genre_vecs.items():
                if c in own or c in answered:
                    continue
                scores.append((c, float(np.dot(v, gv) / (np.linalg.norm(v) * np.linalg.norm(gv)))))
            scores.sort(key=lambda x: x[1], reverse=True)
            for c, _ in scores[:NEAR_GENRES_PER_WORD]:
                add(c, sign, f"「{word}」が{'好き' if sign > 0 else '苦手'}")
    return points, reasons


def estimate(like_words, dislike_words, ratings):
    """答えなかったジャンルの好みを推定する。

    入力：食べたい言葉、避けたい言葉、今の評価（ジャンルコード → 2〜-2）
    出力：全ジャンルの5段階の評価 {ジャンルコード: 2〜-2}
    方法：根拠が2つ以上そろったジャンルだけ「やや食べたい（1）」「やや避けたい（-1）」にする。
          チャットで明言された評価は動かさない
    """
    points, _ = _evidence(like_words, dislike_words, ratings)
    result = {}
    for g in _genres:
        code = g["code"]
        if code in ratings:
            result[code] = int(ratings[code])
        elif points.get(code, 0) >= ESTIMATE_MIN_POINTS:
            result[code] = 1
        elif points.get(code, 0) <= -ESTIMATE_MIN_POINTS:
            result[code] = -1
        else:
            result[code] = 0
    return result


def estimate_basis(like_words, dislike_words, ratings):
    """推定で付けた評価の根拠を、画面に出せる文にして返す {ジャンルコード: "気分が「ガッツリ」・「焼肉」が好き"}。

    確認画面で「なぜそう推定したか」を見せるため（Issue #29 の案B）。app.py が使うかは任意。
    """
    points, reasons = _evidence(like_words, dislike_words, ratings)
    basis = {}
    for code, p in points.items():
        if abs(p) < ESTIMATE_MIN_POINTS:
            continue
        # 結果と同じ向きの根拠だけを出す（「やや食べたい」に「〜が苦手」を混ぜない）
        same = [text for point, text in reasons[code] if (point > 0) == (p > 0)]
        basis[code] = "・".join(dict.fromkeys(same))
    return basis


if __name__ == "__main__":
    # 単体での確かめ方：python nlu.py
    load()

    def names(codes):
        return "・".join(genre_name(c) for c in codes) or "なし"

    # （文章, 状態, 期待する食べたい, 期待する避けたい, 聞き返す言葉, なんでもいい）
    examples = [
        ("焼肉かな、でも中華は無理", "like", ["G008"], ["G007"], [], False),
        ("からあげ食べたい", "like", ["G001"], [], [], False),
        ("豚骨ラーメンがいい", "like", ["G013"], [], [], False),
        ("ハンバーガーが食べたい", "like", [], [], ["ハンバーガー"], False),
        ("ラザニアの気分", "like", ["G006"], [], [], False),
        ("ローストビーフの気分", "like", [], [], ["ローストビーフ"], False),
        ("担々麺", "like", [], [], ["担々麺"], False),
        ("中華以外ならなんでもいい", "like", [], ["G007"], [], False),
        ("なんでもいい", "like", [], [], [], True),
        ("特にないです", "like", [], [], [], True),
        ("寿司と刺身", "dislike", [], ["G004"], [], False),
        ("パクチーが苦手", "like", [], [], ["パクチー"], False),
        ("韓国料理とビビンバ、でも辛いのは嫌", "like", ["G017"], [], [], False),
        ("今日は電車で来た", "like", [], [], [], False),
        ("パスタ", "like", ["G006"], [], [], False),  # 「パス」（否定）を「パスタ」の中で拾わない
        ("中華はパスで", "like", [], ["G007"], [], False),
        ("ラーメンは食べたくない", "like", [], ["G013"], [], False),
        # ボタンを複数選ぶと、ジャンル名が「、」でつながって届く（MeCab が1語にするジャンル名も読む）
        ("居酒屋、ダイニングバー・バル、バー・カクテル、カフェ・スイーツ", "like",
         ["G001", "G002", "G012", "G014"], [], [], False),
        ("カフェ・スイーツ、焼肉・ホルモン", "dislike", [], ["G014", "G008"], [], False),
        # お酒・麺・丼などのまとめた言葉（12/15 に足した辞書の言葉。1文字でも、辞書にあれば読む）
        ("酒飲みたい", "like", [], [], ["酒"], False),
        ("日本酒がいい", "like", [], [], ["日本酒"], False),
        ("焼酎", "like", ["G001"], [], [], False),
        ("麺類いやだ", "like", [], [], ["麺類"], False),
        ("麺はいやだ", "dislike", [], [], ["麺"], False),
        ("丼もの", "like", ["G004"], [], [], False),
    ]
    ok = 0
    for text, step, like, dislike, ask_words, anything in examples:
        r = parse(text, step)
        got_ask = [a["word"] for a in r["ask"]]
        hit = r["like"] == like and r["dislike"] == dislike and got_ask == ask_words and r["anything"] == anything
        ok += hit
        print(f"{'○' if hit else '×'} 「{text}」（{step}）")
        print(f"    食べたい：{names(r['like'])}　避けたい：{names(r['dislike'])}　なんでもいい：{r['anything']}")
        for a in r["ask"]:
            print(f"    聞き返す：「{a['word']}」（{a['side']}）→ {names(a['candidates'])}")
    print(f"\n{ok}/{len(examples)} 件が期待どおり")

    # 聞き返しの候補と向き：「麺類いやだ」は避けたい側で、ラーメン・和食・イタリアン・フレンチから選んでもらう
    ask = parse("麺類いやだ", "like")["ask"][0]
    assert ask["side"] == "dislike" and ask["candidates"] == ["G013", "G004", "G006"], ask
    ask = parse("お酒が飲みたい", "like")["ask"][0]
    assert ask["side"] == "like" and ask["candidates"] == ["G001", "G012"], ask

    # 推定のお試し：何人分かの答えから、推定した評価と根拠を見る
    print("\n===== 推定（estimate） =====")
    people = [
        ("焼肉好き・ガッツリ・ご飯・ワイワイ、寿司は苦手",
         ["焼肉", extra_answer("気分", "ガッツリ"), extra_answer("主食", "ご飯"), extra_answer("雰囲気", "ワイワイ")],
         ["寿司"], {"G008": 2, "G004": -2}),
        ("パスタ好き・甘いもの・麺・おしゃれ",
         ["パスタ", extra_answer("気分", "甘いもの・軽め"), extra_answer("主食", "麺"), extra_answer("雰囲気", "落ち着いて・おしゃれに")],
         [], {"G006": 2}),
        ("なんでもいい・さっぱり・麺・新しい味、焼肉は苦手",
         [extra_answer("気分", "さっぱり・ヘルシー"), extra_answer("主食", "麺"), extra_answer("雰囲気", "新しい味に挑戦")],
         ["焼肉"], {"G008": -2}),
        ("追加の質問はすべて「どれでもいい」、ラーメン好き",
         ["ラーメン", extra_answer("気分", SKIP_OPTION), extra_answer("主食", SKIP_OPTION), extra_answer("雰囲気", SKIP_OPTION)],
         [], {"G013": 2}),
    ]
    for title, likes, dislikes, ratings in people:
        result = estimate(likes, dislikes, ratings)
        basis = estimate_basis(likes, dislikes, ratings)
        assert set(result) == {g["code"] for g in _genres}
        assert all(result[c] == v for c, v in ratings.items())  # 明言した評価は動かさない
        print(f"■ {title}")
        for value, label in [(1, "やや食べたい"), (-1, "やや避けたい")]:
            for code in [c for c, v in result.items() if v == value and c not in ratings]:
                print(f"    {label}：{genre_name(code)}（{basis.get(code, '')}）")
        normal = sum(1 for c, v in result.items() if v == 0)
        print(f"    普通：{normal}ジャンル")
