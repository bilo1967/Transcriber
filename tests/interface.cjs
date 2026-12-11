// Run actual UI handlers with media and HTTP boundaries replaced by test doubles.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert/strict');
const root = path.resolve(__dirname, '..');
class Element {
  constructor(tag='div') { this.tag=tag; this.children=[]; this.listeners={}; this.value=''; this.dataset={}; this.files=[]; this.disabled=false; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren() { this.children=[]; this.value=''; }
  get options() { return this.children.flatMap(e=>e.tag==='optgroup'?e.children:[e]); }
  addEventListener(type, cb) { this.listeners[type]=cb; }
}
const elements = new Map(), callbacks = new Map(), requests = [];
function el(id) { if(!elements.has(id))elements.set(id,new Element());return elements.get(id); }
function descendants(element) { return element.children.flatMap(child=>[child,...descendants(child)]); }
const document = {
  getElementById:el,
  createElement:tag=>new Element(tag),
  querySelectorAll:()=>descendants(el('transcriptionExtraOptions')).filter(e=>e.dataset.optionName)
};
let ready;
function $(selector) {
  if(selector===document)return {ready:fn=>{ready=fn;},on:()=>{}};
  if(typeof selector==='object')return selector;
  const item=el(selector.startsWith('#')?selector.slice(1):selector);
  return {0:item,on:(type,...args)=>callbacks.set(selector+':'+type,args.at(-1)),attr:()=> 'csrf',
    val:(value)=>{if(value===undefined)return item.value;item.value=value;return $(selector);},
    is:()=>false,prop:()=>$(selector),text:()=>$(selector),html:()=>$(selector),show:()=>{},hide:()=>{},
    toggleClass:()=>$(selector),removeClass:()=>$(selector),addClass:()=>$(selector),
    has:()=>({find:()=>({removeClass:()=>{}})})};
}
$.getJSON=(url, cb)=>{cb({tasks:[]});return {fail:()=>{}};};
$.ajax=options=>requests.push(options);
const context = {window:{},document,$,FormData,Option:class extends Element { constructor(label,value){super('option');this.label=label;this.value=value;} },bootstrap:{Tooltip:class{setContent(){}}},setInterval:()=>{},requestAnimationFrame:fn=>fn(),console:{log:()=>{}},showAlert:()=>{throw Error('Unexpected alert');}};
context.window.ffmpegTools={init:async()=>{},analyzeMediaFile:async()=>({hasAudio:true,hasVideo:false,duration:12})};
el('transcriptionCatalog').textContent=fs.readFileSync(path.join(root,'webroot/config/transcription-models.json'),'utf8');
vm.createContext(context);
for (const file of ['transcription-models.js','app.js'])vm.runInContext(fs.readFileSync(path.join(root,'webroot/js',file),'utf8'),context);
(async()=>{
  await ready();
  const models=el('transcriptionModelSelect'),languages=el('transcriptionLanguageSelect');
  const select=id=>{models.value=id;models.listeners.change();};
  assert.equal(models.options.length,14);
  assert.equal(models.value,'whisperx-large-v3-turbo');
  languages.value='it';select('whisper-large-v3');assert.equal(languages.value,'it');
  select('whisper-small-en');assert.equal(languages.value,'en');assert.equal(languages.disabled,true);
  select('cohere-transcribe-2.0');assert.equal(languages.disabled,false);assert.equal(languages.options.length,15);
  assert.equal(document.querySelectorAll().length,1);
  document.querySelectorAll()[0].value='clean';languages.value='es';
  const audio=new Blob(['audio'],{type:'audio/wav'});audio.name='original.wav';el('fileInput').files=[audio];
  await callbacks.get('#uploadBtn:click')();
  let body=requests.at(-1).data;
  assert.equal(body.get('transcription_model_id'),'cohere-transcribe-2.0');
  assert.equal(JSON.parse(body.get('task_options')).transcript_mode,'clean');
  assert.equal(body.get('original_name'),'original.wav');
  select('whisper-large-v3');assert.equal(document.querySelectorAll().length,0);
  await callbacks.get('#uploadBtn:click')();body=requests.at(-1).data;
  assert.equal(JSON.parse(body.get('task_options')).transcript_mode,undefined);
  // Changing the model while media analysis is pending must not change this task.
  select('cohere-transcribe-2.0-nano');
  let complete;
  context.window.ffmpegTools.analyzeMediaFile=()=>new Promise(resolve=>{complete=resolve;});
  const pending=callbacks.get('#uploadBtn:click')();select('whisperx-medium');complete({hasAudio:true,hasVideo:false,duration:1});await pending;
  assert.equal(requests.at(-1).data.get('transcription_model_id'),'cohere-transcribe-2.0-nano');
  context.window.ffmpegTools.analyzeMediaFile=async()=>({hasAudio:true,hasVideo:false,duration:1});
  const click=callbacks.get('#task-selector .nav-link:click');
  click.call({addClass(){},data:key=>key==='task-type'?'demucs':'.demucs-panel'},{preventDefault(){}});
  el('demucsModelSelect').value='voxlock';el('voiceReferenceInput').files=[audio];
  await callbacks.get('#uploadBtn:click')();body=requests.at(-1).data;
  assert.equal(body.get('task_type'),'demucs');assert.equal(body.get('voice_reference').size,audio.size);
  el('demucsModelSelect').value='hush';await callbacks.get('#uploadBtn:click')();
  assert.equal(requests.at(-1).data.get('voice_reference'),null);
  console.log('UI: languages, Cohere controls, option reset, upload snapshot and VoxLock reference OK');
})().catch(error=>{console.error(error);process.exit(1);});
