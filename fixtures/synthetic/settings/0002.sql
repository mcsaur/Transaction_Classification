-- Invented settings as table version 0002 saved them. Never change this file: it shows that
-- later versions can still upgrade it (DB-02).
BEGIN TRANSACTION;
CREATE TABLE accounts (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	reference_key TEXT NOT NULL, 
	name TEXT NOT NULL, 
	institution TEXT NOT NULL, 
	currency_code TEXT NOT NULL, 
	changeover_date TEXT, 
	is_imported INTEGER NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	PRIMARY KEY (user_id, id), 
	UNIQUE (user_id, reference_key), 
	UNIQUE (user_id, name), 
	CHECK (reference_key <> '' AND reference_key = trim(reference_key)), 
	CHECK (name <> '' AND name = trim(name)), 
	CHECK (currency_code GLOB '[A-Z][A-Z][A-Z]'), 
	CHECK (changeover_date IS date(changeover_date)), 
	CHECK (is_imported IN (0, 1)), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "accounts" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','example-checking','Example Checking','Example Bank','CAD','2026-12-01',1,1,1);
INSERT INTO "accounts" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000003','example-cash','Éxample Cash','Example Bank','USD',NULL,0,1,1);
CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
INSERT INTO "alembic_version" VALUES('0002');
CREATE TABLE app_settings (
	user_id TEXT NOT NULL, 
	"key" TEXT NOT NULL, 
	value TEXT NOT NULL, 
	PRIMARY KEY (user_id, "key"), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "app_settings" VALUES('00000000-0000-4000-8000-000000000001','theme','plum');
CREATE TABLE users (
	id TEXT NOT NULL, preferences_revision INTEGER DEFAULT 1 NOT NULL CHECK (preferences_revision >= 1), 
	PRIMARY KEY (id)
)
 STRICT

;
INSERT INTO "users" VALUES('00000000-0000-4000-8000-000000000001',2);
CREATE TRIGGER accounts_keep_reference_key BEFORE UPDATE OF reference_key ON accounts WHEN new.reference_key <> old.reference_key BEGIN SELECT RAISE(ABORT, 'The reference key of an account never changes.'); END;
COMMIT;
