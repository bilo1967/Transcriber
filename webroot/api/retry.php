<?php
require_once dirname(__DIR__) . '/config.inc.php';
session_start();

verifyCsrfToken(); // Verifica token CSRF

if (!isset($_SESSION['user'])) {
    http_response_code(401);
    header('Content-Type: application/json');
    echo json_encode(['error' => 'Unauthorized']);
    exit;
}

$input = json_decode(file_get_contents('php://input'), true);
if (!$input || !isset($input['task_id'])) {
    http_response_code(400);
    header('Content-Type: application/json');
    echo json_encode(['error' => 'Missing task_id']);
    exit;
}

$task_id = $input['task_id'];
$user = $_SESSION['user'];

$db = getDB();

try {
    $db->exec('BEGIN IMMEDIATE');

    $stmt = $db->prepare('SELECT status FROM tasks WHERE id = :id AND user_id = :user AND status != "deleted"');
    $stmt->bindValue(':id', $task_id);
    $stmt->bindValue(':user', $user);
    $res = $stmt->execute();
    $task = $res->fetchArray(SQLITE3_ASSOC);
    if (!$task) {
        $db->exec('ROLLBACK');
        http_response_code(404);
        header('Content-Type: application/json');
        echo json_encode(['error' => 'Task not found']);
        exit;
    }
    if ($task['status'] !== 'processing') {
        $db->exec('ROLLBACK');
        http_response_code(400);
        header('Content-Type: application/json');
        echo json_encode(['error' => 'Task is not in processing state']);
        exit;
    }

    $update = $db->prepare('UPDATE tasks SET status = "pending", started_at = NULL, error = NULL WHERE id = :id');
    $update->bindValue(':id', $task_id);
    $update->execute();
    $db->exec('COMMIT');

} catch (Throwable $e) {
    // In caso di errori, rollback
    @$db->exec('ROLLBACK');
    http_response_code(500);
    die(json_encode(['error' => $e->getMessage()]));
}


header('Content-Type: application/json');
echo json_encode(['ok' => true]);
