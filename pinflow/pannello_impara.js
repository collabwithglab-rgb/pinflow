// W7 (): «Parole imparate» e correzione a mano delle voci della cronologia. Le proposte non entrano mai da sole.
window.editando=false;
function modificaRiga(r,d,i){const b=document.createElement('button');b.className='lk';b.textContent='Modifica';b.title='Correggi il testo: le parole cambiate diventano proposte per il dizionario';
b.onclick=()=>{window.editando=true;const t=document.createElement('input');t.type='text';t.value=d.testo;t.setAttribute('aria-label','Testo corretto');t.style.flex='1 1 200px';
const ok=document.createElement('button'),no=document.createElement('button');ok.className=no.className='lk';ok.textContent='Salva';no.textContent='Annulla';
const fine=()=>{window.editando=false;aggiorna()};
ok.onclick=()=>post('/dettature/modifica',{indice:i,testo:t.value,quando:d.quando}).then(()=>{fine();imparaAggiorna()});no.onclick=fine;
t.onkeydown=e=>{if(e.key==='Enter')ok.onclick();else if(e.key==='Escape')fine()};
r.textContent='';r.append(t,ok,no);t.focus()};r.appendChild(b)}
let ultimeImp='';
function imparaDisegna(l){const j=JSON.stringify(l);if(j===ultimeImp)return;ultimeImp=j;const c=$('imp_lista');c.textContent='';$('imp_sec').hidden=$('imp_box').hidden=!l.length;
l.forEach(p=>{const s=document.createElement('span');s.className='tag';s.textContent=p.tipo==='non_toccare'?p.dico+' · non toccare':p.dico+' → '+p.scrivi;s.title=p.tipo==='non_toccare'?'L\'annulla ha rimesso questa parola: la correzione AI non la cambierà più':'Corretta a mano nella cronologia';
const y=document.createElement('button'),n=document.createElement('button');y.type=n.type='button';y.textContent='✓';n.textContent='✗';y.setAttribute('aria-label','Accetta '+p.dico);n.setAttribute('aria-label','Scarta '+p.dico);
const manda=az=>post('/parole-imparate',{id:p.id,azione:az}).then(r=>{if(r.impostazioni){imp=r.impostazioni;mostraImp()}imparaAggiorna()});y.onclick=()=>manda('accetta');n.onclick=()=>manda('rifiuta');s.append(y,n);c.appendChild(s)})}
function imparaAggiorna(){get('/parole-imparate').then(l=>Array.isArray(l)&&imparaDisegna(l))}
