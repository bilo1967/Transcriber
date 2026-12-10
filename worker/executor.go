package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"log"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// scriptExistsAndExecutable verifica che il file esista e sia eseguibile.
func scriptExistsAndExecutable(path string) bool {
	info, err := os.Stat(path)
	if err != nil {
		return false
	}
	// Controlla che non sia una directory e che abbia il permesso di esecuzione per l'utente (o group/other)
	return !info.IsDir() && (info.Mode()&0111) != 0
}


// runScriptTask esegue uno script esterno per elaborare un task.
// Contratto dello script:
//   - Riceve 4 argomenti posizionali:
//       1. percorso del file audio di input (già preparato dal worker)
//       2. directory di lavoro (per file temporanei)
//       3. percorso del file di output finale
//       4. stringa JSON con le opzioni del task (TaskOptions)
//   - Deve terminare con exit code 0 in caso di successo e produrre il file di output.
//   - In caso di errore, deve terminare con exit code != 0 e scrivere dettagli su stderr.
func runScriptTask(task *Task, taskConfig TaskConfig) {
	start := time.Now()

	// Crea la directory di lavoro per il task
	taskDir := filepath.Join(config.Worker.WorkDir, task.TaskID)
	if err := os.MkdirAll(taskDir, 0755); err != nil {
		sendErrorResult(task, start, fmt.Sprintf("Cannot create work dir: %v", err))
		return
	}
	defer os.RemoveAll(taskDir) // pulizia al termine, indipendentemente dal successo o fallimento

	// Preparazione audio (download + filtri FFmpeg + conversione secondo audio_prep)
	audioFile, err := prepareAudioForTask(task, taskDir, taskConfig.AudioPrep)
	if err != nil {
		sendErrorResult(task, start, err.Error())
		return
	}

	// Determinazione estensione del file di output
	// Priorità:
	//   a) task.TaskOptions.OutputFormat (se specificato dall'utente)
	//   b) taskConfig.DefaultOutputExtension (dalla configurazione)
	//   c) ".bin" come fallback
	var ext string
	if task.TaskOptions.OutputFormat != "" {
		// L'utente ha richiesto un formato specifico; usiamolo come estensione
		if task.TaskOptions.OutputFormat[0] == '.' {
			ext = task.TaskOptions.OutputFormat
		} else {
			ext = "." + task.TaskOptions.OutputFormat
		}
	} else {
		// Nessun formato specificato, usa il default dalla configurazione
		ext = taskConfig.DefaultOutputExtension
		if ext == "" {
			// Se nemmeno il default è configurato, usa .bin
			ext = ".bin"
		}
		// Assicura che inizi con un punto
		if ext[0] != '.' {
			ext = "." + ext
		}
	}
	outputFile := filepath.Join(taskDir, task.TaskID+ext)

	// Serializza le opzioni del task in JSON (passate come quarto argomento allo script)
	optionsJSON, err := json.Marshal(task.TaskOptions)
	if err != nil {
		sendErrorResult(task, start, fmt.Sprintf("Cannot marshal task options: %v", err))
		return
	}

	// Prepara il comando con timeout
	// Il timeout è configurato in secondi e convertito in time.Duration
	timeout := time.Duration(config.Worker.TaskTimeout) * time.Second
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()

	// Costruisce il comando: script_path audio_file work_dir output_file options_json
	cmd := exec.CommandContext(ctx, taskConfig.Script,
		audioFile,
		taskDir,
		outputFile,
		string(optionsJSON),
	)

	// Gestione stdout/stderr
	// Se verbose è attivo, mostra tutto in tempo reale;
	// altrimenti bufferizza per poter mostrare gli output solo in caso di errore.
	var stdoutBuf, stderrBuf bytes.Buffer
	if config.Worker.Verbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stdout = &stdoutBuf
		cmd.Stderr = &stderrBuf
	}

	log.Printf("Executing script: %s with args: %s %s %s <json>",
		taskConfig.Script, audioFile, taskDir, outputFile)

	// Esecuzione effettiva del comando (bloccante fino al termine o timeout)
	err = cmd.Run()

	// Gestione degli errori di esecuzione
	if err != nil {
		errMsg := err.Error()

		// Se il contesto segnala timeout, fornisce un messaggio più chiaro
		if ctx.Err() == context.DeadlineExceeded {
			errMsg = fmt.Sprintf("task timeout after %v", timeout)
		}

		// Aggiunge l'output di stderr (se disponibile e non verbose)
		if stderrBuf.Len() > 0 {
			errMsg += " - stderr: " + stderrBuf.String()
		}
		if stdoutBuf.Len() > 0 && !config.Worker.Verbose {
			errMsg += " - stdout: " + stdoutBuf.String()
		}

		sendErrorResult(task, start, fmt.Sprintf("Script execution failed: %v", errMsg))
		return
	}

	// Verifica che il file di output sia stato creato e non sia vuoto
	info, err := os.Stat(outputFile)
	if err != nil {
		sendErrorResult(task, start, fmt.Sprintf("Output file not found: %v", err))
		return
	}
	if info.Size() == 0 {
		sendErrorResult(task, start, "Output file is empty")
		return
	}

	// Estrae l'estensione effettiva dal nome del file prodotto 
    // (potrebbe differire da quella attesa)
	actualExt := filepath.Ext(outputFile)
	if actualExt != "" && actualExt[0] == '.' {
		actualExt = actualExt[1:] // togli il punto iniziale
	}
	if actualExt == "" {
		actualExt = "bin" // fallback
	}

	// Costruisce il risultato e lo invia al webhook
	result := Result{
		TaskID:         task.TaskID,
		TaskType:       task.TaskType,
		Status:         "completed",
		ProcessingTime: time.Since(start).Seconds(),
		ResultFileExt:  actualExt,
	}
	sendResult(result, outputFile)

	log.Printf("Task %s completed successfully in %.2f seconds", task.TaskID, time.Since(start).Seconds())
}




// prepareAudioForTask scarica il file audio e lo prepara secondo le specifiche di AudioPrep.
// Se AudioPrep è nil, restituisce il file scaricato senza modifiche.
// Se sono specificati filtri FFmpeg nelle opzioni del task, li applica prima della conversione.
func prepareAudioForTask(task *Task, taskDir string, prep *AudioPrep) (string, error) {
	downloadedFile := filepath.Join(taskDir, "input")

	// 1. Download
	log.Printf("Downloading file from %s", task.FileURL)
	if err := downloadFile(
		task.FileURL,
		downloadedFile,
		config.API.APIKey,
		config.Worker.DownloadTimeout,
	); err != nil {
		return "", fmt.Errorf("download failed: %v", err)
	}

	// 2. Se non c'è preparazione, restituisci il file scaricato
	if prep == nil && task.TaskOptions.FfmpegFilters == "" {
		return downloadedFile, nil
	}

	// 3. Applica eventuali filtri FFmpeg (se specificati)
	workingFile := downloadedFile
	if task.TaskOptions.FfmpegFilters != "" {
		filterNames := strings.Split(task.TaskOptions.FfmpegFilters, ",")
		var filters []string
		for _, name := range filterNames {
			name = strings.TrimSpace(name)
			if name == "" {
				continue
			}
			filterDef, ok := config.FFmpeg.Filters[name]
			if !ok {
				log.Printf("Warning: unknown ffmpeg filter '%s' ignored", name)
				continue
			}
			filters = append(filters, filterDef)
		}
		if len(filters) > 0 {
			filteredWav := filepath.Join(taskDir, "filtered.wav")
			if err := applyFiltersToWav(workingFile, filteredWav, filters); err != nil {
				return "", fmt.Errorf("audio filtering failed: %v", err)
			}
			workingFile = filteredWav
		}
	}

	// 4. Se non c'è AudioPrep, restituisci il file corrente (potrebbe essere il file filtrato)
	if prep == nil {
		return workingFile, nil
	}

	// 5. Conversione secondo i parametri di AudioPrep (solo se è diverso dal file corrente)
	//    In questa implementazione convertiamo sempre in WAV PCM s16le.
	outputWav := filepath.Join(taskDir, "prepared.wav")
	sampleRate := prep.SampleRate
	if sampleRate == 0 {
		sampleRate = 44100 // default
	}
	channels := prep.Channels
	if channels == 0 {
		channels = 1 // default mono
	}

	if err := convertToWavWithParams(workingFile, outputWav, sampleRate, channels); err != nil {
		return "", fmt.Errorf("conversion failed: %v", err)
	}

	return outputWav, nil
}

// isExecutableScript verifica che l'elemento puntato dal path sia
// uno script (che esista, che sia un file regolare e che abbia i
// permessi di esecuzione per l'utente corrente)
func isExecutableScript(path string) bool {
	if path == "" {
		return false
	}
	info, err := os.Stat(path)
	if err != nil {
		if os.IsNotExist(err) {
			log.Printf("Script not found: %s", path)
		} else {
			log.Printf("Error checking script %s: %v", path, err)
		}
		return false
	}
	// Controlla che non sia una directory e che abbia il bit di esecuzione per l'utente
	if info.IsDir() {
		log.Printf("Script path is a directory: %s", path)
		return false
	}
	// Verifica il permesso di esecuzione per l'utente (mode & 0100)
	if info.Mode()&0111 == 0 {
		log.Printf("Script is not executable: %s", path)
		return false
	}
	return true
}
