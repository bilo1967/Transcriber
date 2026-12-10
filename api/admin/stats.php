<?php

require_once dirname(__DIR__, 2) . '/config.inc.php';

session_start();

if (!isset($_SESSION['user']) || !isAdmin($_SESSION['user'])) {
    http_response_code(403);
    die(json_encode(['error' => 'Forbidden']));
}

$db = getDB();

$stats = [];

// --------------------------------------------------
// Totale task
// --------------------------------------------------

$res = $db->query('SELECT COUNT(*) AS c FROM tasks');
$row = $res->fetchArray(SQLITE3_ASSOC);

$stats['total_tasks'] = (int)$row['c'];

// --------------------------------------------------
// Per stato
// --------------------------------------------------

$stats['by_status'] = [];

$res = $db->query('
    SELECT status, COUNT(*) AS c
    FROM tasks
    GROUP BY status
');

while ($row = $res->fetchArray(SQLITE3_ASSOC)) {

    $stats['by_status'][$row['status']] = (int)$row['c'];
}

// --------------------------------------------------
// Per task type
// --------------------------------------------------

$stats['by_task_type'] = [];

$res = $db->query('
    SELECT
        COALESCE(task_type, "transcription") AS task_type,
        COUNT(*) AS c
    FROM tasks
    GROUP BY task_type
');

while ($row = $res->fetchArray(SQLITE3_ASSOC)) {

    $type = $row['task_type'] ?: 'transcription';

    $stats['by_task_type'][$type] = (int)$row['c'];
}

// --------------------------------------------------
// Modelli whisper (da task_options)
// --------------------------------------------------

$modelCounts = [];

$res = $db->query('
    SELECT task_type, task_options
    FROM tasks
');

while ($row = $res->fetchArray(SQLITE3_ASSOC)) {

    $taskType = $row['task_type'] ?: 'transcription';

    if ($taskType !== 'transcription') {
        continue;
    }

    $options = json_decode($row['task_options'], true);

    if (!is_array($options)) {
        continue;
    }

    $model = trim($options['model'] ?? '');

    if ($model === '') {
        continue;
    }

    if (!isset($modelCounts[$model])) {
        $modelCounts[$model] = 0;
    }

    $modelCounts[$model]++;
}

arsort($modelCounts);

$stats['top_models'] = [];

foreach ($modelCounts as $model => $count) {

    $stats['top_models'][] = [
        'model' => $model,
        'count' => $count
    ];
}

// --------------------------------------------------
// Utilizzo per utente
// --------------------------------------------------

$stats['per_user'] = [];

$res = $db->query('
    SELECT
        user_id AS user,
        COUNT(*) AS c,
        COALESCE(AVG(processing_time), 0) AS avg_time,
        COALESCE(SUM(processing_time), 0) AS total_time
    FROM tasks
    WHERE status = "completed" or status = "deleted"
    GROUP BY user_id
    ORDER BY total_time DESC
');

while ($row = $res->fetchArray(SQLITE3_ASSOC)) {

    $stats['per_user'][] = [
        'user' => $row['user'],
        'count' => (int)$row['c'],
        'avg_time' => round((float)$row['avg_time'], 1),
        'total_time' => round((float)$row['total_time'], 1)
    ];
}

// --------------------------------------------------
// Task recenti
// --------------------------------------------------

$recent_tasks = [];

$res = $db->query('
    SELECT
        id,
        user_id,
        task_type,
        task_options,
        status,
        created_at,
        completed_at,
        duration,
        processing_time,
        file_size
    FROM tasks
    ORDER BY created_at DESC
    LIMIT 100
');

while ($row = $res->fetchArray(SQLITE3_ASSOC)) {

    if (!$row['task_type']) {
        $row['task_type'] = 'transcription';
    }
    
    $row['created_at']   = date('Y-m-d H:i:s', $row['created_at']);
    $row['completed_at'] = date('Y-m-d H:i:s', $row['completed_at']);

    $options = json_decode($row['task_options'], true);

    if (!is_array($options)) {
        $options = [];
    }

    $row['model'] = $options['model'] ?? null;
    $row['language'] = $options['language'] ?? null;

    unset($row['task_options']);

    $recent_tasks[] = $row;
}

// --------------------------------------------------

header('Content-Type: application/json');

echo json_encode([
    'stats' => $stats,
    'recent_tasks' => $recent_tasks
]);