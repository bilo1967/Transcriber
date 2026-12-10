<?php
require_once 'config.inc.php';
require_once 'lib/common.php';

session_start();
// Genera o recupera il token CSRF
if (!isset($_SESSION['csrf_token'])) {
    $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
}
$csrf_token = $_SESSION['csrf_token'];


if (!isset($_SESSION['user']) || !isAdmin($_SESSION['user'])) {
    header('Location: index.php');
    exit;
}

//$template = file_get_contents('tpl/admin.tpl');

echo renderTemplate('tpl/admin.tpl', [
    'user' => htmlspecialchars($_SESSION['user']),
    'purge_days' => $CONFIG['PURGE_DAYS'],
    'csrf_token' => $csrf_token,
]);

//echo str_replace('{{user}}', htmlspecialchars($_SESSION['user']), $template);
//echo str_replace('{{purge_days}}', $CONFIG['PURGE_DAYS'], $template);
