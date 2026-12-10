<?php

require_once dirname(__DIR__) . '/config.inc.php';
session_start();



if (!isset($_SESSION['user'])) {
    http_response_code(401);
    die('Unauthorized');
}

if (!isset($_GET['task_id'])) {
    http_response_code(400);
    die('Missing task_id');
}

$task_id = $_GET['task_id'];
$user = $_SESSION['user'];

$db = getDB();
$stmt = $db->prepare('SELECT user_id, result_file FROM tasks WHERE id = :id');
$stmt->bindValue(':id', $task_id, SQLITE3_TEXT);
$res = $stmt->execute();
$task = $res->fetchArray(SQLITE3_ASSOC);

if (!$task || $task['user_id'] !== $user) {
    http_response_code(403);
    die('Forbidden');
}

if (empty($task['result_file'])) {
    http_response_code(404);
    die('Result file not found');
}



// $filePath = $CONFIG['DATA_DIR'] .// "/users/$user/" . $task['result_file'];

// Verifichiamo che il path da scaricare sia nella directory dati
$baseDir = realpath($CONFIG['DATA_DIR'] . "/users/$user/");
$filePath = realpath($baseDir . '/' . $task['result_file']);
if ($filePath === false || strpos($filePath, $baseDir) !== 0) {
    http_response_code(403);
    die('Invalid file path');
}


if (!file_exists($filePath)) {
    http_response_code(404);
    die('File not found');
}

$ext = strtolower(pathinfo($filePath, PATHINFO_EXTENSION));

switch ($ext) {
    case 'zip':
        $contentType = 'application/zip';
        break;
    case 'mp3':
        $contentType = 'audio/mpeg';
        break;
    case 'weba':
        $contentType = 'audio/webm';
        break;
    case 'm4a':
        $contentType = 'audio/mp4';
        break;
    case 'wav':
        $contentType = 'audio/wav';
        break;
    default:
        $contentType = 'application/octet-stream';
        break;
}

header('Content-Type: ' . $contentType);
header('Content-Disposition: attachment; filename="' . basename($filePath) . '"');
header('Content-Length: ' . filesize($filePath));
header('Cache-Control: private, max-age=0, must-revalidate');
header('Pragma: public');

readfile($filePath);
exit;