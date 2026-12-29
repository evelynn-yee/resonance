'use strict'
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const escapeMap={'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}
const e=s=>String(s??'').replace(/[&<>"']/g,c=>escapeMap[c])
const json=x=>'<pre>'+e(JSON.stringify(x,null,2))+'</pre>'
const short=s=>e(s?.slice(0,7)), when=x=>new Date(x.at*1000).toLocaleString()
const pages=['Overview','Sources','Curator','Test bench','Interpretations','Workshop','Datasets','Operations']
const stages=['read','synthesis','draft','critique']
let uploaded=null,D,page=0,selected='',profile='',status='',scope='',voice='',source='',chosen=new Set(),callback,timer,waiting=false
const get=(k,id)=>D[k].find(x=>x.id===id)
const btn=(a,label,id='',cl='')=>`<button type="button" class="${cl}" data-action="${a}" data-id="${e(id)}">${e(label)}</button>`
const pill=(x,cl='')=>`<span class="pill ${cl}">${e(x)}</span>`
const options=(xs,v)=>xs.map(([k,t])=>`<option value="${e(k)}" ${k===v?'selected':''}>${e(t)}</option>`).join('')
const dropdown=(id,label,pairs,v)=>`<select id="${id}" aria-label="${label}">${options(pairs,v)}</select>`
const name=id=>{const p=get('profile',id);return p?e(p.data.model)+' · '+short(id):'—'}
const title=(s,desc)=>`<span class="tag">Curation lab / ${pages[page]}</span><h1>${s}</h1><p>${desc}</p>`
const cards=rows=>'<div class="cards">'+rows.map(([k,n,d])=>`<div class="card"><small>${k}</small><span class="metric">${n}</span><small>${d}</small></div>`).join('')+'</div>'
const panel=(t,x)=>`<section class="panel"><h2>${t}</h2>${x}</section>`
const grid=(l,r)=>`<div class="grid"><div>${l}</div><div>${r}</div></div>`
const check=(id,label,yes=false)=>`<label><input type="checkbox" id="${id}" ${yes?'checked':''}>${e(label)}</label>`
const field=(id,label,v='',type='text')=>`<label>${label}<input type="${type}" step="any" id="${id}" value="${e(v)}"></label>`
const area=(id,label,v='',n=4)=>`<label class="wide">${label}<textarea rows="${n}" id="${id}">${e(v)}</textarea></label>`
const details=(label,body)=>`<details><summary>${e(label)}</summary>${body}</details>`
const val=id=>$('#'+id).value
function notice(x){clearTimeout(timer);$('#toast').textContent=x;timer=setTimeout(()=>$('#toast').textContent='',5500)}
function modal(t,html,label='',fn=null){
 $('#title').textContent=t;$('#modal').innerHTML=html;callback=fn;$('#ok').hidden=!fn;$('#ok').textContent=label;$('dialog').showModal()
}
async function api(op,data){
 const res=await fetch('/api/'+op,data?{method:'POST',headers:{'Content-Type':'application/json','X-Distillery':'1'},body:JSON.stringify(data)}:{})
 if(!res.ok){let msg=await res.json().catch(()=>({}));throw Error(msg.error||'Request failed: '+res.status)}
 return op==='export'?res.blob():res.json()
}
async function refresh(next=page){
 D=await api('state'); page=next
 if(!profile||!get('profile',profile))profile=D.settings.active.read
 render()
}
function render(){
 $('nav').innerHTML=pages.map((s,i)=>btn('page',s,i,i===page?'active':'')).join('')
 const n=D.job.filter(x=>['queued','running'].includes(x.state)).length
 $('#health').textContent=(!D.worker?'Worker stopped':D.settings.paused?'Paused':n+' in queue')+'  ·  '+D.source.filter(x=>!x.withdrawn).length+' sources'
 $('main').innerHTML=[overview,sources,curator,bench,interpretations,workshop,datasets,ops][page]()
 if(page===2) provider();uploaded=null
}
function overview(){
 const units=D.unit.filter(x=>!x.withdrawn), jobs=D.job.filter(x=>x.stage==='read'), done=new Set(jobs.filter(x=>x.state==='done').map(x=>x.units[0]))
 const ready=units.filter(x=>!jobs.some(j=>j.units.includes(x.id)&&j.state!=='cancelled'))
 return title('Your curation library','Work locally with authorized sources. Opening a saved reading never calls a model.')+
 cards([['Passages',units.length,ready.length+' new'],['Processed',done.size,'Distinct passages'],['Failed',jobs.filter(x=>x.state==='failed').length,'Reading attempts'],['Examples',D.example.filter(x=>x.decision==='Approved').length,'Approved for export']])+
 grid(panel('Start here',`<p>Load Night Shift, a four-passage exercise, or import a source. Preview requests before processing.</p>
 <div class="buttons">${btn('sample','Load Night Shift')+btn('page','Import a source',1)+btn('new','Process new material','','primary')}</div>
 <p>${btn('page','Review interpretations →',4,'link')}</p>`)+panel('Recent activity',activity(4)),
 panel('Pinned profiles',stages.map(s=>`<div class="line"><b>${s}</b>${pill(name(D.settings.active[s]),'muted')}</div>`).join('')+btn('page','Configure curator',2)+`<article>${D.cloud?'Cloud enabled on host; individual grants required.':'Cloud disabled on host.'} Demo responses are scripted. No private material.</article>`))
}
function sources(){
 const info=`<p>Use a shared work ID for related passages. A work must stay in one split.</p>
 <div class="fields">${field('name','Source name')+field('voice','Target speaker / voice','Mira')+field('family','Work ID')}
 <label>Source type${dropdown('format','Format',[['rp','RP · Speaker: text'],['fiction','Fiction · TXT / Markdown'],['discord','Discord export JSON'],['jsonl','JSONL · speaker / text'],['observation','Observation']])}</label>
 <label>Split${dropdown('split','Split',[['train','Training'],['eval','Held out']])}</label>
 <label>Load UTF-8 file<input type="file" id="file"></label>${area('text','Source text · blank line between scenes','',6)}</div>
 <label>Data type${dropdown('synthetic','Data type',[['yes','Invented example'],['no','Personal source']])}</label>
 ${check('cloud','Permit OpenAI processing of this source and derivatives')+check('export','Permit export of reviewed derivatives')}
 <div class="buttons">${btn('inspect','Preview import','','primary')}</div>`
 const library=D.source.slice().reverse().map(s=>`<div class="row"><b>${e(s.name)}</b> · ${e(s.format)} ${pill(s.withdrawn?'Withdrawn':s.split)}
 <small>${s.synthetic?'Invented':'Personal'} · ${e(s.voice)} · ${e(s.family)} · ${s.cloud?'Cloud permitted':'Local only'} · ${s.export?'Export allowed':'No export'}</small>
 ${s.withdrawn?'':details('Passages and actions',D.unit.filter(u=>u.source===s.id).map(u=>`<div class="buttons">${btn('text',short(u.id),u.id)+btn('readone','Process if new',u.id)+btn('again','Reinterpret',u.id)}</div>`).join('')+btn('withdraw','Withdraw source',s.id,'warn'))}</div>`).join('')
 return title('Source library','Preview before committing. Nothing is sent to a model during import.')+grid(panel('Add a source',info),panel('Saved sources',library||'No imports yet.')+panel('Observatory · contract test',
 `<p>Offline fixture only. Not linked to a live Observatory database. Cursor ${D.settings.cursor}.</p>`+details('Simulate a page',area('feed','Synthetic change feed',JSON.stringify({instance:'fixture',synthetic:true,cursor:D.settings.cursor,changes:[{op:'upsert',id:'demo1',authorized:true,text:'Mira: Shall we sit here?'}]},null,2),9)+btn('feed','Review page'))))
}
function selector(){return dropdown('prof','Revision',D.profile.map(p=>[p.id,p.data.model+' · '+short(p.id)+(p.validated?' ✓':'')]),profile)}
function curator(){
 const x=get('profile',profile),p=x.data
 return title('Curator settings','Clone a saved profile, test it and pin each stage separately. No implicit fallback.')+grid(
 panel('Model & instructions',`<div class="line">${selector()}${pill(x.validated?'Validated':'Untested','muted')}</div>
 <div class="fields"><label>Provider${dropdown('provider','Provider',[['demo','Offline demo'],['llama','llama.cpp'],['openai','OpenAI Responses']],p.provider)}</label>
 ${field('model','Model ID',p.model)+field('context','Context budget',p.context,'number')+field('reserve','Output reserve',p.reserve,'number')+field('timeout','Timeout · seconds',p.timeout,'number')}
 <label id="reason">Reasoning${dropdown('effort','Effort',['low','medium','high'].map(x=>[x,x]),p.effort)}</label>
 ${area('prompt','Curator prompt',p.prompt)}</div><div id="local">
 ${btn('models','Find llama.cpp models')}<div class="fields">${field('temperature','Temperature',p.temperature,'number')+field('top_p','Top-p',p.top_p,'number')+field('seed','Seed · optional',p.seed,'number')+area('grammar','Optional GBNF · empty for JSON Schema',p.grammar,2)}</div></div>
 <div id="route"></div><div class="buttons">${btn('save','Save new revision','','primary')}</div>`),
 panel('Pin saved revision',`<p>Only saved values are used. Choose the stages to change.</p><article>${name(profile)}</article>`+
 stages.map(s=>check('pin'+s,s+'   ·   '+name(D.settings.active[s]),D.settings.active[s]===profile)).join('')+
 `<div class="buttons">${btn('test','Preview bench request',profile)+btn('activate','Pin selected stages',profile)}</div>`)+
 panel('Output contract',`<p>All outputs are validated. Configure keys and origin in the host environment, never in prompts.</p>`+details('Stage schemas',json(D.schemas))))
}
function provider(){
 const k=val('provider');$('#local').hidden=k!=='llama';$('#reason').hidden=k!=='openai'
 $('#model').readOnly=k==='openai'
 if(k==='openai')$('#model').value='gpt-6.3-astra'
 $('#route').textContent=k==='openai'?'Billable API · store=false does not mean zero retention. '+(D.cloud?'Configured for testing.':'Disabled on host.'):k==='demo'?'Scripted offline responses.':D.local?'Origin set by deployment.':'Set LLAMA_ORIGIN on host.'
}
function activity(limit=50){
 return D.job.slice().reverse().slice(0,limit).map(j=>`<div class="row"><b>${j.stage}</b> ${pill(j.state,j.error?'warn':'muted')} · ${short(j.run)}
 <small>${name(j.rev)} · ${when(j)} · ${j.ms??'—'} ms</small>${e(j.error)}${j.state==='failed'&&j.stage==='read'?btn('again','Review retry',j.units[0]):''}${j.state==='queued'?btn('cancel','Cancel',j.id):''}
 ${details('Details',json(j))}</div>`).join('')||'<p>No runs yet.</p>'
}
function bench(){
 return title('Test bench','Use the same invented passage across revisions. Passing the format check does not certify judgment.')+
 panel('Mira: A rough day? I can sit here.',`<div class="buttons">${selector()+btn('test','Preview bench request',profile,'primary')+btn('suite','Compare on seven cases',profile)}</div>`)+
 panel('Saved comparisons','<p>Checks claim vs. abstention only, not whether a claim is accurate. Failures stay in the denominator. Validate each revision with one bench request first.</p><div class="grid">'+D.calibration.slice().reverse().map(x=>panel(name(x.rev),'<p>'+x.agreements+' / '+x.total+' agree · '+x.completed+' completed</p>'+x.answers.map(a=>details(a.case+' · '+a.state+' · '+(a.match?'match':'check'),json(a))).join(''))).join('')+'</div>')+
 '<div class="grid">'+D.job.filter(j=>j.stage==='bench').reverse().map(j=>panel(name(j.rev),pill(j.state)+`<small>${when(j)} · ${j.ms??'—'} ms</small>`+json(j.result||j.error||j.state))).join('')+'</div>'
}
function decisions(x){return dropdown('decision','Review decision',['Pending','Approved','Deferred','Rejected'].map(s=>[s,s]),x.decision)}
function interpretations(){
 const all=D.job.filter(j=>['read','synthesis'].includes(j.stage)&&j.state==='done')
 const key=j=>j.stage+j.units.slice().sort().join(',')
 const current=new Map()
 for(const j of all)if(!D.job.some(x=>x.run===j.run&&['running','queued','failed'].includes(x.state)))current.set(key(j),j)
 const runs=[...new Set(D.job.filter(j=>['read','synthesis'].includes(j.stage)).map(j=>j.run))].reverse()
 const view=scope==='approved'?all.filter(j=>j.decision==='Approved'):scope?all.filter(j=>j.run===scope):[...current.values()]
 const filtered=view.filter(j=>(!status||j.decision===status)&&(!voice||j.units.some(u=>get('unit',u).voice===voice))&&(!source||j.units.some(u=>get('unit',u).source===source)))
 const rows=filtered.filter(j=>j.result.claim)
 const x=rows.find(j=>j.id===selected)||rows[0]
 const runList=runs.map(id=>{const js=D.job.filter(j=>j.run===id);return [id,short(id)+' · '+name(js[0].rev)+' · '+js.filter(j=>j.state==='done').length+'/'+js.length]})
 const toolbar=`<div class="buttons">${dropdown('scope','Run',[['','Latest complete per input'],['approved','Approved history'],...runList],scope)}
 ${dropdown('status','Decision',[['','All decisions'],...['Pending','Approved','Rejected','Deferred'].map(i=>[i,i])],status)}
 ${dropdown('voiceFilter','Voice',[['','All voices'],...[...new Set(D.unit.map(x=>x.voice))].map(v=>[v,v])],voice)}
 ${dropdown('sourceFilter','Source',[['','All sources'],...D.source.filter(s=>!s.withdrawn).map(s=>[s.id,s.name])],source)}${btn('new','Process new material','','primary')}</div>`
 const selection=rows.map(j=>`<div class="row ${j===x?'selected':''}">${btn('pick',j.edit||j.result.claim,j.id,'link')}
 <small>${name(j.rev)} · ${j.stage} · ${short(j.run)}</small><div class="line">${pill(j.decision,j.decision==='Approved'?'':'muted')}
 ${j.stage==='read'?check('s_'+j.id,'Synthesize',chosen.has(j.id)):''}</div></div>`).join('')
 const history=x?all.filter(y=>key(y)===key(x)&&y.id!==x.id):[]
 const stats=filtered.reduce((acc,j)=>{for(const id of j.units){const u=get('unit',id),src=get('source',u.source);const key=src.format+' / '+src.voice+' / '+src.split;if(!acc.has(key))acc.set(key,new Set());acc.get(key).add(u.event)}return acc},new Map())
 const mix=details('Evidence mix · distinct passages by format, voice and split',json(Object.fromEntries([...stats].map(([k,v])=>[k,v.size]))))
 const detail=x?`<span class="tag">${e(x.actual)} · ${when(x)}</span><h2>${e(x.result.claim)}</h2>
 <p>${e(x.result.context)}</p><article class="warn">${e(x.result.exception||'No exception identified.')}</article>
 ${x.units.map(id=>`<div class="line">${pill(x.result.support.includes(id)?'Supporting':x.result.contrary.includes(id)?'Contrary':'Other input','muted')} ${btn('text','View passage '+short(id),id)}</div>`).join('')}
 ${history.length?details('Compare '+history.length+' saved readings',history.map(y=>`<article>${name(y.rev)} · ${when(y)}<br>${e(y.edit||y.result.claim||'No finding')}</article>`).join('')):''}
 ${area('edit','Reviewed wording · optional',x.edit??'',2)}
 <div class="buttons">${decisions(x)+btn('review','Save review',x.id,'primary')}
 ${x.decision==='Approved'?btn('draft','Draft example',x.id):''}
 ${x.stage==='read'?btn('again','Reinterpret',x.units[0]):''}</div>${details('Review history and evidence IDs',json(x))}`:'Select a reading to inspect its evidence.'
 return title('Current interpretations','View saved results without inference. Different profiles can contribute to this view.')+toolbar+
 cards([['Findings',rows.length,(filtered.length-rows.length)+' no finding'],['Pending',rows.filter(j=>j.decision==='Pending').length,'In this view'],['Approved',rows.filter(j=>j.decision==='Approved').length,'For drafting'],['Contrary passages',new Set(rows.flatMap(j=>j.result.contrary)).size,'Distinct cited inputs']])+
 mix+grid(panel('Readings',`<div class="buttons">${btn('synthesize','Synthesize selected')+btn('reset','Clear')}</div>`+(selection||'<p>No findings here. Check the run selector or Operations.</p>')),panel('Evidence & review',detail))
}
function workshop(){
 const xs=D.example.filter(x=>x.decision!=='Withdrawn').reverse()
 const x=xs.find(x=>x.id===selected)||xs[0]
 const available=D.job.filter(j=>j.decision==='Approved'&&j.state==='done')
 return title('Example workshop','Approve the training conversation separately from its interpretation.')+
 grid(panel('Ready for drafting',available.map(j=>`<div class="line">${e(j.edit||j.result.claim)} ${btn('draft','Draft example',j.id)}</div>`).join('')||'Approve an interpretation first.')+
 panel('Drafts',xs.map(y=>`<div class="row">${btn('example',y.user.slice(0,90),y.id,'link')} ${pill(y.decision)}</div>`).join('')||'No drafts yet.'),
 panel('Training conversation',x?`<article>${e(get('job',x.parent).edit||get('job',x.parent).result?.claim)}</article>${area('user','User',x.user)+area('assistant','Assistant',x.assistant)}
 <div class="buttons">${x.decision==='Stale'?'Stale; generate a new draft.':decisions(x)+btn('saveEx','Save example',x.id,'primary')+btn('critique','Critique saved example',x.id)}</div>
 ${D.job.filter(j=>j.stage==='critique'&&j.state==='done'&&j.parents.includes(x.id)).map(j=>`<article>${e(j.result.critique)}</article>`).join('')}
 ${details('Provenance',json(x))}`:'Pick a draft.'))
}
function datasets(){
 const xs=D.example.filter(x=>x.decision==='Approved')
 return title('Dataset exports','A download contains train.jsonl, eval.jsonl and a local-only lineage manifest. Review names and private details manually.')+
 grid(panel('Approved examples',xs.map(x=>`<div class="row">${check('ex_'+x.id,x.user,true)}<small>${get('unit',x.units[0]).split} · ${x.assistant.length} assistant characters</small>${details('Preview row',json({messages:[{role:'user',content:x.user},{role:'assistant',content:x.assistant}]}))}</div>`).join('')+(xs.length?btn('export','Download selected ZIP','','primary'):'Approve an example first.')),
 panel('Local export register',D.bundle.slice().reverse().map(b=>`<article>${short(b.id)} · ${b.examples.length} rows · ${b.valid?'Valid':'Invalidated — recall copies manually'}</article>`).join('')||'Nothing exported.'))
}
function ops(){
 const failed=D.job.filter(j=>j.state==='failed')
 const totals=D.job.reduce((a,j)=>{const u=j.usage||{};a.input+=u.input_tokens??u.prompt_tokens??0;a.output+=u.output_tokens??u.completion_tokens??0;if(j.ms!=null){a.ms+=j.ms;a.jobs++}return a},{input:0,output:0,ms:0,jobs:0})
 return title('Operations','One worker. Pausing leaves any in-flight request alone. Reconcile interrupted calls before retrying.')+
 cards([['Queue',D.job.filter(j=>j.state==='queued').length,D.settings.paused?'Paused':'Ready'],['Failures',failed.length,'All stages'],['Reserved USD',D.settings.spent.toFixed(4),'Cumulative · not an invoice'],['Free space',(D.disk/1073741824).toFixed(1),'GiB · data volume']])+
 `<div class="buttons">${btn(D.settings.paused?'resume':'pause',D.settings.paused?'Resume queue':'Pause queue')}</div>`+
 panel('Usage',json({reported_input_tokens:totals.input,reported_output_tokens:totals.output,mean_duration_ms:Math.round(totals.ms/(totals.jobs||1)),measured_jobs:totals.jobs})+'<p>Missing provider token counts are excluded. After a failure, reconcile the old request, review any retry and resume the queue separately.</p>')+panel('Run history',activity(D.job.length))
}
async function submit(work){
 const q=await api('plan',work)
 modal('Review request',`<p>${e(q.model)} · ${q.provider} · ${q.calls.length} requests · ${q.skipped} skipped</p>
 ${q.provider==='openai'?`<article class="warn">External API. Budget reservation $${q.cost.toFixed(6)}. Charges may vary. Confirm authorization for every passage.</article>`:''}
 ${q.calls.map(c=>details(c.kind+' · input budget '+c.input_bound,json(c.body))).join('')}`,'Confirm & queue',q.calls.length?async()=>{
  let qd=await api('queue',{...work,token:q.token})
  if(work.stage==='synthesis')chosen.clear()
  notice('Queued run '+short(qd.run));await refresh(['bench','calibration'].includes(work.stage)?3:work.stage==='draft'||work.stage==='critique'?5:4)
 }:null)
}
async function act(a,id){
 const mutate=async(op,data,next=page)=>{await api(op,data);await refresh(next)}
 const work=(stage,ids=[],force=false)=>submit({stage,ids,force})
 switch(a){
 case 'confirm':{let f=callback;$('dialog').close();callback=null;return f?.()}
 case 'close':return $('dialog').close()
 case 'page':chosen.clear();window.scrollTo(0,0);return refresh(+id)
 case 'refresh':return refresh()
 case 'sample':return mutate('sample',{})
 case 'inspect':{
 let data=Object.fromEntries(['name','voice','family','text','format','split'].map(k=>[k,val(k)]))
 data.synthetic=val('synthetic')==='yes'
 for(let k of ['cloud','export'])data[k]=$('#'+k).checked
 if(uploaded!==null)data.text=uploaded;const x=await api('inspect',data)
 return modal('Import preview',json(x),'Import',x.count?()=>mutate('import',data):null)}
 case 'feed':{const f=JSON.parse(val('feed'));return modal('Apply fixture changes?',json(f),'Apply locally',()=>mutate('sync',f))}
 case 'withdraw':return modal('Withdraw this source?','Purges the active original and removes dependent readings and examples. External copies and backups remain.','Withdraw',()=>mutate('withdraw',{id}))
 case 'text':return modal('Passage '+short(id),'<pre>'+e((await api('passage/'+id)).text)+'</pre>')
 case 'new':return work('read')
 case 'again':return work('read',[id],true)
 case 'readone':return work('read',[id])
 case 'save':{
 const data=Object.fromEntries(['model','provider','prompt','grammar','effort'].map(k=>[k,val(k)]))
 for(let k of ['temperature','context','reserve','timeout','top_p'])data[k]=Number(val(k))
 data.seed=val('seed')===''?null:Number(val('seed'))
 if(data.provider!=='llama')data.grammar=''
 const x=await api('profile',data);profile=x.id;await refresh();return notice('Saved '+short(profile))}
 case 'models':return modal('Local model IDs',json(await api('models',{})))
 case 'suite':return submit({stage:'calibration',rev:id})
 case 'test':return submit({stage:'bench',rev:id})
 case 'activate':{
 const pins=stages.filter(k=>$('#pin'+k).checked)
 return modal('Change pins for future work?',e(pins.join(', '))+' → '+name(id)+'. Saved work will not be reinterpreted.','Pin',()=>mutate('activate',{id,stages:pins}))}
 case 'pick':case 'example':selected=id;render();if(innerWidth<820)$$('.grid>div').at(-1).scrollIntoView();return
 case 'reset':chosen.clear();return render()
 case 'synthesize':return work('synthesis',[...chosen])
 case 'review':return mutate('review',{kind:'job',id,edit:val('edit'),decision:val('decision')})
 case 'draft':return work('draft',[id])
 case 'critique':return work('critique',[id])
 case 'saveEx':return mutate('review',{kind:'example',id,user:val('user'),assistant:val('assistant'),decision:val('decision')})
 case 'export':{
 let ids=$$('input[id^="ex_"]:checked').map(el=>el.id.slice(3))
 let blob=await api('export',{ids}),link=document.createElement('a')
 link.href=URL.createObjectURL(blob);link.download='distillery-dataset.zip';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);return refresh()}
 case 'cancel':return mutate(a,{id})
 case 'pause':case 'resume':return mutate(a,{})
 }
}
document.addEventListener('click',async ev=>{
 const b=ev.target.closest('[data-action]')
 if(!b||waiting)return
 waiting=true;document.body.setAttribute('aria-busy','true')
 try{await act(b.dataset.action,b.dataset.id)}
 catch(err){notice(err.message)}
 finally{waiting=false;document.body.removeAttribute('aria-busy')}
})
document.addEventListener('input',ev=>{if(ev.target.id==='text')uploaded=null})
document.addEventListener('change',async ev=>{
 const el=ev.target
 switch(el.id){
 case 'file':try{const file=el.files[0];if(file.size>500000)throw Error('File too large');uploaded=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());$('#text').value=uploaded;$('#name').value=file.name}catch(err){notice(err.message)}return
 case 'provider':return provider()
 case 'prof':profile=el.value;break
 case 'scope':scope=el.value;break
 case 'status':status=el.value;break
 case 'voiceFilter':voice=el.value;break
 case 'sourceFilter':source=el.value;break
 default:if(el.id.startsWith('s_'))chosen[el.checked?'add':'delete'](el.id.slice(2));return
 }
 chosen.clear();render()
})
setInterval(async()=>{
 if(!D||waiting||$('dialog').open||!D.job.some(j=>['running','queued'].includes(j.state)))return
 try{
 const prior=D;const next=await api('state');if(waiting||D!==prior)return
 if(next.job.some((j,i)=>D.job[i]?.state!==j.state)){
 if([0,3,7].includes(page)||(!$('#edit')&&!$('#assistant')&&[4,5].includes(page))){D=next;render()}
 else {$('#health').textContent='Run updated · refresh to view';D.job=next.job}
 }
 }catch{}
},1200)
refresh().catch(err=>notice(err.message))
