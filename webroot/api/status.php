<?php
require_once dirname(__FILE__) . '/../config.inc.php';
session_start();
if (!isset($_SESSION['user'])) { http_response_code(401); die('Unauthorized'); }
$task_id = $_GET['task_id'] ?? '';
if (!$task_id) die(json_encode(['error' => 'missing task_id']));

$db = getDB();
$stmt = $db->prepare('SELECT status, result_file, error FROM tasks WHERE id = :id AND user_id = :user');
$stmt->bindValue(':id', $task_id);
$stmt->bindValue(':user', $_SESSION['user']);
$res = $stmt->execute()->fetchArray(SQLITE3_ASSOC);
if (!$res) { http_response_code(404); die(json_encode(['error' => 'not found'])); }
echo json_encode($res);
