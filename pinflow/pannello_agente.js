// Sezione «Agente» del pannello. Salva sempre tutto il blocco `agente` (l'app unisce solo il primo livello).
const CERV={g:'💻 Motore locale',p:'🛠️ Pi',c:'🤖 Claude Code'},MOD={shift:'Shift',ctrl:'Ctrl',alt:'Alt'};
const agImp=()=>imp.agente||{predefinito:'g',attivi:['g','p','c'],modificatore:'shift',acceso:false};
const salvaAg=d=>salva({agente:{...agImp(),...d}});
function mostraAgente(){const a=agImp();$('ag_acceso').classList.toggle('on',!!a.acceso);
['g','p','c'].forEach(k=>{const b=$('ag_'+k);b.classList.toggle('on',a.attivi.includes(k));b.disabled=a.attivi.length===1&&a.attivi.includes(k)});
const s=$('ag_pred');s.textContent='';a.attivi.forEach(k=>s.add(new Option(CERV[k],k)));s.value=a.predefinito;
$('ag_mod').value=a.modificatore;$('ag_voce').classList.toggle('on',!!imp.voce_risposta);caricaVoci();$('ag_box').classList.toggle('spento',!a.acceso);mostraCollegamenti(a)}
let vociCaricate=false;
function riempiVoci(id,voci,scelta){if(scelta&&!scelta.includes(':'))scelta='windows:'+scelta;const s=$(id);s.textContent='';voci.forEach(v=>s.add(new Option(v.nome,v.id)));if(scelta&&!voci.some(v=>v.id===scelta))s.add(new Option(scelta.replace(/^\w+:/,''),scelta));s.value=scelta}
function caricaVoci(){if(vociCaricate)return;vociCaricate=true;fetch('/voci').then(r=>r.json()).then(d=>{const v=d.voci||[];riempiVoci('ag_voce_nome',v,imp.voce_nome||d.scelta);riempiVoci('ag_voce_riserva',v,imp.voce_riserva||d.riserva)}).catch(()=>{vociCaricate=false})}
$('ag_voce_nome').onchange=()=>salva({voce_nome:$('ag_voce_nome').value});
$('ag_voce_riserva').onchange=()=>salva({voce_riserva:$('ag_voce_riserva').value});
$('ag_voce_prova').onclick=()=>post('/voce-prova',{nome:$('ag_voce_nome').value});
$('ag_voce_riserva_prova').onclick=()=>post('/voce-prova',{nome:$('ag_voce_riserva').value});
$('ag_voce').onclick=()=>salva({voce_risposta:!imp.voce_risposta}); // chiave di primo livello
$('ag_acceso').onclick=()=>salvaAg({acceso:!agImp().acceso});
['g','p','c'].forEach(k=>$('ag_'+k).onclick=()=>{const a=agImp().attivi,n=a.includes(k)?a.filter(x=>x!==k):[...a,k];if(n.length)salvaAg({attivi:n})});
$('ag_pred').onchange=()=>salvaAg({predefinito:$('ag_pred').value});
$('ag_mod').onchange=()=>salvaAg({modificatore:$('ag_mod').value});

// Motore locale, vault e collegamento MCP: i campi di testo si salvano uscendo dalla casella.
const CAMPI={ag_url:'locale_url',ag_mod_loc:'locale_modello',va_dir:'vault',nome:'nome'};
const scrivi=(id,v)=>{if(document.activeElement!==$(id))$(id).value=v||''};
function mostraCollegamenti(a){Object.entries(CAMPI).forEach(([id,k])=>scrivi(id,imp[k]));scrivi('ag_dir',a.cartella);
['agire','vault','mcp'].forEach(k=>$('ag_'+k).classList.toggle('on',!!a[k]));if(!statoAgenti)caricaAgenti()}
let statoAgenti=null;
function caricaAgenti(){return get('/agenti').then(d=>{statoAgenti=d;$('ag_g_st').textContent=d.locale?'Acceso: '+d.locale:'Spento adesso. I dati restano in casa';
$('ag_p_st').textContent=d.pi?'Trovato sul PC':'Non installato';$('ag_c_st').textContent=d.claude?'Trovato sul PC, usa il tuo abbonamento':'Non installato';
$('groq_st').textContent=d.groq?'Salvata, cifrata su questo PC':'Nessuna: niente esce dal PC';$('va_st').textContent=imp.vault?(d.vault>=0?mil(d.vault)+' note':'Cartella non trovata'):'';$('mcp_c').disabled=!d.claude;$('mcp_p').disabled=!d.pi}).catch(()=>{})}
Object.entries(CAMPI).forEach(([id,k])=>$(id).onchange=()=>salva({[k]:$(id).value.trim()}).then(()=>{if(k==='nome')saluto();else caricaAgenti()}));
$('ag_dir').onchange=()=>salvaAg({cartella:$('ag_dir').value.trim()});
['agire','vault','mcp'].forEach(k=>$('ag_'+k).onclick=()=>salvaAg({[k]:!agImp()[k]}));
$('groq_ok').onclick=()=>post('/groq-chiave',{valore:$('groq_k').value}).then(r=>{$('groq_k').value='';if(r.ok)caricaAgenti();else $('groq_st').textContent='Non sembra una chiave di Groq: comincia con gsk_'});
const collega=(id,chi)=>$(id).onclick=()=>{$('mcp_st').textContent='Un momento…';post('/agenti/collega',{chi}).then(r=>{$('mcp_st').textContent=r.testo})};
collega('mcp_c','claude');collega('mcp_p','pi');
$('mcp_x').onclick=()=>post('/agenti/collega',{chi:'altri'}).then(r=>navigator.clipboard.writeText(r.config).then(()=>{$('mcp_st').textContent='Copiato: incollalo nella configurazione MCP del tuo programma'}));
if(imp.agente)mostraAgente();
