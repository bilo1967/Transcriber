#!/usr/bin/php
<?php
/**
 * Gestione utenti: lista, aggiungi, modifica, elimina
 */

require_once dirname(__DIR__) . '/config.inc.php';

function generateRandomPassword($length = 10) {
    $chars = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()';
    return substr(str_shuffle($chars), 0, $length);
}

function showHelp() {
    echo <<<HELP
Gestione utenti Whisper

Comandi:
  list                      Elenca tutti gli utenti
  add <username>            Aggiunge un utente
    --local                 Utente con password locale (default: esterno)
    --admin                 Utente amministratotr (default: falso)
    --password PWD          Password per utente locale (obbligatoria se --local)
    --password -            Genera una password casuale di 10 caratteri
    --expires YYYY-MM-DD    Data di scadenza (default: mai)
    --expires never         Mai (default)
  
  del <username>            Elimina un utente
  passwd <username> <pwd>   Cambia password (usa '-' per generare casuale)
  expires <username> <date> Imposta scadenza (YYYY-MM-DD o "never")
  set-admin [0|1]           Attribuisce il ruolo di amministratore 

HELP;
    exit(0);
}

function formatExpires($expiresAt) {
    if ($expiresAt === null || $expiresAt == -1) {
        return "mai";
    }
    return date('Y-m-d', $expiresAt);
}

function isExpired($expiresAt) {
    return $expiresAt !== null && $expiresAt != -1 && $expiresAt < time();
}

// Parsing avanzato degli argomenti
$argv = $_SERVER['argv'];
$command = $argv[1] ?? 'help';

// Per i comandi che hanno opzioni, estraiamo gli argomenti prima di getopt
$username = null;
$extraArgs = [];

switch ($command) {
    case 'add':
        if (count($argv) < 3) {
            echo "ERRORE: specificare username\n";
            exit(1);
        }
        $username = $argv[2];
        // Gli argomenti da passare a getopt sono quelli successivi
        $options = getopt('', ['local', 'password::', 'expires::'], $optind);
        // Ottieni anche l'eventuale valore diretto di password (per --password senza =)
        if (!$options) {
            // Se getopt non ha trovato nulla, cerchiamo gli opzioni manualmente
            for ($i = 3; $i < count($argv); $i++) {
                if ($argv[$i] === '--local') {
                    $options['local'] = false;
                } elseif ($argv[$i] === '--password' && isset($argv[$i+1])) {
                    $options['password'] = $argv[$i+1];
                    $i++;
                } elseif ($argv[$i] === '--expires' && isset($argv[$i+1])) {
                    $options['expires'] = $argv[$i+1];
                    $i++;
                }
            }
        }
        
        $isLocal = isset($options['local']);
        $isAdmin = isset($options['admin']);
        $passwordSpec = $options['password'] ?? null;
        $expires = $options['expires'] ?? 'never';
        
        if ($isLocal && !$passwordSpec) {
            echo "ERRORE: per utente locale serve --password (o --password - per generazione automatica)\n";
            exit(1);
        }
        
        $db = getDB();
        $check = $db->querySingle("SELECT username FROM users WHERE username = '$username'");
        if ($check) {
            echo "ERRORE: utente $username esiste già\n";
            exit(1);
        }
        
        $expiresAt = null;
        if ($expires !== 'never') {
            $timestamp = strtotime($expires);
            if (!$timestamp) {
                echo "ERRORE: formato data scadenza non valido (usa YYYY-MM-DD)\n";
                exit(1);
            }
            $expiresAt = $timestamp;
        }
        
        $passwordHash = null;
        $plainPassword = null;
        if ($isLocal) {
            if ($passwordSpec === '-') {
                $plainPassword = generateRandomPassword(10);
                $passwordHash = password_hash($plainPassword, PASSWORD_DEFAULT);
            } else {
                $plainPassword = $passwordSpec;
                $passwordHash = password_hash($plainPassword, PASSWORD_DEFAULT);
            }
        }
        
        $stmt = $db->prepare('INSERT INTO users (username, password_hash, is_local, is_admin, expires_at, created_at, updated_at) VALUES (:username, :pwd, :local, :admin, :expires, :now, :now)');
        $stmt->bindValue(':username', $username);
        $stmt->bindValue(':pwd', $passwordHash);
        $stmt->bindValue(':local', $isLocal ? 1 : 0);
        $stmt->bindValue(':admin', $isAdmin ? 1 : 0);
        $stmt->bindValue(':expires', $expiresAt);
        $stmt->bindValue(':now', time());
        $stmt->execute();
        
        echo "✅ Utente $username aggiunto con successo\n";
        if ($isLocal && $passwordSpec === '-') {
            echo "Password generata: $plainPassword\n";
        }
        exit(0);
        
    case 'passwd':
        if (count($argv) < 4) {
            echo "ERRORE: specificare username e nuova password (o '-' per generazione automatica)\n";
            exit(1);
        }
        $username = $argv[2];
        $newPasswordSpec = $argv[3];
        $db = getDB();
        
        $user = $db->querySingle("SELECT is_local FROM users WHERE username = '$username'", true);
        if (!$user) {
            echo "ERRORE: utente $username non esiste\n";
            exit(1);
        }
        if (!$user['is_local']) {
            echo "ERRORE: utente $username non è locale (usa autenticazione esterna)\n";
            exit(1);
        }
        
        if ($newPasswordSpec === '-') {
            $plainPassword = generateRandomPassword(10);
            $hash = password_hash($plainPassword, PASSWORD_DEFAULT);
            echo "Nuova password generata: $plainPassword\n";
        } else {
            $plainPassword = $newPasswordSpec;
            $hash = password_hash($plainPassword, PASSWORD_DEFAULT);
        }
        
        $stmt = $db->prepare('UPDATE users SET password_hash = :hash, updated_at = :now WHERE username = :username');
        $stmt->bindValue(':hash', $hash);
        $stmt->bindValue(':now', time());
        $stmt->bindValue(':username', $username);
        $stmt->execute();
        
        echo "✅ Password aggiornata per $username\n";
        exit(0);
        
    case 'expires':
        if (count($argv) < 4) {
            echo "ERRORE: specificare username e scadenza (YYYY-MM-DD o 'never')\n";
            exit(1);
        }
        $username = $argv[2];
        $expireStr = $argv[3];
        $db = getDB();
        
        $check = $db->querySingle("SELECT username FROM users WHERE username = '$username'");
        if (!$check) {
            echo "ERRORE: utente $username non esiste\n";
            exit(1);
        }
        
        $expiresAt = null;
        if ($expireStr !== 'never') {
            $timestamp = strtotime($expireStr);
            if (!$timestamp) {
                echo "ERRORE: formato data non valido\n";
                exit(1);
            }
            $expiresAt = $timestamp;
        }
        
        $stmt = $db->prepare('UPDATE users SET expires_at = :expires, updated_at = :now WHERE username = :username');
        $stmt->bindValue(':expires', $expiresAt);
        $stmt->bindValue(':now', time());
        $stmt->bindValue(':username', $username);
        $stmt->execute();
        
        echo "✅ Scadenza per $username impostata a " . ($expiresAt ? date('Y-m-d', $expiresAt) : 'mai') . "\n";
        exit(0);
        
    case 'del':
        if (count($argv) < 3) {
            echo "ERRORE: specificare username\n";
            exit(1);
        }
        $username = $argv[2];
        $db = getDB();
        
        $check = $db->querySingle("SELECT username FROM users WHERE username = '$username'");
        if (!$check) {
            echo "ERRORE: utente $username non esiste\n";
            exit(1);
        }
        
        $stmt = $db->prepare('DELETE FROM users WHERE username = :username');
        $stmt->bindValue(':username', $username);
        $stmt->execute();
        
        echo "✅ Utente $username eliminato\n";
        exit(0);
        
    case 'list':
        $db = getDB();
        $res = $db->query('SELECT username, is_local, is_admin, expires_at, created_at FROM users ORDER BY username');
        echo "\nUtenti registrati:\n";
        echo str_repeat('-', 90) . "\n";
        printf("%-40s %-8s %-12s %-10s %-10s %s\n", "Username", "Tipo", "Scadenza", "Scaduto?", "Creato il", "Admin");
        echo str_repeat('-', 90) . "\n";
        while ($row = $res->fetchArray(SQLITE3_ASSOC)) {
            $type = $row['is_local'] ? 'locale' : 'esterno';
            $admin = $row['is_admin'] ? '*' : '';
            $expires = formatExpires($row['expires_at']);
            $expired = isExpired($row['expires_at']) ? 'SI' : 'NO';
            $created = date('Y-m-d', $row['created_at']);
            printf("%-40s %-8s %-12s %-10s %10s   %s\n", 
                $row['username'], $type, $expires, $expired, $created, $admin);
        }
        echo str_repeat('-', 90) . "\n";
        exit(0);

    case 'set-admin':
        if (count($argv) < 4) {
            echo "ERRORE: specificare username e valore (0 o 1)\n";
            exit(1);
        }
        $username = $argv[2];
        $adminValue = (int)$argv[3];
        if (!in_array($adminValue, [0,1])) {
            echo "ERRORE: valore deve essere 0 o 1\n";
            exit(1);
        }
        $db = getDB();
        $stmt = $db->prepare('UPDATE users SET is_admin = :admin, updated_at = :now WHERE username = :username');
        $stmt->bindValue(':admin', $adminValue);
        $stmt->bindValue(':now', time());
        $stmt->bindValue(':username', $username);
        $stmt->execute();
        echo "✅ Admin flag per $username impostato a " . ($adminValue ? 'SI' : 'NO') . "\n";
        break;
        
    case 'help':
    default:
        showHelp();
        break;
}