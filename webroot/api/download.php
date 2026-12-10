<?php
require_once dirname(__DIR__) . '/config.inc.php';

$apiKey = getApiKeyFromRequest();
if (!$apiKey || $apiKey !== $CONFIG['WORKER_API_KEY']) {
    http_response_code(401);
    die('Unauthorized');
}

if (!isset($_GET['task_id'])) {
    http_response_code(400);
    die('Missing task_id');
}
$task_id = $_GET['task_id'];

$db = getDB();
$stmt = $db->prepare('SELECT user_id, filename, status FROM tasks WHERE id = :id');
$stmt->bindValue(':id', $task_id);
$res = $stmt->execute();
$task = $res->fetchArray(SQLITE3_ASSOC);
if (!$task) {
    http_response_code(404);
    die('Task not found');
}
if ($task['status'] !== 'processing') {
    http_response_code(403);
    die('Task not in processing state');
}

$filepath = $task['filename'];
if (!file_exists($filepath)) {
    http_response_code(404);
    die('File not found');
}

// Imposta gli header per il download
header('Content-Type: application/octet-stream');
header('Content-Disposition: attachment; filename="' . basename($filepath) . '"');
header('Content-Length: ' . filesize($filepath));
readfile($filepath);
