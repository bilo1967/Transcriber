<?php

require_once __DIR__ . '/lib/ldap_auth.inc.php';
require_once __DIR__ . '/lib/envloader.php';

// I dati privati sono salvati nel file data/.env
// La directory è protetta via .htaccess dall'accesso diretto
EnvLoader::load(__DIR__ . '/data/.env');

// Directory dati e database dell'applicazione
$CONFIG['DATA_DIR']       = __DIR__ . '/data';
$CONFIG['DB_PATH']        = $CONFIG['DATA_DIR'] . '/datadb.db';

// API key usata dal worker per chiamare dequeue.php, webhook.php, download.php
$CONFIG['WORKER_API_KEY'] = getenv('WORKER_API_KEY');

// Gestione dei task
$CONFIG['TASK_TIMEOUT']   = 600;    // secondi dopo i quali un task 'processing' si considera perso
$CONFIG['POLL_INTERVAL']  = 5;      // secondi tra un refresh e l'altro della lista task
$CONFIG['PURGE_DAYS']     = 7;      // elimina task completati più vecchi di N giorni
$CONFIG['UPLOAD_TIMEOUT'] = 1200;   // tempo massimo per il caricamento di un file sul server

// Controllo captcha ed endpoint di verifica di cap.js
$CONFIG['CAP_JS']          = true;
$CONFIG['CAP_JS_ENDPOINT'] = 'https://capjs.ditlab.it/cap/';

// Estensioni permesse nel file di risultato
$CONFIG['ALLOWED_RESULT_EXTENSIONS'] = ['zip', 'mp3', 'weba', 'm4a', 'wav', 'json', 'txt']; 



// Autenticazione esterna (da personalizzare)
function ext_auth($username, $password) {

    $DSA_SERVER = getenv('DSA_SERVER');
    $DSA_DOMAINS = explode(":", getenv('DSA_DOMAINS'));

    global $CONFIG;
    return ldapAuth($username, $password, $DSA_SERVER, $DSA_DOMAINS);
}

// Funzione di autenticazione principale
function authenticate($username, $password) {

    $db = getDB();

    $stmt = $db->prepare('SELECT username, password_hash, is_local, expires_at FROM users WHERE username = :username');
    $stmt->bindValue(':username', $username);
    $res = $stmt->execute();
    $user = $res->fetchArray(SQLITE3_ASSOC);
    
    if (!$user) {
        return false; // Utente non esiste
    }
    
    // Verifica scadenza
    if ($user['expires_at'] !== null && $user['expires_at'] != -1 && $user['expires_at'] < time()) {
        return false; // Account scaduto
    }
    
    // Autenticazione in base al tipo
    if ($user['is_local']) {
        // Utente locale: verifica password hash
        return password_verify($password, $user['password_hash']);
    } else {
        // Utente esterno: chiama la funzione ext_auth
        return ext_auth($username, $password);
    }
}

// Connessione SQLite (WAL mode per miglior concorrenza)
function getDB() {

    global $CONFIG;

    $db = new SQLite3($CONFIG['DB_PATH']);
    $db->exec('PRAGMA journal_mode=WAL;');
    $db->exec('PRAGMA busy_timeout = 5000;');
    return $db;
}

function _isAdmin($username) {
    $db = getDB();
    $result = $db->querySingle("SELECT is_admin FROM users WHERE username = '$username'");
    return (bool)$result;
}

function isAdmin($username) {
    $db = getDB();
    $stmt = $db->prepare('SELECT is_admin FROM users WHERE username = :username');
    $stmt->bindValue(':username', $username, SQLITE3_TEXT);
    $result = $stmt->execute();
    $row = $result->fetchArray(SQLITE3_ASSOC);
    return $row ? (bool)$row['is_admin'] : false;
}


function getApiKeyFromRequest() {
    if (isset($_SERVER['HTTP_X_API_KEY'])) {
        return $_SERVER['HTTP_X_API_KEY'];
    }
    $headers = function_exists('getallheaders') ? getallheaders() : [];
    if (isset($headers['X-API-Key'])) {
        return $headers['X-API-Key'];
    }
    if (isset($headers['X-Api-Key'])) {
        return $headers['X-Api-Key'];
    }
    return null;
}

// Verifica token CSRF
function verifyCsrfToken() {

    @session_start(); // viene ignorato se la sessione è già stata avviata
    $headers = function_exists('getallheaders') ? getallheaders() : [];

    // Normalizzo le chiavi 
    $headers = array_change_key_case($headers, CASE_LOWER);

    $token = $headers['x-csrf-token'] ?? $_POST['csrf_token'] ?? null;
    if (!$token || !isset($_SESSION['csrf_token']) || !hash_equals($_SESSION['csrf_token'], $token)) {
        http_response_code(403);
        $error = json_encode([
            'error' => 'CSRF token validation failed',
            'header-csrf-token' => $token,
            'session-csrf-token' => isset($_SESSION['csrf_token']) || 'not set'
        ]);
        error_log($error);
        die($error);
    }
}


?>
