package main

import "encoding/json"

type Config struct {
 API struct { DequeueURL string `yaml:"dequeue_url"`; WebhookURL string `yaml:"webhook_url"`; APIKey string `yaml:"api_key"` } `yaml:"api"`
 Worker struct { WorkDir string `yaml:"work_dir"`; PollInterval int `yaml:"poll_interval_seconds"`; TaskTimeout int `yaml:"task_timeout_seconds"`; DownloadTimeout int `yaml:"download_timeout_seconds"`; Verbose bool `yaml:"verbose"` } `yaml:"worker"`
 FFmpeg struct { Filters map[string]string `yaml:"filters"` } `yaml:"ffmpeg"`
 OptionSchemaFile string `yaml:"option_schema_file"`
 Bundles BundleLimits `yaml:"bundles"`
 Tasks map[string]TaskConfig `yaml:"tasks"`
 Schemas map[string]TaskSchema `yaml:"-"`
}
type BundleLimits struct {
 MaxArchiveBytes int64 `yaml:"max_archive_bytes"`
 MaxFileBytes int64 `yaml:"max_file_bytes"`
 MaxTotalBytes int64 `yaml:"max_total_bytes"`
 MaxFiles int `yaml:"max_files"`
 AllowLegacy bool `yaml:"allow_legacy"`
}
type TaskConfig struct {
 Script string `yaml:"script"`
 AudioPrep *AudioPrep `yaml:"audio_prep,omitempty"`
 DefaultOutputExtension string `yaml:"default_output_extension,omitempty"`
}
type AudioPrep struct { SampleRate int `yaml:"sample_rate,omitempty" json:"sample_rate,omitempty"`; Channels int `yaml:"channels,omitempty" json:"channels,omitempty"`; Format string `yaml:"format,omitempty" json:"format,omitempty"` }
type TaskOptions map[string]json.RawMessage
func (o TaskOptions) String(key string) string { var s string; _ = json.Unmarshal(o[key], &s); return s }
type OptionRule struct {
 Type string `json:"type"`
 Enum []json.RawMessage `json:"enum,omitempty"`
 Required bool `json:"required,omitempty"`
 Default json.RawMessage `json:"default,omitempty"`
 Min *float64 `json:"min,omitempty"`
 Max *float64 `json:"max,omitempty"`
 MaxLength int `json:"max_length,omitempty"`
 Pattern string `json:"pattern,omitempty"`
}
type InputRule struct {
 Required bool `json:"required,omitempty"`
 Model string `json:"model,omitempty"`
 AudioPrep *AudioPrep `json:"audio_prep,omitempty"`
}
type TaskSchema struct { Options map[string]OptionRule `json:"options"`; Inputs map[string]InputRule `json:"inputs"` }
type Task struct { TaskID string `json:"task_id"`; FileURL string `json:"file_url"`; UserID string `json:"user_id"`; TaskType string `json:"task_type"`; TaskOptions TaskOptions `json:"task_options"` }
type Result struct { TaskID string `json:"task_id"`; TaskType string `json:"task_type"`; Status string `json:"status"`; ProcessingTime float64 `json:"processing_time"`; ResultFileExt string `json:"result_file_ext,omitempty"`; Error string `json:"error,omitempty"` }
type InputFile struct { Path string `json:"path"`; OriginalName string `json:"original_name"` }
