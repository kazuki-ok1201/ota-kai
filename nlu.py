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


def estimate(like_words, dislike_words, ratings):
    """答えなかったジャンルの好みを推定する。

    入力：食べたい言葉、避けたい言葉、今の評価
    出力：全ジャンルの5段階の評価
    """
    raise NotImplementedError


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
