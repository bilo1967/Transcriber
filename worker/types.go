package main

// Config rappresenta la configurazione completa del worker.
type Config struct {
	API struct {
		DequeueURL string `yaml:"dequeue_url"`
		WebhookURL string `yaml:"webhook_url"`
		APIKey     string `yaml:"api_key"`
	} `yaml:"api"`

	Worker struct {
		WorkDir         string `yaml:"work_dir"`
		PollInterval    int    `yaml:"poll_interval_seconds"`
		TaskTimeout     int    `yaml:"task_timeout_seconds"`
		DownloadTimeout int    `yaml:"download_timeout_seconds"`
		Verbose         bool   `yaml:"verbose"`
	} `yaml:"worker"`

	FFmpeg struct {
		Filters map[string]string `yaml:"filters"` // nome_filtro -> filtergraph
	} `yaml:"ffmpeg"`

	// Mappa che associa ogni task_type alla sua configurazione specifica
	Tasks map[string]TaskConfig `yaml:"tasks"`
}

// TaskConfig definisce come eseguire un determinato tipo di task.
type TaskConfig struct {
	Script                 string     `yaml:"script"`   // percorso script esterno
	AudioPrep              *AudioPrep `yaml:"audio_prep,omitempty"` // opzioni preparazione audio
    DefaultOutputExtension string     `yaml:"default_output_extension,omitempty"` // es. ".zip", ".mp3"
}

// AudioPrep specifica i parametri di conversione audio prima di passare il file allo script.
type AudioPrep struct {
	SampleRate int    `yaml:"sample_rate,omitempty"` // frequenza di campionamento (es. 16000)
	Channels   int    `yaml:"channels,omitempty"`    // 1=mono, 2=stereo
	Format     string `yaml:"format,omitempty"`      // "wav", "mp3", ecc. (per ora supportiamo solo wav)
}

// TaskOptions rappresenta le opzioni specifiche inviate dal server per un task.
type TaskOptions struct {
	Model        string `json:"model,omitempty"`
	Language     string `json:"language,omitempty"`
	OutputFormat string `json:"output_format,omitempty"`
	Mp3Bitrate   int    `json:"mp3_bitrate,omitempty"`
	PostFilter   *bool  `json:"post_filter,omitempty"`
	ForceMono    bool   `json:"force_mono,omitempty"`
	FfmpegFilters string `json:"ffmpeg_filters,omitempty"` // lista di nomi di filtri separati da virgola

	// Campi per OmniVoice
	Text    string `json:"text,omitempty"`
	RefText string `json:"ref_text,omitempty"`
}

// Task rappresenta un compito ricevuto dal server.
type Task struct {
	TaskID      string      `json:"task_id"`
	FileURL     string      `json:"file_url"`
	UserID      string      `json:"user_id"`
	TaskType    string      `json:"task_type"`
	TaskOptions TaskOptions `json:"task_options"`
}

// Result rappresenta il risultato di un task da inviare al webhook.
type Result struct {
	TaskID         string  `json:"task_id"`
	TaskType       string  `json:"task_type"`
	Status         string  `json:"status"` // "completed" o "failed"
	ProcessingTime float64 `json:"processing_time"`
	ResultFileExt  string  `json:"result_file_ext,omitempty"`
	Error          string  `json:"error,omitempty"`
	filePath       string  `json:"-"` // non serializzato, usato internamente
}
