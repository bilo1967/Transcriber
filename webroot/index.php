<?php
require_once 'config.inc.php';
require_once 'lib/common.php';
require_once __DIR__ . '/lib/transcription_models.php';
session_start();

// Genera o recupera il token CSRF
if (!isset($_SESSION['csrf_token'])) {
    $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
}
$csrf_token = $_SESSION['csrf_token'];



// Gestione login
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['username'])) {

    if ($CONFIG['CAP_JS']) {
        $you_are_human = false; 
        if (isset($_POST['cap-token'])) {
            $cap_token = $_POST['cap-token'];
            $verify_url = $CONFIG['CAP_JS_ENDPOINT'] . "verify";
            $verifyResponse = file_get_contents(
                $verify_url,
                false,
                stream_context_create(['http' => [
                    'method'  => 'POST',
                    'header'  => 'Content-Type: application/json',
                    'content' => json_encode([ 'token' => $cap_token ])
                ]])
            );
            $responseData = json_decode($verifyResponse);
            $you_are_human = $responseData->success;
        }
    } else {
        // Captcha non abilitato
        $you_are_human = true; 
    }

    if ($you_are_human) {
        if (authenticate($_POST['username'], $_POST['password'])) {
            $_SESSION['user'] = $_POST['username'];
            header('Location: index.php');
            exit;
        }
        $error = "Credenziali non valide o non autorizzate";
    } else {
        $error = "Clicca 'I am human'";
    }


    echo renderTemplate('tpl/login.tpl', [
        'error' => $error,
        'cap_js_endpoint' => $CONFIG['CAP_JS_ENDPOINT'],
    ]);
    exit;
}

// Logout
if (isset($_GET['logout'])) {
    session_destroy();
    header('Location: index.php');
    exit;
}

// Se non loggato, mostra il template di login (senza errori)
if (!isset($_SESSION['user'])) {
    echo renderTemplate('tpl/login.tpl', [
        'cap_js_endpoint' => $CONFIG['CAP_JS_ENDPOINT'],
    ]);
    exit;
}

// Utente loggato: carica il template della dashboard
$user = $_SESSION['user'];
$poll_interval = $CONFIG['POLL_INTERVAL'];
$upload_timeout = $CONFIG['UPLOAD_TIMEOUT'];
$admin_button = isAdmin($user) ? 
    '<a href="admin.php" class="btn btn-sm btn-outline-secondary me-2"><i class="bi bi-gear"></i> Admin</a>' : '';

echo renderTemplate('tpl/index.tpl', [
    'user' => htmlspecialchars($user),
    'admin_button' => $admin_button,
    'poll_interval' => $poll_interval,
    'upload_timeout' => $upload_timeout,
    'csrf_token' => $csrf_token,
    'transcription_catalog' => json_encode(transcriptionCatalog(), JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT | JSON_UNESCAPED_UNICODE),
]);

