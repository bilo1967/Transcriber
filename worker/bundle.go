package main

import (
 "archive/zip"
 "bytes"
 "context"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "path"
 "path/filepath"
 "strings"
 "unicode"
)

type bundleManifest struct { Version int `json:"version"`; Inputs []bundleInput `json:"inputs"` }
type bundleInput struct { Role string `json:"role"`; Path string `json:"path"`; OriginalName string `json:"original_name"` }
type contextReader struct { ctx context.Context; reader io.Reader }
func (r contextReader) Read(p []byte)(int,error){if err:=r.ctx.Err();err!=nil{return 0,err};return r.reader.Read(p)}
func safeBundlePath(name string) bool {
 return name != "" && name != "." && path.Clean(name) == name && !strings.HasPrefix(name,"/") && !strings.HasPrefix(name,"../") && !strings.ContainsAny(name,"\\:") && len(name)<=512 && strings.Count(name,"/")<=8 && strings.IndexFunc(name,unicode.IsControl)<0
}
func validateInputs(inputs map[string]InputFile, schema TaskSchema, options TaskOptions) error {
 if len(inputs)==0 { return fmt.Errorf("empty input bundle") }
 for role := range inputs {
  rule,ok := schema.Inputs[role]; if !ok { return fmt.Errorf("unsupported input role %q",role) }
  if rule.Model!="" && options.String("model")!=rule.Model { return fmt.Errorf("input %s requires model %s",role,rule.Model) }
 }
 for role,rule := range schema.Inputs { if _,ok:=inputs[role];rule.Required&&!ok { return fmt.Errorf("missing input %s",role) } }
 return nil
}

func unpackInputs(ctx context.Context, filename, workdir string, limits BundleLimits, schema TaskSchema, options TaskOptions) (map[string]InputFile,error) {
 header := make([]byte,4)
 file,err := os.Open(filename); if err!=nil{return nil,err}; _,_ = io.ReadFull(file,header); file.Close()
 if !bytes.HasPrefix(header,[]byte("PK")) {
  if !limits.AllowLegacy { return nil,fmt.Errorf("ZIP input required") }
  result:=map[string]InputFile{"source":{Path:filename,OriginalName:"input"}}
  return result,validateInputs(result,schema,options)
 }
 reader,err:=zip.OpenReader(filename);if err!=nil{return nil,fmt.Errorf("invalid ZIP: %w",err)};defer reader.Close()
 files:=map[string]*zip.File{};seen:=map[string]bool{};var total uint64
 if len(reader.File)>limits.MaxFiles*4+16 { return nil,fmt.Errorf("too many ZIP entries") }
 for _,f:=range reader.File {
  name:=f.Name;if f.FileInfo().IsDir(){name=strings.TrimSuffix(name,"/")}
  if !safeBundlePath(name){return nil,fmt.Errorf("unsafe ZIP path %q",f.Name)}
  lower:=strings.ToLower(name);if seen[lower]{return nil,fmt.Errorf("duplicate ZIP path %q",name)};seen[lower]=true
  if f.Mode()&os.ModeType!=0 && !f.FileInfo().IsDir(){return nil,fmt.Errorf("ZIP links and special files are forbidden")}
  if f.FileInfo().IsDir(){continue}
  if f.UncompressedSize64>uint64(limits.MaxFileBytes)||f.UncompressedSize64>uint64(limits.MaxTotalBytes)-total{return nil,fmt.Errorf("ZIP size limit exceeded")};total+=f.UncompressedSize64
  files[name]=f
 }
 if len(files)>limits.MaxFiles+1{return nil,fmt.Errorf("too many ZIP files")}
 manifest:=bundleManifest{Version:1}
 if mf,ok:=files["manifest.json"];ok {
  if mf.UncompressedSize64>65536{return nil,fmt.Errorf("manifest too large")}
  stream,err:=mf.Open();if err!=nil{return nil,err};data,err:=io.ReadAll(io.LimitReader(stream,65537));stream.Close();if err!=nil{return nil,err}
  if len(data)>65536{return nil,fmt.Errorf("manifest too large")}
  decoder:=json.NewDecoder(bytes.NewReader(data));decoder.DisallowUnknownFields()
  if err:=decoder.Decode(&manifest);err!=nil{return nil,fmt.Errorf("invalid manifest: %w",err)}
  if decoder.Decode(new(interface{}))!=io.EOF{return nil,fmt.Errorf("trailing manifest data")}
  if manifest.Version!=1{return nil,fmt.Errorf("unsupported manifest version")}
 } else {
  if len(files)!=1{return nil,fmt.Errorf("manifest required for multiple inputs")}
  for name:=range files {manifest.Inputs=[]bundleInput{{Role:"source",Path:name,OriginalName:path.Base(name)}}}
 }
 if len(manifest.Inputs)>limits.MaxFiles{return nil,fmt.Errorf("too many manifest inputs")}
 result:=map[string]InputFile{};used:=map[string]bool{}
 for _,entry:=range manifest.Inputs {
  if _,ok:=result[entry.Role];ok{return nil,fmt.Errorf("duplicate input role %q",entry.Role)}
  if !safeBundlePath(entry.Path)||entry.Path=="manifest.json"||used[entry.Path]{return nil,fmt.Errorf("invalid manifest path")}
  if _,ok:=files[entry.Path];!ok{return nil,fmt.Errorf("missing input file %s",entry.Path)};used[entry.Path]=true
  if len(entry.OriginalName)>512||strings.IndexFunc(entry.OriginalName,unicode.IsControl)>=0{return nil,fmt.Errorf("invalid original filename")}
  result[entry.Role]=InputFile{Path:filepath.Join(workdir,"inputs",filepath.FromSlash(entry.Path)),OriginalName:entry.OriginalName}
 }
 expected:=len(used);if _,ok:=files["manifest.json"];ok{expected++};if expected!=len(files){return nil,fmt.Errorf("unreferenced ZIP files")}
 if err:=validateInputs(result,schema,options);err!=nil{return nil,err}
 var extracted int64
 for _,entry:=range manifest.Inputs {
  if err:=ctx.Err();err!=nil{return nil,err}
  destination:=result[entry.Role].Path
  if err:=os.MkdirAll(filepath.Dir(destination),0700);err!=nil{return nil,err}
  input,err:=files[entry.Path].Open();if err!=nil{return nil,err}
  output,err:=os.OpenFile(destination,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if err!=nil{input.Close();return nil,err}
  remaining:=limits.MaxFileBytes;if limits.MaxTotalBytes-extracted<remaining{remaining=limits.MaxTotalBytes-extracted}
  n,copyErr:=io.Copy(output,io.LimitReader(contextReader{ctx:ctx,reader:input},remaining+1));input.Close();closeErr:=output.Close();extracted+=n
  if copyErr!=nil{return nil,copyErr};if closeErr!=nil{return nil,closeErr};if n>remaining{return nil,fmt.Errorf("extracted ZIP size exceeded")}
 }
 return result,nil
}
