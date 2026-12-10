<?php

require_once dirname(__DIR__) . '/config.inc.php';

$apiKey = getApiKeyFromRequest();

if (!$apiKey || $apiKey !== $CONFIG['WORKER_API_KEY']) {

    http_response_code(401);

    die('Unauthorized');
}

$db = getDB();

try {

    $db->exec('BEGIN IMMEDIATE');

    // --------------------------------------------------
    // Estrae il prossimo task pending
    // --------------------------------------------------

    $stmt = $db->prepare('
        SELECT
            id,
            filename,
            user_id,
            task_type,
            task_options
        FROM tasks
        WHERE status = "pending"
        ORDER BY created_at
        LIMIT 1
    ');

    if (!$stmt) {
        $db->exec('ROLLBACK');
        http_response_code(500);
        die('SQL prepare error');
    }

    $res = $stmt->execute();

    $task = $res->fetchArray(SQLITE3_ASSOC);

    if (!$task) {
        $db->exec('ROLLBACK');
        http_response_code(204);
        exit;
    }

    // --------------------------------------------------
    // Marca il task come processing
    // --------------------------------------------------

    $update = $db->prepare('
        UPDATE tasks
        SET
            status = "processing",
            started_at = :start
        WHERE id = :id
    ');

    $update->bindValue(
        ':start',
        time(),
        SQLITE3_INTEGER
    );

    $update->bindValue(
        ':id',
        $task['id'],
        SQLITE3_TEXT
    );

    $update->execute();

    $db->exec('COMMIT');

} catch (Throwable $e) {

    // In caso di errori, rollback
    @$db->exec('ROLLBACK');
    http_response_code(500);
    die(json_encode(['error' => $e->getMessage()]));

}

// --------------------------------------------------
// Decodifica task_options
// --------------------------------------------------

$taskType = $task['task_type'] ?: 'transcription';

$options = json_decode(
    $task['task_options'],
    true
);

if (!is_array($options)) {
    $options = [];
}

// --------------------------------------------------
// Costruisce file_url
// --------------------------------------------------

$protocol = isset($_SERVER['HTTPS'])
    ? 'https'
    : 'http';

$file_url =
    $protocol . '://' .
    $_SERVER['HTTP_HOST'] .
    dirname($_SERVER['SCRIPT_NAME']) .
    '/download.php?task_id=' .
    urlencode($task['id']);

// --------------------------------------------------

header('Content-Type: application/json');

echo json_encode([
    'task_id' => $task['id'],
    'file_url' => $file_url,
    'user_id' => $task['user_id'],
    'task_type' => $taskType,
    'task_options' => $options
]);
