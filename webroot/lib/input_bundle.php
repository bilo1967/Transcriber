<?php

/** Build transport ZIP on the server: browser memory holds only the uploaded media. */
function createInputBundle($destination, $taskType, array $options, array $uploads, array $originalNames = []) {
    $schemas = taskSchemas();
    $roles = $schemas[$taskType]['inputs'];
    $allowed = ['mp3', 'mp4', 'm4a', 'm4v', 'wav', 'webm', 'mkv', 'avi', 'mov', 'flac', 'ogg', 'weba'];
    $manifest = ['version' => 1, 'inputs' => []];
    $attachments = [];
    foreach ($uploads as $role => $file) {
        if (($file['error'] ?? UPLOAD_ERR_NO_FILE) === UPLOAD_ERR_NO_FILE) continue;
        if (!isset($roles[$role]) || (isset($roles[$role]['model']) && ($options['model'] ?? '') !== $roles[$role]['model'])) {
            throw new InvalidArgumentException('Allegato non previsto: ' . $role);
        }
        if (!isset($file['error'], $file['tmp_name'], $file['name']) || $file['error'] !== UPLOAD_ERR_OK ||
            !is_string($file['name']) || !is_string($file['tmp_name']) || !is_uploaded_file($file['tmp_name'])) {
            throw new InvalidArgumentException('Caricamento non valido: ' . $role);
        }
        $ext = strtolower(pathinfo($file['name'], PATHINFO_EXTENSION));
        if (!in_array($ext, $allowed, true)) throw new InvalidArgumentException('Formato non supportato: ' . $role);
        $original = $originalNames[$role] ?? $file['name'];
        if (!is_string($original) || strlen($original) > 512 || preg_match('/[\x00-\x1f\x7f]/', $original)) throw new InvalidArgumentException('Nome originale non valido');
        $path = 'inputs/' . $role . '.' . $ext;
        $attachments[$path] = $file['tmp_name'];
        $manifest['inputs'][] = ['role' => $role, 'path' => $path, 'original_name' => basename(str_replace('\\', '/', $original))];
    }
    foreach ($roles as $role => $rule) {
        if (!empty($rule['required']) && !in_array($role, array_column($manifest['inputs'], 'role'), true)) {
            throw new InvalidArgumentException('Allegato obbligatorio: ' . $role);
        }
    }
    if (!class_exists('ZipArchive')) throw new RuntimeException('Estensione PHP ZipArchive non disponibile');
    $zip = new ZipArchive();
    if ($zip->open($destination, ZipArchive::CREATE | ZipArchive::EXCL) !== true) throw new RuntimeException('Impossibile creare il bundle');
    try {
        foreach ($attachments as $path => $file) {
            if (!$zip->addFile($file, $path)) throw new RuntimeException('Impossibile aggiungere un allegato');
            // Media are already compressed: storing avoids unnecessary CPU work.
            if (!$zip->setCompressionName($path, ZipArchive::CM_STORE)) throw new RuntimeException('Impossibile configurare il bundle');
        }
        $json = json_encode($manifest, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
        if (!$zip->addFromString('manifest.json', $json)) throw new RuntimeException('Impossibile creare il manifest');
        if (!$zip->close()) throw new RuntimeException('Impossibile chiudere il bundle');
    } catch (Throwable $e) {
        try { @$zip->close(); } catch (Throwable $ignored) {}
        @unlink($destination);
        throw $e;
    }
}
