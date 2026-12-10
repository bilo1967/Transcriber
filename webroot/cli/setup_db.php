#!/usr/bin/env php
<?php
/**
 * Script per inizializzare il database SQLite
 * Eseguire da riga di comando: php setup_db.php
 */

require_once dirname(__FILE__) . '/../config.inc.php';

// Crea la directory data se non esiste
if (!is_dir($CONFIG['DATA_DIR'])) {
    mkdir($CONFIG['DATA_DIR'], 0755, true);
    echo "✅ Directory " . $CONFIG['DATA_DIR'] . " creata\n";
}

$db = getDB();

// Crea tabella tasks
$sql = "
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    task_type TEXT,
    task_options TEXT,
    filename TEXT,
    original_name TEXT,
    status TEXT CHECK(status IN ('pending','processing','completed','failed','deleted')) DEFAULT 'pending',
    created_at INTEGER NOT NULL,
    started_at INTEGER,
    completed_at INTEGER,
    result_file TEXT,
    result_metadata TEXT,
    processing_time REAL,
    duration REAL,
    error TEXT,
    file_size INTEGER,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_user_status ON tasks(user_id, status);
CREATE INDEX IF NOT EXISTS idx_pending ON tasks(status, created_at);
CREATE INDEX IF NOT EXISTS idx_user_created ON tasks(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    password_hash TEXT,
    is_admin INTEGER DEFAULT 0,
    is_local INTEGER DEFAULT 0,
    expires_at INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_users_expires ON users(expires_at);
";

try {
    $db->exec($sql);
    echo "✅ Tabelle create con successo\n";
    
    // Verifica
    $result = $db->query("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'");
    if ($result->fetchArray()) {
        echo "✅ Tabella 'tasks' verificata\n";
    }
    $result = $db->query("SELECT name FROM sqlite_master WHERE type='table' AND name='users'");
    if ($result->fetchArray()) {
        echo "✅ Tabella 'users' verificata\n";
    }
    
    // Mostra schema
    $schema = $db->query("PRAGMA table_info(tasks)");
    echo "\nSchema della tabella tasks:\n";
    echo str_repeat('-', 50) . "\n";
    while ($col = $schema->fetchArray(SQLITE3_ASSOC)) {
        echo sprintf("  %-20s %-15s %s\n", 
            $col['name'], 
            $col['type'], 
            $col['notnull'] ? 'NOT NULL' : ''
        );
    }
    $schema = $db->query("PRAGMA table_info(users)");
    echo "\nSchema della tabella users:\n";
    echo str_repeat('-', 50) . "\n";
    while ($col = $schema->fetchArray(SQLITE3_ASSOC)) {
        echo sprintf("  %-20s %-15s %s\n", 
            $col['name'], 
            $col['type'], 
            $col['notnull'] ? 'NOT NULL' : ''
        );
    }
    
} catch (Exception $e) {
    echo "❌ Errore: " . $e->getMessage() . "\n";
    exit(1);
}

echo "\nSetup completato!\n";
