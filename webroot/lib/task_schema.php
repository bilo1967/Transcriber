<?php

function taskSchemas() {
    static $schemas;
    if ($schemas === null) {
        $data = json_decode(file_get_contents(__DIR__ . '/../config/task-schemas.json'), true);
        if (!is_array($data) || ($data['version'] ?? null) !== 1) {
            throw new RuntimeException('Schema dei task non valido');
        }
        $schemas = $data['tasks'];
    }
    return $schemas;
}

function validateTaskOptions($taskType, array $options) {
    $schemas = taskSchemas();
    if (!isset($schemas[$taskType])) throw new InvalidArgumentException('Tipo di task non valido');
    $rules = $schemas[$taskType]['options'];
    foreach ($options as $key => $value) {
        if (!isset($rules[$key]) || $key === 'inputs') throw new InvalidArgumentException("Opzione non prevista: $key");
    }
    $result = [];
    foreach ($rules as $key => $rule) {
        if (!array_key_exists($key, $options)) {
            if (array_key_exists('default', $rule)) $options[$key] = $rule['default'];
            elseif (!empty($rule['required'])) throw new InvalidArgumentException("Opzione obbligatoria: $key");
            else continue;
        }
        $value = $options[$key];
        switch ($rule['type']) {
            case 'string':
                if (!is_string($value)) throw new InvalidArgumentException("Testo atteso: $key");
                $length = preg_match_all('/./us', $value);
                if ($length === false || $length > ($rule['max_length'] ?? 65536)) throw new InvalidArgumentException("Testo troppo lungo o non valido: $key");
                if (isset($rule['pattern']) && !preg_match('~' . $rule['pattern'] . '~u', $value)) throw new InvalidArgumentException("Valore non valido: $key");
                break;
            case 'integer':
            case 'number':
                if ((!is_int($value) && !is_float($value)) || !is_finite((float)$value) ||
                    ($rule['type'] === 'integer' && (floor($value) != $value || abs($value) > 9007199254740991)) ||
                    (isset($rule['min']) && $value < $rule['min']) || (isset($rule['max']) && $value > $rule['max'])) {
                    throw new InvalidArgumentException("Numero non valido: $key");
                }
                break;
            case 'boolean':
                if (!is_bool($value)) throw new InvalidArgumentException("Booleano atteso: $key");
                break;
            default: throw new RuntimeException("Tipo non previsto nello schema: $key");
        }
        if (isset($rule['enum']) && !in_array($value, $rule['enum'], true)) throw new InvalidArgumentException("Valore non ammesso: $key");
        $result[$key] = $rule['type'] === 'integer' ? (int)$value : $value;
    }
    return $result;
}
