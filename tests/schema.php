<?php
require __DIR__ . '/../webroot/lib/task_schema.php';
require __DIR__ . '/../webroot/lib/transcription_models.php';
$cases = json_decode(file_get_contents(__DIR__ . '/option-cases.json'), true);
foreach ($cases as $case) {
    try {
        $result = validateTaskOptions($case['task'], $case['options']);
        if (!$case['valid']) throw new RuntimeException('Invalid option accepted: ' . json_encode($case));
    } catch (InvalidArgumentException $e) {
        if ($case['valid']) throw $e;
    }
}
foreach (['cohere-transcribe-2.0', 'cohere-transcribe-2.0-nano'] as $model) {
    $result = resolveTranscriptionRequest($model, 'transcription', ['language' => 'es', 'transcript_mode' => 'clean']);
    $result['task_options'] = validateTaskOptions($result['task_type'], $result['task_options']);
    if ($result['task_type'] !== 'cohere' || $result['task_options']['language'] !== 'Spanish' || $result['task_options']['transcript_mode'] !== 'clean') throw new RuntimeException('Cohere resolution failed');
}
echo "Schema and Cohere mapping: OK\n";
