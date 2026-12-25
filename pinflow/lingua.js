// La lingua della pagina. Il server mette davanti LINGUA e DIZ (en.json, vuoto in italiano): stesse regole di lingua.py.
// In inglese ogni testo nuovo della pagina passa di qui prima di essere disegnato; MIO = le parole della persona, mai toccate.
const EN=LINGUA==='en',MIO='#hist .el,#pp_cloud span,#pp_drl .lg,#pp_dtl .lg,#pp_corr .cr>span:first-child,.tag,.oss,#pp_rtesto .tit,#pp_rtesto .mio,#lingua_app option[value=it],textarea,script,style';
const BUCO=/\{(t?)(\d)\}/g,lit=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const FORME=Object.entries(DIZ).filter(([k])=>k.search(BUCO)>=0).sort((a,b)=>b[0].replace(BUCO,'').length-a[0].replace(BUCO,'').length).map(([k,en])=>{let r='',da=0;for(const m of k.matchAll(BUCO)){r+=lit(k.slice(da,m.index))+'(?<b'+m[2]+'>(?:(?! · ).)+?)';da=m.index+m[0].length}return[new RegExp('^'+r+lit(k.slice(da))+'$','s'),en]});
function nudoT(s){if(Object.hasOwn(DIZ,s))return DIZ[s];for(const[r,en]of FORME){const m=r.exec(s);if(m)return en.replace(BUCO,(_,t,n)=>t?nudoT(m.groups['b'+n]):m.groups['b'+n])}return s.includes(' · ')?s.split(' · ').map(nudoT).join(' · '):s}
const T=s=>{if(!EN||!s)return s;const n=String(s).trim();return n?String(s).replace(n,()=>nudoT(n)):s};
function traduciTesto(n){const p=n.parentElement;if(!p||p.closest(MIO))return;const v=T(n.data);if(v!==n.data)n.data=v}
function traduciAttr(e){for(const a of ['title','placeholder','aria-label']){const v=e.getAttribute(a);if(v){const n=T(v);if(n!==v)e.setAttribute(a,n)}}}
function traduciTutto(r){if(r.nodeType===3)return traduciTesto(r);if(r.nodeType!==1)return;traduciAttr(r);const w=document.createTreeWalker(r,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT);while(w.nextNode())w.currentNode.nodeType===3?traduciTesto(w.currentNode):traduciAttr(w.currentNode)}
if(EN){traduciTutto(document.body);const o=new MutationObserver(l=>{l.forEach(m=>m.type==='childList'?m.addedNodes.forEach(traduciTutto):m.type==='attributes'?traduciAttr(m.target):traduciTesto(m.target));o.takeRecords()});o.observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['title','placeholder','aria-label']})}
