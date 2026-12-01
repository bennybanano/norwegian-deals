(()=>{const A=new Map(),pid=h=>(h.match(/[?&]p=(\d{4,9})/)||h.match(/\/p\/(\d{4,9})(?:\D|$)/)||[])[1];
document.querySelectorAll('a[href]').forEach(a=>{const id=pid(a.href);if(!id)return;let c=a;
for(let i=0;i<8&&c.parentElement;i++){const ids=new Set([...c.parentElement.querySelectorAll('a[href]')].map(x=>pid(x.href)).filter(Boolean));if(ids.size>1)break;c=c.parentElement}
let t=null;for(const e of c.querySelectorAll('*')){const s=e.textContent;if(s.length>80||!/varsl|alert|målpris|ønsket/i.test(s))continue;
const n=s.replace(/[+−-]\s?[\d\s ]+/g,' ').match(/\d[\d\s .]{1,9}\d/);if(n){t=parseInt(n[0].replace(/\D/g,''));break}}
if(!A.has(id)||t)A.set(id,t)});
if(!A.size){alert('Dealfinder: no products on this page. Open your price alerts (varsler) on prisjakt.no first, and scroll to the bottom so all are loaded.');return}
if(confirm('Dealfinder: found '+A.size+' products'+([...A.values()].some(Boolean)?' with alert prices':'')+'. Import them?'))
location.href='__APP__/import#'+encodeURIComponent([...A].map(([i,t])=>'https://www.prisjakt.no/product.php?p='+i+(t?' '+t:'')).join('\n'))})()
