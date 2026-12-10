# 詳細設計：結合とデータベース（A 大森）

この資料は担当者（大森）が書き足し、実装しながら更新する。部品の間で受け渡すデータの形は [システム設計](../システム設計.md) の「1.7」を正とし、変える必要が出たらIssueでAに相談する。

- 部品：`app.py`、`db.py`、`sql/schema.sql`
- 関係するシステム設計：1.2 処理の流れ、1.3 画面とURL、1.5 データベース

## 1. app.py（結合）

**起動時にやること**
1. 環境変数（`.env`）を読む
2. 単語ベクトルのモデル、ジャンルの一覧、駅グラフを読み込む（C・Dの部品の読み込み関数を呼ぶ）

データベースには起動時につながず、`db.py` の関数を呼ぶたびにつないで閉じる（授業のノートブックと同じ）。つないだままにすると、長く置いたときに接続が切れて止まるおそれがあるため。

**URLごとの処理**（URLの一覧はシステム設計の「1.3」）
| URL | やること |
| --- | --- |
| `/groups`（POST） | `create_group` → 幹事を `add_member` で登録 → 幹事の回答フォームへ |
| `/g/<group_id>`（POST） | 締め切り済みなら結果画面へ。そうでなければ `add_member` → チャットへ |
| `.../chat`（POST） | メンバーの状態を読む → `dialogue.next_turn` → `save_member_state` → 画面を返す |
| `.../confirm`（GET） | `nlu.estimate` で推定した評価を画面に渡す |
| `.../confirm`（POST） | 直した評価を `save_member_state` で保存し、完了画面へ |
| `/admin/<admin_token>/close`（POST） | `close_group` → `place.choose_meeting_station` → `aggregate.rank_genres` → `shop_search.recommend` → `save_result` → 結果画面へ |

**app.py から部品を呼ぶ形**（まだできていない部品は、呼んで `NotImplementedError` が出たら app.py の仮の部品を使う。担当者が作れば、app.py を直さずに本物に切り替わる）
| 部品 | 渡すもの | 返してほしいもの |
| --- | --- | --- |
| `dialogue.next_turn`（C） | 今の状態 `{"step", "like_words", "dislike_words", "ratings"}`、入力（ボタンの文字か文章。両方あればボタン） | （返事の文, ボタンの文字のリスト, 更新した状態）。状態の step が `confirm` になったら確認画面へ移る |
| `nlu.estimate`（C） | 食べたい言葉、避けたい言葉、今の評価 | 全ジャンルの評価 `{ジャンルコード: 2〜-2}` |
| `place.choose_meeting_station`（D） | 回答を終えた人の最寄り駅のリスト（同じ駅が重なってもよい） | 1.7「集合駅」の形。ただし times は「最寄り駅 → 分」（D には名前を渡さないため）。app.py が名前ごとに直してから保存する |
| `aggregate.rank_genres`・`shop_search.recommend`（E） | 詳細設計 E のとおり。予算は回答を終えた人の上限の最小値 | 詳細設計 E のとおり |

**results に保存する形**：`{"meeting": 集合駅（1.7）, "genres": recommend の出力, "error": 店を検索できなかったときの文（なければ空）}`。結果画面に出すときに、ジャンルコードを名前に、times を `{"name", "minutes"}` のリストに変える。

**回答の途中で画面を閉じたとき**（ログインは作らない）
- 回答フォームで登録したら、そのグループでのメンバー番号をブラウザに覚えさせる（Cookie、30日）。同じ回答用リンクを開くと、フォームを飛ばして続きの画面（チャット・確認・完了）へ移る
- 別のスマホやブラウザからは、回答フォームの「続きから答える」欄に名前だけ入れて送る（`/g/<group_id>/resume`）。その名前の人の続きの画面へ移り、そのブラウザにもメンバー番号を覚えさせる。回答済みの人は確認画面へ戻し、締め切り前なら答えを直せる（要件定義4.3）
- 注文票で登録済みの名前を入れたら、「すでに回答を始めています。下の『続きから答える』に名前だけ入れてください」と出す

**CSS・JavaScript を HTML に埋め込む**：app.py の `inline_static` が、返す HTML の中の `/static/` の CSS・JavaScript・QRの仮画像を、その場で埋め込む。ngrok 無料版では、スマホから開くと HTML は届くのに `/static/` の取得が ngrok の確認ページに止められ、見た目が崩れたため（12/10。ログに `/static/` の行が出なかった）。templates/・static/ のファイルはそのままでよい

**締め切りの順番**：計算して結果を保存してから、`close_group` で締め切る（計算の途中で止まっても、締め切り済みなのに結果がない状態にならないように）。

## 2. db.py（データベースの読み書き）

| 関数 | 中身 |
| --- | --- |
| create_group | グループを作り、グループIDと幹事用の合言葉を返す。幹事の登録はしない（`app.py` が続けて `add_member` を呼ぶ） |
| get_group | グループIDからグループ（id、admin_token、name、closed）を読む。なければ None |
| get_group_by_admin_token | 幹事用の合言葉からグループを読む。なければ None |
| close_group | 締め切る。回答を終えた人（done が true）が0人なら締め切らず、False を返す |
| add_member | メンバーを登録し、IDを返す。同じグループに同じ名前があれば None を返す |
| get_member | メンバーIDから、そのメンバーの状態（step、言葉、評価など）を読む。なければ None |
| get_member_by_name | グループと名前から、そのメンバーの状態を読む。なければ None（同じ名前で回答し直すときに使う） |
| save_member_state | チャットの進み具合、言葉、評価を保存する |
| list_members | グループのメンバー全員を、登録した順に返す（1人は members の列を名前つきで持つ辞書） |
| save_result・get_result | 結果を保存する・読み出す。保存は、すでにあれば上書きする |

## 3. sql/schema.sql

システム設計の「1.5 テーブル定義」どおりに、3つの表を作る `CREATE TABLE` を書く。データベースを作り直すときは、このファイルを実行する。

## 4. 単体での確かめ方

- db.py：グループ作成から結果の保存まで、順に呼んで確かめる
- app.py：各部品をダミーのデータを返すだけの状態にして、すべての画面を通しで動かす

## 5. 決めたこと

- PostgreSQLにつなぐライブラリ：授業のノートブックと同じ psycopg2（インストールは `psycopg2-binary`。使い方は同じ）