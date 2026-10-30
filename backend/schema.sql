-- Transfer Desk MySQL schema; apply versioned migrations for the application.

CREATE TABLE application_state (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE TABLE audit_events (
	id VARCHAR(32) NOT NULL, 
	time VARCHAR(40) NOT NULL, 
	request_id VARCHAR(32), 
	actor_id VARCHAR(32), 
	actor_name VARCHAR(160) NOT NULL, 
	action VARCHAR(80) NOT NULL, 
	entity_type VARCHAR(40) NOT NULL, 
	entity_id VARCHAR(100), 
	outcome VARCHAR(16) NOT NULL, 
	before_data LONGTEXT, 
	after_data LONGTEXT, 
	details LONGTEXT, 
	ip_address VARCHAR(64), 
	PRIMARY KEY (id)
)

;
CREATE INDEX ix_audit_time ON audit_events (time);

CREATE TABLE companies (
	id VARCHAR(32) NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	legal_name VARCHAR(200), 
	aliases TEXT NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	pause_reason VARCHAR(500), 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
)

;

CREATE TABLE imports (
	id VARCHAR(32) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	data LONGTEXT NOT NULL, 
	PRIMARY KEY (id)
)

;

CREATE TABLE request_logs (
	id VARCHAR(32) NOT NULL, 
	time VARCHAR(40) NOT NULL, 
	method VARCHAR(12) NOT NULL, 
	route VARCHAR(200) NOT NULL, 
	status INTEGER NOT NULL, 
	duration_ms INTEGER NOT NULL, 
	actor_id VARCHAR(32), 
	ip_address VARCHAR(64), 
	PRIMARY KEY (id)
)

;

CREATE TABLE users (
	id VARCHAR(32) NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	display_name VARCHAR(160) NOT NULL, 
	password_hash VARCHAR(300) NOT NULL, 
	`role` VARCHAR(16) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
)

;

CREATE TABLE bank_accounts (
	id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	bank_name VARCHAR(160) NOT NULL, 
	last_four VARCHAR(4) NOT NULL, 
	account_type VARCHAR(16) NOT NULL, 
	currency VARCHAR(3), 
	ownership_verified BOOL NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	pause_reason VARCHAR(500), 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_company_bank_suffix UNIQUE (company_id, last_four), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE runs (
	id VARCHAR(32) NOT NULL, 
	import_id VARCHAR(32) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	config LONGTEXT NOT NULL, 
	error TEXT, 
	result_path TEXT, 
	attempts INTEGER NOT NULL DEFAULT '0', 
	result_data LONGTEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES imports (id)
)

;
CREATE INDEX ix_runs_status ON runs (status, created);

CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	expires VARCHAR(40) NOT NULL, 
	revoked BOOL NOT NULL, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE TABLE match_candidates (
	run_id VARCHAR(32) NOT NULL, 
	id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	counterpart_id VARCHAR(32), 
	kind VARCHAR(20) NOT NULL, 
	status VARCHAR(60) NOT NULL, 
	score INTEGER NOT NULL, 
	data LONGTEXT NOT NULL, 
	PRIMARY KEY (run_id, id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_candidate_source ON match_candidates (run_id, source_id);

CREATE TABLE review_history (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	run_id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	data LONGTEXT NOT NULL, 
	time VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

CREATE TABLE reviews (
	run_id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	candidate_id VARCHAR(32) NOT NULL, 
	counterpart_id VARCHAR(32), 
	decision VARCHAR(40) NOT NULL, 
	note TEXT NOT NULL, 
	time VARCHAR(40) NOT NULL, 
	version INTEGER NOT NULL, 
	PRIMARY KEY (run_id, source_id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

CREATE TABLE transaction_observations (
	run_id VARCHAR(32) NOT NULL, 
	id VARCHAR(32) NOT NULL, 
	company_code VARCHAR(80) NOT NULL, 
	account VARCHAR(100) NOT NULL, 
	date VARCHAR(10) NOT NULL, 
	cents BIGINT NOT NULL, 
	origin VARCHAR(60) NOT NULL, 
	data LONGTEXT NOT NULL, 
	PRIMARY KEY (run_id, id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

CREATE TABLE uploaded_files (
	id VARCHAR(32) NOT NULL, 
	import_id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32), 
	bank_account_id VARCHAR(32), 
	filename VARCHAR(255) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	byte_count BIGINT NOT NULL, 
	content LONGBLOB NOT NULL, 
	details LONGTEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES imports (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id)
)

;
