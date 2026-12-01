(()=>{const A=new Map(),pid=h=>(h.match(/[?&]p=(\d{4,9})/)||h.match(/\/p\/(\d{4,9})(?:\D|$)/)||[])[1];let skipped=0;
document.querySelectorAll('a[href]').forEach(a=>{const id=pid(a.href);if(!id)return;let c=a;
for(let i=0;i<8&&c.parentElement;i++){const ids=new Set([...c.parentElement.querySelectorAll('a[href]')].map(x=>pid(x.href)).filter(Boolean));if(ids.size>1)break;c=c.parentElement}
const s=c.textContent||'';if(/[−-]\s?\d{1,2}\s?%|sponset|annonse|tilbud/i.test(s)){skipped++;return}
A.set(id,1)});
if(!A.size){alert('Dealfinder: no products on this page. Open your price alerts (varsler) on prisjakt.no first, and scroll to the bottom so all are loaded.');return}
if(confirm('Dealfinder: found '+A.size+' alert products (skipped '+skipped+' deals and ads). Import them?'))
location.href='__APP__/import#'+encodeURIComponent([...A.keys()].map(i=>'https://www.prisjakt.no/product.php?p='+i).join('\n'))})()
