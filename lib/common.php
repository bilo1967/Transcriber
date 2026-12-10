<?php

// Funzione semplice per sostituire placeholder nel template (es. {{error}})
function renderTemplate($templatePath, $vars = []) {
    $content = file_get_contents($templatePath);
    if ($content === false) {
        die("Errore: template non trovato: $templatePath");
    }
    foreach ($vars as $key => $value) {
        $content = str_replace('{{' . $key . '}}', $value, $content);
    }
    // Rimuove eventuali placeholder non sostituiti (tipo {{#if error}}...{{/if}} - semplifichiamo)
    // Per semplicità gestiamo solo l'errore condizionale con un piccolo hack
    if (isset($vars['error']) && !empty($vars['error'])) {
        $content = preg_replace('/{{#if error}}.*?{{\/if}}/s', '<div class="alert alert-danger">'.$vars['error'].'</div>', $content);
    } else {
        $content = preg_replace('/{{#if error}}.*?{{\/if}}/s', '', $content);
    }
    return $content;
}
