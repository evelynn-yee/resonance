'use strict'
const $=id=>document.getElementById(id), f=$('job'), fields=f.elements
let state,tab='Workshop',selected,reviewing,noticeTimeout,revision='',refreshID=0
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const btn=(op,label,id='')=>'<button type="button" data-act="'+op+'" data-id="'+esc(id)+'">'+esc(label)+'</button>'
const metric=(a,b)=>'<div class="row"><span>'+esc(a)+'</span><b>'+esc(b)+'</b></div>'
const box=s=>'<article>'+s+'</article>'
const list=(arr,render,empty='Nothing here yet.')=>arr.map(render).join('')||'<p>'+empty+'</p>'
const live=w=>!w.revoked&&state.now-w.seen<25
const jname=j=>'<h2>'+esc(j.spec.name)+' · '+esc(j.status)+'</h2><p>'+esc(j.spec.model)+' / '+esc(j.spec.quant||j.spec.method)+' · '+j.id.slice(0,8)+'</p>'
function notice(msg){$('notice').textContent=msg;clearTimeout(noticeTimeout);noticeTimeout=setTimeout(()=>$('notice').textContent='',7500)}
async function api(path,body){
 const opts=body===undefined?{}:{method:'POST',headers:{'X-Forge':'1','Content-Type':body instanceof Blob?'application/zip':'application/json'},body:body instanceof Blob?body:JSON.stringify(body)}
 const r=await fetch('/api/'+path,opts)
 if(!r.ok){let d=(await r.json().catch(()=>({}))).detail;throw Error(Array.isArray(d)?d.map(x=>x.loc.join('.')+': '+x.msg).join('; '):d||'Request failed: '+r.status)}
 return r.json()
}
const parameters=[
 ['rank','Rank',16,1,64],['alpha','Alpha',32,1,128],['lr','Learning rate',.00005,.0000001,.002],['epochs','Epochs',2,1,10],
 ['dropout','Dropout',.05,0,.5],['length','Sequence limit',2048,64,4096],['accumulation','Accumulate steps',16,1,64],['every','Checkpoint every',50,1,500],['keep','Checkpoints to keep',3,1,5],['seed','Random seed',42,1,2147483647],['trials','Review prompts',3,1,10]]
parameters.forEach(([key,label,v,min,max],i)=>$(i<4?'params':'advanced').insertAdjacentHTML('beforeend','<label>'+label+'<input required type="number" name="'+key+'" min="'+min+'" max="'+max+'" step="'+(['lr','dropout'].includes(key)?'any':'1')+'" value="'+v+'"></label>'))
function spec(){
 let obj=Object.fromEntries(new FormData(f));obj.gguf=fields.gguf.checked
 for(let [k] of parameters)obj[k]=Number(obj[k])
 return obj
}
function preview(){
 if(!state)return
 const a=spec(),tiny=a.model==='tiny',d=state.datasets.find(d=>d.id===a.data)
 let estimate=(a.model.includes('4B-')?4:8)*(a.method==='lora'?2:.7)+2+a.length/1024+a.rank/16
 $('estimate').textContent=tiny?'CPU rehearsal':'~ '+estimate.toFixed(1)+' GiB VRAM'
 $('profile').textContent=tiny?'Random miniature model. Real adapter updates, no meaningful conversation.':'Rough estimate only. Stage the pinned model on the desktop before queuing.'
 $('summary').innerHTML=metric('Training rows',d?.train??'—')+metric('Held out',d?.eval??'—')+metric('Optimizer steps',d?Math.ceil(d.train/a.accumulation)*a.epochs:'—')+metric('Batch size',1)+metric('Loss','Assistant only')
 $('availability').textContent=state.workers.some(w=>live(w)&&w.ready&&w.models.includes(a.model)&&(tiny||w.staged?.includes(a.model+'@'+a.revision))&&(!a.gguf||w.gguf)&&(a.method!=='qlora'||w.qlora))?'Worker accepting jobs':'Queued jobs wait for a compatible worker.'
 $('submit').disabled=!d
}
function modelChange(){
 let t=fields.model.value==='tiny'
 fields.revision.value=t?'fixture-v1':revision;fields.revision.readOnly=t
 if(t){fields.gguf.checked=false;fields.method.value='lora'}
 fields.method.querySelector('[value=qlora]').disabled=t;fields.gguf.disabled=t;preview()
}
fields.model.onchange=modelChange;fields.revision.oninput=()=>revision=fields.revision.value;f.oninput=preview;modelChange()
function show(name){
 tab=name;document.querySelectorAll('section').forEach(s=>s.hidden=s.id!==name)
 document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===name))
 if(name!=='Workers')$('code').textContent=''
 $('crumb').textContent=name.toUpperCase();window.scrollTo(0,0);render()
}
let targets=[]
const recovery=j=>j.spec.method==='recover'
const download=j=>'<a href="/api/export/'+j.id+'">Download correction ZIP</a>'
function recoveryPreview(){
 const t=targets.find(v=>v.fingerprint===$('target').value)
 if(t?.experts)$('rank').value='4'
 else if($('rank').disabled)$('rank').value='16'
 $('rank').disabled=!!t?.experts
 $('recover').disabled=!t
 $('pairinfo').innerHTML=t?metric('Tensors',t.matrices)+metric('Scope',t.experts?'Includes routed experts · ~600 MiB':t.model.includes('35B')?'Compact · may only target 8-bit weights':'Dense projections')+metric('File pair',t.fingerprint.slice(0,16))+metric('Revision',t.revision.slice(0,12)):'<p>No pairs yet. Register your GGUF below, then start the paired worker.</p>'
 $('ready').textContent=!t?'Waiting for a registered pair.':state.workers.some(w=>live(w)&&w.ready&&w.targets?.some(x=>x.fingerprint===t.fingerprint))?'Worker accepting jobs.':'You can queue now. The job waits for its matching worker to become available.'
}
$('target').onchange=recoveryPreview
$('recover').onclick=async()=>{
 const t=targets.find(v=>v.fingerprint===$('target').value)
 if(!t)return
 $('recover').disabled=true
 try{
 const rank=Number($('rank').value)
 const j=await api('recover',{...t,name:t.quant+' · rank '+rank+' · '+t.fingerprint.slice(0,8),rank})
 selected=j.id;show('Experiments');await refresh()
 }catch(e){notice(e.message)}finally{recoveryPreview()}
}
function render(){
 if(!state)return
 const {workers,jobs,datasets,registry,history}=state
 const ready=datasets.filter(d=>d.valid&&d.eval)
 if(tab==='Workshop'){
 const key=ready.map(d=>d.id).join(',')
 if(fields.data.dataset.key!==key){
 fields.data.dataset.key=key;const prev=fields.data.value
 fields.data.innerHTML=ready.map(d=>'<option value="'+d.id+'">'+d.id.slice(0,12)+' · '+d.train+' train / '+d.eval+' eval</option>').join('')
 if(ready.some(d=>d.id===prev))fields.data.value=prev
 }
 $('empty').innerHTML=ready.length?'':'Add a sample or import a ZIP with both splits. '+btn('sample','Load sample')
 $('pool').innerHTML=list(workers.filter(w=>!w.revoked),w=>metric(w.name,live(w)?w.hardware.mode:'Offline'),'No workers paired.')
 preview()
 }
 if(tab==='Recovery'){
 const prev=$('target').value
 targets=Array.from(new Map(workers.filter(w=>!w.revoked).flatMap(w=>w.targets||[]).map(t=>[t.fingerprint,t])).values()).sort((a,b)=>Number(b.quant==='Q4_K_M')-Number(a.quant==='Q4_K_M'))
 $('target').innerHTML=targets.map(t=>'<option value="'+esc(t.fingerprint)+'">'+esc(t.quant+(t.experts?' + experts':'')+' · '+t.model.split('/').pop()+' · '+t.fingerprint.slice(0,8))+'</option>').join('')
 if(targets.some(t=>t.fingerprint===prev))$('target').value=prev
 recoveryPreview()
 $('corrections').innerHTML=list(jobs.filter(j=>recovery(j)&&j.status==='done'),j=>box(jname(j)+metric('Weight error reduction',fmt(j.metrics.residual_reduction_pct)+'%')+'<pre>SHA-256 '+esc(j.digest)+'</pre>'+download(j)))
 }
 if(tab==='Datasets')$('datasets').innerHTML=list(datasets,d=>box('<pre>'+d.id+'</pre>'+metric('Origin',d.synthetic===false?'Personal / mixed':'Synthetic')+metric('Examples',d.train+' train / '+d.eval+' eval')+(d.valid?btn('withdraw','Withdraw',d.id):'Withdrawn')))
 if(tab==='Workers')$('workers').innerHTML=list(workers,w=>box(metric(w.name,w.revoked?'Revoked':live(w)?'Online':'Offline')+'<pre>'+esc(JSON.stringify({...w.hardware,staged:w.staged},null,2))+'</pre>'+(w.revoked?'':btn('revoke','Revoke',w.id))))
 if(tab==='Experiments'){
 let current=jobs.find(j=>j.id===selected)||jobs[0]
 $('jobs').innerHTML=list(jobs,j=>box(jname(j)+btn('view','Inspect',j.id)+(recovery(j)?btn('again','Open recovery',j.id):btn('clone','Copy settings',j.id))))
 if(current)focusRun(current).catch(e=>notice(e.message))
 }
 let done=jobs.filter(j=>!recovery(j)&&j.status==='done')
 if(tab==='Reviews'){
 $('reviews').innerHTML=list(done,j=>box(jname(j)+btn('review',j.revealed?'View results':'Review '+j.votes+' prompts',j.id)),'Complete an experiment to begin.')
 if(!done.some(j=>j.id===reviewing))$('review').replaceChildren()
 }
 if(tab==='Registry'){
 $('adapters').innerHTML=list(done.filter(j=>j.revealed),j=>box(jname(j)+'<pre>SHA-256 '+j.digest+'</pre>'+btn('select',registry.some(r=>r.job===j.id)?'Selected · revert to base':'Select this version',j.id)+' <a href="/api/export/'+j.id+'">Download ZIP</a>'),'Finish a blind review to register an adapter.')
 $('history').innerHTML=list([...history].reverse(),h=>box(esc(new Date(h.time*1000).toLocaleString()+' · '+h.model+' → '+(h.job||'Base'))))
 }
}
const fmt=v=>v==null?'—':Number(v.toPrecision(4)).toString()
async function focusRun(j){
 const points=await api('points/'+j.id)
 if(tab!=='Experiments'||(selected&&selected!==j.id))return
 let controls=[],m=j.metrics
 if(['running','paused'].includes(j.status))controls=[j.status==='paused'?'resume':'pause','checkpoint','hibernate']
 if(['sleeping','interrupted'].includes(j.status))controls=['resume']
 if(!['withdrawn','cancelled','done'].includes(j.status))controls.push('cancel')
 if(recovery(j)){
 $('focus').innerHTML=box(jname(j)+metric('File pair',j.spec.fingerprint.slice(0,16))+metric('Tensors', (m.step||0)+' / '+j.spec.matrices)+'<progress max="'+j.spec.matrices+'" value="'+(m.step||0)+'"></progress>'+metric('Weight error reduction',m.residual_reduction_pct!=null?fmt(m.residual_reduction_pct)+'%':m.verifying?'Checking model files…':'—')+'<p>Selected matrices only, not an accuracy score.</p><p>'+esc(j.note)+'</p>'+controls.map(a=>btn(a,a,j.id)).join('')+(j.status==='done'?download(j):''))
 return
 }
 const charts=[['loss','Training loss'],['eval_loss','Evaluation loss'],['grad','Gradient norm'],['lr','Learning rate'],['busy_pct','GPU %'],['temp_c','Temperature °C'],['used_gb','VRAM GiB'],['tokens_s','Tokens / s']]
 const open=$('focus').querySelector('details')?.open
 $('focus').innerHTML=box(jname(j)+metric('Worker',state.workers.find(w=>w.id===j.worker)?.name||'Waiting')+metric('Step',(m.step||0)+' / '+(m.total||'—'))+metric('Epoch',fmt(m.epoch))+metric('Estimated seconds left',fmt(m.remaining_s))+'<progress max="'+(m.total||1)+'" value="'+(m.step||0)+'"></progress><p>'+esc(j.note)+'</p>'+controls.map(a=>btn(a,a,j.id)).join('')+'<div class="grid">'+charts.map(([key,label])=>'<div class="metric">'+esc(label)+'<b>'+fmt(m[key])+'</b><canvas id="g'+key+'" width="460" height="115"></canvas></div>').join('')+'</div><details '+(open?'open':'')+'><summary>Frozen settings</summary><pre>'+esc(JSON.stringify(j.spec,null,2))+'</pre></details>')
 charts.forEach(([key])=>{
 const g=$('g'+key).getContext('2d'),v=points.map(p=>p[key]).filter(Number.isFinite),lo=Math.min(...v),hi=Math.max(...v)
 g.strokeStyle='#ffb578';g.lineWidth=3
 if(v.length===1)v.push(v[0])
 v.forEach((n,i)=>g.lineTo(i*460/(v.length-1),hi===lo?56:105-(n-lo)*95/(hi-lo)));g.stroke()
 })
}
async function review(id){
 if(reviewing!==id)$('review').replaceChildren()
 reviewing=id;const notes=Object.fromEntries(Array.from(document.querySelectorAll('#review textarea'),el=>[el.id,el.value]));const rows=await api('review/'+id)
 const names=['Base','Base + prompt','Adapter','Adapter + prompt']
 $('review').innerHTML=rows.map((r,i)=>box('<h2>'+esc(r.prompt)+'</h2>'+r.responses.map((x,k)=>'<div class="metric"><strong>'+String.fromCharCode(65+k)+(r.order?' · '+names[r.order[k]]:'')+'</strong><pre>'+esc(x)+'</pre></div>').join('')+(r.choice!==undefined?'<p>Vote: '+(r.choice===-1?'Tie':String.fromCharCode(65+r.choice))+' · '+esc(r.comment)+'</p>':'<label>Notes<textarea maxlength="500" id="comment'+i+'"></textarea></label>'+['A','B','C','D','Tie'].map((c,k)=>btn('vote',c,i+':'+(k===4?-1:k))).join('')))).join('')
 for(const [key,value] of Object.entries(notes))if($(key))$(key).value=value
 $('review').scrollIntoView()
}
async function refresh(){
 const id=++refreshID
 try{let data=await api('state');if(id!==refreshID)return;state=data;$('link').textContent='● Controller online';render()}
 catch(e){$('link').textContent='Disconnected';notice(e.message)}
}
f.onsubmit=async e=>{
 e.preventDefault()
 try{const j=await api('jobs',spec());selected=j.id;show('Experiments');await refresh()}catch(e){notice(e.message)}
}
document.addEventListener('click',async e=>{
 let b=e.target.closest('button');if(!b)return
 let {tab:t,act:a,id}=b.dataset
 if(t){show(t);return}
 if(!a)return
 try{
 if(['withdraw','revoke','cancel','select'].includes(a)&&!confirm('Confirm '+a+'? This updates the local registry or job.'))return
 if(a==='pair'){$('code').textContent=(await api('pair',{})).code;setTimeout(()=>$('code').textContent='',300000)}
 else if(a==='import'){let file=$('file').files[0];if(!file)throw Error('Choose a reviewed ZIP first');await api('import',file)}
 else if(a==='view'){selected=id;render();window.scrollTo(0,0)}
 else if(a==='again'){
 const q=state.jobs.find(j=>j.id===id).spec;show('Recovery')
 $('target').value=q.fingerprint;$('rank').value=q.rank;recoveryPreview()
 }
 else if(a==='clone'){
 const q=state.jobs.find(j=>j.id===id).spec;show('Workshop')
 for(let [key,v] of Object.entries(q))if(key==='gguf')fields.gguf.checked=v;else fields[key].value=v
 revision=q.revision;modelChange();preview()
 }
 else if(a==='vote'){let [index,choice]=id.split(':').map(Number);await api('vote/'+reviewing,{index,choice,comment:$('comment'+index).value});await review(reviewing)}
 else if(a==='review')await review(id)
 else if(['withdraw','revoke','select'].includes(a))await api(a+'/'+id,{})
 else if(a==='sample')await api(a,{})
 else{if(a==='resume'&&state.jobs.find(j=>j.id===id)?.status==='interrupted'&&!confirm('Confirm the previous process has stopped. Resume from local files, or restart if none exist?'))return;await api('jobs/'+id+'/'+a,{})}
 await refresh()
 }catch(e){notice(e.message)}
})
show('Workshop');refresh();const stream=new EventSource('/api/events');stream.onmessage=refresh;setInterval(refresh,8500)
