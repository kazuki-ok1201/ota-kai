# 詳細設計：結合とデータベース（A 大森）

この資料は担当者（大森）が書き足し、実装しながら更新する。部品の間で受け渡すデータの形は [システム設計](../システム設計.md) の「1.7」を正とし、変える必要が出たらIssueでAに相談する。

- 部品：`app.py`、`db.py`、`sql/schema.sql`
- 関係するシステム設計：1.2 処理の流れ、1.3 画面とURL、1.5 データベース

## 1. app.py（結合）

**起動時にやること**
1. 環境変数（`.env`）を読む
2. 単語ベクトルのモデル、ジャンルの一覧、駅グラフを読み込む（C・Dの部品の読み込み関数を呼ぶ）
3. データベースに接続する

**URLごとの処理**（URLの一覧はシステム設計の「1.3」）
| URL | やること |
| --- | --- |
| `/groups`（POST） | `create_group` → 幹事を `add_member` で登録 → 幹事の回答フォームへ |
| `/g/<group_id>`（POST） | 締め切り済みなら結果画面へ。そうでなければ `add_member` → チャットへ |
| `.../chat`（POST） | メンバーの状態を読む → `dialogue.next_turn` → `save_member_state` → 画面を返す |
| `.../confirm`（GET） | `nlu.estimate` で推定した評価を画面に渡す |
| `.../confirm`（POST） | 直した評価を `save_member_state` で保存し、完了画面へ |
| `/admin/<admin_token>/close`（POST） | `close_group` → `place.choose_meeting_station` → `aggregate.rank_genres` → `shop_search.recommend` → `save_result` → 結果画面へ |

## 2. db.py（データベースの読み書き）

| 関数 | 中身 |
| --- | --- |
| create_group | グループを作り、グループIDと幹事用の合言葉を返す。幹事をメンバーとして登録する |
| add_member | メンバーを登録し、IDを返す。同じ名前があれば知らせる |
| save_member_state | チャットの進み具合、言葉、評価を保存する |
| list_members | グループのメンバー一覧と、回答が終わったかを返す |
| close_group | 締め切る。回答が0人なら締め切らない |
| save_result・get_result | 結果を保存する・読み出す |

## 3. sql/schema.sql

システム設計の「1.5 テーブル定義」どおりに、3つの表を作る `CREATE TABLE` を書く。データベースを作り直すときは、このファイルを実行する。

## 4. 単体での確かめ方

- db.py：グループ作成から結果の保存まで、順に呼んで確かめる
- app.py：各部品をダミーのデータを返すだけの状態にして、すべての画面を通しで動かす

## 5. これから決めること

- PostgreSQLにつなぐライブラリ（授業の配布資料で使っているものに合わせる）
