CREATE DATABASE IF NOT EXISTS assemble_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE assemble_db;

-- The API creates parliament_project_data_<project_id> at runtime. Each table
-- stores that project's project, vote-session, and ballot records.

CREATE TABLE IF NOT EXISTS parliament_members (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    position VARCHAR(120) NOT NULL DEFAULT '',
    district VARCHAR(120) NOT NULL DEFAULT '',
    image VARCHAR(500) NOT NULL DEFAULT '',
    bio TEXT NOT NULL,
    social JSON NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_projects (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    project_number VARCHAR(50) NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    submitted_by VARCHAR(120) NOT NULL DEFAULT '',
    status ENUM(
        'draft', 'submitted', 'under_review', 'approved',
        'rejected', 'withdrawn'
    ) NOT NULL DEFAULT 'submitted',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_parliament_project_title (title)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_member_faces (
    member_id INT NOT NULL PRIMARY KEY,
    face_descriptor MEDIUMTEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_member_face_member FOREIGN KEY (member_id)
        REFERENCES parliament_members (id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_member_face_images (
    member_id INT NOT NULL PRIMARY KEY,
    encrypted_image LONGBLOB NOT NULL,
    image_hash CHAR(64) NOT NULL,
    media_type VARCHAR(40) NOT NULL DEFAULT 'image/jpeg',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_member_face_image_member FOREIGN KEY (member_id)
        REFERENCES parliament_members (id) ON DELETE CASCADE
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_face_enrollment_requests (
    request_id VARCHAR(36) NOT NULL PRIMARY KEY,
    image_hash CHAR(64) NOT NULL UNIQUE,
    encrypted_image MEDIUMBLOB NOT NULL,
    profile JSON NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_votes (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    project_id INT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    status ENUM('draft', 'active', 'closed') NOT NULL DEFAULT 'draft',
    created_by VARCHAR(120) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_parliament_vote_project (project_id),
    CONSTRAINT fk_parliament_vote_project FOREIGN KEY (project_id)
        REFERENCES parliament_projects (id) ON DELETE RESTRICT
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS parliament_ballots (
    id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    vote_id INT NOT NULL,
    member_id INT NOT NULL,
    choice ENUM('yes', 'no', 'abstain') NOT NULL,
    cast_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_parliament_ballot_voter (vote_id, member_id),
    CONSTRAINT fk_parliament_ballot_vote FOREIGN KEY (vote_id)
        REFERENCES parliament_votes (id) ON DELETE CASCADE,
    CONSTRAINT fk_parliament_ballot_member FOREIGN KEY (member_id)
        REFERENCES parliament_members (id) ON DELETE RESTRICT
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
