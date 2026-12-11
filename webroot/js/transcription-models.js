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
            const option = new Option(model.label, model.id);
            option.disabled = model.enabled !== true;
            groups.get(model.family).append(option);
        }
        const enabledModels = catalog.models.filter(model => model.enabled === true);
        const defaultModel = enabledModels.find(model => model.id === catalog.default_model) || enabledModels[0];
        modelSelect.value = defaultModel?.id || '';
        modelSelect.disabled = enabledModels.length === 0;

        const selectedModel = () => enabledModels.find(model => model.id === modelSelect.value);
        const tooltip = new bootstrap.Tooltip(modelSelect, {
            title: selectedModel()?.hint || 'Nessun modello disponibile',
            trigger: 'hover focus',
            placement: 'right'
        });

        function updateLanguages() {
            const extra = document.getElementById('transcriptionExtraOptions');
            extra.replaceChildren();
            const previous = languageSelect.value;
            // Anche se il default è disabilitato, scegli sempre una voce utilizzabile.
            if (!selectedModel()) modelSelect.value = defaultModel?.id || '';
            const model = selectedModel();
            if (!model) {
                languageSelect.replaceChildren();
                languageSelect.disabled = true;
                return;
            }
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
            for (const option of model.options || []) {
                const wrapper = document.createElement('div');
                wrapper.className = 'mb-2';
                const label = document.createElement('label');
                label.className = 'form-label fw-medium';
                label.htmlFor = 'asr-option-' + option.name;
                label.textContent = option.label;
                const control = document.createElement('select');
                control.id = label.htmlFor;
                control.className = 'form-select';
                control.dataset.optionName = option.name;
                for (const choice of option.choices) control.append(new Option(choice.label, choice.value));
                control.value = option.default;
                wrapper.append(label, control);
                extra.append(wrapper);
            }
            tooltip.setContent({ '.tooltip-inner': model.hint });
        }

        modelSelect.addEventListener('change', updateLanguages);
        updateLanguages();
    }

    window.transcriptionModels = { initialize };
}());
