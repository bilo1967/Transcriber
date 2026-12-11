package main

import (
 "bytes"
 "encoding/json"
 "fmt"
 "math"
 "os"
 "path/filepath"
 "regexp"
 "unicode/utf8"
)

func validateValue(raw json.RawMessage, rule OptionRule) error {
 var value interface{}
 dec := json.NewDecoder(bytes.NewReader(raw)); dec.UseNumber()
 if err := dec.Decode(&value); err != nil { return fmt.Errorf("invalid JSON value") }
 switch rule.Type {
 case "string":
  s, ok := value.(string); if !ok { return fmt.Errorf("expected string") }
  if rule.MaxLength > 0 && utf8.RuneCountInString(s) > rule.MaxLength { return fmt.Errorf("string too long") }
  if rule.Pattern != "" { re, err := regexp.Compile(rule.Pattern); if err != nil { return err }; if !re.MatchString(s) { return fmt.Errorf("invalid value") } }
 case "boolean":
  if _, ok := value.(bool); !ok { return fmt.Errorf("expected boolean") }
 case "integer", "number":
  n, ok := value.(json.Number); if !ok { return fmt.Errorf("expected number") }
  f, err := n.Float64(); if err != nil || math.IsNaN(f) || math.IsInf(f, 0) { return fmt.Errorf("invalid number") }
  if rule.Type == "integer" && (math.Trunc(f) != f || math.Abs(f)>9007199254740991) { return fmt.Errorf("expected integer") }
  if rule.Min != nil && f < *rule.Min || rule.Max != nil && f > *rule.Max { return fmt.Errorf("number out of range") }
 default: return fmt.Errorf("unsupported schema type %q", rule.Type)
 }
 if len(rule.Enum) > 0 {
  matched := false
  for _, allowed := range rule.Enum { var a interface{}; d := json.NewDecoder(bytes.NewReader(allowed)); d.UseNumber(); if d.Decode(&a) == nil && fmt.Sprintf("%T:%v", a,a) == fmt.Sprintf("%T:%v",value,value) { matched = true; break } }
  if !matched { return fmt.Errorf("value not allowed") }
 }
 return nil
}

func validateOptions(options TaskOptions, schema TaskSchema) (TaskOptions, error) {
 result := TaskOptions{}
 for key, raw := range options {
  rule, ok := schema.Options[key]; if !ok || key == "inputs" { return nil, fmt.Errorf("unknown option %q",key) }
  if err := validateValue(raw,rule); err != nil { return nil, fmt.Errorf("option %s: %w",key,err) }
  if rule.Type=="integer" { var n json.Number; _=json.Unmarshal(raw,&n); f,_:=n.Float64(); raw,_=json.Marshal(int64(f)) }
  result[key] = raw
 }
 for key, rule := range schema.Options {
  if _, ok := result[key]; ok { continue }
  if len(rule.Default) > 0 { result[key] = rule.Default } else if rule.Required { return nil, fmt.Errorf("missing option %q",key) }
 }
 return result,nil
}

func loadSchemas(configPath string) error {
 if config.OptionSchemaFile == "" { return fmt.Errorf("option_schema_file is required") }
 path := config.OptionSchemaFile
 if !filepath.IsAbs(path) { path = filepath.Join(filepath.Dir(configPath),path) }
 data, err := os.ReadFile(path); if err != nil { return err }
 var document struct { Version int `json:"version"`; Tasks map[string]TaskSchema `json:"tasks"` }
 if err := json.Unmarshal(data,&document); err != nil { return err }
 if document.Version != 1 { return fmt.Errorf("unsupported option schema version") }
 for task := range config.Tasks {
  schema, ok := document.Tasks[task]; if !ok { return fmt.Errorf("missing schema for task %s",task) }
  if _, ok := schema.Inputs["source"]; !ok { return fmt.Errorf("missing source input for task %s",task) }
  for key, rule := range schema.Options {
   if key == "inputs" { return fmt.Errorf("reserved option inputs") }
   switch rule.Type { case "string","boolean","integer","number": default: return fmt.Errorf("unsupported option type for %s.%s",task,key) }
   if rule.Pattern != "" { if _,err := regexp.Compile(rule.Pattern); err != nil { return err } }
   if len(rule.Default)>0 { if err := validateValue(rule.Default,rule); err != nil { return fmt.Errorf("invalid default %s.%s: %w",task,key,err) } }
  }
 }
 config.Schemas = document.Tasks
 if config.Bundles.MaxArchiveBytes <= 0 { config.Bundles.MaxArchiveBytes = 2147483648 }
 if config.Bundles.MaxFileBytes <= 0 { config.Bundles.MaxFileBytes = 2147483648 }
 if config.Bundles.MaxTotalBytes <= 0 { config.Bundles.MaxTotalBytes = 4294967296 }
 if config.Bundles.MaxFiles <= 0 { config.Bundles.MaxFiles = 8 }
 if config.Worker.TaskTimeout <= 0 || config.Worker.DownloadTimeout <= 0 || config.Worker.PollInterval <= 0 { return fmt.Errorf("timeouts and polling must be positive") }
 return nil
}
