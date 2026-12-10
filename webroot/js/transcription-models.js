(function () {
    'use strict';

    function initialize() {
        const catalog = JSON.parse(document.getElementById('transcriptionCatalog').textContent);
        const modelSelect = document.getElementById('transcriptionModelSelect');
        const languageSelect = document.getElementById('transcriptionLanguageSelect');
        const groups = new Map();

        for (const model of catalog.models) {
            if (!groups.has(model.family)) {
                const group = document.createElement('optgroup');
                group.label = model.family;
                modelSelect.append(group);
                groups.set(model.family, group);
            }
            groups.get(model.family).append(new Option(model.label, model.id));
        }
        modelSelect.value = catalog.default_model;

        const selectedModel = () => catalog.models.find(model => model.id === modelSelect.value);
        const tooltip = new bootstrap.Tooltip(modelSelect, {
            title: selectedModel().hint,
            trigger: 'hover focus',
            placement: 'right'
        });

        function updateLanguages() {
            const previous = languageSelect.value;
            const model = selectedModel();
            const profile = catalog.language_profiles[model.language_profile];
            languageSelect.replaceChildren();
            if (profile.auto_detect) {
                languageSelect.append(new Option('Automatico (rilevamento automatico)', ''));
            }
            for (const id of profile.languages) {
                languageSelect.append(new Option(catalog.languages[id].label, id));
            }
            languageSelect.value = profile.languages.includes(previous) ? previous
                : (profile.auto_detect ? '' : profile.languages[0]);
            languageSelect.disabled = !profile.auto_detect && profile.languages.length === 1;
            tooltip.setContent({ '.tooltip-inner': model.hint });
        }

        modelSelect.addEventListener('change', updateLanguages);
        updateLanguages();
    }

    window.transcriptionModels = { initialize };
}());
