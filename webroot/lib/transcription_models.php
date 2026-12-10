<?php

/** Catalogo condiviso dalla dashboard e dalla validazione dell'upload. */
function transcriptionCatalog() {
    static $catalog = null;
    if ($catalog === null) {
        $catalog = json_decode(file_get_contents(__DIR__ . '/../config/transcription-models.json'), true);
        if (!is_array($catalog) || empty($catalog['models']) || empty($catalog['language_profiles'])) {
            throw new RuntimeException('Catalogo dei modelli di trascrizione non valido');
        }
    }
    return $catalog;
}

/** Converte anche le richieste della vecchia interfaccia nei valori del catalogo. */
function resolveTranscriptionRequest($modelId, $taskType, array $options) {
    $catalog = transcriptionCatalog();
    $selected = null;
    if ($modelId !== null) {
        if (!is_string($modelId) || $modelId === '') {
            throw new InvalidArgumentException('Modello di trascrizione non valido');
        }
        foreach ($catalog['models'] as $model) {
            if ($model['id'] === $modelId) {
                $selected = $model;
                break;
            }
        }
    } else {
        // Compatibilità con pagine già aperte prima dell'aggiornamento.
        $legacyModel = $options['model'] ?? 'turbo';
        if ($legacyModel === '') $legacyModel = 'turbo';
        foreach ($catalog['models'] as $model) {
            if (($model['task_type'] ?? null) === $taskType && ($model['model'] ?? null) === $legacyModel) {
                $selected = $model;
                break;
            }
        }
    }
    if ($selected === null) {
        throw new InvalidArgumentException('Modello di trascrizione non disponibile');
    }

    if (($selected['enabled'] ?? false) !== true) {
        throw new InvalidArgumentException('Modello di trascrizione disabilitato');
    }

    $profile = $catalog['language_profiles'][$selected['language_profile']];
    $language = $options['language'] ?? '';
    if (!is_string($language)) {
        throw new InvalidArgumentException('Lingua non valida');
    }
    // Corregge il valore usato dalla vecchia select.
    if ($language === 'Ukranian') $language = 'Ukrainian';
    $languageId = null;
    foreach ($profile['languages'] as $id) {
        if ($language === $id || strcasecmp($language, $catalog['languages'][$id]['worker_value']) === 0) {
            $languageId = $id;
            break;
        }
    }
    if ($language === '' && !$profile['auto_detect'] && count($profile['languages']) === 1) {
        $languageId = $profile['languages'][0];
    } elseif (!($language === '' && $profile['auto_detect']) && $languageId === null) {
        throw new InvalidArgumentException('Lingua non supportata dal modello selezionato');
    }

    // Invia al worker solo le opzioni pertinenti e già supportate.
    $resolved = [
        'model' => $selected['model'],
        'language' => $languageId === null ? '' : $catalog['languages'][$languageId]['worker_value'],
        'output_format' => 'zip',
    ];
    if (isset($options['ffmpeg_filters'])) {
        if (!is_string($options['ffmpeg_filters'])) {
            throw new InvalidArgumentException('Filtri audio non validi');
        }
        $resolved['ffmpeg_filters'] = $options['ffmpeg_filters'];
    }
    return ['task_type' => $selected['task_type'], 'task_options' => $resolved];
}
