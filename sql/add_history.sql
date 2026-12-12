-- すでに作った members テーブルに、history の列を足す（12/12）
-- schema.sql を最初から実行する場合は不要
ALTER TABLE members ADD COLUMN IF NOT EXISTS history JSONB NOT NULL DEFAULT '[]';
