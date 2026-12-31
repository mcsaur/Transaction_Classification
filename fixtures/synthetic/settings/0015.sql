-- Invented settings as table version 0015 saved them. Never change this file: it shows that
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
INSERT INTO "alembic_version" VALUES('0015');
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
CREATE TABLE bank_category_mappings (
	user_id TEXT NOT NULL, 
	institution TEXT NOT NULL, 
	bank_category TEXT NOT NULL, 
	category_id TEXT NOT NULL, 
	PRIMARY KEY (user_id, institution, bank_category), 
	FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id), 
	CHECK (institution <> '' AND institution = trim(institution)), 
	CHECK (bank_category <> '' AND bank_category = trim(bank_category)), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "bank_category_mappings" VALUES('00000000-0000-4000-8000-000000000001','example bank','éxample groceries','00000000-0000-4000-8000-000000000020');
INSERT INTO "bank_category_mappings" VALUES('00000000-0000-4000-8000-000000000001','example bank','fast food','00000000-0000-4000-8000-000000000021');
CREATE TABLE categories (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	template_key TEXT, 
	parent_id TEXT, 
	name TEXT NOT NULL, 
	name_key TEXT NOT NULL, 
	description TEXT NOT NULL, 
	kind TEXT NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	PRIMARY KEY (user_id, id), 
	UNIQUE (user_id, template_key), 
	UNIQUE (user_id, id, kind), 
	FOREIGN KEY(user_id, parent_id, kind) REFERENCES categories (user_id, id, kind), 
	CHECK (template_key <> ''), 
	CHECK (parent_id <> id), 
	CHECK (name <> '' AND name = trim(name)), 
	CHECK (instr(name, ':') + instr(name, '[') + instr(name, ']') = 0), 
	CHECK (name_key <> '' AND name_key = trim(name_key)), 
	CHECK (description = trim(description)), 
	CHECK (kind IN ('expense', 'income', 'transfer', 'neutral')), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "categories" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000020','food',NULL,'Éxample Food','éxample food','','expense',1,2);
INSERT INTO "categories" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000021','food.snacks','00000000-0000-4000-8000-000000000020','Snacks','snacks','Between meals','expense',0,2);
INSERT INTO "categories" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000022',NULL,NULL,'Salary','salary','','income',1,1);
CREATE TABLE import_profile_versions (
	user_id TEXT NOT NULL, 
	"key" TEXT NOT NULL, 
	version INTEGER NOT NULL, 
	definition TEXT NOT NULL, 
	PRIMARY KEY (user_id, "key", version), 
	FOREIGN KEY(user_id, "key") REFERENCES import_profiles (user_id, "key"), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	CHECK (version >= 1), 
	CHECK (json_valid(definition) AND json_type(definition) = 'object')
)
 STRICT

;
INSERT INTO "import_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-card',1,'{"schema_version":1,"key":"example-card","name":"Éxample Card","format_key":"csv","encoding":"utf-8","delimiter":";","decimal_character":",","lines_before_header":0,"header":["Tag","Text","Betrag",""],"columns":{"transaction_date":{"name":"Tag","format":"DD.MM.YYYY"},"original_description":{"name":"Text"},"amount":{"name":"Betrag","money_out":"positive"}}}');
INSERT INTO "import_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-card',2,'{"schema_version":1,"key":"example-card","name":"Example Card","format_key":"csv","encoding":"utf-8","delimiter":";","decimal_character":",","lines_before_header":0,"header":["Tag","Text","Betrag",""],"columns":{"transaction_date":{"name":"Tag","format":"DD.MM.YYYY"},"original_description":{"name":"Text"},"amount":{"name":"Betrag","money_out":"positive"}}}');
INSERT INTO "import_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-old',1,'{"schema_version":1,"key":"example-old","name":"Example Old","format_key":"csv","encoding":"utf-8","delimiter":";","decimal_character":",","lines_before_header":0,"header":["Tag","Text","Betrag",""],"columns":{"transaction_date":{"name":"Tag","format":"DD.MM.YYYY"},"original_description":{"name":"Text"},"amount":{"name":"Betrag","money_out":"positive"}}}');
INSERT INTO "import_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-budget',1,'{"schema_version":1,"key":"example-budget","name":"Éxample Budget","format_key":"csv","encoding":"utf-8","delimiter":",","decimal_character":".","lines_before_header":0,"header":["Account","Date","Payee","Group","Category","Out","In"],"columns":{"transaction_date":{"name":"Date","format":"YYYY-MM-DD"},"account":{"name":"Account"},"payee":{"name":"Payee","transfer_starts":["Transfer :"]},"category":{"name":"Category","placeholders":[]},"main_category":{"name":"Group"},"money_out":{"name":"Out"},"money_in":{"name":"In"}}}');
CREATE TABLE import_profiles (
	user_id TEXT NOT NULL, 
	"key" TEXT NOT NULL, 
	name TEXT NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, kind TEXT DEFAULT 'bank' NOT NULL CHECK (kind IN ('bank', 'history')), 
	PRIMARY KEY (user_id, "key"), 
	UNIQUE (user_id, name), 
	CHECK (key GLOB '[a-z0-9]*' AND key NOT GLOB '*[^a-z0-9-]*'), 
	CHECK (name <> '' AND name = trim(name)), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "import_profiles" VALUES('00000000-0000-4000-8000-000000000001','example-card','Example Card',1,2,'bank');
INSERT INTO "import_profiles" VALUES('00000000-0000-4000-8000-000000000001','example-old','Example Old',0,2,'bank');
INSERT INTO "import_profiles" VALUES('00000000-0000-4000-8000-000000000001','example-budget','Éxample Budget',1,1,'history');
CREATE TABLE "payee_aliases" (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	payee_id TEXT NOT NULL, 
	institution TEXT NOT NULL, 
	"match" TEXT NOT NULL, 
	text TEXT NOT NULL, 
	PRIMARY KEY (user_id, id), 
	FOREIGN KEY(user_id, payee_id) REFERENCES payees (user_id, id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	UNIQUE (user_id, institution, "match", text), 
	CHECK (institution = trim(institution)), 
	CHECK (text <> '' AND text = trim(text)), 
	CHECK (match = 'exact' OR (match = 'prefix' AND length(text) >= 2) OR (match = 'contains' AND length(text) >= 2))
)
 STRICT

;
INSERT INTO "payee_aliases" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000010','','prefix','éxample pets');
INSERT INTO "payee_aliases" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000012','00000000-0000-4000-8000-000000000010','example bank','exact','pets');
INSERT INTO "payee_aliases" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000014','00000000-0000-4000-8000-000000000013','','exact','alex example');
CREATE TABLE payee_categories (
	user_id TEXT NOT NULL, 
	payee_id TEXT NOT NULL, 
	category_id TEXT NOT NULL, 
	PRIMARY KEY (user_id, payee_id, category_id), 
	FOREIGN KEY(user_id, payee_id) REFERENCES payees (user_id, id), 
	FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "payee_categories" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000013','00000000-0000-4000-8000-000000000020');
INSERT INTO "payee_categories" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000013','00000000-0000-4000-8000-000000000021');
CREATE TABLE payee_defaults (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	payee_id TEXT NOT NULL, 
	direction TEXT NOT NULL, 
	account_id TEXT, 
	transaction_type TEXT NOT NULL, 
	category_id TEXT NOT NULL, 
	layout_type TEXT NOT NULL, 
	is_active INTEGER NOT NULL, 
	created_on TEXT NOT NULL, 
	PRIMARY KEY (user_id, id), 
	FOREIGN KEY(user_id, payee_id) REFERENCES payees (user_id, id), 
	FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id), 
	FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id), 
	CHECK (direction IN ('money_out', 'money_in')), 
	CHECK (transaction_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate')), 
	CHECK (layout_type IN ('expense', 'fee', 'refund', 'income', 'transfer_candidate', 'unknown')), 
	CHECK (is_active IN (0, 1)), 
	CHECK (created_on IS date(created_on)), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "payee_defaults" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000030','00000000-0000-4000-8000-000000000010','money_out',NULL,'expense','00000000-0000-4000-8000-000000000020','expense',1,'2026-12-15');
INSERT INTO "payee_defaults" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000031','00000000-0000-4000-8000-000000000010','money_out','00000000-0000-4000-8000-000000000002','fee','00000000-0000-4000-8000-000000000020','transfer_candidate',1,'2026-12-15');
INSERT INTO "payee_defaults" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000032','00000000-0000-4000-8000-000000000013','money_in',NULL,'income','00000000-0000-4000-8000-000000000022','unknown',0,'2026-12-15');
CREATE TABLE payees (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	name TEXT NOT NULL, 
	name_key TEXT NOT NULL, 
	kind TEXT NOT NULL, 
	ask_each_time INTEGER NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, merchant_type TEXT CHECK (merchant_type IS NULL OR (merchant_type <> '' AND kind IN ('merchant', 'payment_service', 'other'))), 
	PRIMARY KEY (user_id, id), 
	UNIQUE (user_id, name_key), 
	CHECK (name <> '' AND name = trim(name)), 
	CHECK (name_key <> '' AND name_key = trim(name_key)), 
	CHECK (kind IN ('merchant', 'person', 'payment_service', 'own_account', 'cash', 'other')), 
	CHECK (ask_each_time IN (0, 1)), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "payees" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000010','Éxample Pets','éxample pets','merchant',0,1,1,'pet_store');
INSERT INTO "payees" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000013','Alex Example','alex example','person',1,0,2,NULL);
CREATE TABLE rules (
	user_id TEXT NOT NULL, 
	id TEXT NOT NULL, 
	name TEXT NOT NULL, 
	name_key TEXT NOT NULL, 
	account_id TEXT, 
	conditions TEXT NOT NULL, 
	category_id TEXT NOT NULL, 
	priority TEXT NOT NULL, 
	mode TEXT NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	PRIMARY KEY (user_id, id), 
	UNIQUE (user_id, name_key), 
	FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id), 
	FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id), 
	CHECK (name <> '' AND name = trim(name)), 
	CHECK (name_key <> '' AND name_key = trim(name_key)), 
	CHECK (json_valid(conditions) AND json_type(conditions) = 'array'), 
	CHECK (priority IN ('high', 'normal', 'low')), 
	CHECK (mode IN ('suggest', 'automatic')), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "rules" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-0000000000f1','Éxample small purchases','éxample small purchases',NULL,'[{"field":"merchant_type","values":["pet_store"]},{"field":"payee","values":["00000000-0000-4000-8000-000000000010"]},{"field":"expense_amount","op":"lt","currency":"CAD","value":"15.00"}]','00000000-0000-4000-8000-000000000020','high','automatic',1,2);
INSERT INTO "rules" VALUES('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-0000000000f2','Example old rule','example old rule','00000000-0000-4000-8000-000000000002','[{"field":"cleaned_text","op":"contains","values":["éxample","pets"]},{"field":"date","op":"between","value":"2026-01-01","upper":"2026-12-31"}]','00000000-0000-4000-8000-000000000020','normal','suggest',0,1);
CREATE TABLE target_profile_versions (
	user_id TEXT NOT NULL, 
	"key" TEXT NOT NULL, 
	version INTEGER NOT NULL, 
	definition TEXT NOT NULL, 
	PRIMARY KEY (user_id, "key", version), 
	FOREIGN KEY(user_id, "key") REFERENCES target_profiles (user_id, "key"), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	CHECK (version >= 1), 
	CHECK (json_valid(definition) AND json_type(definition) = 'object')
)
 STRICT

;
INSERT INTO "target_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-budget',1,'{"schema_version":1,"key":"example-budget","program":"Éxample Budget","tested_versions":[],"format":"csv","options":{"date_format":"DD.MM.YYYY","accounts_per_file":"many","money_out":"negative","decimal_character":",","category_style":{"separator":" > ","replace":{"&":"and"}},"delimiter":";","columns":[{"name":"Tag","content":"date"},{"name":"Konto","content":"account"},{"name":"Name","content":"payee"},{"name":"Betrag","content":"amount"},{"name":"Kategorie","content":"category"}]},"capabilities":{"categories":true,"linked_transfers":"none","duplicates":"none","account_names":"exact"},"hints":{"import_steps":["An invented step."],"import_notes":[]}}');
INSERT INTO "target_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-budget',2,'{"schema_version":1,"key":"example-budget","program":"Example Budget","tested_versions":[],"format":"csv","options":{"date_format":"DD.MM.YYYY","accounts_per_file":"many","money_out":"negative","decimal_character":",","category_style":{"separator":" > ","replace":{"&":"and"}},"delimiter":";","columns":[{"name":"Tag","content":"date"},{"name":"Konto","content":"account"},{"name":"Name","content":"payee"},{"name":"Betrag","content":"amount"},{"name":"Kategorie","content":"category"}]},"capabilities":{"categories":true,"linked_transfers":"none","duplicates":"none","account_names":"exact"},"hints":{"import_steps":["An invented step."],"import_notes":[]}}');
INSERT INTO "target_profile_versions" VALUES('00000000-0000-4000-8000-000000000001','example-old',1,'{"schema_version":1,"key":"example-old","program":"Example Old","tested_versions":[],"format":"csv","options":{"date_format":"DD.MM.YYYY","accounts_per_file":"many","money_out":"negative","decimal_character":",","category_style":{"separator":" > ","replace":{"&":"and"}},"delimiter":";","columns":[{"name":"Tag","content":"date"},{"name":"Konto","content":"account"},{"name":"Name","content":"payee"},{"name":"Betrag","content":"amount"},{"name":"Kategorie","content":"category"}]},"capabilities":{"categories":true,"linked_transfers":"none","duplicates":"none","account_names":"exact"},"hints":{"import_steps":["An invented step."],"import_notes":[]}}');
CREATE TABLE target_profiles (
	user_id TEXT NOT NULL, 
	"key" TEXT NOT NULL, 
	program TEXT NOT NULL, 
	program_key TEXT NOT NULL, 
	format TEXT NOT NULL, 
	is_active INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	PRIMARY KEY (user_id, "key"), 
	UNIQUE (user_id, program_key, format), 
	CHECK (key GLOB '[a-z0-9]*' AND key NOT GLOB '*[^a-z0-9-]*'), 
	CHECK (program <> '' AND program = trim(program)), 
	CHECK (program_key <> '' AND program_key = trim(program_key)), 
	CHECK (format GLOB '[a-z0-9]*' AND format NOT GLOB '*[^a-z0-9]*'), 
	CHECK (is_active IN (0, 1)), 
	CHECK (revision >= 1), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)
 STRICT

;
INSERT INTO "target_profiles" VALUES('00000000-0000-4000-8000-000000000001','example-budget','Example Budget','example budget','csv',1,2);
INSERT INTO "target_profiles" VALUES('00000000-0000-4000-8000-000000000001','example-old','Example Old','example old','csv',0,2);
CREATE TABLE users (
	id TEXT NOT NULL, preferences_revision INTEGER DEFAULT 1 NOT NULL CHECK (preferences_revision >= 1), bank_categories_revision INTEGER DEFAULT 1 NOT NULL CHECK (bank_categories_revision >= 1), 
	PRIMARY KEY (id)
)
 STRICT

;
INSERT INTO "users" VALUES('00000000-0000-4000-8000-000000000001',2,3);
CREATE TRIGGER accounts_keep_reference_key BEFORE UPDATE OF reference_key ON accounts WHEN new.reference_key <> old.reference_key BEGIN SELECT RAISE(ABORT, 'The reference key of an account never changes.'); END;
CREATE TRIGGER import_profiles_keep_key BEFORE UPDATE OF user_id, key ON import_profiles WHEN new.key <> old.key OR new.user_id <> old.user_id BEGIN SELECT RAISE(ABORT, 'The key of a layout never changes.'); END;
CREATE TRIGGER import_profile_versions_never_change BEFORE UPDATE ON import_profile_versions BEGIN SELECT RAISE(ABORT, 'A saved version of a layout never changes.'); END;
CREATE UNIQUE INDEX categories_main_name ON categories (user_id, name_key) WHERE parent_id IS NULL;
CREATE UNIQUE INDEX categories_child_name ON categories (user_id, parent_id, name_key) WHERE parent_id IS NOT NULL;
CREATE UNIQUE INDEX payee_defaults_all_accounts ON payee_defaults (user_id, payee_id, direction) WHERE account_id IS NULL;
CREATE UNIQUE INDEX payee_defaults_one_account ON payee_defaults (user_id, payee_id, direction, account_id) WHERE account_id IS NOT NULL;
CREATE TRIGGER import_profiles_keep_kind BEFORE UPDATE OF kind ON import_profiles WHEN new.kind <> old.kind BEGIN SELECT RAISE(ABORT, 'The kind of a layout never changes.'); END;
CREATE TRIGGER target_profiles_keep_key BEFORE UPDATE OF user_id, key, format ON target_profiles WHEN new.key <> old.key OR new.user_id <> old.user_id OR new.format <> old.format BEGIN SELECT RAISE(ABORT, 'The key and format of a target profile never change.'); END;
CREATE TRIGGER target_profile_versions_never_change BEFORE UPDATE ON target_profile_versions BEGIN SELECT RAISE(ABORT, 'A saved version of a target profile never changes.'); END;
COMMIT;
