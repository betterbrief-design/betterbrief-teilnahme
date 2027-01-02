/* Confirmed answers live on the backend; selection is deliberately transient. */
(() => {
  let run = null, selection = null, busy = false, loaded = false;
  const labels = new Map([[2,'Ich mag es sehr'],[1,'Ich mag es'],[0,'Neutral'],[-1,'Ich mag es nicht'],[-2,'Ich mag es gar nicht']]);
  const dirty = () => run?.status === 'active' && selection !== run.answer;
  const controls = ['run-start','run-reload','run-back','run-next','run-skip','run-finish'];
  const helpKey='betterbrief.questionnaire-help.dismissed.v1';
  const localDemo=document.body.dataset.localDemo==='true'&&!document.body.dataset.observer;
  const autoEnabled=(localDemo||document.body.dataset.autoAdvance==='true')&&!document.body.dataset.observer;
  const autoKey=localDemo?'betterbrief.local-demo.auto-advance.v1':'betterbrief.participant.auto-advance.v1';
  let autoAdvance=autoEnabled, choiceBlockedUntil=0, choiceTimer;
  let autoToggle=null;
  let nextImage=null;
  function preloadNextImage(){
    if(document.body.dataset.staticParticipant!=='true'||navigator.connection?.saveData)return;
    const image=el('run-image');
    if(run?.status!=='active'||!run.next_image_url){nextImage=null;return;}
    // Let the visible poster finish first; retain at most one speculative image.
    if(!image.complete||!image.naturalWidth||nextImage?.src===run.next_image_url)return;
    nextImage=new Image();nextImage.decoding='async';nextImage.fetchPriority='low';
    nextImage.src=run.next_image_url;
  }
  const manualHelp=el('run-help').querySelector('p').textContent;
  if(autoEnabled){
    try{autoAdvance=localStorage.getItem(autoKey)!=='false';}catch{}
    const label=node('label'),input=node('input');input.type='checkbox';input.id='run-auto-advance';input.checked=autoAdvance;
    label.append(input,document.createTextNode(localDemo?' Lokaler Test: nach Bewertung automatisch weiter':' Nach Bewertung automatisch weiter'));
    el('run-intro').before(label);autoToggle=input;
    input.addEventListener('change',()=>{
      if(busy){input.checked=autoAdvance;return;}
      if(dirty()&&!confirm('Unbestätigte Auswahl verwerfen und Bedienmodus wechseln?')){input.checked=autoAdvance;return;}
      autoAdvance=input.checked;selection=run?.answer??null;
      try{localStorage.setItem(autoKey,String(autoAdvance));}catch{}
      showHelp(true);render();
    });
  }
  function showHelp(visible){
    el('run-help').hidden=!visible;el('run-help-show').hidden=visible;
  }
  try{showHelp(localStorage.getItem(helpKey)!=='true');}catch{showHelp(true);}
  el('run-help-close').addEventListener('click',()=>{showHelp(false);el('run-help-show').focus();});
  el('run-help-dismiss').addEventListener('click',()=>{
    try{localStorage.setItem(helpKey,'true');}
    catch{el('run-help-storage').hidden=false;el('run-help-storage').textContent='Der Browser erlaubt keine dauerhafte Speicherung. Der Hinweis bleibt nur bis zum Neuladen ausgeblendet.';}
    showHelp(false);el('run-help-show').focus();
  });
  el('run-help-show').addEventListener('click',()=>{
    try{localStorage.removeItem(helpKey);}catch{}
    showHelp(true);el('run-help-close').focus();
  });
  for (const [value, label] of labels) {
    const b = button(`${label} (${value > 0 ? '+' : ''}${value})`, () => {
      if(busy||run?.status!=='active')return;
      if(autoAdvance){
        if(Date.now()<choiceBlockedUntil)return;
        selection=value;
        act('next',true);
        return;
      }
      selection = selection === value ? null : value;
      render();
    });
    b.dataset.value = value;
    b.setAttribute('aria-pressed','false');
    el('run-choices').append(b);
  }
  function render() {
    const active = run?.status === 'active';
    if(autoToggle)autoToggle.disabled=busy||!loaded;
    el('run-help').querySelector('p').textContent=autoAdvance
      ? 'Deine Auswahl wird sofort gespeichert; danach erscheint das nächste Poster. Mit „Zurück“ kannst du sie korrigieren, mit „Weiter“ unverändert vorgehen. Am letzten Poster bleibt die Antwort gespeichert; erst „Fertig“ schließt den Durchlauf ab.'
      : manualHelp;
    el('run-start').textContent = run ? 'Neuen Durchlauf starten' : 'Durchlauf starten';
    el('run-intro').hidden = Boolean(run);
    el('run-content').hidden = !active;
    el('run-completed').hidden = run?.status !== 'completed';
    controls.forEach(id => {el(id).disabled = busy || !loaded;});
    el('run-reload').disabled = busy;
    if (run?.status === 'completed') {
      el('run-completed').textContent = `Durchlauf abgeschlossen: ${run.answered} von ${run.total} Postern beantwortet, ${run.total-run.answered} unbeantwortet. Die Antworten sind lokal gespeichert. Dein Präferenzprofil findest du unter „Auswertung“.`;
    }
    if (!active) return;
    el('run-progress').textContent = `Poster ${run.position+1} von ${run.total} · ${run.answered} bestätigte Antworten · ${run.total-run.answered} unbeantwortet`;
    el('run-progress-bar').max = run.total;
    el('run-progress-bar').value = run.answered;
    if (el('run-image').getAttribute('src') !== run.poster.image_url) el('run-image').src = run.poster.image_url;
    preloadNextImage();
    el('run-pin').href = run.poster.pin_url;
    if(!run.poster.pin_url)el('run-pin').removeAttribute('href');
    el('run-back').disabled = busy || run.position === 0;
    el('run-finish').disabled = busy || run.answered === 0;
    el('run-selection').textContent = dirty()
      ? 'Unbestätigte Änderung – mit „Weiter“ übernehmen.'
      : (run.answer === null ? 'Noch keine bestätigte Antwort.' : `Bestätigte Antwort: ${labels.get(run.answer)}`);
    el('run-choices').querySelectorAll('button').forEach(b => {
      b.disabled = busy || Date.now()<choiceBlockedUntil;
      b.setAttribute('aria-pressed', String(Number(b.dataset.value) === selection));
    });
  }
  async function load() {
    if (busy) return;
    if (dirty() && !confirm('Unbestätigte Auswahl verwerfen und gespeicherten Stand laden?')) return;
    busy = true; render();
    try {
      run = await api('/api/run'); selection = run?.answer ?? null; loaded = true;
      el('run-error').textContent = ''; el('run-message').textContent = '';
    } catch (error) {el('run-error').textContent = error.message;}
    finally {busy = false; render();}
  }
  async function start() {
    if (busy) return;
    if (drafts()) {el('run-error').textContent = 'Bitte offene Merkmalsbewertungen zuerst speichern oder verwerfen.'; return;}
    if (run && !confirm('Neuen Durchlauf starten? Der bisherige Durchlauf einschließlich seiner Antworten wird ersetzt. Es wird der aktuelle vollständig bewertete Katalog verwendet.')) return;
    busy = true; render();
    try {
      run = await api('/api/run', 'POST', {confirmed: Boolean(run), expected_id: run?.id ?? null, expected_revision: run?.revision ?? null});
      selection = run.answer;
      el('run-error').textContent = ''; el('run-message').textContent = 'Durchlauf gestartet. Reihenfolge und Datengrundlage sind gespeichert.';
    } catch (error) {el('run-error').textContent = error.message;}
    finally {busy = false; render(); if (run?.status === 'active') el('run-question').focus();}
  }
  async function act(action, automatic=false) {
    if (busy || run?.status !== 'active') return;
    let confirm_clear = false;
    if ((action === 'skip' || (action === 'next' && selection === null)) && run.answer !== null) {
      if (!confirm('Die bestätigte Antwort dieses Posters entfernen und ohne Antwort weitergehen?')) return;
      confirm_clear = true;
    }
    if (action === 'finish' && !confirm(dirty()
      ? 'Durchlauf abschließen? Die unbestätigte Auswahl wird verworfen. Nur bereits mit „Weiter“ bestätigte Antworten bleiben erhalten.'
      : 'Durchlauf mit den bisher bestätigten Antworten abschließen?')) return;
    busy = true; render();
    try {
      run = await api('/api/run', 'PUT', {run_id:run.id, revision:run.revision, action, selection: action === 'next' ? selection : null, confirm_clear});
      selection = run.answer;
      el('run-error').textContent = '';
      el('run-message').textContent = action === 'finish' ? 'Durchlauf abgeschlossen und gespeichert.'
        : automatic&&run.position===run.total-1&&run.answer!==null
          ? 'Antwort gespeichert. Letztes Poster – mit „Fertig“ abschließen oder mit „Zurück“ prüfen.'
          : 'Stand gespeichert.';
      if (run.status === 'active') el('run-question').focus();
      if (action === 'finish' && run.status === 'completed') {
        // Wait for the shared/participant shell to reveal the results before focusing.
        window.addEventListener('hashchange', () => requestAnimationFrame(() => {
          if (location.hash !== '#auswertung') return;
          const heading = el('auswertung').querySelector('h1');
          heading.setAttribute('tabindex', '-1');
          heading.focus({preventScroll:true});
          window.scrollTo({top:0,left:0,behavior:'instant'});
        }), {once:true});
        location.hash = 'auswertung';
      }
    } catch (error) {
      if(automatic)selection=run.answer;
      el('run-error').textContent = `${error.message} Bei einem Konflikt bitte „Gespeicherten Stand laden“ wählen.`;
    }
    finally {
      busy = false;
      if(automatic){
        choiceBlockedUntil=Date.now()+350;clearTimeout(choiceTimer);
        choiceTimer=setTimeout(render,360);
      }
      render();
    }
  }
  el('run-start').addEventListener('click', start);
  el('run-image').addEventListener('load',preloadNextImage);
  el('run-reload').addEventListener('click', load);
  for (const action of ['back','next','skip','finish']) el(`run-${action}`).addEventListener('click', () => act(action));
  el('run-image').addEventListener('error', () => {el('run-error').textContent = document.body.dataset.staticParticipant==='true'
    ? 'Posterbild konnte nicht geladen werden. Bitte Verbindung prüfen und die Seite erneut laden. Gespeicherte Antworten bleiben erhalten.'
    : 'Posterbild konnte nicht geladen werden. Bitte lokalen Datenbestand prüfen.';});
  window.addEventListener('beforeunload', e => {if (dirty() || busy) {e.preventDefault(); e.returnValue = '';}});
  window.addEventListener('hashchange', () => {
    if (location.hash === '#bewertung' && !dirty()) load();
  });
  // Read-only endpoint; no need to wait for the administrative polling token.
  load();
})();