package main

import (
	"bytes"
	"fmt"
	"log"
	"strings"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
)


// convertToWav converte un file audio in WAV col sample rate specificato (default 44100)
func convertToWav(inputFile, outputWav string, sampleRate int) error {

	if sampleRate <= 0 {
		sampleRate = 44100
	}

	args := []string{
		"ffmpeg",
		"-y",
		"-i", inputFile,
		"-vn",
		"-ac", "1",
		"-ar", strconv.Itoa(sampleRate),
		"-acodec", "pcm_s16le",
		outputWav,
	}

	log.Printf("Running command: %v", args)

	cmd := exec.Command(args[0], args[1:]...)

	var stderrBuf bytes.Buffer

	if config.Worker.Verbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stderr = &stderrBuf
	}

	if err := cmd.Run(); err != nil {

		errMsg := err.Error()

		if stderrBuf.Len() > 0 && !config.Worker.Verbose {
			errMsg += " - " + stderrBuf.String()
		}

		return fmt.Errorf(errMsg)
	}

	return nil
}


// convertWavToMp3 converte un WAV in MP3 con bitrate e opzionale mono.
func convertWavToMp3(inputWav, outputMp3 string, bitrate int, mono bool) error {
	args := []string{
		"ffmpeg",
		"-y",
		"-i", inputWav,
		"-codec:a", "libmp3lame",
		"-b:a", strconv.Itoa(bitrate) + "k",
	}
	if mono {
		args = append(args, "-ac", "1")
	}
	args = append(args, outputMp3)

	log.Printf("Running command: %v", args)

	cmd := exec.Command(args[0], args[1:]...)
	var stderrBuf bytes.Buffer
	if config.Worker.Verbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stderr = &stderrBuf
	}

	if err := cmd.Run(); err != nil {
		errMsg := err.Error()
		if stderrBuf.Len() > 0 && !config.Worker.Verbose {
			errMsg += " - " + stderrBuf.String()
		}
		return fmt.Errorf(errMsg)
	}
	return nil
}

// applyFiltersToWav converte un file audio in WAV applicando una lista di filtri ffmpeg.
func applyFiltersToWav(inputFile, outputWav string, filters []string) error {
    filterStr := ""
    for i, f := range filters {
        if i > 0 {
            filterStr += ","
        }
        filterStr += f
    }

    args := []string{
        "ffmpeg",
        "-y",
        "-i", inputFile,
        "-af", filterStr,
        "-acodec", "pcm_s16le",
        outputWav,
    }

    log.Printf("Running command: %v", args)

    cmd := exec.Command(args[0], args[1:]...)
    var stderrBuf bytes.Buffer
    if config.Worker.Verbose {
        cmd.Stdout = os.Stdout
        cmd.Stderr = os.Stderr
    } else {
        cmd.Stderr = &stderrBuf
    }

    if err := cmd.Run(); err != nil {
        errMsg := err.Error()
        if stderrBuf.Len() > 0 && !config.Worker.Verbose {
            errMsg += " - " + stderrBuf.String()
        }
        return fmt.Errorf(errMsg)
    }
    return nil
}

// prepareAudio scarica il file e, se specificati, applica i filtri ffmpeg configurati.
// Restituisce il percorso del file da utilizzare per il modello.
func prepareAudio(task *Task, taskDir string) (string, error) {
    inputFile := filepath.Join(taskDir, "input")

    log.Printf("Downloading file from %s", task.FileURL)
    if err := downloadFile(
        task.FileURL,
        inputFile,
        config.API.APIKey,
        config.Worker.DownloadTimeout,
    ); err != nil {
        return "", fmt.Errorf("download failed: %v", err)
    }

    // Gestione filtri ffmpeg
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
            // Applica i filtri e restituisci il WAV processato
            outputWav := filepath.Join(taskDir, "processed.wav")
            if err := applyFiltersToWav(inputFile, outputWav, filters); err != nil {
                return "", fmt.Errorf("audio filtering failed: %v", err)
            }
            return outputWav, nil
        }
        // Se nessun filtro valido, usa il file originale
    }

    // Nessun filtro richiesto
    return inputFile, nil
}

func convertWavToM4A(inputWav, outputM4A string) error {
	args := []string{
		"ffmpeg",
		"-y",
		"-i", inputWav,
		"-c:a", "aac",
		"-b:a", "192k",
		outputM4A,
	}

	log.Printf("Running command: %v", args)

	cmd := exec.Command(args[0], args[1:]...)

	var stderrBuf bytes.Buffer
	if config.Worker.Verbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stderr = &stderrBuf
	}

	err := cmd.Run()
	if err != nil {
		errMsg := err.Error()
		if stderrBuf.Len() > 0 && !config.Worker.Verbose {
			errMsg += " - " + stderrBuf.String()
		}
		return fmt.Errorf(errMsg)
	}

	return nil
}

// convertToWavWithParams converte un file audio in WAV PCM s16le con sample rate e canali specificati.
// Se sampleRate <= 0, viene usato 44100 come default.
// Se channels <= 0, viene usato 1 (mono) come default.
func convertToWavWithParams(inputFile, outputWav string, sampleRate, channels int) error {
	if sampleRate <= 0 {
		sampleRate = 44100
	}
	if channels <= 0 {
		channels = 1
	}

	args := []string{
		"ffmpeg", "-y",
		"-i", inputFile,
		"-vn", // nessuna traccia video
		"-ac", strconv.Itoa(channels),
		"-ar", strconv.Itoa(sampleRate),
		"-acodec", "pcm_s16le",
		outputWav,
	}

	log.Printf("Running ffmpeg conversion: %v", args)

	cmd := exec.Command(args[0], args[1:]...)
	var stderrBuf bytes.Buffer

	if config.Worker.Verbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stderr = &stderrBuf
	}

	err := cmd.Run()
	if err != nil {
		errMsg := err.Error()
		if stderrBuf.Len() > 0 && !config.Worker.Verbose {
			errMsg += " - " + stderrBuf.String()
		}
		return fmt.Errorf("ffmpeg conversion failed: %v", errMsg)
	}

	return nil
}
