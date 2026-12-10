<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="csrf-token" content="{{csrf_token}}">
    <title>Transcriber - Dashboard</title>

    <!-- Bootstrap 5 -->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/@popperjs/core@2.11.8/dist/umd/popper.min.js" integrity="sha384-I7E8VVD/ismYTF4hNIPjVp/Zjvgyol6VFvRkX/vR+Vc4jQkC+hVqc2pM8ODewa9r" crossorigin="anonymous"></script>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

    <!-- JQuery -->
    <script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>

    <!-- Bootstrap icons -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.13.1/font/bootstrap-icons.min.css">

    <!-- Bootbox -->
    <script src="https://cdnjs.cloudflare.com/ajax/libs/bootbox.js/6.0.4/bootbox.all.min.js"></script>
    
    <!-- i18next -->
    <!--
    <script src="https://cdn.jsdelivr.net/npm/i18next@26.0.10/i18next.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/jquery-i18next/1.2.1/jquery-i18next.min.js" integrity="sha512-79RgNpOyaf8AvNEUdanuk1x6g53UPoB6Fh2uogMkOMGADBG6B0DCzxc+dDktXkVPg2rlxGvPeAFKoZxTycVooQ==" crossorigin="anonymous" referrerpolicy="no-referrer"></script>
    -->

    <!-- Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400..900&family=Fredericka+the+Great&display=swap" rel="stylesheet">

    <!-- Modulo per il caricamento di FFmpeg.WASM -->
    <script type="module" src="js/loadFFmpeg.js"></script>      
    
    
    <link href="css/style.css" rel="stylesheet">
    <script src="js/ffmpeg-tools.js"></script>
    <script src="js/common.js"></script>
    <script src="js/app.js"></script>

    <!-- Costanti trasferite dal file di configurazione -->
    <script>
        window.pollInterval  = {{poll_interval}};  // secondi
        window.uploadTimeout = {{upload_timeout}}; // secondi

        // Il tooltip Bootstrap segue l'hint dell'opzione selezionata.
        $(document).ready(function () {
            const demucsModelSelect = document.getElementById('demucsModelSelect');
            const readDemucsModelHint = () => {
                const selectedOption = demucsModelSelect.selectedOptions[0];
                return selectedOption?.dataset.hint || '';
            };

            const demucsModelTooltip = new bootstrap.Tooltip(demucsModelSelect, {
                title: readDemucsModelHint(),
                trigger: 'hover',
                placement: 'right'
            });

            demucsModelSelect.addEventListener('change', () => {
                demucsModelTooltip.setContent({ '.tooltip-inner': readDemucsModelHint() });
            });
        });


    </script>

<style>
.no-resize {
    resize: none!important;
}

.tasks-panel-height {
    height: 26rem;
}

.task-badge {
    width: 5rem;
}
.spinner-border-mini {
    width: 0.75rem;
    height: 0.75rem;
    border-width: .2em;
}

.hidden {
    display: none !important;
}

.tab-pane:not(.active) {
    z-index: 0;
}

.tab-pane.active {
    z-index: 10;
}

.model-tooltip {
    text-align: left !important;
    hyphens: auto;
    word-wrap: break-word !important;
    word-break: break-word !important;
}

</style>
<script>
// Abilita i tooltip
$(document).ready(() => {
    $('[data-bs-toggle="tooltip"]').each((index, el) => {
        return new bootstrap.Tooltip(el, { trigger: 'hover'})
    });
});
</script>

</head>
<body class="bg-light" _data-bs-theme="dark">
<!-- Spinner di avvio FFmpeg -->
<div id="loadingOverlay" class="loading-overlay" style="display: none;">
    <div class="loading-content text-center">
        <div class="spinner-border text-light" style="width: 3rem; height: 3rem;" role="status">
            <span class="visually-hidden">Loading...</span>
        </div>
        <p class="text-light mt-3" id="loadingText">
            Caricamento di <span style="color:yellow">FFmpeg.wasm</span> nel tuo browser.<br/>
            Potrebbe volerci un po'.<br/>
            Attendere, prego&hellip;
        </p>
    </div>
</div>
<div class="container-fluid py-1">

    <div class="card  border-0 rounded-0 bg-transparent">
      <div class="card-body d-flex justify-content-between align-items-center px-0 pt-0">
          <h2 class="lh-1">
              <span class="app-title">DIT.Lab Transcriber</span><br/>
              <span class="fs-6 fw-lighter">Trascrizioni A/V con OpenAI-Whisper e isolamento vocale avanzato</span>
          </h2>
          <div>
              <span class="me-3">Benvenuto, <strong id="username">{{user}}</strong></span>
              {{admin_button}}
              <a href="?logout" class="btn btn-sm btn-outline-danger">Logout</a>
          </div>
      </div>
    </div>

    <div class="row g-2">
        <div class="col-md-4">
            
            <div class="card shadow-sm" style="_height: calc( 100vh - 80pt )!important">

                <!-- selettore tipo di task -->
                <div class="card-header">
                
                  <ul class="nav nav-tabs" id="task-selector" role="tablist">
                    <li class="nav-item">
                      <button 
                        data-task-type="transcription"
                        class="nav-link active"
                        data-bs-target=".transcription-panel"
                        data-bs-toggle="tooltip"
                        data-bs-placement="top" 
                        title="Trascivi la voce usando OpenAI Whisper. Il modello neurale funziona meglio con un audio pulito. Puoi applicare i filtri per migliorare la qualità dell'audio.">Trascrizione</button>
                    </li>
                    <li class="nav-item">
                      <button 
                        data-task-type="demucs"
                        class="nav-link"
                        data-bs-target=".demucs-panel"
                        data-bs-toggle="tooltip"
                        data-bs-placement="top" 
                        title="Usa un modello neurale per isolare la voce da musica, effetti sonori, rumori ambientali e improvvisi. Potrai scaricare l'audio ripulito e usarlo, per esempio, per una trascrizione.">Isolamento vocale</button>
                    </li>
                    <li class="nav-item">
                      <button 
                        data-task-type="omnivoice"
                        class="nav-link"
                        data-bs-target=".omnivoice-panel"
                        data-bs-toggle="tooltip"
                        data-bs-placement="top" 
                        title="Usa un modello neurale di clonazione vocale per riprodurre un testo con la tua voce. Dovrai fornire un campione della voce da riprodurre. Le implicazioni etiche e legali possono essere importanti, per cui usalo solo col consenso esplicito dell'interessato, se la voce non è la tua.">Clonazione voce</button>
                    </li>                    
                  </ul>
                </div>

                <!-- definizione task: l'altezza è fissa per evitare sovrapposizioni -->
                <div class="card-body tasks-panel-height">

                  <!-- titolo del  task -->
                  <div class="tab-content card-title position-relative pt-0 pb-2" id="taskTitle" >
                    <h5 id="transcription-panel-title"
                        class="tab-pane show active fade position-absolute transcription-panel d-flex w-100">
                        <div>Nuova trascrizione</div>
                        <a class="btn btn-info btn-sm ms-auto text-white"
                        data-bs-toggle="offcanvas" data-bs-target="#offcanvas-transcription"
                        role="button" aria-controls="offcanvasExample">                        
                        <i class="ms-auto bi bi-question-circle-fill"></i></a>
                    </h5>
                    <h5 id="demucs-panel-title" 
                        class="tab-pane fade position-absolute demucs-panel d-flex w-100">
                        <div>Isola voce da musica e suoni ambientali</div>
                        <a class="btn btn-info btn-sm ms-auto text-white"
                        data-bs-toggle="offcanvas" data-bs-target="#offcanvas-demux"
                        role="button" aria-controls="offcanvasExample">                        
                        <i class="ms-auto bi bi-question-circle-fill"></i></a>
                    </h5>
                    <h5 id="omnivoice-panel-title" 
                        class="tab-pane fade position-absolute omnivoice-panel d-flex w-100">
                        <div>Clonazione della voce</div>
                        <a class="btn btn-info btn-sm ms-auto text-white"
                        data-bs-toggle="offcanvas" data-bs-target="#offcanvas-omnivoice"
                        role="button" aria-controls="offcanvasExample">
                        <i class="ms-auto bi bi-question-circle-fill"></i></a>
                    </h5>                    
                  </div>
                  
                  
                  <!-- sezione comune: selettore file -->
                  <div class="mt-3 mb-2">
                  
                      <label for="fileInput" class="form-label fw-medium ">
                          <i class="bi bi-file-earmark-music"></i> Carica un nuovo file...
                      </label>
                      <input type="file" class="form-control" id="fileInput" hidden
                             accept=".mp3,.mp4,.m4a,.m4v,.wav,.webm,.mkv">
                             
                      <!-- Sostituisce graficamente fileInput, per modificare il testo del bottone -->
                      <div class="input-group flex-nowrap"
                           data-bs-toggle="tooltip"
                           data-bs-placement="top" 
                           title="Seleziona il file multimediale da utilizzare. Se si tratta di un video, solo la parte audio verrà inviata al server.">
                          <!-- trigger del click su fileInput via JQuery -->
                          <button id="fileInputButton" class="btn btn-success btn-sm">Nuovo&nbsp;file</button>
                          <div id="fileLabel" class="input-group-text flex-fill text-truncate">
                              Nessun file selezionato
                          </div>
                      </div>
                      <div class="d-flex" id="ffmpeg-filters-panel">
                          <div class="flex-fill form-check mt-1"
                                   data-bs-toggle="tooltip"
                                   title="Imposta il volume a un livello ottimale. Usare se il volume è molto basso o se 'gracchia' perché troppo alto.">
                            <input class="form-check-input" 
                                   type="checkbox" 
                                   value="" id="normalizeVolume">
                            <label class=".form-check-label" for="normalizeVolume">
                              Normalizza il volume
                            </label>
                          </div>
                          <div class="flex-fill form-check mt-1"
                                   data-bs-toggle="tooltip"
                                   title="Riduce fruscii, ronzii e rumori di fondo costanti o stazionari. È un filtro sottrattivo e può cambiare il timbro della voce.">
                            <input class="form-check-input" 
                                   type="checkbox" 
                                   value="" id="noiseReduction">
                            <label class="form-check-label" for="noiseReduction">
                                Riduce i rumori di fondo
                            </label>
                          </div>
                    </div>
                  </div>

                  <!-- Pannelli con opzioni task -->  
                  <div class="tab-content position-relative">
                  
                    <!-- begin: pannello trascrizioni -->
                    <div id="transcription-panel" 
                      class="tab-pane show fade active transcription-panel position-absolute w-100">
                        
                        <div class="mb-2">
                            <div class="w-100 d-flex">
                            <label for="transcriptionModelSelect" class="form-label fw-medium"><i class="bi bi-openai"></i> Modello Whisper</label>
<div class="ms-auto">

                                <input class="form-check-input" type="checkbox" value="" id="useWhisperX" checked>
                                <label class="form-check-label" for="useWhisperX">
                                  Usa WhisperX
                                </label>



</div>
                            </div>
                            <select id="transcriptionModelSelect" class="form-select">
                                <option value="small">small</option>
                                <option value="small.en">small.en (solo inglese)</option>
                                <option value="medium">medium</option>
                                <option value="medium.en">medium.en (solo inglese)</option>
                                <option value="turbo" selected>large v3 turbo</option>
                                <option value="large-v3">large v3</option>
                            </select>
                        </div>
                        <div class="mb-2">
                            <label for="transcriptionLanguageSelect" class="form-label fw-medium"><i class="bi bi-translate"></i> Lingua</label>
                            <select id="transcriptionLanguageSelect" class="form-select">
                                <option value="" selected>Automatico (rilevamento automatico)</option>
                                <option value="Italian">🇮🇹 Italiano</option>
                                <option value="English">🇬🇧 English</option>
                                <option value="Spanish">🇪🇸 Español</option>
                                <option value="French">🇫🇷 Français</option>
                                <option value="German">🇩🇪 Deutsch</option>
                                <option value="Russian">🇷🇺 Русский</option>
                                <option value="Ukranian">🇺🇦 Укрaïнська Мо́ва</option>
                                <option value="Chinese">🇨🇳 中文</option>
                                <option value="Japanese">🇯🇵 日本語</option>
                                <option value="Portuguese">🇵🇹 Português</option>
                                <option value="Arabic">🇸🇦 العربية</option>
                            </select>
                        </div>
                        
                    </div>
                    <!-- end: pannello trascrizioni -->


                    <!-- begin: pannello isolamento voce -->
                    <div id="demucs-panel"
                        class="tab-pane fade demucs-panel position-absolute w-100">


                        <div class="w-100 -col-md-12">
                            <label for="demucsModelSelect" class="form-label  fw-medium">
                                <i class="bi bi-noise-reduction"></i> Modello neurale
                            </label>
                            <select id="demucsModelSelect" class="form-select" data-bs-placement="right" data-bs-html="true">
                                <option 
                                    data-hint='<div class="model-tooltip"><b>HTDemucs</b>: isola voci umane da musica e rumori.<br> Se ci sono più voci, le unisce tutte nella traccia parlato.</div>' 
                                    value="htdemucs" selected>HTDemucs — isolamento del parlato dal resto</option>
                                <option 
                                    data-hint='<div class="model-tooltip"><b>HTDemucs_FT</b>: isola voci umane da musica e rumori.<br>Se ci sono più voci, le unisce tutte nella traccia parlato.</div>'
                                    value="htdemucs_ft">HTDemucs Fine Tuned — isolamento più accurato del parlato</option>
                                <option
                                    data-hint='<div class="model-tooltip"><b>VoxLock</b>: isola la voce dominante dal brusio e dalle altre voci.<br>Identifica automaticamente la voce da conservare, usando i 3 secondi più intensi nei primi 15 secondi dell’audio. È piuttosto efficiente.</div>'
                                    value="voxlock">VoxLock — isola la voce dominante</option>
                                <option 
                                    data-hint='<div class="model-tooltip"><b>Hush</b>: isola la voce dominante dal brusio e da altre voci.<br>Pensato per trascrizione automatica, non per alta fedeltà. Richiede una voce nettamente più forte delle altre.</div>'
                                    value="hush">Hush — isola la voce dominante</option>
                                <option 
                                    data-hint='<div class="model-tooltip"><b>MossFormer2</b>: separa due voci sovrapposte (blind mode).<br>Se le voci sono simili o più di due, la qualità può calare.</div>'
                                    value="mossformer2">MossFormer2 — separazione di 2 voci</option>
                            </select>
                            <div class="form-text">
                                Modello per isolamento/separazione vocale
                            </div>
                        </div>

                        <div class="d-flex mt-1">
                            <div class="border rounded p-1 m-1 flex-fill">
                                <label for="demucsBitrate" class="form-label fw-medium">
                                   <i class="bi bi-bar-chart"></i> Bitrate (qualità)
                                </label>
                                <select id="demucsBitrate" class="form-select">
                                    <option value="128">128 bps</option>
                                    <option value="160">160 bps</option>
                                    <option value="192" selected>192 bps</option>
                                    <option value="256">256 bps</option>
                                    <option value="320">320 bps</option>
                                </select>
                            </div>                        
                            <div class="border rounded p-1 m-1 flex-fill">
                              <label class="form-label fw-medium"><i class="bi bi-volume-off"></i> Converti a mono</label>
                              <div class="form-check mt-2">
                                <input class="form-check-input" type="checkbox" value="" id="demucsForceMono" _checked>
                                <label class="form-check-label" for="demucsForceMono">
                                  Mono
                                </label>
                              </div>
                            
                            </div>
                        
                        </div>
                    </div>
                    <!-- end: pannello isolamento voce -->


                    <!-- begin: pannello clonazione voce -->
                    <div id="omnivoice-panel"
                        class="tab-pane fade omnivoice-panel position-absolute w-100">

                        <div class="w-100">
                            <label for="omnivoiceRefText" class="form-label fw-medium m-0">
                                <i class="bi bi-chat-left-text"></i> Testo del campione audio
                            </label>
                            <textarea
                                id="omnivoiceRefText"
                                class="form-control no-resize fw-lighter fs-7"
                                rows="2" 
                                data-bs-toggle="tooltip"
                                data-bs-placement="top" 
                                title="Usa possibilmente una frase intera e controlla bene la punteggiatura."></textarea>
                            </select>
                        </div>

                        <div class="w-100 mt-1">
                            <label for="omnivoiceText" class="form-label  fw-medium m-0">
                                <i class="bi bi-chat-right-text-fill"></i> Testo da leggere
                            </label>
                            <textarea id="omnivoiceText" class="form-control no-resize fw-lighter fs-7" rows="2"></textarea>
                            </select>
                        </div>

                        <div class="w-100 mt-1">
                            <label for="omnivoiceLanguage" class="form-label fw-medium  m-0"><i class="bi bi-translate"></i> Lingua del testo da leggere</label>
                            <select id="omnivoiceLanguage" class="form-select">
                                <option value="" selected>Automatico (rilevamento automatico)</option>
                                <option value="Italian">🇮🇹 Italiano</option>
                                <option value="English">🇬🇧 English</option>
                                <option value="Spanish">🇪🇸 Español</option>
                                <option value="French">🇫🇷 Français</option>
                                <option value="German">🇩🇪 Deutsch</option>
                                <option value="Russian">🇷🇺 Русский</option>
                                <option value="Ukranian">🇺🇦 Укрaïнська Мо́ва</option>
                                <option value="Chinese">🇨🇳 中文</option>
                                <option value="Japanese">🇯🇵 日本語</option>
                                <option value="Portuguese">🇵🇹 Português</option>
                                <option value="Arabic">🇸🇦 العربية</option>
                            </select>
                        </div>


                    </div>
                    <!-- end: pannello clonazione voce -->



                    
                  </div>
                  <!-- end: tab content -->

                </div>
                <!-- end: card body -->
                
                <!-- sezione comune: bottone di upload e indicatore di progresso -->
                <div class="card-footer border-top-0  bg-body py-2 position-relative">
                    <button id="uploadBtn" class="btn btn-primary w-100">
                        Carica e trascrivi</button>
                    <div id="uploadProgress" class="mt-2 text-muted small"></div>
                </div>

            </div>
        </div>

        <div class="col-md-8">
            <div class="card shadow-sm">
                <div class="card-body">
                    <h5 class="card-title">Trascrizioni recenti</h5>
                    <div id="tasksContainer" style="max-height: 70vh; overflow-y: auto;">
                        <div id="tasksList">
                            <div class="text-muted">Caricamento in corso...</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

    </div>
</div>




<div class="offcanvas offcanvas-end"  tabindex="-2" 
    id="offcanvas-omnivoice"
    data-bs-scroll="true"    
    aria-labelledby="offcanvas-omnivoice-label">
  <div class="offcanvas-header">
    <h5 class="offcanvas-title" id="offcanvas-omnivoice-label">Clonazione della voce</h5>
    <button type="button" class="btn-close" data-bs-dismiss="offcanvas" aria-label="Close"></button>
  </div>
  <div class="offcanvas-body">
    <p>Questa funzione permette di generare una nuova registrazione audio utilizzando la voce presente in un campione che avrai fornito.</p>
    <p>Procedi così:</p>
    <ul>
        <li>Carica un breve campione audio con voce chiara e poco rumore di fondo. Per ottenere un risultato migliore, la durata dev'essere tra i 3 e 9 secondi</li>
        <li>Inserisci nel campo <i>Testo del campione audio</i> il testo effettivamente pronunciato nell’audio caricato.</li>
        <li>Inserisci nel campo <i>Testo da leggere</i> il nuovo testo che desideri venga sintetizzato con quella voce.</li>
        <li>Clicca su “Carica e riproduci” e attendi che il tuo task venga elaborato</li>
    </ul>
    <p>La qualità del risultato dipende dalla chiarezza del campione audio di riferimento e dalla correttezza del testo associato, anche a livello di punteggiatura. Anche il tono del discorso pronunciato dipende fortemente dal campione.</p>
    <p><b>Usare esclusivamente materiale audio per cui si dispone dell’autorizzazione all’utilizzo e alla riproduzione vocale.</b></p>
    
  </div>
</div>

<div class="offcanvas offcanvas-end" tabindex="-2" 
    id="offcanvas-demux"
    data-bs-scroll="true"     
    aria-labelledby="offcanvas-demux-label">
  <div class="offcanvas-header">
    <h5 class="offcanvas-title" id="offcanvas-demux-label">Isolamento vocale</h5>
    <button type="button" class="btn-close" data-bs-dismiss="offcanvas" aria-label="Close"></button>
  </div>
  <div class="offcanvas-body">
    <p>Questa funzione permette di isolare le voci da una registrazione audio o video, riducendo musica, rumori ambientali o di fondo e altri suoni presenti nella traccia originale.</p>
    <p>Può essere utile, ad esempio, per:
    <ul>
    <li>Preparare materiale didattico;</li>
    <li>migliorare l’intelligibilità di registrazioni;</li>
    <li>ottenere tracce vocali più pulite per esercitazioni e test.</li>
    </ul>
    <p>Procedura:</p>
    <ul>
    <li>carica un file audio o video</li>
    <li>seleziona le opzioni desiderate</li>
    <li>avvia il task e attendi l’elaborazione.</li>
    </ul>
    <p>Per risultati migliori, utilizzare registrazioni con voce sufficientemente chiara e non eccessivamente distorta o rumorosa.</p>
   
  </div>
</div>

<div class="offcanvas offcanvas-end" tabindex="-3" 
    id="offcanvas-transcription" 
    data-bs-scroll="true"
    aria-labelledby="offcanvas-transcription-label">
  <div class="offcanvas-header">
    <h5 class="offcanvas-title" id="offcanvas-transcription-label">Trascrizioni</h5>
    <button type="button" class="btn-close" data-bs-dismiss="offcanvas" aria-label="Close"></button>
  </div>
  <div class="offcanvas-body">
        <p>Trascrivi un video o un audio usando OpenAI Whisper.</p>
        <p>Per effettuare una trascrizione:</p>
        <ul>
        <li><b>Seleziona il video o l'audio da trascrivere.</b><br>
        Se carichi un video, ne verrà estratta la traccia audio e verrà elaborata solo quella.
        </li>
        <li><b>Scegli il modello neurale.</b><br>
        Il modello <i>large v3 turbo</i> è il più veloce tra quelli a disposizione ed ha una precisione molto simile a quella del modello <i>large v3</i>, che è il più preciso.
        </li>
        <li><b>Scegli la lingua.</b><br>
        Puoi lasciare il riconoscimento automatico, ma ricordca che si basa sui primi secondi di parlato. Fai attenzione quindi che l'audio non inizi con una lingua diversa.
        </i>
        <li><b>Avvia il task e attendi l’elaborazione.</b><br>
        Il risultato dell'elaborazione è un file ZIP con la trascrizione in vari formati testuali.
        </li>
        </ul>
        <p>Puoi selezionare <b>Usa WhisperX</b> per avere i timestamp a livello di parola con precisione del millisecondo. WhisperX è un'implementazione alternativa a quella di OpenAI, che usa gli stessi modelli integrati da uno neurale per l'allineamento. Trattandosi di un'implementazione diversa, anche i risultati della trascrizione possono essere leggermente diversi.</p>
        
        
  </div>
</div>


</body>
</html>
