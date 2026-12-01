(()=>{const pid=h=>(h.match(/[?&]p=(\d{4,9})/)||h.match(/\/p\/(\d{4,9})(?:\D|$)/)||[])[1],links=e=>[...e.querySelectorAll('a[href]')].filter(a=>pid(a.href)),n=e=>links(e).length;
let root=null;const btn=[...document.querySelectorAll('a,button')].find(e=>/administrer varsler/i.test(e.textContent||''));
if(btn){let c=btn;while(c.parentElement&&n(c)<1)c=c.parentElement;if(c!==document.body)root=c}
if(!root){const cnt=new Map();links(document).forEach(a=>{for(let e=a.parentElement;e&&e!==document.body;e=e.parentElement)if(getComputedStyle(e).position==='fixed'){cnt.set(e,(cnt.get(e)||0)+1);break}});
let m=0;cnt.forEach((v,e)=>{if(v>m){m=v;root=e}})}
if(!root){const d=document.querySelector('[role=dialog],dialog[open]');if(d&&n(d))root=d}
if(!root){const big=[...document.querySelectorAll('body *')].some(e=>getComputedStyle(e).position==='fixed'&&e.offsetHeight>innerHeight*.5&&e.offsetWidth>innerWidth*.5);
if(big){alert('Dealfinder: open one list (or Varsler) first, then tap this again.');return}root=document.body}
const page=root===document.body,A=new Map();let skipped=0;
links(root).forEach(a=>{const id=pid(a.href);let c=a;
for(let i=0;i<8&&c.parentElement&&c.parentElement!==root;i++){const ids=new Set(links(c.parentElement).map(x=>pid(x.href)));if(ids.size>1)break;c=c.parentElement}
if(page&&/[−-]\s?\d{1,2}\s?%|sponset|annonse/i.test(c.textContent||'')){skipped++;return}A.set(id,1)});
if(!A.size){alert('Dealfinder: no products found. Open Varsler or one of your lists on prisjakt.no first, and scroll to the bottom so all are loaded.');return}
const h=page?null:root.querySelector('h1,h2,h3,[role=heading]'),t=(h&&h.textContent||'').trim(),def=/^varsler$/i.test(t)?'From Prisjakt':(t||'From Prisjakt');
const name=prompt('Dealfinder: found '+A.size+' products'+(page?' on the whole page':'')+(skipped?' (skipped '+skipped+' deals/ads)':'')+'. Import into list:',def);if(name===null)return;
location.href='__APP__/import#'+new URLSearchParams({list:name.trim()||'From Prisjakt',items:[...A.keys()].map(i=>'https://www.prisjakt.no/product.php?p='+i).join('\n')})})()
