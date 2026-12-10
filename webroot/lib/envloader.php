<?php

final class EnvLoader
{
    public static function load(string $path, bool $overwrite = false): void
    {
        if (!is_file($path) || !is_readable($path)) {
            throw new RuntimeException("File .env non leggibile: {$path}");
        }

        $lines = file($path, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);

        foreach ($lines as $line) {
            $line = trim($line);

            if ($line === '' || str_starts_with($line, '#')) {
                continue;
            }

            if (!str_contains($line, '=')) {
                continue;
            }

            [$name, $value] = explode('=', $line, 2);

            $name = trim($name);
            $value = trim($value);

            if ($name === '') {
                continue;
            }

            if (!$overwrite && getenv($name) !== false) {
                continue;
            }

            $value = self::parseValue($value);

            putenv("{$name}={$value}");
            $_ENV[$name] = $value;
            $_SERVER[$name] = $value;
        }
    }

    private static function parseValue(string $value): string
    {
        $value = trim($value);

        if ($value === '') {
            return '';
        }

        $first = $value[0];
        $last = $value[strlen($value) - 1];

        if (
            strlen($value) >= 2 &&
            (($first === '"' && $last === '"') || ($first === "'" && $last === "'"))
        ) {
            $value = substr($value, 1, -1);

            if ($first === '"') {
                $value = str_replace(
                    ['\n', '\r', '\t', '\"', '\\\\'],
                    ["\n", "\r", "\t", '"', '\\'],
                    $value
                );
            }

            return $value;
        }

        $hashPosition = strpos($value, ' #');
        if ($hashPosition !== false) {
            $value = substr($value, 0, $hashPosition);
        }

        return trim($value);
    }
}

if (!function_exists('str_starts_with')) {
    function str_starts_with($haystack, $needle)
    {
        if ($needle === '') {
            return true;
        }

        return strpos($haystack, $needle) === 0;
    }
}

if (!function_exists('str_contains')) {
    function str_contains($haystack, $needle)
    {
        if ($needle === '') {
            return true;
        }

        return strpos($haystack, $needle) !== false;
    }
}

if (!function_exists('str_ends_with')) {
    function str_ends_with($haystack, $needle)
    {
        if ($needle === '') {
            return true;
        }

        $length = strlen($needle);

        return substr($haystack, -$length) === $needle;
    }
}
