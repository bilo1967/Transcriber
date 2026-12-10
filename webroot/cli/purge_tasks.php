#!/usr/bin/env php
<?php
/**
 * Elimina i task completati o falliti più vecchi di PURGE_DAYS
 * Uso: php purge_tasks.php [--dry-run]
 *   --dry-run: mostra cosa sarebbe eliminato senza farlo
 */

require_once dirname(__DIR__) . '/config.inc.php';

$dryRun = in_array('--dry-run', $argv);
$days = $CONFIG['PURGE_DAYS'];
$cutoff = time() - ($days * 86400);

$db = getDB();

// Conta i task da eliminare
$stmt = $db->prepare('SELECT COUNT(*) as cnt FROM tasks WHERE status IN ("completed", "failed") AND completed_at < :cutoff');
$stmt->bindValue(':cutoff', $cutoff);
$res = $stmt->execute();
$row = $res->fetchArray(SQLITE3_ASSOC);
$count = $row['cnt'];

if ($count == 0) {
    echo "Nessun task da eliminare (più vecchio di $days giorni).\n";
    exit(0);
}

echo "Trovati $count task da eliminare (completati/falliti prima del " . date('Y-m-d H:i:s', $cutoff) . ")\n";

if ($dryRun) {
    echo "DRY RUN: nessuna eliminazione effettiva.\n";
    // Mostra i primi 5 task come esempio
    $stmt = $db->prepare('SELECT id, user_id, original_name, completed_at FROM tasks WHERE status IN ("completed", "failed") AND completed_at < :cutoff LIMIT 5');
    $stmt->bindValue(':cutoff', $cutoff);
    $res = $stmt->execute();
    echo "Esempi di task che verrebbero eliminati:\n";
    while ($task = $res->fetchArray(SQLITE3_ASSOC)) {
        echo "  - {$task['id']} ({$task['user_id']}) - {$task['original_name']} del " . date('Y-m-d', $task['completed_at']) . "\n";
    }
    if ($count > 5) {
        echo "  ... e altri " . ($count - 5) . " task\n";
    }
    exit(0);
}

// Eliminazione effettiva

// Elimina i file
$stmt = $db->prepare('SELECT result_file, user_id FROM tasks WHERE status IN ("completed", "failed") AND completed_at < :cutoff');
$stmt->bindValue(':cutoff', $cutoff);
$res = $stmt->execute();
while ($task = $res->fetchArray(SQLITE3_ASSOC)) {
    if ($task['result_file']) {
        $filePath = $CONFIG['DATA_DIR'] . "/users/{$task['user_id']}/{$task['result_file']}";
        if (file_exists($filePath)) {
            unlink($filePath);
            echo "Eliminato file: $filePath\n";
        }
        if (!empty($task['filename']) && file_exists($task['filename'])) {
            unlink($task['filename']);
        }        
    }
}

// Elimina i record
$db->exec('BEGIN IMMEDIATE');
$stmt = $db->prepare('DELETE FROM tasks WHERE status IN ("completed", "failed") AND completed_at < :cutoff');
$stmt->bindValue(':cutoff', $cutoff);
$stmt->execute();
$deleted = $db->changes();
$db->exec('COMMIT');

echo "Eliminati $deleted task.\n";



