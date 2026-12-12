"""データベース（PostgreSQL）の読み書き。

担当：A 大森
詳細設計：docs/詳細設計/A_結合とデータベース.md
テーブル定義：docs/システム設計.md「1.5 データベース」
"""

import secrets

import psycopg2
import psycopg2.errors
from psycopg2.extras import Json


# PostgreSQL に接続（授業のノートブック14と同じ）
def get_db_connection():
    conn = psycopg2.connect(
        host="localhost",
        database="postgres",
        user="postgres",
        password="test"
    )
    return conn


# members の列（SELECT の順番と、辞書にするときの名前をそろえる）
MEMBER_COLUMNS = ["id", "group_id", "is_organizer", "name", "station", "budget",
                  "step", "like_words", "dislike_words", "ratings", "done", "history"]


def member_to_dict(row):
    """members の1行（タプル）を、列名つきの辞書にする。"""
    return dict(zip(MEMBER_COLUMNS, row))


# ---------- groups ----------

def create_group(name):
    """グループを作り、グループIDと幹事用の合言葉を返す。"""
    group_id = secrets.token_urlsafe(8)
    admin_token = secrets.token_urlsafe(16)

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO groups (id, admin_token, name) VALUES (%s, %s, %s)',
        (group_id, admin_token, name)
    )
    conn.commit()
    cur.close()
    conn.close()
    return group_id, admin_token


def get_group(group_id):
    """グループIDからグループを読む。なければ None。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT id, admin_token, name, closed FROM groups WHERE id = %s',
        (group_id,)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None:
        return None
    return {"id": row[0], "admin_token": row[1], "name": row[2], "closed": row[3]}


def get_group_by_admin_token(admin_token):
    """幹事用の合言葉からグループを読む。なければ None。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT id, admin_token, name, closed FROM groups WHERE admin_token = %s',
        (admin_token,)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None:
        return None
    return {"id": row[0], "admin_token": row[1], "name": row[2], "closed": row[3]}


def close_group(group_id):
    """締め切る。回答が終わった人が0人なら締め切らず False を返す。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT COUNT(*) FROM members WHERE group_id = %s AND done = true',
        (group_id,)
    )
    done_count = cur.fetchone()[0]

    if done_count == 0:
        cur.close()
        conn.close()
        return False

    cur.execute('UPDATE groups SET closed = true WHERE id = %s', (group_id,))
    conn.commit()
    cur.close()
    conn.close()
    return True


# ---------- members ----------

def add_member(group_id, name, station, budget, is_organizer=False):
    """メンバーを登録し、IDを返す。同じグループに同じ名前があれば None を返す。"""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            'INSERT INTO members (group_id, name, station, budget, is_organizer) '
            'VALUES (%s, %s, %s, %s, %s) RETURNING id',
            (group_id, name, station, budget, is_organizer)
        )
        member_id = cur.fetchone()[0]
        conn.commit()
    except psycopg2.errors.UniqueViolation:
        # UNIQUE (group_id, name) に引っかかった ＝ 同じ名前の人がいる
        conn.rollback()
        member_id = None
    cur.close()
    conn.close()
    return member_id


def get_member(member_id):
    """メンバーIDから、そのメンバーの回答の状態を読む。なければ None。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT ' + ', '.join(MEMBER_COLUMNS) + ' FROM members WHERE id = %s',
        (member_id,)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None:
        return None
    return member_to_dict(row)


def get_member_by_name(group_id, name):
    """グループと名前から、そのメンバーの状態を読む。なければ None。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT ' + ', '.join(MEMBER_COLUMNS) + ' FROM members WHERE group_id = %s AND name = %s',
        (group_id, name)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None:
        return None
    return member_to_dict(row)


def save_member_state(member_id, step, like_words, dislike_words, ratings, done, history=None):
    """チャットの進み具合、言葉、評価を保存する。
    history（それまでの状態のリスト。「ひとつ戻る」に使う）を渡したときだけ、history も書き換える。"""
    conn = get_db_connection()
    cur = conn.cursor()
    if history is None:
        cur.execute(
            'UPDATE members '
            'SET step = %s, like_words = %s, dislike_words = %s, ratings = %s, done = %s '
            'WHERE id = %s',
            (step, Json(like_words), Json(dislike_words), Json(ratings), done, member_id)
        )
    else:
        cur.execute(
            'UPDATE members '
            'SET step = %s, like_words = %s, dislike_words = %s, ratings = %s, done = %s, history = %s '
            'WHERE id = %s',
            (step, Json(like_words), Json(dislike_words), Json(ratings), done, Json(history), member_id)
        )
    conn.commit()
    cur.close()
    conn.close()


def list_members(group_id):
    """グループのメンバー全員を、登録した順に辞書のリストで返す。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'SELECT ' + ', '.join(MEMBER_COLUMNS) + ' FROM members '
        'WHERE group_id = %s ORDER BY id',
        (group_id,)
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [member_to_dict(row) for row in rows]


# ---------- results ----------

def save_result(group_id, result):
    """結果を保存する。すでにあれば上書きする。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        'INSERT INTO results (group_id, result) VALUES (%s, %s) '
        'ON CONFLICT (group_id) '
        'DO UPDATE SET result = EXCLUDED.result, created_at = CURRENT_TIMESTAMP',
        (group_id, Json(result))
    )
    conn.commit()
    cur.close()
    conn.close()


def get_result(group_id):
    """結果を読み出す。まだなければ None。"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT result FROM results WHERE group_id = %s', (group_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row is None:
        return None
    return row[0]