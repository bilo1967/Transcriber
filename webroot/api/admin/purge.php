<?php
require_once dirname(__DIR__, 2) . '/config.inc.php';
session_start();


if (!isset($_SESSION['user']) || !isAdmin($_SESSION['user'])) {
    http_response_code(403);
    die(json_encode(['error' => 'Forbidden']));
}

$db = getDB();
$purge_days = $CONFIG['PURGE_DAYS'];
$cutoff = time() - ($purge_days * 86400);

$dry_run = isset($_GET['dry_run']);

if (! $dry_run) {
    verifyCsrfToken(); // Verifica token CSRF
}

// Seleziona solo i completed vecchi
$stmt = $db->prepare("SELECT id, user_id, filename, result_file FROM tasks 
    WHERE (status = 'completed' OR status = 'deleted') AND created_at < :cutoff");
$stmt->bindValue(':cutoff', $cutoff, SQLITE3_INTEGER);
$res = $stmt->execute();

$tasks = [];
while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
    $tasks[] = $row;
}

if ($dry_run) {
    header('Content-Type: application/json');
    echo json_encode(['count' => count($tasks)]);
    exit;
}

// Hard delete: elimina file e record
$deleted = 0;
$db->exec('BEGIN IMMEDIATE');
foreach ($tasks as $t) {
    // Cancella file originale
    if (!empty($t['filename']) && file_exists($t['filename'])) {
        @unlink($t['filename']);
    }
    // Cancella file risultato
    if (!empty($t['result_file'])) {
        $resPath = $CONFIG['DATA_DIR'] . "/users/{$t['user_id']}/{$t['result_file']}";
        if (file_exists($resPath)) {
            @unlink($resPath);
        }
    }
    // Elimina record
    $del = $db->prepare('DELETE FROM tasks WHERE id = :id');
    $del->bindValue(':id', $t['id']);
    $del->execute();
    $deleted++;
}
$db->exec('COMMIT');

header('Content-Type: application/json');
echo json_encode(['deleted' => $deleted]);