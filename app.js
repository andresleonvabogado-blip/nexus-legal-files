'use strict';
const $=id=>document.getElementById(id), token=document.querySelector('meta[name=nexus-token]').content;
const titles={home:'Tu espacio de trabajo',legal:'Legal & Files',auto:'Nexus Automate',monitor:'Nexus PC Monitor',pdf:'PDF & Scan Studio'};
function msg(t,e=false){$('message').textContent=t;$('message').classList.toggle('error',e)}
async function api(p,d={}){const r=await fetch('/api/'+p,{method:'POST',headers:{'Content-Type':'application/json','X-Nexus-Token':token},body:JSON.stringify(d)});const x=await r.json();if(!r.ok)throw Error(x.error||'Error');return x}
function form(f){return Object.fromEntries(new FormData(f))}
function make(tag,text,cls){let e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e}
function record(parent,heading,lines,action){const e=make('div','','record');e.append(make('b',heading));for(const line of lines)e.append(make('small',line));if(action){const b=make('button','Editar');b.onclick=action;e.append(b)}parent.append(e)}
function bind(id,fn){$(id).addEventListener('submit',async e=>{e.preventDefault();const b=e.target.querySelector('button[type=submit],button:not([type])');if(b)b.disabled=true;try{msg('Procesando…');await fn(e.target)}catch(err){msg(err.message,true)}finally{if(b)b.disabled=false}})}
let cases=[];
async function loadCases(){cases=await api('cases');const now=new Date(),today=[now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-');$('caseCount').textContent=cases.length;$('activeCount').textContent=cases.filter(c=>c.status==='Activo').length;$('dueCount').textContent=cases.filter(c=>c.due&&c.due<=today&&c.status!=='Cerrado').length;$('cases').replaceChildren();
 for(const c of cases)record($('cases'),c.title,[c.client+' · '+c.status,(c.radicado||'Sin radicado')+' · '+(c.due||'Sin vencimiento')],()=>{for(const [k,v] of Object.entries(c)){const e=$('caseForm').elements.namedItem(k);if(e)e.value=v??''}$('actionCase').value=c.id;loadActions().catch(e=>msg(e.message,true))});
 if(!cases.length)$('cases').append(make('p','Todavía no tienes expedientes.','muted'));
 for(const id of ['actionCase','indexCase','searchCase']){const s=$(id),old=s.value;s.replaceChildren();if(id!=='actionCase')s.append(new Option(id==='searchCase'?'Todos':'Sin asociación',''));for(const c of cases)s.append(new Option(c.title,c.id));if([...s.options].some(o=>o.value===old))s.value=old}
 await loadActions()
}
async function loadActions(){$('actions').replaceChildren();if(!$('actionCase').value)return;for(const a of await api('actions',{id:$('actionCase').value}))record($('actions'),a.day,[a.note])}
$('actionCase').onchange=()=>loadActions().catch(e=>msg(e.message,true));
$('caseForm').addEventListener('reset',()=>{$('caseForm').elements.namedItem('id').value=''});
$('clearIndex').onclick=async()=>{
 if(!confirm('¿Vaciar todo el índice local y sus asociaciones? Se conservan los expedientes y los archivos originales.'))return;
 try{await api('clear-index');$('files').replaceChildren();msg('Índice vaciado.')}catch(e){msg(e.message,true)}
};
bind('caseForm',async f=>{const saved=await api('save',form(f));f.reset();await loadCases();$('actionCase').value=saved.id;await loadActions();msg('Expediente guardado.')});
bind('actionForm',async f=>{await api('action',form(f));f.elements.note.value='';await loadActions();msg('Actuación registrada.')});
async function search(){const rows=await api('search',form($('searchForm')));$('files').replaceChildren();for(const f of rows)record($('files'),f.name,[f.path,Math.round(f.size/1024)+' KB'+(f.copies>1?' · '+f.copies+' copias idénticas':''),f.preview||'Sin texto indexado']);if(!rows.length)$('files').append(make('p','Sin coincidencias.','muted'));return rows.length}
bind('indexForm',async f=>{const r=await api('index',form(f));await search();msg(r.indexed+' archivos indexados · '+r.skipped+' omitidos'+(r.truncated?' · Límite de 600 archivos alcanzado.':''))});
bind('searchForm',async()=>msg((await search())+' resultados (máximo 300).'));
$('close').onclick=async()=>{if(!confirm('¿Cerrar el motor de Nexus?'))return;try{await api('close');msg('Motor cerrado. Puedes cerrar esta pestaña.')}catch(e){msg(e.message,true)}};

function download(b,name){const u=URL.createObjectURL(new Blob([b]));const a=document.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),30000)}
for(const [id,action] of [['backup','backup'],['exportCases','export']])$(id).onclick=async()=>{try{if(action==='backup'&&!confirm('La copia NO está cifrada. ¿Continuar?'))return;const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Nexus-Token':token,Accept:'application/octet-stream'},body:'{}'});
if(!r.ok)throw Error((await r.json()).error);
download(await r.blob(),action==='backup'?'Nexus-Legal-Backup.sqlite3':'Nexus-Legal-Expedientes.csv');msg('Descarga preparada.')}catch(e){msg(e.message,true)}};
loadCases().catch(e=>msg(e.message,true));
