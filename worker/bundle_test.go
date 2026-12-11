package main

import (
 "archive/zip"
 "bytes"
 "context"
 "encoding/binary"
 "encoding/json"
 "io"
 "net/http"
 "net/http/httptest"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "testing"
 "time"
)
func testSchemas(t *testing.T){
 t.Helper();config=Config{};config.OptionSchemaFile="../webroot/config/task-schemas.json";config.Worker.TaskTimeout=30;config.Worker.DownloadTimeout=30;config.Worker.PollInterval=1
 config.Tasks=map[string]TaskConfig{"cohere":{},"transcription":{},"transcriptionx":{},"demucs":{},"omnivoice":{}}
 config.Bundles.AllowLegacy=true
 if err:=loadSchemas("config.yaml");err!=nil{t.Fatal(err)}
}
func TestOptionCases(t *testing.T){
 testSchemas(t);data,err:=os.ReadFile("../tests/option-cases.json");if err!=nil{t.Fatal(err)}
 var cases []struct{Task string `json:"task"`;Options TaskOptions `json:"options"`;Valid bool `json:"valid"`};if err:=json.Unmarshal(data,&cases);err!=nil{t.Fatal(err)}
 for _,c:=range cases{result,err:=validateOptions(c.Options,config.Schemas[c.Task]);if (err==nil)!=c.Valid{t.Fatalf("%s %s: %v",c.Task,c.Options,err)};if c.Valid&&c.Task=="cohere"&&result.String("output_format")!="zip"{t.Fatal("default not applied")}}
}
type zipEntry struct{name,data string;mode os.FileMode}
func makeZIP(t *testing.T,entries []zipEntry)[]byte{
 t.Helper();var buf bytes.Buffer;writer:=zip.NewWriter(&buf)
 for _,entry:=range entries{h:=&zip.FileHeader{Name:entry.name,Method:zip.Deflate};if entry.mode!=0{h.SetMode(entry.mode)};f,err:=writer.CreateHeader(h);if err!=nil{t.Fatal(err)};if _,err:=io.WriteString(f,entry.data);err!=nil{t.Fatal(err)}}
 if err:=writer.Close();err!=nil{t.Fatal(err)};return buf.Bytes()
}
func unpackTest(t *testing.T,data []byte,limits BundleLimits,schema TaskSchema,options TaskOptions)(map[string]InputFile,error){
 t.Helper();dir:=t.TempDir();filename:=filepath.Join(dir,"download");if err:=os.WriteFile(filename,data,0600);err!=nil{t.Fatal(err)}
 return unpackInputs(context.Background(),filename,dir,limits,schema,options)
}
func TestBundles(t *testing.T){
 testSchemas(t);schema:=config.Schemas["demucs"];options,_:=validateOptions(TaskOptions{"model":json.RawMessage(`"voxlock"`)},schema)
 manifest:=`{"version":1,"inputs":[{"role":"source","path":"inputs/audio.wav","original_name":"original.mp4"},{"role":"voice_reference","path":"inputs/ref.wav","original_name":"voice.wav"}]}`
 valid:=[]zipEntry{{"manifest.json",manifest,0},{"inputs/audio.wav","audio",0},{"inputs/ref.wav","voice",0}}
 inputs,err:=unpackTest(t,makeZIP(t,valid),config.Bundles,schema,options);if err!=nil{t.Fatal(err)}
 if inputs["source"].OriginalName!="original.mp4"||filepath.Ext(inputs["source"].Path)!=".wav"{t.Fatal("names not preserved")}
 cases:=map[string][]zipEntry{
  "traversal":{{"../escape","x",0}},"absolute":{{"/escape","x",0}},"windows":{{`C:\escape`,"x",0}},
  "symlink":{{"audio.wav","/etc/passwd",os.ModeSymlink|0777}},"duplicate":{{"a.wav","x",0},{"a.wav","y",0}},
  "case collision":{{"a.wav","x",0},{"A.wav","y",0}},"ambiguous":{{"a.wav","x",0},{"b.wav","y",0}},
  "bad manifest":{{"manifest.json","not json",0}},"unknown version":{{"manifest.json",`{"version":2,"inputs":[]}`,0}},
  "unknown role":{{"manifest.json",`{"version":1,"inputs":[{"role":"evil","path":"x"}]}`,0},{"x","x",0}},
  "duplicate role":{{"manifest.json",`{"version":1,"inputs":[{"role":"source","path":"x"},{"role":"source","path":"y"}]}`,0},{"x","x",0},{"y","y",0}},
  "unreferenced":append(append([]zipEntry{},valid...),zipEntry{"extra","x",0}),
 }
 for name,entries:=range cases{t.Run(name,func(t *testing.T){if _,err:=unpackTest(t,makeZIP(t,entries),config.Bundles,schema,options);err==nil{t.Fatal("unsafe ZIP accepted")}})}
 single:=makeZIP(t,[]zipEntry{{"audio.wav","audio",0}});if _,err:=unpackTest(t,single,config.Bundles,schema,options);err!=nil{t.Fatal(err)}
 if _,err:=unpackTest(t,[]byte("old audio"),config.Bundles,schema,options);err!=nil{t.Fatal(err)}
 limits:=config.Bundles;limits.AllowLegacy=false;if _,err:=unpackTest(t,[]byte("old audio"),limits,schema,options);err==nil{t.Fatal("legacy accepted")}
 limits=config.Bundles;limits.MaxFileBytes=2;if _,err:=unpackTest(t,single,limits,schema,options);err==nil{t.Fatal("oversized file accepted")}
 limits=config.Bundles;limits.MaxTotalBytes=4;if _,err:=unpackTest(t,makeZIP(t,valid),limits,schema,options);err==nil{t.Fatal("oversized total accepted")}
 other,_:=validateOptions(TaskOptions{},schema);if _,err:=unpackTest(t,makeZIP(t,valid),config.Bundles,schema,other);err==nil{t.Fatal("reference accepted for non-VoxLock")}
 if _,err:=unpackTest(t,[]byte("PK broken ZIP"),config.Bundles,schema,options);err==nil{t.Fatal("bad ZIP fell back to media")}
}
func testWAV()[]byte{
 var b bytes.Buffer;b.WriteString("RIFF");_ = binary.Write(&b,binary.LittleEndian,uint32(36+320));b.WriteString("WAVEfmt ");_ = binary.Write(&b,binary.LittleEndian,uint32(16));_ = binary.Write(&b,binary.LittleEndian,uint16(1));_ = binary.Write(&b,binary.LittleEndian,uint16(1));_ = binary.Write(&b,binary.LittleEndian,uint32(16000));_ = binary.Write(&b,binary.LittleEndian,uint32(32000));_ = binary.Write(&b,binary.LittleEndian,uint16(2));_ = binary.Write(&b,binary.LittleEndian,uint16(16));b.WriteString("data");_ = binary.Write(&b,binary.LittleEndian,uint32(320));b.Write(make([]byte,320));return b.Bytes()
}
func TestExecuteBundle(t *testing.T){
 if _,err:=exec.LookPath("ffmpeg");err!=nil{t.Skip("ffmpeg missing")};testSchemas(t)
 data:=makeZIP(t,[]zipEntry{{"clip.wav",string(testWAV()),0}})
 server:=httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){w.Write(data)}));defer server.Close()
 dir:=t.TempDir();script:=filepath.Join(dir,"run.sh");if err:=os.WriteFile(script,[]byte("#!/bin/sh\nprintf '%s' \"$4\" > \"$3\"\n"),0700);err!=nil{t.Fatal(err)}
 task:=Task{TaskID:"test",TaskType:"cohere",FileURL:server.URL,TaskOptions:TaskOptions{"transcript_mode":json.RawMessage(`"clean"`)}}
 output,err:=executeTask(context.Background(),&task,TaskConfig{Script:script,AudioPrep:&AudioPrep{SampleRate:16000,Channels:1,Format:"wav"}},dir);if err!=nil{t.Fatal(err)}
 result,err:=os.ReadFile(output);if err!=nil{t.Fatal(err)};var got struct{Mode string `json:"transcript_mode"`;Inputs map[string]InputFile `json:"inputs"`};if err:=json.Unmarshal(result,&got);err!=nil{t.Fatal(err)}
 if got.Mode!="clean"||filepath.Base(got.Inputs["source"].Path)!="prepared.wav"{t.Fatal(string(result))}
 if bytes,err:=os.ReadFile(got.Inputs["source"].Path);err!=nil||!strings.HasPrefix(string(bytes),"RIFF"){t.Fatal("prepared audio missing")}
 // Invalid options are rejected before any download or command execution.
 task.TaskOptions["extra"]=json.RawMessage(`true`);task.FileURL="invalid"
 if _,err:=executeTask(context.Background(),&task,TaskConfig{Script:script},dir);err==nil||!strings.Contains(err.Error(),"unknown option"){t.Fatal(err)}
}
func TestPHPCreatedBundle(t *testing.T){
 testSchemas(t);data,err:=os.ReadFile("../tests/fixtures/php-bundle.zip");if os.IsNotExist(err){t.Skip("PHP HTTP fixture generated in CI")};if err!=nil{t.Fatal(err)}
 options,_:=validateOptions(TaskOptions{},config.Schemas["cohere"])
 inputs,err:=unpackTest(t,data,config.Bundles,config.Schemas["cohere"],options);if err!=nil{t.Fatal(err)};if inputs["source"].OriginalName!="original.mp4"{t.Fatal(inputs)}
}

func TestTaskTimeoutAndDownloadLimit(t *testing.T){
 testSchemas(t)
 server:=httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){w.Write([]byte("123456"))}));defer server.Close()
 if err:=downloadInput(context.Background(),server.URL,filepath.Join(t.TempDir(),"download"),"",2,2);err==nil{t.Fatal("download limit ignored")}
 dir:=t.TempDir();script:=filepath.Join(dir,"sleep.sh");if err:=os.WriteFile(script,[]byte("#!/bin/sh\nsleep 30 &\nwait\n"),0700);err!=nil{t.Fatal(err)}
 ctx,cancel:=context.WithTimeout(context.Background(),200*time.Millisecond);defer cancel()
 start:=time.Now();task:=Task{TaskType:"cohere",FileURL:server.URL}
 if _,err:=executeTask(ctx,&task,TaskConfig{Script:script},dir);err==nil{t.Fatal("timeout ignored")}
 if time.Since(start)>3*time.Second{t.Fatal("child process was not killed")}
}
