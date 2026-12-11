package main

import (
 "context"
 "encoding/json"
 "fmt"
 "io"
 "log"
 "os"
 "os/exec"
 "path/filepath"
 "regexp"
 "syscall"
 "time"
)

func scriptExistsAndExecutable(path string)bool{info,err:=os.Stat(path);return err==nil&&info.Mode().IsRegular()&&info.Mode()&0111!=0}
// Keep the beginning of logs without allowing an unbounded allocation.
type boundedLog struct{ data []byte }
func (b *boundedLog) Write(p []byte)(int,error){n:=len(p);remaining:=65536-len(b.data);if remaining>len(p){remaining=len(p)};if remaining>0{b.data=append(b.data,p[:remaining]...)};return n,nil}

func executeTask(ctx context.Context,task *Task,taskConfig TaskConfig,taskDir string)(string,error){
 schema,ok:=config.Schemas[task.TaskType];if !ok{return "",fmt.Errorf("missing task schema")}
 options,err:=validateOptions(task.TaskOptions,schema);if err!=nil{return "",err}
 downloaded:=filepath.Join(taskDir,"download")
 if err:=downloadInput(ctx,task.FileURL,downloaded,config.API.APIKey,config.Worker.DownloadTimeout,config.Bundles.MaxArchiveBytes);err!=nil{return "",err}
 inputs,err:=unpackInputs(ctx,downloaded,taskDir,config.Bundles,schema,options);if err!=nil{return "",err}
 source:=inputs["source"]
 source.Path,err=prepareAudioFile(ctx,source.Path,taskDir,taskConfig.AudioPrep,options.String("ffmpeg_filters"));if err!=nil{return "",err};inputs["source"]=source
 for role,input:=range inputs {
  if role=="source"{continue}
  if prep:=schema.Inputs[role].AudioPrep;prep!=nil{
   dir:=filepath.Join(taskDir,"prepared-"+role);if err:=os.Mkdir(dir,0700);err!=nil{return "",err}
   input.Path,err=prepareAudioFile(ctx,input.Path,dir,prep,"");if err!=nil{return "",err};inputs[role]=input
  }
 }
 ext:=options.String("output_format");if ext==""{ext=taskConfig.DefaultOutputExtension};if ext==""{ext="bin"};if ext[0]!='.'{ext="."+ext}
 if !regexp.MustCompile(`^\.[a-z0-9]{1,10}$`).MatchString(ext){return "",fmt.Errorf("invalid output extension")}
 output:=filepath.Join(taskDir,"result"+ext)
 options["inputs"],_=json.Marshal(inputs)
 payload,err:=json.Marshal(options);if err!=nil{return "",err}
 if err:=os.WriteFile(filepath.Join(taskDir,"input-manifest.json"),options["inputs"],0600);err!=nil{return "",err}
 cmd:=exec.CommandContext(ctx,taskConfig.Script,source.Path,taskDir,output,string(payload))
 cmd.SysProcAttr=&syscall.SysProcAttr{Setpgid:true}
 cmd.Cancel=func()error{if cmd.Process==nil{return os.ErrProcessDone};err:=syscall.Kill(-cmd.Process.Pid,syscall.SIGKILL);if err==syscall.ESRCH{return os.ErrProcessDone};return err}
 cmd.WaitDelay=2*time.Second
 var stdout,stderr boundedLog
 cmd.Stdout=&stdout;cmd.Stderr=&stderr
 if config.Worker.Verbose{cmd.Stdout=io.MultiWriter(os.Stdout,&stdout);cmd.Stderr=io.MultiWriter(os.Stderr,&stderr)}
 if err:=cmd.Run();err!=nil{if ctx.Err()!=nil{return "",ctx.Err()};return "",fmt.Errorf("script execution failed: %w - stderr: %s - stdout: %s",err,stderr.data,stdout.data)}
 info,err:=os.Lstat(output);if err!=nil{return "",err};if !info.Mode().IsRegular()||info.Size()==0{return "",fmt.Errorf("output is not a nonempty regular file")}
 return output,nil
}
func runScriptTask(task *Task,taskConfig TaskConfig){
 start:=time.Now();ctx,cancel:=context.WithTimeout(context.Background(),time.Duration(config.Worker.TaskTimeout)*time.Second);defer cancel()
 dir,err:=os.MkdirTemp(config.Worker.WorkDir,"task-");if err!=nil{sendErrorResult(task,start,err.Error());return};defer os.RemoveAll(dir)
 output,err:=executeTask(ctx,task,taskConfig,dir);if err!=nil{sendErrorResult(task,start,err.Error());return}
 sendResult(Result{TaskID:task.TaskID,TaskType:task.TaskType,Status:"completed",ProcessingTime:time.Since(start).Seconds(),ResultFileExt:filepath.Ext(output)[1:]},output)
 log.Printf("Task %s completed in %.2fs",task.TaskID,time.Since(start).Seconds())
}
