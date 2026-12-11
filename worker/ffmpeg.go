package main

import (
 "context"
 "fmt"
 "os/exec"
 "path/filepath"
 "strconv"
 "strings"
)

func prepareAudioFile(ctx context.Context,input,workdir string,prep *AudioPrep,filterNames string)(string,error){
 var filters []string
 for _,name:=range strings.Split(filterNames,","){if name==""{continue};definition,ok:=config.FFmpeg.Filters[name];if !ok{return "",fmt.Errorf("unknown audio filter %q",name)};filters=append(filters,definition)}
 if prep==nil&&len(filters)==0{return input,nil}
 working:=input
 if len(filters)>0 {
  working=filepath.Join(workdir,"filtered.wav")
  if err:=runFFmpeg(ctx,input,working,[]string{"-af",strings.Join(filters,","),"-c:a","pcm_s16le"});err!=nil{return "",err}
 }
 if prep==nil{return working,nil}
 if prep.Format!=""&&prep.Format!="wav"{return "",fmt.Errorf("unsupported audio preparation format")}
 rate,channels:=prep.SampleRate,prep.Channels;if rate==0{rate=44100};if channels==0{channels=1}
 output:=filepath.Join(workdir,"prepared.wav")
 err:=runFFmpeg(ctx,working,output,[]string{"-ac",strconv.Itoa(channels),"-ar",strconv.Itoa(rate),"-c:a","pcm_s16le"})
 return output,err
}
func runFFmpeg(ctx context.Context,input,output string,options []string)error{
 args:=[]string{"-nostdin","-hide_banner","-loglevel","error","-y","-protocol_whitelist","file,pipe","-i",input,"-vn"};args=append(args,options...);args=append(args,output)
 cmd:=exec.CommandContext(ctx,"ffmpeg",args...)
 var logs boundedLog;cmd.Stderr=&logs
 err:=cmd.Run();if err!=nil{return fmt.Errorf("audio preparation: %w: %s",err,logs.data)};return nil
}
