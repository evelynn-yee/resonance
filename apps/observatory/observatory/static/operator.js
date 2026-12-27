'use strict';
(()=>{
 const $=id=>document.getElementById(id);
 const el=(kind,value,cls='')=>{
   const x=document.createElement(kind);x.className=cls;x.textContent=value??'';return x;
 };
 const fmt=x=>JSON.stringify(x,null,2);
 const tag=d=>el('b',d,'tag '+d);
 const raw=(title,data)=>{
   const x=el('details');x.append(el('summary',title),el('pre',typeof data==='string'?data:fmt(data)));return x;
 };
 let state,view='home',offset=0,current,stopped=false,manualKey;
 const flash=(msg='',err=false)=>{
   $('notice').textContent=msg;$('notice').className=err?'error':'';
   if($('detail').open)$('detailError').textContent=msg;
 };
 async function call(path,body){
   const res=await fetch('/api/v1/'+path,body===undefined?{}:{
     method:'POST',headers:{'X-Observatory':'1','Content-Type':'application/json'},body:JSON.stringify(body)
   });
   if(!res.ok)throw Error((await res.json()).detail||'Request failed');
   return res.json();
 }
 const handle=(x,fn)=>x.onclick=async()=>{
   x.disabled=true;flash();
   try{await fn()}catch(e){flash(e.message,true)}finally{x.disabled=false}
 };
 const button=(text,fn)=>{const b=el('button',text,'secondary');handle(b,fn);return b};
 const numeric=['tokens','temperature','threshold','context','timeout'];
 const object=['output','mapping'];
 function draft(){
   const profile={};
   for(const k of Object.keys(state.template)){
     const v=$('p-'+k).value;
     profile[k]=numeric.includes(k)?Number(v):object.includes(k)?JSON.parse(v):v;
   }
   return profile;
 }
 function changes(){
   try{
     const p=draft(),base=state.profile||state.template;
     const different=Object.keys(p).filter(k=>fmt(p[k])!==fmt(base[k]));
     $('diff').textContent=different.map(k=>k+'\n− '+fmt(base[k])+'\n+ '+fmt(p[k])).join('\n\n')||'No changes';
     $('draftStatus').textContent=different.length+' changed fields · '+(fmt(p)===fmt(state.draft)?'Saved':'Working copy');
   }catch{$('diff').textContent='Invalid JSON';$('draftStatus').textContent='Check JSON'}
   $('schemaBox').hidden=$('p-mode').value!=='schema';
   $('grammarBox').hidden=!$('schemaBox').hidden;
   $('validation').textContent='';
 }
 function populate(p){
   for(const k of Object.keys(state.template)){
     $('p-'+k).value=object.includes(k)?fmt(p[k]):p[k];
   }
   changes();
 }
 function tab(k){
   for(const b of document.querySelectorAll('[data-edit]')){
     const on=b.dataset.edit===k;b.setAttribute('aria-pressed',on);$('edit-'+b.dataset.edit).hidden=!on;
   }
 }
 async function load(init=false){
   const [ws,status]=await Promise.all([call('workspace'),call('status')]);
   state=ws;
   if(init){
     populate(ws.draft||ws.profile||ws.template);
     $('example').add(new Option('Custom observation',''));
     $('example').add(new Option('All 18 sandbox cases','all'));
     ws.examples.forEach((t,i)=>$('example').add(new Option((i+1)+'. '+t,i+1)));
     $('filterOrigin').replaceChildren(...Array.from($('origin').options,o=>new Option(o.value||'All origins',o.value)));
   }
   const p=ws.profile,q=status.sandbox;
   $('activeTitle').textContent=p?p.name:ws.active?'Profile unavailable':'Connect your model';
   $('activeHelp').textContent=p?p.url+' · '+p.mode+' · revision '+ws.active.slice(0,12):
     'Configure llama.cpp or try the preset cases below. No live conversations are connected.';
   $('activeState').textContent=ws.paused?'Paused · '+ws.paused:p?'Enabled for synthetic jobs':'No active revision';
   $('mode').replaceChildren(el('i'),document.createTextNode(p?ws.paused?'Paused':'Configured':ws.active?'Blocked':'Mock only'));
   $('selected').textContent=p?.model||'No model connected';
   $('pause').hidden=!p;$('pause').textContent=ws.paused?'Resume':'Pause';
   $('setup').textContent=p?'Edit profiles':'Set up profile';
   $('totals').textContent=(q.queued+q.running)+' pending · '+q.records+' records · '+q.reviews+' for review';
   $('destination').textContent=p?'Destination: '+p.url+' · '+p.model:'Activate a profile first.';
   $('compare').disabled=!p;if(!p)$('compare').checked=false;
   $('recent').replaceChildren();
   for(const j of ws.last){
     const row=el('div',null,'row');
     row.append(tag(j.decision),el('span',j.rule),el('small',j.model?j.model+' · '+j.latency_ms+' ms':'Local'),button('View',()=>detail(j.id)));
     $('recent').append(row);
   }
   const old=$('filterRevision').value;
   $('filterRevision').replaceChildren(new Option('All revisions',''),new Option('Presets',q.revision));
   $('revisions').replaceChildren();
   for(const {revision:r,created} of ws.history){
     $('filterRevision').add(new Option(r.slice(0,10),r));
     const row=el('div',null,'row');
     row.append(el('code',r.slice(0,12)),el('span',created.slice(0,19).replace('T',' ')+' UTC'),
       button('Clone',async()=>{populate(await call('profiles/'+r));flash('Loaded a working copy.');}));
     if(r===ws.active)row.append(tag('ACTIVE'));
     else row.append(button('Roll back',async()=>{
       if(confirm('Revalidate this revision against its original server and make it active?')){
         flash('Validating…');await call('rollback/'+r,{});await load();populate(state.profile);flash('Rolled back.');
       }
     }));
     $('revisions').append(row);
   }
   $('filterRevision').value=old;
   if(ws.warnings.length)flash(ws.warnings.join(' '),true);
 }
 async function visit(k){
   view=k;flash();
   for(const b of document.querySelectorAll('[data-view]')){
     const on=b.dataset.view===k;b.setAttribute('aria-pressed',on);$(b.dataset.view).hidden=!on;
   }
   window.scrollTo(0,0);
   if(k==='inbox'){await load();await list()}
   if(k==='home')await load();
   if(k==='bench'){
     $('benchTitle').textContent=$('p-name').value+' · '+$('p-model').value;
     $('benchDest').textContent='Draft: '+$('p-url').value+(state.profile?' · Active: '+state.profile.url:'')+'. Only synthetic data. Results stay in this tab.';
   }
 }
 async function list(){
   const params=new URLSearchParams({q:$('search').value,origin:$('filterOrigin').value,
     decision:$('outcome').value,day:$('day').value,revision:$('filterRevision').value,offset});
   const rows=await call('inbox?'+params);
   const root=$('list');root.replaceChildren();
   for(const j of rows){
     const b=button('',()=>detail(j.id));b.className='row';
     b.append(tag(j.decision||j.state),el('span',j.evidence||j.rule||j.id),
       el('small',j.disposition||j.origin||'—'),el('small',j.created.slice(0,16).replace('T',' ')+' UTC'),el('code','›'));
     root.append(b);
   }
   if(!rows.length)root.append(el('p','No matching jobs. Try the preset cases on Overview or add a synthetic observation.'));
   $('range').textContent=rows.length?(offset+1)+'–'+(offset+rows.length):'No results';
   $('prev').disabled=!offset;$('next').disabled=rows.length<25;
 }
 async function detail(id){
   const j=await call('jobs/'+id);current=id;
   const root=$('entry'),r=j.record||j.review;
   root.replaceChildren(tag(j.decision||j.state),el('p',j.rule),el('p',r?.evidence||'No retained evidence.'));
   if(r?.prior_evidence)root.append(el('p','Prior: '+r.prior_evidence));
   if(r?.score)root.append(el('p',r.score.why),el('pre',fmt(r.score)));
   for(const link of [...j.links,...j.related]){
     const ref=link.target||link.job_id;
     root.append(button(link.relation+' · '+ref.slice(0,10),()=>detail(ref)));
   }
   if(j.resolution)root.append(el('p','Assessment: '+j.resolution.disposition+' · '+j.resolution.note));
   root.append(raw('Job, revision & attempts',j));
   $('review').hidden=!!j.resolution||!['REVIEW','PROTECT'].includes(j.decision);
   $('retry').hidden=!j.review||!state.profile||j.revision.startsWith('sandbox:');
   $('note').value='';$('detailError').textContent='';
   if(!$('detail').open)$('detail').showModal();
   $('detail').scrollTop=0;
 }
 $('close').onclick=()=>$('detail').close();
 handle($('resolve'),async()=>{
   await call('review/'+current,{disposition:$('verdict').value,note:$('note').value});
   await detail(current);await list();await load();
 });
 handle($('retry'),async()=>{const j=await call('retry/'+current,{});await detail(j.id);await list()});
 $('new').onclick=()=>{$('composer').hidden=!$('composer').hidden};
 const uid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
 $('composer').oninput=()=>{manualKey=null};
 handle($('enqueue'),async()=>{
   if(!$('consent').checked)throw Error('Confirm synthetic authorization before submitting.');
   if(!state.profile||state.paused)throw Error('Activate or resume a profile first.');
   const file=$('batch').files[0];
   if(file?.size>1000000)throw Error('Choose a JSONL file under 1 MB.');
   manualKey=manualKey||uid();
   const items=file?(await file.text()).trim().split(/\r?\n/).map(line=>JSON.parse(line)):
    [{event_id:manualKey,candidate_id:'one',origin:$('origin').value||null,parent:$('parent').value||null,
      sample:{evidence:$('observation').value,prior:$('prior').value||null,verified_f:Number($('frequency').value)},
      scope:'synthetic',authorized:true,veto:false}];
   if(items.length>100)throw Error('Limit each import to 100 lines.');
   if(!confirm('Send '+items.length+' synthetic observation(s) to '+state.profile.url+'?'))return;
   let n=0;
   for(const item of items){
     try{await call('intake',item);n++}catch(e){throw Error(n+' accepted; stopped at line '+(n+1)+': '+e.message)}
   }
   manualKey=null;$('composer').hidden=true;$('consent').checked=false;
   for(const k of ['batch','observation','prior','parent','origin'])$(k).value='';
   $('frequency').value='0';offset=0;await list();flash(n+' accepted. Refresh to check decisions.');
 });
 for(const b of document.querySelectorAll('[data-view]'))handle(b,()=>visit(b.dataset.view));
 for(const b of document.querySelectorAll('[data-edit]'))b.onclick=()=>tab(b.dataset.edit);
 for(const [id,k] of Object.entries({setup:'profiles',browse:'inbox',toBench:'bench',toProfile:'profiles'}))handle($(id),()=>visit(k));
 $('prev').onclick=()=>{offset=Math.max(0,offset-25);list().catch(e=>flash(e.message,true))};
 $('next').onclick=()=>{offset+=25;list().catch(e=>flash(e.message,true))};
 handle($('refresh'),async()=>{offset=0;await load();await list()});
 for(const k of ['outcome','filterOrigin','filterRevision','day'])$(k).onchange=()=>$('refresh').click();
 $('search').onkeydown=e=>{if(e.key==='Enter')$('refresh').click()};
 handle($('pause'),async()=>{await call('queue/'+(state.paused?'resume':'pause'),{});await load()});
 $('profiles').oninput=changes;
 handle($('clone'),()=>populate(state.profile||state.template));
 handle($('saveDraft'),async()=>{const p=draft();await call('draft',p);state.draft=p;changes();flash('Draft saved separately.')});
 handle($('discover'),async()=>{
   const models=await call('models',{...state.template,url:$('p-url').value});
   $('models').replaceChildren(...models.map(m=>new Option(m,m)));
   if(models.length&&!models.includes($('p-model').value))$('p-model').value=models[0];
   $('found').textContent=models.length+' models · select an ID above';changes();
 });
 handle($('validate'),async()=>{
   $('validation').textContent='Testing constraint and scoring a synthetic example…';
   try{
     const r=await call('validate',draft());
     $('validation').textContent='Valid · '+r.mode+' · '+r.ms+' ms · '+r.decision+' (format check only)';
   }catch(e){$('validation').textContent=e.message;throw e}
 });
 handle($('activate'),async()=>{
   const p=draft();
   if(!confirm('Validate and use '+p.model+' at '+p.url+' for new synthetic jobs?'))return;
   flash('Checking server and output…');
   await call('activate',p);await load();changes();flash('Activated revision '+state.active.slice(0,12)+'.');
 });
 $('upload').onchange=async()=>{
   try{
     const file=$('upload').files[0];if(!file||file.size>100000)throw Error('Choose a small profile JSON file.');
     const p=JSON.parse(await file.text());
     if(!Object.keys(state.template).every(k=>k in p))throw Error('Incomplete profile.');
     populate(p);flash('Imported working copy. Check the destination before use.');
   }catch(e){flash(e.message,true)}
 };
 handle($('download'),()=>{
   const a=el('a');a.href=URL.createObjectURL(new Blob([fmt(draft())],{type:'application/json'}));
   a.download='observatory-draft.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
 });
 $('example').onchange=()=>{$('customBox').hidden=!!$('example').value};
 $('stopBench').onclick=()=>{stopped=true};
 handle($('runBench'),async()=>{
   const p=draft(),compare=$('compare').checked,choice=$('example').value;
   const cases=choice==='all'?state.examples.map((_,i)=>i+1):[Number(choice)];
   const custom=$('custom').value;
   stopped=false;$('stopBench').hidden=cases.length===1;$('comparisons').replaceChildren();
   let n=0,changed=0,valid=0;
   try{
     for(const i of cases){
       $('benchProgress').textContent='Testing '+(n+1)+' of '+cases.length+'…';
       const result=await call('bench',{profile:p,compare,...(i?{case:i}:{sample:{evidence:custom}})});
       const box=el('section',null,'history panel'),grid=el('div',null,'grid');
       box.append(el('h2',i?'Case '+i:'Custom observation'),el('p',i?state.examples[i-1]:custom));
       const d=result.draft,a=result.active;
       if(d.valid)valid++;
       if(a){
         const diff=['challenge','seed','uncertain'].filter(k=>d.score?.[k]!==a.score?.[k]);
         if(d.decision!==a.decision)changed++;
         box.append(el('p',(d.decision!==a.decision?'Decision changed':'Same decision')+
           (diff.length?' · flags changed: '+diff.join(', '):' · same flags')));
       }
       for(const [label,r] of Object.entries(result)){
         const side=el('div');
         side.append(el('p',label+' · '+r.model+' · '+r.ms+' ms'),tag(r.decision),el('p',r.rule),
           el('p',r.score?.why||'Validation or connection failed.'),raw('Validated score',r.score),raw('Raw output',r.raw));
         grid.append(side);
       }
       box.append(grid);$('comparisons').append(box);n++;
       if(stopped||!d.valid||(a&&!a.valid))break;
     }
   }finally{
     $('benchProgress').textContent=n+'/'+cases.length+' tested · '+valid+' valid drafts'+(compare?' · '+changed+' decisions changed':'');
     $('stopBench').hidden=true;
   }
 });
 tab('server');
 load(true).then(()=>visit('home')).catch(e=>flash(e.message,true));
 setInterval(async()=>{
   if(document.hidden||$('detail').open)return;
   try{
     if(view==='home')await load();
     if(view==='inbox'&&$('composer').hidden&&$('list').querySelector('.queued,.running'))await list();
   }catch{flash('Connection lost. Refresh to reconnect.',true)}
 },6000);
})();
