-- まんなかメシのテーブル定義（docs/システム設計.md 1.5）

-- グループ
CREATE TABLE IF NOT EXISTS groups (
  id          TEXT PRIMARY KEY,
  admin_token TEXT NOT NULL UNIQUE,
  name        TEXT NOT NULL,
  created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  closed      BOOLEAN NOT NULL DEFAULT false
);

-- メンバー
CREATE TABLE IF NOT EXISTS members (
  id            SERIAL PRIMARY KEY,
  group_id      TEXT NOT NULL REFERENCES groups(id),
  is_organizer  BOOLEAN NOT NULL DEFAULT false,
  name          TEXT NOT NULL,
  station       TEXT NOT NULL,
  budget        INTEGER NOT NULL,
  step          TEXT NOT NULL DEFAULT 'like',
  like_words    JSONB DEFAULT '[]',
  dislike_words JSONB DEFAULT '[]',
  ratings       JSONB DEFAULT '{}',
  done          BOOLEAN NOT NULL DEFAULT false,
  history       JSONB NOT NULL DEFAULT '[]',
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (group_id, name)
);

-- 結果
CREATE TABLE IF NOT EXISTS results (
  group_id   TEXT PRIMARY KEY REFERENCES groups(id),
  result     JSONB NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);