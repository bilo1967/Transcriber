function loadUsers() {
    $.getJSON('api/admin/users.php', function(users) {
        users.sort((a, b) => a.username.localeCompare(b.username));

        let html = '<table class="table table-sm align-middle">' +
            '<thead><tr><th>Username</th><th>Tipo</th><th>Admin</th><th>Scadenza</th><th>Creato</th><th></th></tr></thead><tbody>';

        let currentLetter = '';

        users.forEach(u => {
            let first = (u.username || '#').charAt(0).toUpperCase();

            if (first !== currentLetter) {
                currentLetter = first;
                html += `<tr class="table-secondary letter-row" data-letter="${escapeHtml(first)}">
                            <td colspan="6"><strong>${escapeHtml(first)}</strong></td>
                         </tr>`;
            }

            let expiredClass = u.is_expired ? 'expired-row' : '';
            let expiredBadge = u.is_expired ? ' <span class="badge text-bg-light border">scaduto</span>' : '';

            html += `<tr class="user-row ${expiredClass}" data-username="${escapeHtml(u.username)}" data-expired="${u.is_expired ? 1 : 0}">
                        <td>${escapeHtml(u.username)}</td>
                        <td>${u.is_local ? 'locale' : 'esterno'}</td>
                        <td>${u.is_admin ? '<i class="bi bi-check-lg"></i>' : ''}</td>
                        <td>${u.expires_at || 'mai'} ${expiredBadge}</td>
                        <td>${u.created_at}</td>
                        <td>
                            <button class="btn btn-sm btn-outline-danger del-user" data-username="${escapeHtml(u.username)}">
                                <i class="bi bi-trash3"></i>
                            </button>
                        </td>
                    </tr>`;
        });

        html += '</tbody></table>';
        $('#userList').html(html);
        applyUserFilter($('#userSearch').val().trim().toLowerCase());
    });
}


function loadStats() {

    $('#statsLoader').show();
    $('#statsContent').hide();

    $.getJSON('api/admin/stats.php', function(data) {

        let html = '';

        // --------------------------------------------------
        // Riepilogo
        // --------------------------------------------------

        html += '<h5><i class="bi bi-list-task"></i> Riepilogo task</h5>';
        html += '<ul>';

        html += `<li>Totale: ${data.stats.total_tasks}</li>`;

        // Per stato

        html += '<li>Per stato:<ul>';

        for (let [status, count] of Object.entries(data.stats.by_status)) {

            html += `
                <li>
                    ${escapeHtml(status)}: ${count}
                </li>
            `;
        }

        html += '</ul></li>';

        // Per task type

        html += '<li>Per tipo task:<ul>';

        for (let [type, count] of Object.entries(data.stats.by_task_type)) {

            html += `
                <li>
                    ${escapeHtml(type)}: ${count}
                </li>
            `;
        }

        html += '</ul></li>';

        // Modelli whisper

        if (data.stats.top_models &&
            data.stats.top_models.length > 0) {

            html += '<li>Modelli:<ul>';

            for (let m of data.stats.top_models) {

                html += `
                    <li>
                        ${escapeHtml(m.model)}:
                        ${m.count} task
                    </li>
                `;
            }

            html += '</ul></li>';
        }

        html += '</ul>';

        // --------------------------------------------------
        // Utilizzo utenti
        // --------------------------------------------------

        html += `
            <h5>
                <i class="bi bi-people"></i>
                Utilizzo per utente
            </h5>

            <table class="table table-sm">

                <thead>
                    <tr>
                        <th>Utente</th>
                        <th>Task completati</th>
                        <th>GPU medio (s)</th>
                        <th>GPU totale (s)</th>
                    </tr>
                </thead>

                <tbody>
        `;

        for (let u of data.stats.per_user) {

            html += `
                <tr>
                    <td>${escapeHtml(u.user)}</td>
                    <td>${u.count}</td>
                    <td>${u.avg_time}</td>
                    <td>${u.total_time}</td>
                </tr>
            `;
        }

        html += '</tbody></table>';

        // --------------------------------------------------
        // Task recenti
        // --------------------------------------------------

        html += `
            <h5 class="mt-4">
                <i class="bi bi-watch"></i>
                Task recenti (ultimi 100)
            </h5>

            <div class="table-responsive">

            <table class="table table-sm">

                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Tipo</th>
                        <th>Utente</th>
                        <th>Stato</th>
                        <th>Creato</th>
                        <th>Completato</th>
                        <th>Durata (s)</th>
                        <th>GPU (s)</th>
                        <th>Dim. (MB)</th>
                        <th>Modello</th>
                        <th>Lingua</th>
                    </tr>
                </thead>

                <tbody>
        `;

        for (let t of data.recent_tasks) {

            let size = t.file_size
                ? (t.file_size / (1024*1024)).toFixed(1)
                : '-';

            let model = '-';
            let language = '-';

            switch (t.task_type) {
                case 'transcription':
                case 'transcriptionx':
                    model = t.model || '-';
                    language = t.language || '&dash;';
                    break;
                case 'demucs':
                case 'denoise':
                    model = t.model || '&dash;';
                    language = '';
                    break;
            }

            html += `
                <tr>
                    <td>${escapeHtml(t.id.substring(0,8))}…</td>
                    <td>${escapeHtml(t.task_type)}</td>
                    <td>${escapeHtml(t.user_id)}</td>
                    <td>${escapeHtml(t.status)}</td>
                    <td>${t.created_at}</td>
                    <td>${t.completed_at}</td>
                    <td>${t.duration ? t.duration.toFixed(1) : '-'}</td>
                    <td>${t.processing_time ? t.processing_time.toFixed(1) : '-'}</td>
                    <td>${size}</td>
                    <td>${escapeHtml(model)}</td>
                    <td>${language}</td>
                </tr>
            `;
        }

        html += '</tbody></table></div>';

        // --------------------------------------------------

        $('#statsContent').html(html);

        $('#statsLoader').hide();
        $('#statsContent').show();

    }).fail(() => {

        $('#statsLoader').html(
            '<span class="text-danger">' +
            'Errore nel caricamento statistiche' +
            '</span>'
        );
    });
}


function escapeHtml(s) {
    if (s === null || s === undefined) return '';
    return String(s).replace(/[&<>"']/g, function(m) {
        if (m === '&') return '&amp;';
        if (m === '<') return '&lt;';
        if (m === '>') return '&gt;';
        if (m === '"') return '&quot;';
        if (m === "'") return '&#039;';
        return m;
    });
}

function parseUserList(raw) {
    let users = raw
        .split(/[\s,;]+/)
        .map(u => u.trim())
        .filter(u => u.length > 0);

    return [...new Set(users)];
}

let searchTimeout = null;


function applyUserFilter(value) {
    let showExpired = $('#showExpired').is(':checked');
    let rows = $('#userList table tbody tr');

    rows.each(function() {
        let row = $(this);

        if (row.hasClass('letter-row')) {
            row.hide();
            return;
        }

        let username = String(row.data('username') || '').toLowerCase();
        let expired = parseInt(row.data('expired'), 10) === 1;
        let searchMatch = value.length < 3 ? true : username.includes(value);
        let visible = searchMatch && (showExpired || !expired);

        if (visible) {
            row.show();
            row.prevAll('.letter-row:first').show();
        } else {
            row.hide();
        }
    });
}

function jumpToLetter(letter) {
    let container = $('#userListWrapper');
    let target = $(`.letter-row[data-letter="${letter}"]:visible`);

    if (!target.length) {
        target = $(`.letter-row[data-letter="${letter}"]`);
    }

    if (target.length) {
        container.animate({
            scrollTop: container.scrollTop() + target.position().top
        }, 200);
    }
}

function showImportResult(res) {
    let skipped = res.skipped || [];
    let errors = res.errors || [];

    let html = `<p><strong>Creati:</strong> ${res.created || 0}</p>`;

    if (skipped.length) {
        html += `<p><strong>Saltati:</strong> ${skipped.length}</p><ul>`;
        skipped.slice(0, 20).forEach(s => html += `<li>${escapeHtml(s)}</li>`);
        if (skipped.length > 20) html += `<li>… altri ${skipped.length - 20}</li>`;
        html += '</ul>';
    }

    if (errors.length) {
        html += `<p><strong>Errori:</strong> ${errors.length}</p><ul>`;
        errors.slice(0, 20).forEach(e => html += `<li>${escapeHtml(e)}</li>`);
        if (errors.length > 20) html += `<li>… altri ${errors.length - 20}</li>`;
        html += '</ul>';
    }

    showAlert('importazione completata', html);
}

$(document).ready(function() {
    
    
    const csrfToken = $('meta[name="csrf-token"]').attr('content');


    loadUsers();

    $('#collapseStats').on('show.bs.collapse', function () {
        if ($('#statsContent').html() === '') {
            loadStats();
        }
    });
    
    $('#statsContent').on('dblclick', loadStats);

    $('#purgeBtn').click(async function() {
        const confirm = await askConfirm('Conferma', 'Eliminare definitivamente i task vecchi?');
        if (!confirm) return;
        $.ajax({
            url: 'api/admin/purge.php',
            type: 'POST',
            headers: { 'X-CSRF-Token': csrfToken },
            success: function(data) {
                $('#purgeResult').html(`<div class="alert alert-success">✅ Eliminati ${data.deleted} task.</div>`);
                setTimeout(() => $('#purgeResult').empty(), 3000);                
            },
            error: function() {
                $('#purgeResult').html('<div class="alert alert-danger">Errore</div>');
            }
        });
/*        
        $.post('api/admin/purge.php', function(data) {
            $('#purgeResult').html(`<div class="alert alert-success">✅ Eliminati ${data.deleted} task.</div>`);
            setTimeout(() => $('#purgeResult').empty(), 3000);
        }).fail(() => $('#purgeResult').html('<div class="alert alert-danger">Errore</div>'));
*/        
    });

    $('#purgeDryBtn').click(function() {
        $.getJSON('api/admin/purge.php?dry_run=1', function(data) {
            $('#purgeResult').html(`<div class="alert alert-info"><i class="bi bi-umbrella"></i> Dry-run: ${data.count} task sarebbero eliminati.</div>`);
        });
    });

    $('#addUserBtn').click(function() {
        bootbox.prompt({
            title: 'Nuovo utente',
            inputType: 'text',
            callback: function(username) {
                if (!username) return;
                bootbox.prompt({
                    title: 'Password (per utente locale, lascia vuoto per esterno)',
                    inputType: 'password',
                    callback: function(pwd) {
                        let isLocal = pwd ? 1 : 0;
                        bootbox.prompt({
                            title: 'Scadenza (YYYY-MM-DD, lascia vuoto per mai)',
                            callback: function(expires) {
                                bootbox.confirm({
                                    message: 'Amministratore?',
                                    buttons: {
                                        confirm: {
                                            label: 'Sì',
                                            className: 'btn-success'
                                        },
                                        cancel: {
                                            label: 'No',
                                            className: 'btn-danger'
                                        }
                                    },
                                    callback: function(isAdmin) {
                                        $.ajax({
                                            url: 'api/admin/users.php',
                                            type: 'POST',
                                            contentType: 'application/json',
                                            headers: { 'X-CSRF-Token': csrfToken },
                                            data: JSON.stringify({
                                                username: username,
                                                password: pwd,
                                                is_local: isLocal,
                                                is_admin: isAdmin ? 1 : 0,
                                                expires_at: expires || null
                                            }),
                                            success: function() { loadUsers(); },
                                            error: function(xhr) { showAlert('Errore', xhr.responseText); }
                                        });
                                    }
                                });
                            }
                        });
                    }
                });
            }
        });
    });

    $('#importUsersBtn').click(function() {
        bootbox.dialog({
            locale: 'it',
            title: 'Importa utenti esterni',
            centerVertical: true,
            message: `
                <div class="mb-3">
                    <label for="bulkUsers" class="form-label">Utenti</label>
                    <textarea id="bulkUsers" class="form-control" rows="8" placeholder="Uno o più utenti, separati da spazi, virgole, punto e virgola o nuove righe"></textarea>
                    <div class="form-text">Gli utenti importati saranno esterni, non amministratori, senza password locale.</div>
                </div>
                <div>
                    <label for="bulkExpire" class="form-label">Scadenza comune</label>
                    <input type="date" id="bulkExpire" class="form-control">
                    <div class="form-text">Lascia vuoto per nessuna scadenza.</div>
                </div>
            `,
            buttons: {
                cancel: {
                    label: 'Annulla',
                    className: 'btn-secondary'
                },
                confirm: {
                    label: 'Importa',
                    className: 'btn-primary',
                    callback: function() {
                        let raw = $('#bulkUsers').val();
                        let expires = $('#bulkExpire').val() || null;
                        let users = parseUserList(raw);

                        if (users.length === 0) {
                            $('#bulkUsers').addClass('is-invalid');
                            return false;
                        }

                        $.ajax({
                            url: 'api/admin/users.php',
                            type: 'POST',
                            contentType: 'application/json',
                            headers: { 'X-CSRF-Token': csrfToken },
                            data: JSON.stringify({
                                users: users,
                                is_local: 0,
                                is_admin: 0,
                                expires_at: expires
                            }),
                            success: function(res) {
                                loadUsers();
                                showImportResult(res);
                            },
                            error: function(xhr) {
                                showAlert('Errore', xhr.responseText);
                            }
                        });
                    }
                }
            }
        });
    });

    $(document).on('click', '.del-user', async function(e) {
        e.stopPropagation();
        let username = $(this).data('username');

        const confirm = await askConfirm('Conferma', `Vuoi davvero cancellare ${username}?`);
        if (!confirm) return;
        $.ajax({
            url: 'api/admin/users.php?username=' + encodeURIComponent(username),
            type: 'DELETE',
            success: loadUsers,
            headers: { 'X-CSRF-Token': csrfToken },
            error: () => showAlert('Errore', 'Cancellazione fallita')
        });
    });

    $(document).on('click', '.user-row', function() {
        let username = $(this).data('username');
        bootbox.prompt({
            title: `Modifica scadenza per ${username} (YYYY-MM-DD o "null" per mai)`,
            callback: function(expires) {
                if (expires === undefined) return;
                let expiresVal = (expires === '' || expires === 'null') ? null : expires;
                $.ajax({
                    url: 'api/admin/users.php',
                    type: 'PUT',
                    data: `username=${encodeURIComponent(username)}&expires_at=${expiresVal || ''}`,
                    headers: {
                        'Content-Type': 'application/x-www-form-urlencoded',
                        'X-CSRF-Token': csrfToken
                    },
                    success: loadUsers,
                    error: function(xhr) { showAlert('Errore', xhr.responseText); }
                });
            }
        });
    });

    $('#userSearch').on('input', function() {
        clearTimeout(searchTimeout);
        let value = $(this).val().trim().toLowerCase();
        searchTimeout = setTimeout(() => {
            applyUserFilter(value);
        }, 300);
    });

    $('#userSearch').on('keypress', function(e) {
        if (e.which === 13) {
            let value = $(this).val().trim();
            if (value.length === 1) {
                jumpToLetter(value.toUpperCase());
            } else {
                applyUserFilter(value.toLowerCase());
            }
        }
    });

    $('#showExpired').on('change', function() {
        applyUserFilter($('#userSearch').val().trim().toLowerCase());
    });
});
