CREATE TABLE IF NOT EXISTS users (
    username VARCHAR(40) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    active TINYINT(1) NOT NULL DEFAULT 1,
    pv INT NOT NULL DEFAULT 1,
    email VARCHAR(254) NULL,
    notify TINYINT(1) NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (username),
    UNIQUE KEY users_email (email)
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key VARCHAR(64) NOT NULL,
    setting_value VARCHAR(255) NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (setting_key)
);

CREATE TABLE IF NOT EXISTS teams (
    id VARCHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    owner VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY teams_owner (owner)
);

CREATE TABLE IF NOT EXISTS members (
    team_id VARCHAR(32) NOT NULL,
    username VARCHAR(40) NOT NULL,
    PRIMARY KEY (team_id, username),
    KEY members_username (username)
);

CREATE TABLE IF NOT EXISTS boards (
    id VARCHAR(32) NOT NULL,
    team_id VARCHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY boards_team (team_id)
);

CREATE TABLE IF NOT EXISTS lists (
    id VARCHAR(32) NOT NULL,
    board_id VARCHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    position INT NOT NULL,
    PRIMARY KEY (id),
    KEY lists_board (board_id, position)
);

CREATE TABLE IF NOT EXISTS cards (
    id VARCHAR(32) NOT NULL,
    list_id VARCHAR(32) NOT NULL,
    board_id VARCHAR(32) NOT NULL,
    title VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    assignee VARCHAR(40) NOT NULL DEFAULT '',
    start_date VARCHAR(10) NOT NULL DEFAULT '',
    due_date VARCHAR(10) NOT NULL DEFAULT '',
    progress INT NOT NULL DEFAULT 0,
    labels VARCHAR(500) NOT NULL,
    position INT NOT NULL,
    created_by VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY cards_list (list_id, position),
    KEY cards_board (board_id),
    KEY cards_assignee (assignee)
);

CREATE TABLE IF NOT EXISTS comments (
    id VARCHAR(32) NOT NULL,
    card_id VARCHAR(32) NOT NULL,
    author VARCHAR(40) NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    KEY comments_card (card_id, created_at)
);

CREATE TABLE IF NOT EXISTS datasets (
    id VARCHAR(32) NOT NULL,
    name VARCHAR(255) NOT NULL,
    parquet_path VARCHAR(500) NOT NULL,
    total_rows BIGINT NULL,
    total_features INT NULL,
    columns_json MEDIUMTEXT NULL,
    numeric_columns_json MEDIUMTEXT NULL,
    categorical_columns_json MEDIUMTEXT NULL,
    datetime_columns_json MEDIUMTEXT NULL,
    missing_total BIGINT NULL,
    duplicates BIGINT NULL,
    memory_kb DOUBLE NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    owner VARCHAR(40) NULL,
    PRIMARY KEY (id),
    KEY datasets_owner (owner)
);

CREATE TABLE IF NOT EXISTS receptions (
    id VARCHAR(32) NOT NULL,
    lot VARCHAR(40) NOT NULL,
    material VARCHAR(100) NOT NULL,
    origin_type VARCHAR(20) NOT NULL,
    origin_name VARCHAR(200) NOT NULL DEFAULT '',
    station VARCHAR(100) NOT NULL DEFAULT '',
    pond VARCHAR(100) NOT NULL DEFAULT '',
    weight DOUBLE NOT NULL,
    unit VARCHAR(8) NOT NULL,
    weight_kg DOUBLE NOT NULL,
    containers INT NOT NULL,
    container_type VARCHAR(20) NOT NULL,
    received_at VARCHAR(16) NOT NULL,
    cert_asc VARCHAR(20) NOT NULL DEFAULT '',
    cert_bap VARCHAR(20) NOT NULL DEFAULT '',
    sulfite VARCHAR(20) NOT NULL DEFAULT '',
    contamination_free VARCHAR(20) NOT NULL DEFAULT '',
    notes VARCHAR(500) NOT NULL DEFAULT '',
    created_by VARCHAR(40) NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY receptions_lot (lot),
    KEY receptions_received (received_at)
);

CREATE TABLE IF NOT EXISTS lab_samples (
    id VARCHAR(32) NOT NULL,
    code VARCHAR(40) NOT NULL,
    method VARCHAR(30) NOT NULL,
    source_area VARCHAR(30) NOT NULL,
    reception_id VARCHAR(32) NULL,
    lot VARCHAR(40) NOT NULL,
    material VARCHAR(100) NOT NULL DEFAULT '',
    sampled_at VARCHAR(16) NOT NULL,
    delivered_by VARCHAR(60) NOT NULL DEFAULT '',
    notes VARCHAR(500) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    conclusion VARCHAR(20) NOT NULL DEFAULT '',
    created_by VARCHAR(40) NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY lab_samples_code (code),
    KEY lab_samples_method (method, status),
    KEY lab_samples_lot (lot),
    KEY lab_samples_reception (reception_id)
);

CREATE TABLE IF NOT EXISTS lab_results (
    sample_id VARCHAR(32) NOT NULL,
    data MEDIUMTEXT NOT NULL,
    computed MEDIUMTEXT NOT NULL,
    checks MEDIUMTEXT NOT NULL,
    analyst VARCHAR(60) NOT NULL DEFAULT '',
    analyzed_at VARCHAR(16) NOT NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (sample_id)
);

CREATE TABLE IF NOT EXISTS lab_events (
    id VARCHAR(32) NOT NULL,
    sample_id VARCHAR(32) NOT NULL,
    username VARCHAR(40) NOT NULL DEFAULT '',
    action VARCHAR(30) NOT NULL,
    detail VARCHAR(500) NOT NULL DEFAULT '',
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    KEY lab_events_sample (sample_id, created_at)
);

CREATE TABLE IF NOT EXISTS primary_records (
    id VARCHAR(32) NOT NULL,
    recorded_at VARCHAR(16) NOT NULL,
    lot VARCHAR(40) NOT NULL,
    production_order VARCHAR(60) NOT NULL DEFAULT '',
    shift VARCHAR(60) NOT NULL DEFAULT '',
    room VARCHAR(60) NOT NULL DEFAULT '',
    module VARCHAR(60) NOT NULL DEFAULT '',
    thermometer VARCHAR(60) NOT NULL DEFAULT '',
    analyst VARCHAR(60) NOT NULL DEFAULT '',
    product_type VARCHAR(60) NOT NULL DEFAULT '',
    size VARCHAR(60) NOT NULL DEFAULT '',
    uniformity DOUBLE NULL,
    temp_whole DOUBLE NULL,
    temp_tail DOUBLE NULL,
    temp_peeled DOUBLE NULL,
    temp_hopper DOUBLE NULL,
    temp_ambient DOUBLE NULL,
    chlorine_ppm DOUBLE NULL,
    sample_units INT NULL,
    defects_units INT NULL,
    defects_pct DOUBLE NULL,
    cert_asc VARCHAR(20) NOT NULL DEFAULT '',
    cert_bap VARCHAR(20) NOT NULL DEFAULT '',
    sulfite VARCHAR(20) NOT NULL DEFAULT '',
    contamination_free VARCHAR(20) NOT NULL DEFAULT '',
    corrective_action VARCHAR(600) NOT NULL DEFAULT '',
    observations VARCHAR(600) NOT NULL DEFAULT '',
    conclusion VARCHAR(20) NOT NULL DEFAULT '',
    created_by VARCHAR(60) NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY primary_records_time (recorded_at),
    KEY primary_records_lot (lot)
);

CREATE TABLE IF NOT EXISTS primary_defects (
    record_id VARCHAR(32) NOT NULL,
    defect VARCHAR(60) NOT NULL,
    units INT NOT NULL,
    pct DOUBLE NULL,
    max_pct DOUBLE NULL,
    PRIMARY KEY (record_id, defect)
);
