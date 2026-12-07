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

CREATE TABLE customers (
	notes TEXT, 
	id VARCHAR(32) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	pseudoname VARCHAR(80) NOT NULL DEFAULT '', 
	contact_name VARCHAR(160), 
	email VARCHAR(254), 
	status VARCHAR(16) NOT NULL, 
	pause_reason VARCHAR(500), 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id)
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
	must_change_password BOOL NOT NULL DEFAULT '0', 
	id VARCHAR(32) NOT NULL, 
	username VARCHAR(80) NOT NULL, 
	display_name VARCHAR(160) NOT NULL, 
	password_hash VARCHAR(300) NOT NULL, 
	email VARCHAR(254) NOT NULL DEFAULT '', 
	team_details LONGTEXT, 
	`role` VARCHAR(16) NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (username)
)

;

CREATE TABLE workspace_preferences (
	`key` VARCHAR(60) NOT NULL, 
	data LONGTEXT NOT NULL, 
	version INTEGER NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (`key`)
)

;

CREATE TABLE collaboration_notes (
	id VARCHAR(32) NOT NULL, 
	author_id VARCHAR(32) NOT NULL, 
	entity_type VARCHAR(40) NOT NULL, 
	entity_id VARCHAR(100) NOT NULL, 
	body TEXT NOT NULL, 
	mention_ids TEXT NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(author_id) REFERENCES users (id)
)

;

CREATE TABLE companies (
	id VARCHAR(32) NOT NULL, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	legal_name VARCHAR(200), 
	customer_id VARCHAR(32), 
	pseudoname VARCHAR(80) NOT NULL DEFAULT '', 
	details LONGTEXT, 
	aliases TEXT NOT NULL, 
	status VARCHAR(16) NOT NULL, 
	pause_reason VARCHAR(500), 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code), 
	FOREIGN KEY(customer_id) REFERENCES customers (id)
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
	source_system VARCHAR(40) NOT NULL DEFAULT 'FILE_UPLOAD', 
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

CREATE TABLE user_preferences (
	user_id VARCHAR(32) NOT NULL, 
	data LONGTEXT NOT NULL, 
	version INTEGER NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE TABLE bank_accounts (
	id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	bank_name VARCHAR(160) NOT NULL, 
	pseudoname VARCHAR(80) NOT NULL DEFAULT '', 
	details LONGTEXT, 
	account_number_encrypted LONGTEXT, 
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

CREATE TABLE match_candidates (
	run_id VARCHAR(32) NOT NULL, 
	id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	counterpart_id VARCHAR(32), 
	kind VARCHAR(20) NOT NULL, 
	status VARCHAR(60) NOT NULL, 
	score INTEGER NOT NULL, 
	data LONGTEXT NOT NULL, 
	source_system VARCHAR(40) NOT NULL DEFAULT 'FILE_UPLOAD', 
	PRIMARY KEY (run_id, id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;
CREATE INDEX ix_candidate_source ON match_candidates (run_id, source_id);

CREATE TABLE mention_notifications (
	id VARCHAR(32) NOT NULL, 
	note_id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	read_at VARCHAR(40), 
	archived_at VARCHAR(40), 
	PRIMARY KEY (id), 
	FOREIGN KEY(note_id) REFERENCES collaboration_notes (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE TABLE notification_rules (
	notes TEXT, 
	id VARCHAR(32) NOT NULL, 
	name VARCHAR(160) NOT NULL, 
	active BOOL NOT NULL, 
	customer_id VARCHAR(32), 
	company_id VARCHAR(32), 
	event_type VARCHAR(80) NOT NULL, 
	`condition` LONGTEXT NOT NULL, 
	recipients TEXT NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	version INTEGER NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES customers (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE pending_bridge_tokens (
	hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	session_hash VARCHAR(64) NOT NULL, 
	kind VARCHAR(12) NOT NULL, 
	scope LONGTEXT NOT NULL, 
	consumed BOOL NOT NULL, 
	expires VARCHAR(40) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (hash), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(session_hash) REFERENCES sessions (token_hash)
)

;

CREATE TABLE qbo_connections (
	company_id VARCHAR(32) NOT NULL, 
	environment VARCHAR(16) NOT NULL, 
	realm_id VARCHAR(40) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	tokens_encrypted LONGTEXT, 
	expires_at VARCHAR(40), 
	company_info LONGTEXT NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (company_id), 
	CONSTRAINT uq_qbo_realm UNIQUE (environment, realm_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE qbo_fetches (
	id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	realm_id VARCHAR(40) NOT NULL, 
	environment VARCHAR(16) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	start_date VARCHAR(10) NOT NULL, 
	end_date VARCHAR(10) NOT NULL, 
	bank_count INTEGER NOT NULL, 
	row_count INTEGER NOT NULL, 
	details LONGTEXT NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE qbo_oauth_states (
	state_hash VARCHAR(64) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	user_id VARCHAR(32) NOT NULL, 
	session_hash VARCHAR(64) NOT NULL, 
	environment VARCHAR(16) NOT NULL, 
	expires VARCHAR(40) NOT NULL, 
	consumed BOOL NOT NULL, 
	PRIMARY KEY (state_hash), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;

CREATE TABLE qbo_posting_intents (
	id VARCHAR(64) NOT NULL, 
	run_id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	approval_version INTEGER NOT NULL, 
	revision INTEGER NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	plan LONGTEXT NOT NULL, 
	approval_hash VARCHAR(64) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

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
	source_system VARCHAR(40) NOT NULL DEFAULT 'FILE_UPLOAD', 
	PRIMARY KEY (run_id, id), 
	FOREIGN KEY(run_id) REFERENCES runs (id)
)

;

CREATE TABLE notification_outbox (
	id VARCHAR(32) NOT NULL, 
	rule_id VARCHAR(32) NOT NULL, 
	event_id VARCHAR(32) NOT NULL, 
	recipients TEXT NOT NULL, 
	recipient_key VARCHAR(254) NOT NULL, 
	subject VARCHAR(200) NOT NULL, 
	html_body LONGTEXT NOT NULL, 
	text_body LONGTEXT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	attempts INTEGER NOT NULL, 
	last_error TEXT, 
	next_attempt VARCHAR(40), 
	created VARCHAR(40) NOT NULL, 
	sent_at VARCHAR(40), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_notification_rule_event_recipient UNIQUE (rule_id, event_id, recipient_key), 
	FOREIGN KEY(rule_id) REFERENCES notification_rules (id), 
	FOREIGN KEY(event_id) REFERENCES audit_events (id)
)

;

CREATE TABLE pending_bank_mappings (
	id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	bank_account_id VARCHAR(32) NOT NULL, 
	realm_id VARCHAR(40) NOT NULL, 
	qbo_bank_account_id VARCHAR(80) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_pending_realm_bank UNIQUE (realm_id, qbo_bank_account_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	UNIQUE (bank_account_id), 
	FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id)
)

;

CREATE TABLE qbo_bank_links (
	company_id VARCHAR(32) NOT NULL, 
	qbo_account_id VARCHAR(40) NOT NULL, 
	bank_account_id VARCHAR(32) NOT NULL, 
	updated VARCHAR(40) NOT NULL, 
	PRIMARY KEY (company_id, qbo_account_id), 
	CONSTRAINT uq_qbo_local_bank UNIQUE (company_id, bank_account_id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id)
)

;

CREATE TABLE qbo_posting_identities (
	id VARCHAR(64) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	bank_account_id VARCHAR(32) NOT NULL, 
	reference VARCHAR(200) NOT NULL, 
	facts LONGTEXT NOT NULL, 
	intent_id VARCHAR(64) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id), 
	FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id), 
	FOREIGN KEY(intent_id) REFERENCES qbo_posting_intents (id)
)

;

CREATE TABLE qbo_posting_operations (
	id VARCHAR(32) NOT NULL, 
	intent_id VARCHAR(64) NOT NULL, 
	revision INTEGER NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	environment VARCHAR(16) NOT NULL, 
	realm_id VARCHAR(40) NOT NULL, 
	action VARCHAR(24) NOT NULL, 
	status VARCHAR(24) NOT NULL, 
	request_id VARCHAR(36) NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	data LONGTEXT NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_posting_intent_revision_company UNIQUE (intent_id, revision, company_id), 
	CONSTRAINT uq_posting_realm_request UNIQUE (environment, realm_id, request_id), 
	FOREIGN KEY(intent_id) REFERENCES qbo_posting_intents (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE qbo_posting_source_links (
	source_key VARCHAR(64) NOT NULL, 
	intent_id VARCHAR(64) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	identity_basis VARCHAR(40) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (source_key), 
	FOREIGN KEY(intent_id) REFERENCES qbo_posting_intents (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE statement_transactions (
	import_id VARCHAR(32) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	company_code VARCHAR(80) NOT NULL, 
	account VARCHAR(100) NOT NULL, 
	bank_account_id VARCHAR(32), 
	data LONGTEXT NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (import_id, source_id), 
	FOREIGN KEY(import_id) REFERENCES imports (id), 
	FOREIGN KEY(bank_account_id) REFERENCES bank_accounts (id)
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

CREATE TABLE notification_reads (
	user_id VARCHAR(32) NOT NULL, 
	notification_id VARCHAR(32) NOT NULL, 
	read_at VARCHAR(40) NOT NULL, 
	archived_at VARCHAR(40), 
	PRIMARY KEY (user_id, notification_id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(notification_id) REFERENCES notification_outbox (id)
)

;

CREATE TABLE pending_observation_batches (
	id VARCHAR(64) NOT NULL, 
	mapping_id VARCHAR(32) NOT NULL, 
	payload_hash VARCHAR(64) NOT NULL, 
	data LONGTEXT NOT NULL, 
	created VARCHAR(40) NOT NULL,
	captured_at VARCHAR(40) NOT NULL DEFAULT '',
	PRIMARY KEY (id), 
	FOREIGN KEY(mapping_id) REFERENCES pending_bank_mappings (id)
)

;

CREATE INDEX ix_pending_latest_capture ON pending_observation_batches (mapping_id, captured_at, created);

CREATE TABLE pending_observations (
	id VARCHAR(64) NOT NULL, 
	mapping_id VARCHAR(32) NOT NULL, 
	source_pending_id VARCHAR(128) NOT NULL, 
	observation_hash VARCHAR(64) NOT NULL, 
	data LONGTEXT NOT NULL, 
	first_seen_at VARCHAR(40) NOT NULL, 
	last_seen_at VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(mapping_id) REFERENCES pending_bank_mappings (id)
)

;

CREATE TABLE qbo_posting_aliases (
	id VARCHAR(64) NOT NULL, 
	identity_id VARCHAR(64) NOT NULL, 
	source_id VARCHAR(32) NOT NULL, 
	company_id VARCHAR(32) NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(identity_id) REFERENCES qbo_posting_identities (id), 
	FOREIGN KEY(company_id) REFERENCES companies (id)
)

;

CREATE TABLE qbo_posting_attempts (
	id VARCHAR(32) NOT NULL, 
	operation_id VARCHAR(32) NOT NULL, 
	outcome VARCHAR(24) NOT NULL, 
	details LONGTEXT NOT NULL, 
	created VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(operation_id) REFERENCES qbo_posting_operations (id)
)

;

CREATE TABLE qbo_posting_realm_locks (
	id VARCHAR(64) NOT NULL, 
	operation_id VARCHAR(32) NOT NULL, 
	claim VARCHAR(32) NOT NULL, 
	expires VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(operation_id) REFERENCES qbo_posting_operations (id)
)

;

CREATE TABLE qbo_posting_receipts (
	operation_id VARCHAR(32) NOT NULL, 
	intent_id VARCHAR(64) NOT NULL, 
	environment VARCHAR(16) NOT NULL, 
	realm_id VARCHAR(40) NOT NULL, 
	entity_type VARCHAR(24) NOT NULL, 
	qbo_id VARCHAR(80) NOT NULL, 
	kind VARCHAR(24) NOT NULL, 
	data LONGTEXT NOT NULL, 
	verified_at VARCHAR(40) NOT NULL, 
	PRIMARY KEY (operation_id), 
	CONSTRAINT uq_posting_receipt_entity UNIQUE (environment, realm_id, entity_type, qbo_id), 
	FOREIGN KEY(operation_id) REFERENCES qbo_posting_operations (id), 
	FOREIGN KEY(intent_id) REFERENCES qbo_posting_intents (id)
)

;
