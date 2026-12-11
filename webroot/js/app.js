$(document).ready(async function() {

    let currentTaskType = 'transcription';
    window.transcriptionModels.initialize();
    const updateReference = () => {
        const supported = currentTaskType === 'demucs' && $('#demucsModelSelect').val() === 'voxlock';
        $('#voiceReferencePanel').toggleClass('d-none', !supported);
    };
    $('#demucsModelSelect').on('change', updateReference);

    const csrfToken = $('meta[name="csrf-token"]').attr('content');


    // --------------------------------------------------
    // Task selector
    // --------------------------------------------------
    $('#task-selector .nav-link').on('click', function(e) {

        e.preventDefault();

        $('#task-selector .nav-link').removeClass('active');

        $(this).addClass('active');

        currentTaskType = $(this).data('task-type') || 'transcription';

        updateReference();
        switch(currentTaskType) {
        case 'denoise':
        case 'demucs':
            $('#ffmpeg-filters-panel').removeClass('d-none');
            $('#uploadBtn').text('Carica e isola la voce')
            break;
        case 'omnivoice':
            $('#ffmpeg-filters-panel').addClass('d-none');
            $('#uploadBtn').text('Carica e riproduci')
            break;
        case 'transcription':
        default:
            $('#ffmpeg-filters-panel').removeClass('d-none');
            $('#uploadBtn').text('Carica e trascrivi')
            break;
        }


        /*
         * Bootstrap non onora correttamente i selettori indicati nel target dei
         * nav-link quando indicano più elementi. Quando si clicca su un nav-link,
         * viene selezionato solo il primo. Questa è la mia soluzione.
         */

        const targetSelector = $(this).data('bs-target');
        $('.tab-content').has(targetSelector).find('.tab-pane').removeClass('show active');
        $(`${targetSelector}.tab-pane`).addClass('active');
        requestAnimationFrame(() => {
            $(`${targetSelector}.tab-pane`).addClass('show');
        });


    });

    // --------------------------------------------------
    // FFmpeg init
    // --------------------------------------------------

    $('#loadingOverlay').show();

    try {
        await window.ffmpegTools.init();
        $('#loadingOverlay').hide();
    } catch (err) {
        $('#loadingOverlay').hide();
        showError('FFmpeg non disponibile: ' + err.message);
        return;
    }

    // --------------------------------------------------
    // Load tasks
    // --------------------------------------------------

    function loadTasks() {

        $.getJSON('api/tasks.php', function(data) {


            if (data.error) {
                $('#tasksList').html(
                    '<div class="alert alert-danger">' + data.error + '</div>'
                );
                return;
            }

            if (data.tasks.length === 0) {
                $('#tasksList').html(
                    '<div class="text-muted">Nessun task.</div>'
                );
                return;
            }

            let html =
                '<div class="table-responsive">' +
                '<table class="table table-sm table-hover">' +
                '<thead>' +
                '<tr>' +
                '<th>Tipo</th>' +
                '<th>File</th>' +
                '<th>Durata</th>' +
                '<th>Caricato</th>' +
                '<th>Stato</th>' +
                '<th>Risultato</th>' +
                '<th></th>' +
                '</tr>' +
                '</thead>' +
                '<tbody>';

            for (let t of data.tasks) {

                let created = new Date(
                    t.created_at * 1000
                ).toLocaleString();

                let duration = t.duration
                    ? (Math.round(t.duration * 10) / 10) + "s"
                    : "-";

                let statusHtml = '';
                let actionHtml = '';

                let deleteHtml =
                    (t.status === 'completed' || t.status === 'failed' || t.is_stuck)
                    ? `<div class="delete-btn btn btn-sm btn-outline-danger"
                            data-task-id="${t.id}">
                            <i class="bi bi-trash3"></i>
                       </div>`
                    : '';

                let typeBadge = '';

                switch (t.task_type) {
                    case 'denoise':
                        typeBadge = '<span class="task-badge badge bg.-info">Denoise</span>';
                        break;
                    case 'demucs':
                        typeBadge = '<span class="task-badge badge bg-info">Isolamento</span>';
                        break;
                    case 'omnivoice':
                        typeBadge = '<span class="task-badge badge bg-danger">Clonazione</span>';
                        break;
                    case 'transcription':
                    default:
                        typeBadge = '<span class="task-badge badge bg-primary">Trascrizione</span>';
                        break;
                }

                if (t.status === 'pending') {

                    statusHtml =
                        '<span class="badge bg-warning text-dark">' +
                        '<i class="bi bi-hourglass-split"></i> In coda' +
                        '</span>';

                    actionHtml = '-';

                } else if (t.status === 'processing') {

                    if (t.is_stuck) {

                        statusHtml =
                            '<span class="badge bg-secondary">' +
                            '<i class="bi bi-clock-history"></i> Scaduto' +
                            '</span>';

                        actionHtml =
                            `<button class="btn btn-sm btn-outline-primary retry-btn"
                                     data-task-id="${t.id}">
                                     ⟳ Riprova
                             </button>`;

                    } else {

                        statusHtml =
                            '<span class="badge bg-info">' +
                            '<div class="spinner-border spinner-border-mini" role="status"></div> ' +
                            'Attivo&hellip;' +
                            '</span>';

                        actionHtml = '-';
                    }

                } else if (t.status === 'completed') {

                    statusHtml =
                        '<span class="badge bg-success">' +
                        '<span style="color:lime">✓</span> Completo' +
                        '</span>';

                    if (t.result_file) {

                        let icon = 'bi-file-earmark';

                        switch (t.task_type) {
                            case 'denoise':
                            case 'demucs':
                                icon = 'bi-file-earmark-zip text-lightblue';
                                break;
                            case 'omnivoice':
                                icon = 'bi-file-earmark-music text-lightred';
                                break;
                            case 'transcription':
                            case 'transcriptionx':
                            case 'cohere':
                                icon = 'bi-file-earmark-zip text-lightyellow';
                                break;
                            default:
                                icon = 'bi-file-earmark';
                                break;
                        }

                        actionHtml =
                            `<a href="api/download_result.php?task_id=${t.id}"
                                class="btn btn-sm btn-success">
                                <i class="bi ${icon}"></i> Download
                             </a>`;

                    } else {

                        actionHtml = '-';
                    }

                } else if (t.status === 'failed') {

                    statusHtml =
                        '<span class="badge bg-danger">' +
                        '<i class="bi bi-exclamation-circle"></i> Fallito' +
                        '</span>';

                    actionHtml = '';

                } else {

                    statusHtml = escapeHtml(t.status);
                    actionHtml = '-';
                }

                html += `
                    <tr>
                        <td>${typeBadge}</td>
                        <td>${escapeHtml(t.original_name)}</td>
                        <td>${duration}</td>
                        <td>${created}</td>
                        <td>${statusHtml}</td>
                        <td>${actionHtml}</td>
                        <td>${deleteHtml}</td>
                    </tr>
                `;
            }

            html += '</tbody></table></div>';

            $('#tasksList').html(html);

        }).fail(function() {

            $('#tasksList').html(
                '<div class="alert alert-danger">' +
                'Errore nel caricamento dei task.' +
                '</div>'
            );
        });
    }

    // --------------------------------------------------
    // File input
    // --------------------------------------------------

    $('#fileInputButton').on('click', function() {
        $('#fileInput').trigger('click');
    });

    $('#fileInput').on('change', function() {

        const files = $(this).get(0).files;

        if (files && files.length > 0) {
            $('#fileLabel').text(files[0].name);
        } else {
            $('#fileLabel').text('Nessun file selezionato');
        }
    });

    // --------------------------------------------------
    // Retry
    // --------------------------------------------------

    $(document).on('click', '.retry-btn', async function() {

        let taskId = $(this).data('task-id');

        const confirm = await askConfirm(
            'Conferma',
            'Rimettere questo task in coda?'
        );

        if (!confirm) return;

        $.ajax({
            url: 'api/retry.php',
            type: 'POST',
            contentType: 'application/json',
            headers: { 'X-CSRF-Token': csrfToken },
            dataType: 'json',
            data: JSON.stringify({
                task_id: taskId
            }),
            success: function(resp) {

                if (resp.ok) {
                    loadTasks();
                } else {
                    showAlert(
                        '<i class="bi bi-exclamation-circle"></i> Errore',
                        'Errore: ' + (resp.error || 'Sconosciuto')
                    );
                }
            },
            error: function() {

                showAlert(
                    '<i class="bi bi-exclamation-circle"></i> Errore',
                    'Errore di comunicazione col server'
                );
            }
        });
    });

    // --------------------------------------------------
    // Delete
    // --------------------------------------------------

    $(document).on('click', '.delete-btn', async function() {

        let taskId = $(this).data('task-id');

        const confirm = await askConfirm(
            'Conferma',
            'Eliminare definitivamente questo task?<br>I file associati verranno cancellati.'
        );

        if (!confirm) return;

        $.ajax({
            url: 'api/delete_task.php',
            type: 'POST',
            contentType: 'application/json',
            headers: { 'X-CSRF-Token': csrfToken },
            dataType: 'json',
            data: JSON.stringify({
                task_id: taskId
            }),
            success: function(resp) {

                if (resp.ok) {
                    loadTasks();
                } else {

                    showAlert(
                        '<i class="bi bi-exclamation-circle"></i> Errore',
                        'Errore sconosciuto nella cancellazione del task'
                    );
                }
            },
            error: function() {

                showAlert(
                    '<i class="bi bi-exclamation-circle"></i> Errore',
                    'Errore di comunicazione col server'
                );
            }
        });
    });

    // --------------------------------------------------
    // Upload
    // --------------------------------------------------

    $('#uploadBtn').on('click', async function() {

        const file = $('#fileInput')[0].files[0];

        if (!file) {

            showAlert(
                '<i class="bi bi-info-circle"></i> Attenzione',
                'Seleziona un file.'
            );

            return;
        }

        const submittedTaskType = currentTaskType;
        const formData = new FormData();
        formData.append('original_name', file.name);
        const referenceFile = $('#voiceReferenceInput')[0].files[0];
        if (submittedTaskType === 'demucs' && $('#demucsModelSelect').val() === 'voxlock' && referenceFile) {
            formData.append('voice_reference', referenceFile);
            formData.append('voice_reference_original_name', referenceFile.name);
        }
        // --------------------------------------------
        // Generic task model
        // --------------------------------------------


        let taskOptions = {};


        switch (submittedTaskType) {

            case 'demucs':

                taskOptions = {
                    model: $('#demucsModelSelect').val() || 'htdemucs',
                    output_format: 'zip',
                    mp3_bitrate: parseInt($('#demucsBitrate').val(), 10)*1 || 256,
                    force_mono: $('#demucsForceMono').is(':checked'),
                };

                break;

            case 'denoise':

                taskOptions = {
                    model: $('#denoiseModelSelect').val() || 'DeepFilterNet3',
                    post_filter: $('#denoisePostFilter').is(':checked'),
                    output_format: $('#denoiseOutputFormat').val() || 'm4a',
                };

                break;

            case 'omnivoice':

                taskOptions = {
                    ref_text: $('#omnivoiceRefText').val() || '',
                    text: $('#omnivoiceText').val() || 'Non hai indicato nessun testo da riprodurre!',
                };

                break;


            case 'transcription':
            default:

                formData.append('transcription_model_id', $('#transcriptionModelSelect').val());
                taskOptions = {
                    language: $('#transcriptionLanguageSelect').val(),
                    output_format: 'zip',
                };

                document.querySelectorAll('#transcriptionExtraOptions [data-option-name]').forEach(control => {
                    taskOptions[control.dataset.optionName] = control.value;
                });
                break;
        }

        formData.append(
            'task_type',
            submittedTaskType
        );


        // Filtri ffmpeg
        const filters = [];

        // Flag riduzione rumori di fondo
        if ($('#noiseReduction').is(':checked')) filters.push('NoiseReduction');

        // Flag normalizzazione volume
        if ($('#normalizeVolume').is(':checked')) filters.push('NormalizeVolume');

        if (submittedTaskType !== 'omnivoice' && filters.length > 0) taskOptions['ffmpeg_filters'] = filters.join(',');



        console.log("Task options:", taskOptions);



        formData.append(
            'task_options',
            JSON.stringify(taskOptions)
        );

        const allowed = [
            'mp3',
            'mp4',
            'm4a',
            'm4v',
            'wav',
            'webm',
            'mkv',
            'avi',
            'mov'
        ];

        const ext = file.name.split('.').pop().toLowerCase();

        if (!allowed.includes(ext)) {

            showAlert(
                'Formato non supportato',
                'Usa: ' + allowed.join(', ')
            );

            return;
        }

        $('#uploadBtn')
            .prop('disabled', true)
            .text('Caricamento...');

        $('#uploadProgress')
            .text('Analisi file in corso...');

        let fileToUpload = file;
        let duration = null;
        let fileHasAudio = false;
        let needsExtraction = false;

        try {

            const mediaInfo =
                await window.ffmpegTools.analyzeMediaFile(file);

            fileHasAudio = mediaInfo.hasAudio;
            duration = mediaInfo.duration;

            if (!fileHasAudio) {
                throw new Error(
                    'Il file non contiene tracce audio'
                );
            }

            if (mediaInfo.hasVideo) {

                needsExtraction = true;

                $('#uploadProgress')
                    .text('Estrazione audio in corso...');

                fileToUpload =
                    await window.ffmpegTools.extractAudioFromVideo(
                        file,
                        'mp3',
                        (progress) => {

                            $('#uploadProgress').text(
                                `Estrazione audio: ${Math.round(progress * 100)}%`
                            );
                        }
                    );
            }

        } catch (err) {

            $('#uploadProgress').html(
                `<span class="text-danger">Errore: ${err.message}</span>`
            );

            resetUploadButton();

            return;
        }

        if (needsExtraction) {

            const baseName =
                file.name.replace(/\.[^/.]+$/, '');

            formData.append(
                'file',
                fileToUpload,
                `${baseName}.mp3`
            );

        } else {

            formData.append('file', fileToUpload);
        }

        if (duration !== null) {
            formData.append('duration', duration);
        }

        $('#uploadProgress').text('Invio in corso...');

        $.ajax({

            url: 'api/upload.php',
            type: 'POST',
            data: formData,
            processData: false,
            contentType: false,
            headers: { 'X-CSRF-Token': csrfToken },
            success: function(resp) {

                if (typeof resp === 'string') {

                    try {
                        resp = JSON.parse(resp);
                    } catch(e) {}
                }

                if (resp && resp.task_id) {

                    // Reset del campo di input nascosto e della label visibile
                    $('#fileInput').val('');
                    $('#voiceReferenceInput').val('');
                    $('#fileLabel').text('Nessun file selezionato');

                    resetUploadButton();

                    $('#uploadProgress').html(
                        `<span class="text-success">
                            ✅ Task ${resp.task_id} accodato
                         </span>`
                    );

                    loadTasks();

                } else {

                    $('#uploadProgress').html(
                        `<span class="text-danger">
                            Errore: ${resp.error || 'task_id mancante'}
                         </span>`
                    );

                    resetUploadButton();
                }

                setTimeout(() => {
                    $('#uploadProgress').html('');
                }, window.uploadTimeout );
            },

            error: function(xhr) {

                $('#uploadProgress').html(
                    '<span class="text-danger">' +
                    escapeHtml(xhr.responseJSON?.error || 'Errore di rete o server.') +
                    '</span>'
                );

                resetUploadButton();
            }
        });
    });

    // --------------------------------------------------
    // Helpers
    // --------------------------------------------------

    function resetUploadButton() {

        let label = 'Carica e trascrivi';

        if (currentTaskType === 'denoise' || currentTaskType === 'demucs') {
            label = 'Carica e isola la voce';
        }

        $('#uploadBtn')
            .prop('disabled', false)
            .text(label);
    }


    function escapeHtml(str) {

        if (!str) return '';

        return String(str).replace(/[&<>]/g, function(m) {

            if (m === '&') return '&amp;';
            if (m === '<') return '&lt;';
            if (m === '>') return '&gt;';

            return m;
        });
    }

    // --------------------------------------------------
    // Initial load
    // --------------------------------------------------

    loadTasks();

    if (window.pollInterval && !isNaN(window.pollInterval)) {

        setInterval(
            loadTasks,
            window.pollInterval * 1000
        );

    } else {

        setInterval(loadTasks, 5000);
    }

});
