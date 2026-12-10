<?php
require_once dirname(__DIR__, 2) . '/config.inc.php';
session_start();

header('Content-Type: application/json; charset=utf-8');

if (!isset($_SESSION['user']) || !isAdmin($_SESSION['user'])) {
    http_response_code(403);
    echo json_encode(['error' => 'Forbidden']);
    exit;
}

$method = $_SERVER['REQUEST_METHOD'];
// Verifica token CSRF se l'azione non modifica lo stato
if ($method !== 'GET') {
    verifyCsrfToken(); 
}


$db = getDB();

function send_error($status, $message) {
    http_response_code($status);
    echo json_encode(['error' => $message]);
    exit;
}

function normalize_username($username) {
    return trim((string)$username);
}

function validate_username($username) {
    if ($username === '') {
        return 'username vuoto';
    }
    if (strlen($username) > 190) {
        return 'username troppo lungo';
    }
    if (!preg_match('/^[A-Za-z0-9._@\-]+$/', $username)) {
        return 'username non valido';
    }
    return null;
}

function parse_expires($value) {
    if ($value === null || $value === '' || $value === 'null') {
        return null;
    }

    if (!is_string($value)) {
        send_error(400, 'Invalid expires_at');
    }

    if (!preg_match('/^\d{4}-\d{2}-\d{2}$/', $value)) {
        send_error(400, 'Invalid expires_at format');
    }

    $ts = strtotime($value . ' 23:59:59');
    if ($ts === false) {
        send_error(400, 'Invalid expires_at');
    }

    return $ts;
}

function user_exists($db, $username) {
    $stmt = $db->prepare('SELECT 1 FROM users WHERE username = :u LIMIT 1');
    $stmt->bindValue(':u', $username, SQLITE3_TEXT);
    $res = $stmt->execute();
    return (bool)$res->fetchArray(SQLITE3_NUM);
}

function insert_user($db, $username, $passwordHash, $isLocal, $isAdmin, $expires) {
    $stmt = $db->prepare('INSERT INTO users (username, password_hash, is_local, is_admin, expires_at, created_at, updated_at) VALUES (:u, :p, :loc, :adm, :exp, :now, :now)');
    $stmt->bindValue(':u', $username, SQLITE3_TEXT);

    if ($passwordHash === null) {
        $stmt->bindValue(':p', null, SQLITE3_NULL);
    } else {
        $stmt->bindValue(':p', $passwordHash, SQLITE3_TEXT);
    }

    $stmt->bindValue(':loc', $isLocal, SQLITE3_INTEGER);
    $stmt->bindValue(':adm', $isAdmin, SQLITE3_INTEGER);

    if ($expires === null) {
        $stmt->bindValue(':exp', null, SQLITE3_NULL);
    } else {
        $stmt->bindValue(':exp', $expires, SQLITE3_INTEGER);
    }

    $stmt->bindValue(':now', time(), SQLITE3_INTEGER);
    return $stmt->execute() !== false;
}

switch ($method) {
    case 'GET':
        $res = $db->query('SELECT username, is_local, is_admin, expires_at, created_at FROM users ORDER BY username');
        $users = [];
        $now = time();

        while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
            $expiresRaw = $row['expires_at'];
            $isExpired = ($expiresRaw !== null && (int)$expiresRaw !== -1 && (int)$expiresRaw < $now) ? 1 : 0;

            $row['expires_at'] = $expiresRaw ? date('Y-m-d', (int)$expiresRaw) : null;
            $row['created_at'] = date('Y-m-d H:i:s', (int)$row['created_at']);
            $row['is_expired'] = $isExpired;
            $users[] = $row;
        }

        echo json_encode($users);
        break;

    case 'POST':
        $input = json_decode(file_get_contents('php://input'), true);
        if (!is_array($input)) {
            send_error(400, 'Invalid input');
        }

        $expires = parse_expires($input['expires_at'] ?? null);

        if (isset($input['users']) && is_array($input['users'])) {
            $rawUsers = $input['users'];
            $seen = [];
            $created = 0;
            $skipped = [];
            $errors = [];

            foreach ($rawUsers as $rawUsername) {
                $username = normalize_username($rawUsername);
                $key = strtolower($username);

                if (isset($seen[$key])) {
                    continue;
                }
                $seen[$key] = true;

                $validationError = validate_username($username);
                if ($validationError !== null) {
                    $errors[] = $username . ': ' . $validationError;
                    continue;
                }

                if (user_exists($db, $username)) {
                    $skipped[] = $username . ': già esistente';
                    continue;
                }

                // Import batch: sempre utenti esterni, non amministratori, senza password locale.
                if (insert_user($db, $username, null, 0, 0, $expires)) {
                    $created++;
                } else {
                    $errors[] = $username . ': inserimento fallito';
                }
            }

            echo json_encode([
                'ok' => true,
                'created' => $created,
                'skipped' => $skipped,
                'errors' => $errors
            ]);
            break;
        }

        $username = normalize_username($input['username'] ?? '');
        $validationError = validate_username($username);
        if ($validationError !== null) {
            send_error(400, $validationError);
        }

        $isLocal = (int)($input['is_local'] ?? 0);
        $isAdmin = (int)($input['is_admin'] ?? 0);
        $password = $input['password'] ?? null;

        if ($isLocal && !$password) {
            send_error(400, 'Password required for local user');
        }

        if (user_exists($db, $username)) {
            send_error(409, 'User already exists');
        }

        $hash = $isLocal ? password_hash($password, PASSWORD_DEFAULT) : null;

        if (!insert_user($db, $username, $hash, $isLocal, $isAdmin, $expires)) {
            send_error(500, 'Insert failed');
        }

        echo json_encode(['ok' => true]);
        break;

    case 'PUT':
        parse_str(file_get_contents('php://input'), $put);
        $username = normalize_username($put['username'] ?? '');
        if ($username === '') {
            send_error(400, 'Username required');
        }

        $fields = [];
        $params = [];

        if (isset($put['is_admin'])) {
            $fields[] = 'is_admin = :admin';
            $params[':admin'] = [(int)$put['is_admin'], SQLITE3_INTEGER];
        }

        if (isset($put['expires_at'])) {
            $exp = parse_expires($put['expires_at']);
            $fields[] = 'expires_at = :exp';
            $params[':exp'] = [$exp, $exp === null ? SQLITE3_NULL : SQLITE3_INTEGER];
        }

        if (isset($put['password']) && !empty($put['password'])) {
            $fields[] = 'password_hash = :pwd';
            $params[':pwd'] = [password_hash($put['password'], PASSWORD_DEFAULT), SQLITE3_TEXT];
        }

        if (empty($fields)) {
            send_error(400, 'No fields to update');
        }

        $params[':username'] = [$username, SQLITE3_TEXT];
        $params[':now'] = [time(), SQLITE3_INTEGER];
        $sql = 'UPDATE users SET ' . implode(', ', $fields) . ', updated_at = :now WHERE username = :username';
        $stmt = $db->prepare($sql);

        foreach ($params as $k => $tuple) {
            $stmt->bindValue($k, $tuple[0], $tuple[1]);
        }

        $stmt->execute();
        echo json_encode(['ok' => true]);
        break;

    case 'DELETE':
        $username = normalize_username($_GET['username'] ?? '');
        if ($username === '') {
            send_error(400, 'Username required');
        }

        if ($username === $_SESSION['user']) {
            send_error(400, 'Cannot delete yourself');
        }

        $stmt = $db->prepare('DELETE FROM users WHERE username = :u');
        $stmt->bindValue(':u', $username, SQLITE3_TEXT);
        $stmt->execute();
        echo json_encode(['ok' => true]);
        break;

    default:
        send_error(405, 'Method not allowed');
}
