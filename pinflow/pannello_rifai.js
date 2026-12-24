// W8 (): «Rifai» dalla cronologia con un altro motore o un altro stile. Il risultato aggiorna la riga e va negli appunti.
const rifaiSt=new Map(),RIFAI_STILI={chat:'Chat',mail:'Mail',appunti:'Appunti',codice:'Codice'};
function rifaiFila(r,d,i,st,disegna){const f=document.createElement('div');f.className='ro';f.style.flexWrap='wrap';
const aggiungi=(testo,aiuto,att,on,fn)=>{const b=document.createElement('button');b.type='button';b.className='chip'+(on?' on':'');b.textContent=testo;b.title=aiuto;b.disabled=on||st.occupato;b.onclick=fn;att.appendChild(b)};
const vai=a=>{if(st.occupato)return;st.occupato=true;st.nota='';disegna();post('/dettature/rifai',Object.assign({indice:i,quando:d.quando},a)).then(x=>{st.occupato=false;
st.nota=x.ok?'Copiato negli appunti':(x.errore||'Non sono riuscito a rifarla');st.errore=!x.ok;aggiorna()}).catch(()=>{st.occupato=false;st.nota='Non sono riuscito a rifarla';st.errore=true;disegna()})};
if(d.audio){const t=document.createElement('span');t.className='ml';t.textContent='Riascolta con';f.appendChild(t);
aggiungi('Whisper del PC','Riascolta l\'audio con Whisper sul PC',f,false,()=>vai({motore:'locale'}));aggiungi('Groq','Riascolta l\'audio con Groq, online',f,false,()=>vai({motore:'groq'}))}
const s=document.createElement('span');s.className='ml';s.textContent='Stile';f.appendChild(s);
Object.keys(RIFAI_STILI).forEach(k=>aggiungi(RIFAI_STILI[k],'Rifai il testo in stile '+RIFAI_STILI[k],f,k===(d.stile||'appunti'),()=>vai({stile:k})));
if(st.nota){const n=document.createElement('span');n.className=st.errore?'err':'ml';n.style.marginTop='0';n.textContent=st.nota;f.appendChild(n)}return f}
function rifaiRiga(r,d,i){if(d.snippet||d.tipo==='riscrivi')return;const st=rifaiSt.get(d.quando)||{aperto:false,occupato:false,nota:''};rifaiSt.set(d.quando,st);
if(d.stile&&d.stile!=='appunti'){const m=r.querySelector('.ml');if(m)m.textContent+=' · '+(RIFAI_STILI[d.stile]||d.stile)}
const b=document.createElement('button');b.className='lk';b.title='Rifai questa frase con un altro motore o un altro stile';let fila=null;
const disegna=()=>{b.textContent=st.occupato?'Rifaccio…':'Rifai';if(fila)fila.remove();fila=null;if(!st.aperto)return;fila=rifaiFila(r,d,i,st,disegna);if(r.parentNode)r.after(fila);else queueMicrotask(()=>{if(fila&&r.parentNode)r.after(fila)})};
b.onclick=()=>{st.aperto=!st.aperto;if(!st.aperto)st.nota='';disegna()};r.appendChild(b);disegna()}
window.rifaiRiga=rifaiRiga;
