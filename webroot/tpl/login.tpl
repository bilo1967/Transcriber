<!DOCTYPE html>
<html lang="it">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Whisper Prototype - Login</title>

    <!-- Bootstrap 5 -->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"></script>

    <!-- JQuery -->
    <script src="https://code.jquery.com/jquery-3.7.1.slim.min.js" integrity="sha256-kmHvs0B+OpCW5GVHUNjv9rOmY0IvSIRcf7zGUDTDQM8=" crossorigin="anonymous"></script>

    <!-- Bootstrap Icons -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.13.1/font/bootstrap-icons.min.css"><link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.13.1/font/bootstrap-icons.min.css">

    <!-- Show password -->

    <!-- Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cinzel:wght@400..900&family=Fredericka+the+Great&display=swap" rel="stylesheet">

    

    <!-- cap.js -->
    <script src="https://cdn.jsdelivr.net/npm/@cap.js/widget@0.1.28"></script>

    <!-- CSS locali -->
    <link href="css/style.css" rel="stylesheet">

<script>
    $('document').ready(function() {
        $("input[type='password']#password").one('focus', function() {
            $('#toggle-password').html('<i class="bi bi-eye-slash"></i>'); 

        });
        var togglePasswordTimeout = null;
        $('#toggle-password').on('click', function() {
            if ($('#password').attr('type') == 'password') {
            $('#password').attr('type', 'text');
                $(this).html('<i class="bi bi-eye"></i>'); 
                togglePasswordTimeout = setTimeout(() => {
                    $('#password').attr('type', 'password');
                    $(this).html('<i class="bi bi-eye-slash"></i>'); 
                }, 4000);
                
            } else {
                $('#password').attr('type', 'password');
                $(this).html('<i class="bi bi-eye-slash"></i>'); 
                clearTimeout(togglePasswordTimeout);
            }
         });
    });
</script>

<style>
cap-widget {
/*
  --cap-border-radius: 6px;
  --cap-background: #f0f0f0;
  --cap-color: #333;
  --cap-spinner-color: #10b981;
*/  
}
</style>

</head>
<body class="bg-light" _data-bs-theme="dark">
<div class="container mt-5 " >
    <div class="row justify-content-center">


        <div class="col-md-4">


            <div class="card shadow">

                <div class="card-header bg-primary text-white d-flex">
                    <div class="m-0 text-center ">
                        <img class="mb-1" style="width: 100px" src="images/logo.png"><br>
                        <div class="logo-font">Dipartimento di<br>Interpretazione<br>e Traduzione</div>
                    </div>
                    <div class="text-clear text-center w-100 d-flex flex-column justify-content-center  align-items-center align-content-center">
                        <h2 class="app-title lh-1 mb-3">DIT.Lab Transcriber</h2>
                        <div class="fs-6 fw-lighter lh-1">Trascrizioni A/V con Whisper<br>e isolamento vocale avanzato</div>
                    </div>
                </div>

                <div class="card-body pt-2">
                    {{#if error}}
                    <div class="alert alert-danger">{{error}}</div>
                    {{/if}}
                    <form method="post" action="index.php">
                        <div class="mb-3">
                            <label for="username" class="form-label">Username</label>
                            <input type="text" class="form-control" id="username" name="username" required>
                        </div>
                        <div class="mb-3">
                            <label for="password" class="form-label">Password</label>
                            <div class="input-group">
                                <input type="password" class="form-control" id="password" name="password" data-toggle="password" required>
                                <button id="toggle-password" type="button"
                                        style="width: 2.5rem; _background: rgb(232, 240, 254)"
                                        class="text-center btn border-start-0 border-top border-end border bottom -none"></button>
                            </div>
                        </div>

                        <div class="mb-3 text-center d-flex justify-content-center">
                            <cap-widget id="cap" data-cap-api-endpoint="{{cap_js_endpoint}}"></cap-widget>
                        </div>


                        <button type="submit" class="btn btn-primary w-100">Accedi</button>
                    </form>
                </div>

                <div class="card-footer fw-lighter lh-1 mt-2 p-2 bg-warning-subtle rounded-top-0 border">
                  Solo gli utenti autorizzati possono accedere a questo servizio. 
                  Per l'autorizzazione, scrivere a ufftec<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" fill="currentColor" class="bi bi-at" viewBox="0 0 14 16">
  <path d="M13.106 7.222c0-2.967-2.249-5.032-5.482-5.032-3.35 0-5.646 2.318-5.646 5.702 0 3.493 2.235 5.708 5.762 5.708.862 0 1.689-.123 2.304-.335v-.862c-.43.199-1.354.328-2.29.328-2.926 0-4.813-1.88-4.813-4.798 0-2.844 1.921-4.881 4.594-4.881 2.735 0 4.608 1.688 4.608 4.156 0 1.682-.554 2.769-1.416 2.769-.492 0-.772-.28-.772-.76V5.206H8.923v.834h-.11c-.266-.595-.881-.964-1.6-.964-1.4 0-2.378 1.162-2.378 2.823 0 1.737.957 2.906 2.379 2.906.8 0 1.415-.39 1.709-1.087h.11c.081.67.703 1.148 1.503 1.148 1.572 0 2.57-1.415 2.57-3.643zm-7.177.704c0-1.197.54-1.907 1.456-1.907.93 0 1.524.738 1.524 1.907S8.308 9.84 7.371 9.84c-.895 0-1.442-.725-1.442-1.914"/>
</svg>dipintra.it.
                </div>                
            </div>
        </div>
    </div>
</div>
</body>
</html>
