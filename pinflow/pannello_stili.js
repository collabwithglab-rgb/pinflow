// W6 (DET-02): «Stile per app». L'elenco viene da /stili-app; Automatico toglie la scelta per quell'app.
const STILI_NOMI={chat:'Chat',mail:'Mail',appunti:'Appunti',codice:'Codice'};
let ultimiStili='';
function disegnaStili(l){const j=JSON.stringify(l);if(j===ultimiStili)return;ultimiStili=j;const c=$('st_lista');c.textContent='';
if(!l.length){const m=document.createElement('div');m.className='ml';m.style.paddingTop='8px';m.textContent='Le app compaiono qui dopo la prima dettatura.';c.appendChild(m);return}
l.forEach(a=>{const r=document.createElement('div');r.className='ro';const t=document.createElement('div');t.className='tt';t.textContent=a.app.replace(/\.exe$/,'');
const s=document.createElement('select');s.setAttribute('aria-label','Stile per '+a.app);s.add(new Option('Automatico ('+STILI_NOMI[a.automatico].toLowerCase()+')',''));Object.keys(STILI_NOMI).forEach(k=>s.add(new Option(STILI_NOMI[k],k)));s.value=a.scelto?a.stile:'';
s.onchange=()=>{const m={...(imp.stili_per_app||{})};if(s.value)m[a.app]=s.value;else delete m[a.app];ultimiStili='';salva({stili_per_app:m}).then(caricaStili)};
r.append(t,s);c.appendChild(r)})}
function caricaStili(){return get('/stili-app').then(l=>Array.isArray(l)&&disegnaStili(l))}
function mostraStili(){const b=$('stili_app');if(!b)return;b.classList.toggle('on',imp.stili_app!==false);if(!$('pb').hidden)caricaStili()}
$('stili_app').onclick=()=>salva({stili_app:imp.stili_app===false});
setInterval(()=>{if(!document.hidden&&!$('pb').hidden)caricaStili()},5000);
