/* Pinned Python runtime. Only public code is fetched; participant inputs stay here. */
let runtime;
let exportRuntime;
async function initialize(){
  importScripts('https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.js');
  const python=await loadPyodide();
  await python.loadPackage('numpy');
  python.FS.mkdirTree('/site/app');
  const modules=await Promise.all(['__init__','browser_analysis','statistics','display','ratings','preference_summary','tag_analysis',
    'result_payload','result_export','profile_image','summary_export','tag_image','criterion_icons','tag_icons',
    'event_brief_data','event_brief_image'].map(async name=>{
    const response=await fetch(new URL(`../python/app/${name}.py`,self.location.href));
    if(!response.ok)throw Error('Berechnungsmodul fehlt: '+name);
    return [name,await response.text()];
  }));
  for(const [name,text] of modules){
    python.FS.writeFile(`/site/app/${name}.py`,text);
  }
  python.runPython("import sys; sys.path.insert(0, '/site')");
  return python;
}
async function initializeExports(python){
  await python.loadPackage('pillow');
  const manifest=await fetch(new URL('export-assets.json',self.location.href));
  if(!manifest.ok)throw Error('Exportdateiliste fehlt. Bitte neu laden.');
  for(const asset of await manifest.json()){
    const response=await fetch(new URL(asset,self.location.href));
    if(!response.ok)throw Error('Exportillustration fehlt: '+asset);
    const path='/site/app/web/'+asset;
    python.FS.mkdirTree(path.slice(0,path.lastIndexOf('/')));
    python.FS.writeFile(path,new Uint8Array(await response.arrayBuffer()));
  }
}
let queue=Promise.resolve();
self.onmessage=event=>{
  queue=queue.then(async()=>{
    const {id,input}=event.data;
    try{
      runtime??=initialize().catch(error=>{runtime=undefined;exportRuntime=undefined;throw error;});
      const python=await runtime;
      if(['export','event_export'].includes(input.operation)&&input.format!=='json'){
        exportRuntime??=initializeExports(python).catch(error=>{exportRuntime=undefined;throw error;});
        await exportRuntime;
      }
      python.globals.set('request_json',JSON.stringify(input));
      const result=python.runPython(`
import json
from app.browser_analysis import browser_analysis
from app.result_payload import result_payload, result_basis
request = json.loads(request_json)
operation = request.pop('operation', 'analysis')
if operation == 'event_export':
    from app.event_brief_data import validated_brief
    brief = validated_brief(request['brief'])
    if request['format'] == 'json':
        output = json.dumps(request['brief'], ensure_ascii=False, allow_nan=False, indent=2).encode('utf-8')
        media, filename = 'application/json', 'veranstaltungsbogen.json'
    else:
        from app.event_brief_image import export_brief, export_brief_pdf
        output, media, filename = export_brief_pdf(brief) if request['format'] == 'pdf' else export_brief(brief, request['format'])
    import base64
    response = {'base64': base64.b64encode(output).decode('ascii'), 'media': media, 'filename': filename}
elif operation == 'export':
    data = browser_analysis(**request['analysis'])
    if result_basis(data) != request['basis']:
        raise ValueError('Ergebnis wurde geändert. Bitte Auswertung neu laden.')
    if request['format'] == 'json':
        output = json.dumps(result_payload(data), ensure_ascii=False, allow_nan=False, indent=2).encode('utf-8')
    else:
        from app.result_export import render_result
        output = render_result(data, request['format'])
    import base64
    response = {'base64': base64.b64encode(output).decode('ascii')}
else:
    response = browser_analysis(**request)
    if response.get('status') == 'ok':
        response['result_export_basis'] = result_basis(response)
json.dumps(response, ensure_ascii=False, allow_nan=False)
`);
      self.postMessage({id,result:JSON.parse(result)});
    }catch(error){self.postMessage({id,error:String(error.message||error)});}
  });
};