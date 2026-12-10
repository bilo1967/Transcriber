<?php
require_once dirname(__DIR__) . '/config.inc.php';
session_start();

header('Content-Type: application/json');

if (!isset($_SESSION['user'])) {
    http_response_code(401);
    echo json_encode(['error' => 'Unauthorized']);
    exit;
}

$user = $_SESSION['user'];
$db = getDB();
$timeout = $CONFIG['TASK_TIMEOUT'];
$now = time();


try {
    $db->exec('BEGIN IMMEDIATE');

    // Prima di tutto, recupera i task pending e verifica l'esistenza del file.
    $pendingStmt = $db->prepare('SELECT id, filename FROM tasks WHERE user_id = :user AND status = "pending"');
    $pendingStmt->bindValue(':user', $user, SQLITE3_TEXT);
    $pendingRes = $pendingStmt->execute();

    while ($row = $pendingRes->fetchArray(SQLITE3_ASSOC)) {
        if (!file_exists($row['filename'])) {
            $update = $db->prepare('UPDATE tasks SET status = "failed", error = "File originale mancante", completed_at = :now WHERE id = :id');
            $update->bindValue(':now', $now, SQLITE3_INTEGER);
            $update->bindValue(':id', $row['id'], SQLITE3_TEXT);
            $update->execute();
        }
    }
    $db->exec('COMMIT');

} catch (Throwable $e) {

    // In caso di errori, rollback
    @$db->exec('ROLLBACK');
    http_response_code(500);
    die(json_encode(['error' => $e->getMessage()]));
}

// Ora recupera tutti i task per la visualizzazione.
$stmt = $db->prepare('
    SELECT
        id,
        original_name,
        user_id,
        created_at,
        started_at,
        completed_at,
        duration,
        processing_time,
        result_file,
        result_metadata,
        file_size,
        status,
        task_type,
        task_options,
        error,
        notes
    FROM tasks
    WHERE user_id = :user
      AND status != "deleted"
    ORDER BY created_at DESC
');
$stmt->bindValue(':user', $user, SQLITE3_TEXT);
$result = $stmt->execute();

$tasks = [];
while ($row = $result->fetchArray(SQLITE3_ASSOC)) {
    $taskOptions = [];
    if (!empty($row['task_options'])) {
        $decoded = json_decode($row['task_options'], true);
        if (is_array($decoded)) {
            $taskOptions = $decoded;
        }
    }

    $resultMetadata = [];
    if (!empty($row['result_metadata'])) {
        $decoded = json_decode($row['result_metadata'], true);
        if (is_array($decoded)) {
            $resultMetadata = $decoded;
        }
    }

    $taskType = $row['task_type'] ?: 'transcription';

    $row['task_type'] = $taskType;
    $row['task_options'] = $taskOptions;
    $row['result_metadata'] = $resultMetadata;
    $row['is_stuck'] = ($row['status'] === 'processing' && $row['started_at'] && ($row['started_at'] + $timeout < $now));

    $tasks[] = $row;
}

echo json_encode(['tasks' => $tasks]);
