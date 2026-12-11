<?php

require_once dirname(__DIR__) . '/config.inc.php';
require_once dirname(__DIR__) . '/lib/common.php';
require_once dirname(__DIR__) . '/lib/transcription_models.php';
require_once dirname(__DIR__) . '/lib/task_schema.php';
require_once dirname(__DIR__) . '/lib/input_bundle.php';

session_start();

verifyCsrfToken(); // Verifica token CSRF

header('Content-Type: application/json');

if (!isset($_SESSION['user'])) {
    http_response_code(401);
    echo json_encode(['error' => 'Unauthorized']);
    exit;
}

if (!isset($_FILES['file'])) {
    http_response_code(400);
    echo json_encode(['error' => 'Missing file']);
    exit;
}

$user = $_SESSION['user'];
$db = getDB();

$file = $_FILES['file'];

if ($file['error'] !== UPLOAD_ERR_OK) {
    http_response_code(400);
    echo json_encode(['error' => 'Upload failed']);
    exit;
}

$taskType = trim($_POST['task_type'] ?? 'transcription');
if ($taskType === '') {
    $taskType = 'transcription';
}

$taskOptionsRaw = $_POST['task_options'] ?? '{}';
$taskOptions = json_decode($taskOptionsRaw, true);

if (!is_array($taskOptions)) {
    http_response_code(400);
    echo json_encode(['error' => 'Invalid task_options']);
    exit;
}

switch ($taskType) {
    case 'demucs':

        if (!isset($taskOptions['model']) || $taskOptions['model'] === '') {
            $taskOptions['model'] = 'htdemucs';
        }

        // Demucs restituisce sempre uno ZIP con entrambi gli stem:
        // vocals.mp3 e no_vocals.mp3.
        $taskOptions['output_format'] = 'zip';

        if (!isset($taskOptions['mp3_bitrate'])) {
            $taskOptions['mp3_bitrate'] = 256;
        }

        break;

    case 'denoise':
        if (!isset($taskOptions['model']) || $taskOptions['model'] === '') {
            $taskOptions['model'] = 'DeepFilterNet3';
        }

        if (!array_key_exists('post_filter', $taskOptions)) {
            $taskOptions['post_filter'] = true;
        }

        if (!isset($taskOptions['output_format']) || $taskOptions['output_format'] === '') {
            $taskOptions['output_format'] = 'm4a';
        }
        break;

    case 'omnivoice':
        if (!isset($taskOptions['text']) || $taskOptions['text'] === '') {
            $taskOptions['text'] = 'Non hai inserito nessun testo';
        }

        if (!isset($taskOptions['ref_text']) || $taskOptions['ref_text'] === '') {
            $taskOptions['ref_text'] = 'Non hai inserito nessun testo';
        }

        if (!isset($taskOptions['language']) || $taskOptions['language'] === '') {
            $taskOptions['language'] = 'it';
        }
        break;

    case 'transcription':
    case 'transcriptionx':
    case 'cohere':
    default:
        if ($taskType !== 'transcription' && $taskType !== 'transcriptionx' && $taskType !== 'cohere') {
            http_response_code(400);
            echo json_encode(['error' => 'Tipo di task non valido']);
            exit;
        }
        if (!array_key_exists('language', $taskOptions)) {
            $taskOptions['language'] = $_POST['language'] ?? '';
        }
        try {
            $resolved = resolveTranscriptionRequest(
                $_POST['transcription_model_id'] ?? null,
                $taskType,
                $taskOptions
            );
            $taskType = $resolved['task_type'];
            $taskOptions = $resolved['task_options'];
        } catch (InvalidArgumentException $e) {
            http_response_code(400);
            echo json_encode(['error' => $e->getMessage()]);
            exit;
        }
        break;
}

try {
    $taskOptions = validateTaskOptions($taskType, $taskOptions);
} catch (InvalidArgumentException $e) {
    http_response_code(400);
    echo json_encode(['error' => $e->getMessage()]);
    exit;
}

$duration = isset($_POST['duration']) ? (float) $_POST['duration'] : null;

$taskId = bin2hex(random_bytes(16));

$userDir = $CONFIG['DATA_DIR'] . '/users/' . $user;
$uploadDir = $userDir . '/uploads';

if (!is_dir($uploadDir) && !mkdir($uploadDir, 0755, true)) {
    http_response_code(500);
    echo json_encode(['error' => 'Cannot create upload directory']);
    exit;
}

$originalName = $file['name'];
$storedName = $taskId . '.zip';
$storedPath = $uploadDir . '/' . $storedName;
try {
    foreach (array_keys($_FILES) as $field) {
        if (!in_array($field, ['file', 'voice_reference'], true)) throw new InvalidArgumentException('Allegato sconosciuto');
    }
    $uploads = ['source' => $file];
    if (isset($_FILES['voice_reference'])) $uploads['voice_reference'] = $_FILES['voice_reference'];
    createInputBundle($storedPath, $taskType, $taskOptions, $uploads, [
        'source' => $_POST['original_name'] ?? $originalName,
        'voice_reference' => $_POST['voice_reference_original_name'] ?? ($_FILES['voice_reference']['name'] ?? ''),
    ]);
    $originalName = basename(str_replace('\\', '/', $_POST['original_name'] ?? $originalName));
} catch (Throwable $e) {
    @unlink($storedPath);
    http_response_code($e instanceof InvalidArgumentException ? 400 : 500);
    echo json_encode(['error' => $e->getMessage()]);
    exit;
}

$fileSize = @filesize($storedPath);
if ($fileSize === false) {
    $fileSize = null;
}



try {
    $stmt = $db->prepare('
        INSERT INTO tasks (
            id,
            user_id,
            task_type,
            task_options,
            filename,
            original_name,
            status,
            created_at,
            duration,
            file_size
        ) VALUES (
            :id,
            :user_id,
            :task_type,
            :task_options,
            :filename,
            :original_name,
            "pending",
            :created_at,
            :duration,
            :file_size
        )
    ');



    $stmt->bindValue(':id', $taskId, SQLITE3_TEXT);
    $stmt->bindValue(':user_id', $user, SQLITE3_TEXT);
    $stmt->bindValue(':task_type', $taskType, SQLITE3_TEXT);
    $stmt->bindValue(':task_options', json_encode($taskOptions, JSON_UNESCAPED_UNICODE), SQLITE3_TEXT);
    $stmt->bindValue(':filename', $storedPath, SQLITE3_TEXT);
    $stmt->bindValue(':original_name', $originalName, SQLITE3_TEXT);
    $stmt->bindValue(':created_at', time(), SQLITE3_INTEGER);

    if ($duration !== null) {
        $stmt->bindValue(':duration', $duration, SQLITE3_FLOAT);
    } else {
        $stmt->bindValue(':duration', null, SQLITE3_NULL);
    }

    if ($fileSize !== null) {
        $stmt->bindValue(':file_size', $fileSize, SQLITE3_INTEGER);
    } else {
        $stmt->bindValue(':file_size', null, SQLITE3_NULL);
    }



    $res = $stmt->execute();

    if ($res === false) {
        http_response_code(500);
        @unlink($storedPath);
        echo json_encode(['error' => 'Database insert failed']);
        exit;
    }

} catch (Throwable $e) {
    @unlink($storedPath);
    http_response_code(500);
    echo json_encode(['error' => 'Database insert failed']);
    exit;
}

echo json_encode([
    'ok' => true,
    'task_id' => $taskId
]);
