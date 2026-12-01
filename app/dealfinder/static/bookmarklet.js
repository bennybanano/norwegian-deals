(()=>{const pid=h=>(h.match(/[?&]p=(\d{4,9})/)||h.match(/\/p\/(\d{4,9})(?:\D|$)/)||[])[1],n=e=>[...e.querySelectorAll('a[href]')].filter(a=>pid(a.href)).length;
let root=document.querySelector('[role=dialog],dialog[open]');
const btn=[...document.querySelectorAll('a,button')].find(e=>/administrer varsler/i.test(e.textContent||''));
if(btn){let c=btn;while(c.parentElement&&n(c)<3)c=c.parentElement;root=c}
if(!root||n(root)<1)root=document.body;
const A=new Map();let skipped=0;
root.querySelectorAll('a[href]').forEach(a=>{const id=pid(a.href);if(!id)return;let c=a;
for(let i=0;i<8&&c.parentElement&&c.parentElement!==root;i++){const ids=new Set([...c.parentElement.querySelectorAll('a[href]')].map(x=>pid(x.href)).filter(Boolean));if(ids.size>1)break;c=c.parentElement}
if(/[−-]\s?\d{1,2}\s?%|sponset|annonse/i.test(c.textContent||'')){skipped++;return}A.set(id,1)});
if(!A.size){alert('Dealfinder: no products found. Open your price alerts (Varsler) on prisjakt.no first, and scroll to the bottom so all are loaded.');return}
if(confirm('Dealfinder: found '+A.size+' alerts'+(root===document.body?' (whole page)':' in the Varsler panel')+(skipped?' (skipped '+skipped+' deals/ads)':'')+'. Import them?'))
location.href='__APP__/import#'+encodeURIComponent([...A.keys()].map(i=>'https://www.prisjakt.no/product.php?p='+i).join('\n'))})()
