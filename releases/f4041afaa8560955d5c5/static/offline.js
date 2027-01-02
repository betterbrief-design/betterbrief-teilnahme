/* Static participant shell. No server API, administration, uploads or deployment. */
let token='';
const el=id=>document.getElementById(id);
const drafts=()=>false;
const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
const button=(text,action)=>{const b=node('button',text);b.type='button';b.addEventListener('click',action);return b;};
const storageKey='betterbrief.static.participant.v1';
let publication,session=null,worker,sequence=0;
const pending=new Map();
const participantReady=(async()=>{
  const response=await fetch(new URL('catalog.json',document.baseURI));
  if(!response.ok)throw Error('Veröffentlichter Katalog fehlt.');
  publication=await response.json();
  let stored;
  try{stored=localStorage.getItem(storageKey);}catch{throw Error('Browserspeicher nicht verfügbar. Bitte dauerhafte Speicherung erlauben.');}
  if(stored){
    try{
      session=JSON.parse(stored);
      if(session.schema!==1||!session.run||!session.snapshot?.posters?.length||!session.release)throw Error();
    }catch{throw Error('Gespeicherter Durchlauf ist beschädigt. Browserdaten nicht ungeprüft löschen.');}
    if(session.release!==publication.version){
      const previous=new URL(`../${encodeURIComponent(session.release)}/`,document.baseURI);
      const check=await fetch(new URL('catalog.json',previous));
      if(!check.ok)throw Error('Der Katalog deines bisherigen Durchlaufs ist nicht mehr verfügbar. Kein automatischer Wechsel.');
      const notice=node('p','Dein bisheriger Durchlauf verwendet einen älteren Katalogstand.');
      const resume=node('a','Bisherigen Durchlauf fortsetzen');resume.href=new URL('index.html',previous).href+location.hash;
      notice.append(document.createTextNode(' '),resume);
      const restart=button('Aktuellen Katalog verwenden',()=>{
        if(confirm('Bisherigen Durchlauf und Antworten ersetzen?')){localStorage.removeItem(storageKey);location.reload();}
      });
      notice.append(document.createTextNode(' '),restart);el('participant-error').before(notice);
      throw Error('Bitte bisherigen Stand fortsetzen oder den Wechsel ausdrücklich bestätigen.');
    }
  }
})();
function save(next){
  try{localStorage.setItem(storageKey,JSON.stringify(next));}
  catch{throw Error('Speichern fehlgeschlagen. Der vorherige bestätigte Stand bleibt erhalten.');}
  session=next;
}
async function exportEventBrief(brief,format){
  // Deliberately independent of participantReady: older runs must not block briefing exports.
  const result=await calculate({operation:'event_export',brief,format});
  return {blob:new Blob([Uint8Array.from(atob(result.base64),c=>c.charCodeAt(0))],{type:result.media}),filename:result.filename};
}
function publicRun(){
  if(!session)return null;
  const r=session.run,p=session.snapshot.posters[r.position];
  return {...r,total:session.snapshot.posters.length,answered:Object.keys(session.answers).length,
    answer:session.answers[p.id]??null,poster:{id:p.id,pin_url:p.pin_url,image_url:p.image_url},
    next_image_url:r.status==='active'?session.snapshot.posters[r.position+1]?.image_url:null};
}
function calculate(input){
  if(!worker){
    worker=new Worker(new URL('static/offline_worker.js',document.baseURI));
    worker.onmessage=({data})=>{const task=pending.get(data.id);if(!task)return;pending.delete(data.id);clearTimeout(task.timer);data.error?task.reject(Error(data.error)):task.resolve(data.result);};
    worker.onerror=()=>{for(const task of pending.values()){clearTimeout(task.timer);task.reject(Error('Browserberechnung konnte nicht geladen werden. Internetverbindung prüfen und neu laden.'));}pending.clear();worker.terminate();worker=null;};
  }
  return new Promise((resolve,reject)=>{
    const id=++sequence;
    const timer=setTimeout(()=>{pending.delete(id);reject(Error('Berechnung dauert zu lange. Bitte erneut laden.'));},120000);
    pending.set(id,{resolve,reject,timer});worker.postMessage({id,input});
  });
}
async function api(path,method='GET',body){
  await participantReady;
  // Reload confirmed state before every operation so two tabs cannot silently overwrite it.
  const stored=localStorage.getItem(storageKey);
  if(stored){
    let latest;
    try{latest=JSON.parse(stored);}catch{throw Error('Gespeicherter Durchlauf ist beschädigt.');}
    if(latest.release!==publication.version)throw Error('Ein anderer Tab verwendet einen anderen Katalog. Bitte Seite neu laden.');
    session=latest;
  }else session=null;
  if(path==='/api/state'&&method==='GET')return {local_token:''};
  if(path==='/api/appearance'&&method==='GET')return {appearance:publication.appearance};
  if(path==='/api/run'&&method==='GET')return publicRun();
  if(path==='/api/run'&&method==='POST'){
    if(session&&(!body.confirmed||body.expected_id!==session.run.id||body.expected_revision!==session.run.revision))throw Error('Durchlauf wurde geändert. Bitte gespeicherten Stand laden.');
    const snapshot=structuredClone(publication.snapshot);
    // Rejection sampling avoids modulo bias in Fisher-Yates.
    for(let i=snapshot.posters.length-1;i>0;i--){
      const range=i+1,limit=Math.floor(4294967296/range)*range,array=new Uint32Array(1);
      do{crypto.getRandomValues(array);}while(array[0]>=limit);
      const j=array[0]%range;[snapshot.posters[i],snapshot.posters[j]]=[snapshot.posters[j],snapshot.posters[i]];
    }
    for(const poster of snapshot.posters){
      poster.image_url=new URL(poster.image_url,document.baseURI).href;
      if(poster.thumbnail_url)poster.thumbnail_url=new URL(poster.thumbnail_url,document.baseURI).href;
    }
    save({schema:1,release:publication.version,snapshot,answers:{},display:publication.display,intercept:publication.intercept,
      run:{id:crypto.randomUUID(),revision:0,position:0,status:'active',started_at:new Date().toISOString(),finished_at:null}});
    return publicRun();
  }
  if(path==='/api/run'&&method==='PUT'){
    if(!session||session.run.id!==body.run_id||session.run.revision!==body.revision||session.run.status!=='active')throw Error('Durchlauf wurde geändert. Bitte gespeicherten Stand laden.');
    const next=structuredClone(session),r=next.run,p=next.snapshot.posters[r.position];
    if(['next','skip'].includes(body.action)){
      const value=body.action==='skip'?null:body.selection;
      if(value!==null&&(!Number.isInteger(value)||value < -2||value > 2))throw Error('Ungültige Bewertung.');
      if(value===null){if(p.id in next.answers&&!body.confirm_clear)throw Error('Entfernen der Antwort bitte bestätigen.');delete next.answers[p.id];}
      else next.answers[p.id]=value;
      r.position=Math.min(r.position+1,next.snapshot.posters.length-1);
    }else if(body.action==='back')r.position=Math.max(0,r.position-1);
    else if(body.action==='finish'){
      if(!Object.keys(next.answers).length)throw Error('Mindestens eine Antwort mit „Weiter“ bestätigen.');
      r.status='completed';r.finished_at=new Date().toISOString();
    }else throw Error('Unbekannte Aktion.');
    r.revision++;save(next);return publicRun();
  }
  if(path==='/api/analysis/display'&&method==='PUT'){
    if(!session||JSON.stringify(session.display)!==JSON.stringify(body.expected_display))throw Error('Darstellung wurde geändert.');
    if(body.display.mode!=='fixed'||!['factor','bound'].every(k=>Number.isFinite(body.display[k])&&body.display[k]>=0.000001&&body.display[k]<=1000000))throw Error('Ungültiger Faktor oder Grenze.');
    save({...session,display:body.display});return api('/api/analysis');
  }
  if(path==='/api/analysis'&&method==='GET'){
    if(session?.run.status!=='completed')return {status:'unavailable',display:session?.display||publication.display,intercept_enabled:publication.intercept,message:'Bitte zuerst einen Bewertungsdurchlauf abschließen.'};
    el('analysis-status').textContent='Auswertung wird im Browser berechnet. Beim ersten Mal wird die Rechenumgebung geladen …';
    return calculate({snapshot:session.snapshot,answers:session.answers,run_id:session.run.id,finished_at:session.run.finished_at,display:session.display,intercept:session.intercept});
  }
  throw Error('Diese Funktion ist in der statischen Teilnehmerseite nicht verfügbar.');
}
async function downloadFile(path,method='GET',filename){
  const url=new URL(path,location.origin);
  const format=url.pathname.match(/^\/api\/analysis\/export\/(pdf|jpg|json)$/)?.[1];
  if(method!=='GET'||!format)throw Error('Dieser Download ist in der Teilnehmerseite nicht verfügbar.');
  const data=await api('/api/analysis');
  if(data.status!=='ok'||data.run_id!==url.searchParams.get('run_id')||data.result_export_basis!==url.searchParams.get('basis')){
    throw Error('Ergebnis wurde geändert. Bitte Auswertung vor dem Download neu laden.');
  }
  const analysis={snapshot:session.snapshot,answers:session.answers,run_id:session.run.id,
    finished_at:session.run.finished_at,display:session.display,intercept:session.intercept};
  const result=await calculate({operation:'export',format,analysis,basis:data.result_export_basis});
  const bytes=Uint8Array.from(atob(result.base64),c=>c.charCodeAt(0));
  const blob=new Blob([bytes],{type:{pdf:'application/pdf',jpg:'image/jpeg',json:'application/json'}[format]});
  const href=URL.createObjectURL(blob),link=node('a');
  link.href=href;link.download=filename;document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(href),60000);
}
function showParticipantView(){
  const name=['bewertung','auswertung','veranstaltungsinfos'].includes(location.hash.slice(1))?location.hash.slice(1):'bewertung';
  document.querySelectorAll('.view').forEach(section=>{section.hidden=section.id!==name;});
  document.querySelectorAll('nav button').forEach(b=>{if(b.dataset.view===name)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
}
document.querySelectorAll('nav button').forEach(b=>b.addEventListener('click',()=>{location.hash=b.dataset.view;}));
window.addEventListener('hashchange',showParticipantView);showParticipantView();
participantReady.catch(error=>{el('participant-error').append(node('p',error.message));});