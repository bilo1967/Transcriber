package main

import (
	"flag"
	"log"
	"fmt"
	"os"
	"time"

	"gopkg.in/yaml.v3"
)

var config Config

func main() {
	configPath := flag.String(
		"config",
		"whisper-worker.yaml",
		"Path to configuration file",
	)
	verboseFlag := flag.Bool(
		"verbose",
		false,
		"Override verbose setting from config",
	)
	flag.Parse()

	// 1. Leggi il file di configurazione
	data, err := os.ReadFile(*configPath)
	if err != nil {
		log.Fatalf("Failed to read config: %v", err)
	}
	if err := yaml.Unmarshal(data, &config); err != nil {
		log.Fatalf("Failed to parse config: %v", err)
	}

	if err := loadSchemas(*configPath); err != nil {
		log.Fatalf("Invalid task configuration: %v", err)
	}

	if *verboseFlag {
		config.Worker.Verbose = true
	}

	// 2. Crea la directory di lavoro
	if err := os.MkdirAll(config.Worker.WorkDir, 0755); err != nil {
		log.Fatalf("Cannot create work dir: %v", err)
	}

	log.Printf(
		"Worker started. Polling every %d seconds (verbose=%v)",
		config.Worker.PollInterval,
		config.Worker.Verbose,
	)

	// 3. Loop principale
	for {
		task, err := fetchTask()
		if err != nil {
			log.Printf("Error fetching task: %v", err)
			time.Sleep(5 * time.Second)
			continue
		}
		if task == nil {
			time.Sleep(time.Duration(config.Worker.PollInterval) * time.Second)
			continue
		}

		log.Printf(
			"Processing task %s for user %s (type=%s)",
			task.TaskID,
			task.UserID,
			task.TaskType,
		)

		// 4. Cerca la configurazione per questo task_type
		taskConfig, ok := config.Tasks[task.TaskType]
		if !ok {
			sendErrorResult(task, time.Now(), fmt.Sprintf("unknown task type: %s", task.TaskType))
			continue
		}

		// 5. Verifica che lo script sia definito e sia eseguibile
		if taskConfig.Script == "" {
			sendErrorResult(task, time.Now(), fmt.Sprintf("no script defined for task type: %s", task.TaskType))
			continue
		}
		if !scriptExistsAndExecutable(taskConfig.Script) {
			sendErrorResult(task, time.Now(), fmt.Sprintf("script not found or not executable: %s", taskConfig.Script))
			continue
		}

		// 6. Esegui lo script
		runScriptTask(task, taskConfig)
	}
}
