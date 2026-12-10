<?php
require_once dirname(__DIR__) . '/config.inc.php';
session_start();

verifyCsrfToken(); // Verifica token CSRF

if (!isset($_SESSION['user'])) {
    http_response_code(401);
    die(json_encode(['error' => 'Unauthorized']));
}

$input = json_decode(file_get_contents('php://input'), true);
if (!$input || empty($input['task_id'])) {
    http_response_code(400);
    die(json_encode(['error' => 'Missing task_id']));
}

$user = $_SESSION['user'];
$task_id = $input['task_id'];

$db = getDB();

try {
    $db->exec('BEGIN IMMEDIATE');

    // Verifica proprietà e recupera dati per cancellazione file
    $stmt = $db->prepare('SELECT user_id, filename, result_file, status FROM tasks WHERE id = :id');
    $stmt->bindValue(':id', $task_id);
    $res = $stmt->execute();
    $task = $res->fetchArray(SQLITE3_ASSOC);

    if (!$task || $task['user_id'] !== $user) {
        $db->exec('ROLLBACK');
        http_response_code(403);
        die(json_encode(['error' => 'Forbidden']));
    }

    if ($task['status'] === 'deleted') {
        $db->exec('ROLLBACK');
        header('Content-Type: application/json');
        echo json_encode(['ok' => true, 'already_deleted' => true]);
        exit;
    }

    // Soft delete: oscura nomi file e imposta stato 'deleted'
    $update = $db->prepare('UPDATE tasks 
        SET status = "deleted", 
            filename = "deleted", 
            original_name = NULL, 
            result_file = NULL
        WHERE 
            id = :id');  // tolto 'AND status != "processing"' perché non abbiamo lo stato timed-out

    $update->bindValue(':id', $task_id);
    $update->execute();
    $db->exec('COMMIT');

/*
    // Cancella file fisici, solo se il soft delete è riuscito
    if (!empty($task['filename']) && file_exists($task['filename'])) {
        @unlink($task['filename']);
    }
    if (!empty($task['result_file'])) {
        $resultPath = $CONFIG['DATA_DIR'] . "/users/$user/" . $task['result_file'];
        if (file_exists($resultPath)) {
            @unlink($resultPath);
        }
    }
*/

    // Cancella originale e risultato, con verifica che i path
    // siano effettivamente all'interno della directory dati
    $dataDir = realpath($CONFIG['DATA_DIR']);
    if ($dataDir === false) {
        $dataDir = $CONFIG['DATA_DIR']; // fallback, ma realpath dovrebbe funzionare
    }

    // Cancellazione del file originale (filename)
    if (!empty($task['filename']) && file_exists($task['filename'])) {
        $filePath = realpath($task['filename']);

        if ($filePath !== false && strpos($filePath, $dataDir) === 0) {
            @unlink($filePath);
        }
    }

    // Cancellazione del file risultato (result_file)
    if (!empty($task['result_file'])) {
        $resultPath = $CONFIG['DATA_DIR'] . "/users/$user/" . $task['result_file'];
        $resolvedPath = realpath($resultPath);

        $userDir = realpath($CONFIG['DATA_DIR'] . "/users/$user");
        if ($resolvedPath !== false && $userDir !== false && strpos($resolvedPath, $userDir) === 0) {
            @unlink($resolvedPath);
        }
    }


    header('Content-Type: application/json');
    echo json_encode(['ok' => true]);

} catch (Throwable $e) {

    // In caso di errori, rollback
    @$db->exec('ROLLBACK');
    http_response_code(500);
    die(json_encode(['error' => $e->getMessage()]));
}
