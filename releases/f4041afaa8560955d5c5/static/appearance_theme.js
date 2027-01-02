/* Shared theme values: usable in the head before the body or catalog exists. */
window.BetterBriefTheme=(()=>{
  function readMode(){
    try{return localStorage.getItem('betterbrief-theme')==='dark'?'dark':'light';}
    catch{return 'light';}
  }
  function apply(target,value,selected=readMode()){
    const colors=selected==='dark'?value.dark:value;
    for(const key of ['background','surface','text','accent','border','track'])target.style.setProperty(`--design-${key}`,colors[key]);
    target.style.colorScheme=selected;
    const rgb=colors.accent.slice(1).match(/../g).map(v=>parseInt(v,16));
    const light=rgb.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});
    target.style.setProperty('--design-on-accent',(.2126*light[0]+.7152*light[1]+.0722*light[2])>.179?'#000000':'#ffffff');
    const fonts={sans:'Inter, "Segoe UI", sans-serif',serif:'Georgia, "Times New Roman", serif',mono:'Consolas, "Courier New", monospace'};
    target.style.setProperty('--design-font',fonts[value.body_font]);target.style.setProperty('--design-heading-font',fonts[value.heading_font]);
    target.style.setProperty('--design-font-size',`${value.font_size}px`);
    target.style.setProperty('--design-heading-size',{small:'32px',normal:'45px',large:'54px'}[value.heading_size]);
    target.style.setProperty('--design-radius',{square:'0px',soft:'12px',round:'24px'}[value.corners]);
    target.style.setProperty('--design-shadow',{none:'none',subtle:'0 3px 14px #0000000d',strong:'0 6px 24px #00000024'}[value.shadow]);
    target.style.setProperty('--design-space',{compact:'16px',normal:'24px',generous:'32px'}[value.spacing]);
    target.style.setProperty('--design-width',{narrow:'1150px',normal:'1500px',wide:'1800px'}[value.width]);
    target.style.setProperty('--design-alignment',value.alignment);
  }
  const initial=document.getElementById('participant-appearance');
  const appearance=initial?JSON.parse(initial.textContent):null;
  if(appearance){
    const mode=readMode();
    document.documentElement.dataset.theme=mode;
    apply(document.documentElement,appearance,mode);
  }
  return {apply,readMode,appearance};
})();