<?php
require_once dirname(__DIR__) . '/config.inc.php';

error_log("webhook.php invoked at " . date('Y-m-d H:i:s'));

$apiKey = getApiKeyFromRequest();
if (!$apiKey || $apiKey !== $CONFIG['WORKER_API_KEY']) {
    error_log("Unauthorized - bad API key");
    http_response_code(401);
    die('Unauthorized');
}

// Supporto solo multipart/form-data (nuovo protocollo)
if (empty($_POST['task_id'])) {
    error_log("Missing task_id in POST");
    http_response_code(400);
    die('Missing task_id');
}

$task_id   = $_POST['task_id'];
$status    = $_POST['status'] ?? 'completed';
$task_type = $_POST['task_type'] ?? 'transcription';
$ext       = $_POST['result_file_ext'] ?? 'zip';
$errorMsg  = $_POST['error'] ?? null;
$procTime  = $_POST['processing_time'] ?? null;

error_log("Processing task_id: $task_id, status: $status");

$db = getDB();

try {
    $db->exec('BEGIN IMMEDIATE');
    
    // Recupera user_id
    $stmt = $db->prepare('SELECT user_id FROM tasks WHERE id = :id');
    $stmt->bindValue(':id', $task_id);
    $res = $stmt->execute();
    $task = $res->fetchArray(SQLITE3_ASSOC);
    if (!$task) {
        $db->exec('ROLLBACK');
        error_log("Task $task_id not found");
        http_response_code(404);
        die('Task not found');
    }
    $user = $task['user_id'];

    $result_file_rel = null;
    
    // Verifiche di sicurezza sul tipo di file col risultato
    $allowed_extensions = $CONFIG['ALLOWED_RESULT_EXTENSIONS'];
    if (!in_array($ext, $allowed_extensions, true)) {
        $db->exec('ROLLBACK');
        http_response_code(400);
        die('Invalid file extension');
    }

    // Gestione file risultato (solo se completato e senza errori)
    if ($status === 'completed' && empty($errorMsg) && isset($_FILES['result_file'])) {
        $uploadedFile = $_FILES['result_file'];
        if ($uploadedFile['error'] !== UPLOAD_ERR_OK) {
            error_log("Upload error code: " . $uploadedFile['error']);
            $db->exec('ROLLBACK');
            http_response_code(500);
            die('File upload error');
        }

        $userResultDir = $CONFIG['DATA_DIR'] . "/users/$user/results";
        if (!is_dir($userResultDir)) {
            mkdir($userResultDir, 0755, true);
        }
        $userResultDir = realpath($userResultDir);


        $filename = basename("${task_id}.${ext}");
        $filepath = "${userResultDir}/${filename}";
        

        // Sposta il file caricato nella destinazione finale
        if (!move_uploaded_file($uploadedFile['tmp_name'], $filepath)) {
            error_log("Failed to move uploaded file to $filepath");
            $db->exec('ROLLBACK');
            http_response_code(500);
            die('Failed to save result file');
        }

        $result_file_rel = "results/$filename";
        error_log("Saved result file $filepath");
    }

    // Aggiorna il database
    $update = $db->prepare('UPDATE tasks SET status = :status, completed_at = :completed, processing_time = :time, result_file = :res, error = :err WHERE id = :id');
    $update->bindValue(':status', $status);
    $update->bindValue(':completed', time());
    $update->bindValue(':time', $procTime);
    $update->bindValue(':res', $result_file_rel);
    $update->bindValue(':err', $errorMsg);
    $update->bindValue(':id', $task_id);
    $update->execute();

    $db->exec('COMMIT');
    error_log("Task $task_id updated successfully");
    echo json_encode(['ok' => true]);

} catch (Throwable $e) {
    @$db->exec('ROLLBACK');
    error_log("Transaction error: " . $e->getMessage());
    http_response_code(500);
    die(json_encode(['error' => $e->getMessage()]));
}
