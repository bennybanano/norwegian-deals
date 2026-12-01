(()=>{const bar=document.getElementById('selbar');if(!bar)return;
const mode=bar.dataset.mode,lid=bar.dataset.list,cnt=bar.querySelector('.selcount'),to=bar.querySelector('[data-sel-to]'),S=new Set(),body=document.body;
const items=()=>[...document.querySelectorAll('[data-pid]')].filter(e=>!e.closest('.gone'));
const mark=(id,on)=>{on?S.add(id):S.delete(id);items().filter(x=>x.dataset.pid===id).forEach(x=>x.classList.toggle('picked',on))};
const upd=()=>{cnt.textContent=S.size;bar.classList.toggle('some',S.size>0)};
const start=()=>{body.classList.add('selecting');bar.hidden=false;bar.classList.remove('in');bar.offsetHeight;bar.classList.add('in');upd()};
const stop=()=>{body.classList.remove('selecting');bar.hidden=true;[...S].forEach(id=>mark(id,false));to.value='';upd()};
const flash=t=>{let f=document.getElementById('flash');if(!f){f=document.createElement('div');f.id='flash';f.className='undo';document.body.append(f)}
f.textContent=t;f.hidden=false;f.classList.remove('show');f.offsetHeight;f.classList.add('show');clearTimeout(f._t);f._t=setTimeout(()=>f.hidden=true,2600)};
const count=d=>{const c=document.querySelector('.toolbar .count');if(c&&mode==='list'){const n=parseInt(c.textContent)+d;c.textContent=n+' items'}};
const send=async(action,extra={})=>{const f=new FormData();f.append('action',action);f.append('ids',[...S].join(','));f.append('from_list',lid);
for(const k in extra)f.append(k,extra[k]);const r=await fetch('/bulk',{method:'POST',body:f});if(!r.ok)throw 0;return r.json()};
const drop=()=>{const els=items().filter(x=>S.has(x.dataset.pid)).map(x=>x.closest('.item')||x);
els.forEach(el=>{el.style.height=el.offsetHeight+'px';el.offsetHeight;el.classList.add('gone');setTimeout(()=>el.remove(),350)});count(-S.size)};
document.querySelectorAll('[data-sel-start]').forEach(b=>b.onclick=start);
bar.querySelector('[data-sel-close]').onclick=stop;
bar.querySelector('[data-sel-all]').onclick=()=>{const ids=[...new Set(items().map(e=>e.dataset.pid))],all=ids.every(i=>S.has(i));ids.forEach(i=>mark(i,!all));upd()};
document.addEventListener('click',e=>{if(!body.classList.contains('selecting'))return;const el=e.target.closest('[data-pid]');if(!el)return;
e.preventDefault();e.stopPropagation();mark(el.dataset.pid,!S.has(el.dataset.pid));upd()},true);
to.onchange=async()=>{if(!S.size){to.value='';return}let extra={to:to.value};
if(to.value==='new'){const n=prompt('Name of the new list');if(!n){to.value='';return}extra={new_list:n}}
try{const r=await send(mode==='list'?'move':'add',extra),n=S.size;if(mode==='list')drop();
flash((mode==='list'?'Moved ':'Added ')+n+' to '+r.list_name);stop()}catch(_){flash('Could not save, try again');to.value=''}};
const rm=bar.querySelector('[data-sel-remove]');if(rm)rm.onclick=async()=>{if(!S.size)return;const n=S.size;
if(n>1&&!confirm('Remove '+n+' products from this list?'))return;
try{await send('remove');drop();flash('Removed '+n);stop()}catch(_){flash('Could not save, try again')}};
})();
