<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="csrf-token" content="{{csrf_token}}">
    <title>DIT.Lab Transcriber - Admin</title>

    <!-- Bootstrap 5.x -->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

    <!-- JQuery 3.x -->
    <script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>

    <!-- Bootbox -->
    <script src="https://cdnjs.cloudflare.com/ajax/libs/bootbox.js/6.0.4/bootbox.all.min.js"></script>

    <!-- Bootstrap Icons -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.13.1/font/bootstrap-icons.min.css">

    <!-- Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400..900&family=Fredericka+the+Great&display=swap" rel="stylesheet">

    <link rel="stylesheet" href="css/style.css">


    <style>
        .bi-medium { font-size: 1.6rem; }
        .user-row { cursor: pointer; }
        .user-row:hover { background-color: #f0f0f0; }
        .expired-row { color: #aaaaaa!important;  }
        .expired-row:hover { background-color: #f1f3f5 !important; }
        #userListWrapper {
            max-height: calc(100vh - 400px);
            min-height: 220px;
            overflow-y: auto;
        }
        #userList table { margin-bottom: 0; }
        #userList thead th {
            position: sticky;
            top: 0;
            z-index: 2;
            background: #fff;
        }
        .letter-row td {
            line-height: 0.8rem;
            position: sticky;
            top: 31px;
            z-index: 1;
            background: rgb(195, 255, 255);
        }
        #userSearch { min-width: 220px; }
    </style>
    <script src="js/common.js"></script>
    <script src="js/admin.js"></script>

</head>
<body class="bg-light">
<div class="container-fluid py-2">


    <div class="card  border-0 rounded-0 bg-transparent">
      <div class="card-body d-flex justify-content-between align-items-center px-0 pt-0">
          <h2 class="lh-1">
              <span class="app-title">DIT.Lab Transcriber</span><br/>
              <span class="fs-6 fw-lighter">Pannello di amministrazione</span>
          </h2>
          <a href="index.php" class="btn btn-sm btn-secondary">← Dashboard</a>
      </div>
    </div>



    <!-- Blocco Manutenzione -->
    <div class="card shadow-sm mb-4">
        <div class="card-header fw-medium"><i class="bi bi-tools"></i> Manutenzione</div>
        <div class="card-body">
            <p>Elimina i task completati/falliti più vecchi di {{purge_days}} giorni.</p>
            <button id="purgeBtn" class="btn btn-warning"><i class="bi bi-recycle"></i> Esegui purge</button>
            <button id="purgeDryBtn" class="btn btn-secondary"><i class="bi bi-umbrella"></i> Dry-run</button>
            <div id="purgeResult" class="mt-2"></div>
        </div>
    </div>

    <!-- Statistiche e task recenti (accordion) -->
    <div id="statsPanel" class="card shadow-sm mb-4">
        <div class="card-header d-flex" id="headingStats" data-bs-toggle="collapse" data-bs-target="#collapseStats">
            <div class="fw-medium"><i class="bi bi-stack"></i> Statistiche e task recenti</div>
            <div class="ms-auto">
                <button class="btn btn-sm btn-outline-dark" type="button" data-bs-toggle="collapse" data-bs-target="#collapseStats" aria-expanded="false" aria-controls="collapseStats">
                    <i class="bi bi-window-plus"></i>
                </button>
            </div>
        </div>
        <div id="collapseStats" class="collapse" aria-labelledby="headingStats" data-bs-parent="#accordionAdmin">
            <div class="card-body">
                <div id="statsLoader" class="text-muted">Caricamento statistiche...</div>
                <div id="statsContent" style="display:none;"></div>
            </div>
        </div>
    </div>

    <!-- Blocco Utenti -->
    <div class="card shadow-sm">
        <div class="card-header d-flex align-items-center gap-3 flex-wrap">
            <div class="d-flex">
                <div class="me-4 fw-medium"><i class="bi bi-person-gear"></i> Gestione utenti</div>
            </div>


            <div class="ms-auto">
                <div class="input-group">
                    <span class="input-group-text"><i class="bi bi-search"></i></span>
                    <input type="text" id="userSearch" class="form-control form-control-sm" placeholder="Cerca utente...">
                </div>
            </div>

            <div class="ms-2 d-flex align-items-center gap-3 flex-wrap">
                <div class="form-check form-check-sm mb-0">
                    <input class="form-check-input" type="checkbox" id="showExpired" checked>
                    <label class="form-check-label small" for="showExpired">Mostra scaduti</label>
                </div>
            </div>
        </div>

        <div id="userListWrapper">
            <div id="userList" class="ps-1 pe-1"></div>
        </div>

        <div class="card-footer d-flex gap-2 flex-wrap">
            <button class="btn btn-primary" id="addUserBtn"><i class="bi bi-person-add"></i> Nuovo utente</button>
            <button class="btn btn-secondary" id="importUsersBtn"><i class="bi bi-upload"></i> Importa utenti esterni</button>
        </div>
    </div>
</div>

</body>
</html>
