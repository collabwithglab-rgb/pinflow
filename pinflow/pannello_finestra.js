// La finestra: barra sottile, schermo intero, zoom. `pywebview` c'è solo nella finestra di PinFlow; in un browser la barra la mette lui.
let intero=false;
const finestra=()=>window.pywebview&&window.pywebview.api;
const mostraCima=()=>{$('cima').hidden=!finestra()||intero};
async function schermoIntero(){if(finestra())intero=await finestra().intero();else if(document.fullscreenElement){await document.exitFullscreen();intero=false}else{await root.requestFullscreen();intero=true}mostraCima()}
$('intero').onclick=schermoIntero;
$('c_rid').onclick=()=>finestra().riduci();$('c_ing').onclick=()=>finestra().ingrandisci();$('c_chi').onclick=()=>finestra().chiudi();
$('c_su').onmousedown=e=>{if(e.button===0)finestra().bordo_alto()};
let attesaZoom=0;
const mostraZoom=()=>{for(const c of['.wrap','.fondo'])document.querySelector(c).style.zoom=(imp.zoom||100)/100};
function zoom(verso){const z=verso?Math.max(60,Math.min(220,(imp.zoom||100)+verso*10)):100;imp.zoom=z;mostraZoom();clearTimeout(attesaZoom);attesaZoom=setTimeout(()=>salva({zoom:z}),400)}
window.addEventListener('keydown',e=>{if(ask)return;
if(e.key==='F11'){e.preventDefault();if(!e.repeat)schermoIntero()}
else if(e.key==='Escape'&&intero&&!$('canali').matches(':popover-open'))schermoIntero();
else if(e.ctrlKey&&!e.altKey){const v={'+':1,'=':1,Add:1,'-':-1,'_':-1,'0':0}[e.key];if(v!==undefined){e.preventDefault();zoom(v)}}});
window.addEventListener('wheel',e=>{if(e.ctrlKey){e.preventDefault();zoom(e.deltaY<0?1:-1)}},{passive:false});
for(const a of $('canali').children)a.addEventListener('click',()=>$('canali').hidePopover());
window.addEventListener('pywebviewready',mostraCima);mostraCima();
