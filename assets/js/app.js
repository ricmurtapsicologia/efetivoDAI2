(() => {
  'use strict';

  const $=(s,r=document)=>r.querySelector(s);
  const $$=(s,r=document)=>Array.from(r.querySelectorAll(s));
  const el=(tag,cls='',text='')=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=='')n.textContent=text;return n;};
  const normalize=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
  const safeStorage={get(k){try{return localStorage.getItem(k);}catch(_){return null;}},set(k,v){try{localStorage.setItem(k,v);}catch(_){}}};

  const ddqod=window.DAI2_DDQOD||{};
  const personnel=Array.isArray(window.DAI2_PERSONNEL)?window.DAI2_PERSONNEL:[];
  const contacts=window.DAI2_CONTACTS||{};
  const legalDB=window.DAI2_LEGAL||{};
  const tpbMeta=window.DAI_TPB_META||{};
  const ranks=['Sd/Cb','Sgt/SubTen','Ten','Cap','Maj','Ten-Cel'];
  const rankLabel={'Sd/Cb':'Cb/Sd','Sgt/SubTen':'SubTen/Sgt',Ten:'Ten',Cap:'Cap',Maj:'Maj','Ten-Cel':'Ten-Cel'};
  const rankWeight={'Sd/Cb':1,'Sgt/SubTen':2,Ten:3,Cap:4,Maj:5,'Ten-Cel':6};
  const chartMap=Object.fromEntries($$('.block[data-orgao]').map(block=>[block.dataset.orgao,$('canvas',block)?.id]).filter(([,id])=>Boolean(id)));
  const orgDisplay={'COORDENAÇÃO DAI/2':'COORDENAÇÃO DAI/2','Fundação SALVAR':'Assessoria Fundacional',Intendência:'Intendência CAMG',SENASP:'SENASP/MJ'};

  const classifyRank=rank=>{const v=normalize(rank).replace(/º/g,'');if(v.includes('ten cel')||v.includes('ten-cel')||v==='cel')return'Ten-Cel';if(v.startsWith('maj'))return'Maj';if(v.startsWith('cap'))return'Cap';if(v.includes('sub ten')||v.includes('subten')||v.includes('sgt'))return'Sgt/SubTen';if(v.includes('ten'))return'Ten';if(v.startsWith('cb')||v.startsWith('sd'))return'Sd/Cb';return null;};
  const normalizeWhatsApp=raw=>{let d=String(raw||'').replace(/\D/g,'');if(d.startsWith('55')&&d.length>=12)d=d.slice(2);if(d.length===10)d=`${d.slice(0,2)}9${d.slice(2)}`;return d.length===11?`55${d}`:'';};
  const formatWhatsApp=raw=>{const e164=normalizeWhatsApp(raw);if(!e164)return String(raw||'Contato não cadastrado');const d=e164.slice(2);return `+55 (${d.slice(0,2)}) ${d.slice(2,7)}-${d.slice(7)}`;};
  // Apenas a designação cadastrada pode colocar o chefe antes dos demais.
  function rosterOrder(a,b){
    return a.org.localeCompare(b.org,'pt-BR')
      || Number(b.chefe===true)-Number(a.chefe===true)
      || (rankWeight[classifyRank(b.rank)]||0)-(rankWeight[classifyRank(a.rank)]||0)
      || a.name.localeCompare(b.name,'pt-BR');
  }

  const grouped=Object.fromEntries(Object.keys(chartMap).map(org=>[org,[]]));
  for(const person of personnel) grouped[person.org].push(person);
  for(const list of Object.values(grouped)) list.sort(rosterOrder);

  const metrics={};Object.keys(chartMap).forEach(org=>{const grades=ddqod[org]||{},existingByRank=Object.fromEntries(ranks.map(r=>[r,0]));(grouped[org]||[]).forEach(p=>{const r=classifyRank(p.rank);if(r)existingByRank[r]++;});const planned=ranks.reduce((s,r)=>s+Number(grades[r]||0),0),existing=(grouped[org]||[]).length,claro=ranks.reduce((s,r)=>s+Math.max(Number(grades[r]||0)-existingByRank[r],0),0),excess=ranks.reduce((s,r)=>s+Math.max(existingByRank[r]-Number(grades[r]||0),0),0),filled=ranks.reduce((s,r)=>s+Math.min(existingByRank[r],Number(grades[r]||0)),0);metrics[org]={planned,existing,claro,excess,filled,grades,existingByRank};});

  let initialized=false,activeModal=null,lastFocus=null,legalRendered=false,resizeFrame=0;
  const clear=n=>{while(n&&n.firstChild)n.removeChild(n.firstChild);};
  const addP=(parent,label,value,cls='')=>{const p=el('p',cls);p.append(el('strong','',`${label}: `),document.createTextNode(String(value)));parent.appendChild(p);return p;};

  function showStep(step){$$('.onboarding-step').forEach(n=>n.classList.add('hidden'));$(`.onboarding-step[data-step="${step}"]`)?.classList.remove('hidden');}
  function showMain(){const tutorial=$('#onboarding'),wasOpen=tutorial&&!tutorial.classList.contains('hidden');tutorial?.classList.add('hidden');$('#splash')?.classList.add('hidden');$('#mainContent')?.classList.remove('hidden');$('#mainContent')?.removeAttribute('inert');if(activeModal===tutorial)activeModal=null;safeStorage.set('dai2_onboarding_seen_v3','1');if(wasOpen)$('#mainContent')?.focus();scheduleCharts();}
  function initOnboarding(){
    let step=1;
    // Duração histórica: 3 s na página pública, 2 s no ambiente local.
    const localTest=['localhost','127.0.0.1'].includes(location.hostname);
    const splashDelay=localTest?2000:3000;
    $('#mainContent')?.setAttribute('inert','');
    if(safeStorage.get('dai2_onboarding_seen_v3')==='1'){
      setTimeout(showMain,splashDelay);
      return;
    }
    setTimeout(()=>{
      $('#splash')?.classList.add('hidden');
      $('#onboarding')?.classList.remove('hidden');
      showStep(step);
      activeModal=$('#onboarding');
      $('.onboarding-step:not(.hidden) .btn-continue')?.focus();
    },splashDelay);
    document.addEventListener('click',e=>{
      if(e.target.classList?.contains('btn-continue')){
        step++;
        if(step<=4){
          showStep(step);
          document.querySelector('.onboarding-step[data-step="'+step+'"] .btn-continue')?.focus();
        }else showMain();
      }
      if(e.target.classList?.contains('btn-skip'))showMain();
    });
  }

  function modalFocusables(modal){return $$('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])',modal).filter(n=>!n.hidden&&n.getAttribute('aria-hidden')!=='true'&&n.getClientRects().length>0);}
  function trapFocus(e){if(!activeModal||e.key!=='Tab')return;const f=modalFocusables(activeModal);if(!f.length){e.preventDefault();activeModal.focus();return;}const first=f[0],last=f[f.length-1];if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}
  function openModal(modal){if(!modal)return;lastFocus=document.activeElement;activeModal=modal;modal.style.display='flex';modal.setAttribute('aria-hidden','false');document.body.style.overflow='hidden';$('#mainContent')?.setAttribute('inert','');$('.close-button',modal)?.focus();}
  function closeModal(modal){if(!modal)return;modal.style.display='none';modal.setAttribute('aria-hidden','true');document.body.style.overflow='';$('#mainContent')?.removeAttribute('inert');if(activeModal===modal)activeModal=null;if(lastFocus&&typeof lastFocus.focus==='function')lastFocus.focus();}
  function bindModal(modal,close){close?.addEventListener('click',()=>closeModal(modal));modal?.addEventListener('click',e=>{if(e.target===modal)closeModal(modal);});}

  function drawDonut(canvas,m,org){if(!canvas)return;canvas.setAttribute('aria-hidden','true');const ctx=canvas.getContext('2d');if(!ctx)return;const dpr=Math.max(1,devicePixelRatio||1),w=Math.max(180,Math.round(canvas.getBoundingClientRect().width||240)),h=150;canvas.width=w*dpr;canvas.height=h*dpr;canvas.style.height=`${h}px`;ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);const cx=w/2,cy=75,r=48;ctx.lineWidth=14;if(m.planned<=0){ctx.strokeStyle='#e0e0e0';ctx.beginPath();ctx.arc(cx,cy,r,0,Math.PI*2);ctx.stroke();ctx.fillStyle='#2e7d32';ctx.font='600 15px Segoe UI';ctx.textAlign='center';ctx.fillText(org==='SEMAD'?'Extra-DDQOD':'Sem previsão',cx,cy+5);return;}ctx.strokeStyle='#ffeb3b';ctx.beginPath();ctx.arc(cx,cy,r,0,Math.PI*2);ctx.stroke();const inner=r-15,start=-Math.PI/2,filledAngle=Math.PI*2*(m.filled/m.planned);ctx.lineWidth=12;ctx.strokeStyle='#4caf50';ctx.beginPath();ctx.arc(cx,cy,inner,start,start+filledAngle);ctx.stroke();if(m.claro>0){ctx.strokeStyle='#f44336';ctx.beginPath();ctx.arc(cx,cy,inner,start+filledAngle,start+Math.PI*2);ctx.stroke();}ctx.fillStyle='#333';ctx.font='700 17px Segoe UI';ctx.textAlign='center';ctx.fillText(`${m.filled}/${m.planned}`,cx,cy+6);}

  function renderGeneral(){const totalPlanned=Object.values(metrics).reduce((s,m)=>s+m.planned,0),totalExisting=personnel.length,totalClaro=Object.values(metrics).reduce((s,m)=>s+m.claro,0),general=$('.general-data');clear(general);addP(general,'Total Previsto',totalPlanned);addP(general,'Total Existente',totalExisting);addP(general,'Total Claro',totalClaro);$$('.block').forEach(block=>{const org=block.dataset.orgao,m=metrics[org]||{planned:0,existing:0,claro:0,excess:0,filled:0},nums=$('.numbers',block);clear(nums);nums.append(document.createTextNode(`Previsto: ${m.planned}`),el('br'),document.createTextNode(`Existente: ${m.existing}`),el('br'),document.createTextNode(`Claro P/G: ${m.claro}`));if(org==='SEMAD')nums.append(el('div','excess-note',`Extra-DDQOD: ${m.existing}`));else if(m.excess)nums.append(el('div','excess-note',`Excedente(s) em P/G: ${m.excess}`));block.setAttribute('role','button');block.setAttribute('tabindex','0');block.setAttribute('aria-label',`${orgDisplay[org]||org}. Previsto ${m.planned}, existente ${m.existing}, claro por P/G ${m.claro}. Ative para ver a relação nominal.`);drawDonut($('canvas',block),m,org);});}

  function renderDdqodList(){const ul=$('#militaryList ul');clear(ul);Object.keys(chartMap).sort((a,b)=>a.localeCompare(b,'pt-BR')).forEach(org=>{const li=el('li');li.appendChild(el('strong','',`${orgDisplay[org]||org}: `));if(org==='SEMAD')li.appendChild(document.createTextNode(`${metrics[org].planned} previsto no DDQOD · ${metrics[org].existing} militar(es) extra-DDQOD/implantação`));else{const parts=ranks.slice().reverse().filter(r=>Number((ddqod[org]||{})[r]||0)>0).map(r=>`${(ddqod[org]||{})[r]} ${rankLabel[r]}`);li.appendChild(document.createTextNode(`${parts.join(', ')} · Total: ${metrics[org].planned}`));}ul.appendChild(li);});}

  function addWhatsAppAction(parent,person){const raw=contacts[person.name]||'',phone=normalizeWhatsApp(raw),display=formatWhatsApp(raw);addP(parent,'WhatsApp',display,'whatsapp-number');const btn=el('button','whatsapp-action',phone?'Abrir WhatsApp':'WhatsApp indisponível');btn.type='button';btn.disabled=!phone;btn.setAttribute('aria-label',phone?`Abrir conversa no WhatsApp com ${person.rank} ${person.name} pelo número ${display}`:`WhatsApp não cadastrado para ${person.rank} ${person.name}`);btn.title=phone?`Conversar com ${display}`:'Contato não cadastrado';if(phone)btn.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();const msg=`Olá, ${person.rank} ${person.name}.`;window.open(`https://wa.me/${phone}?text=${encodeURIComponent(msg)}`,'_blank','noopener,noreferrer');});parent.appendChild(btn);}

  function addPersonnelName(card,person){
    const line=el('p');
    line.append(el('strong','','Nome: '));
    if(person.chefe===true) line.append(el('span','chefe-badge','CHEFE'),' ');
    line.append(person.rank+' '+person.name);
    card.appendChild(line);
    if(person.reconvocado===true) card.appendChild(el('span','reconvocado-badge','RECONVOCADO'));
  }
  function openOrg(org){const modal=$('#modal'),body=$('#militares-list'),m=metrics[org];clear(body);$('#modalTitle').textContent=`Relação de Militares - ${orgDisplay[org]||org}`;const summary=el('div','modal-clear-summary');if(org==='SEMAD')summary.appendChild(el('p','',`SEMAD: ${m.planned} previsto no DDQOD; ${m.existing} militar(es) em exercício classificado(s) como extra-DDQOD/implantação.`));else{summary.appendChild(el('p','',`Previsto ${m.planned} · Existente ${m.existing} · Claro por P/G ${m.claro} · Excedentes em P/G ${m.excess}.`));const breakdown=ranks.slice().reverse().map(r=>{const p=Number(m.grades[r]||0),e=Number(m.existingByRank[r]||0),c=Math.max(p-e,0);return(p||e)?`${rankLabel[r]}: Prev. ${p}, Ex. ${e}, Claro ${c}`:null;}).filter(Boolean);if(breakdown.length)summary.appendChild(el('p','',breakdown.join(' · ')));}body.appendChild(summary);const list=grouped[org]||[];if(!list.length)body.appendChild(el('p','','Nenhum militar registrado neste órgão.'));list.forEach((p,i)=>{if(i)body.appendChild(el('hr','modal-divider'));const card=el('div','modal-military-item');addPersonnelName(card,p);if(p.subunit)addP(card,'Subunidade',p.subunit);addWhatsAppAction(card,p);body.appendChild(card);});openModal(modal);$('.modal-content',modal).scrollTop=0;}

  function renderSearchResults(root,results){clear(root);if(!results.length){const p=el('p','','Nenhum militar encontrado.');p.style.color='#b3261e';root.appendChild(p);return;}results.forEach((person,i)=>{const card=el('div','modal-military-item');addPersonnelName(card,person);addP(card,'Órgão Externo',orgDisplay[person.org]||person.org);if(person.subunit)addP(card,'Subunidade',person.subunit);addWhatsAppAction(card,person);root.appendChild(card);if(i<results.length-1)root.appendChild(el('hr','modal-divider'));});}

  // Nomes do cadastro e da tela. Nas consultas de chefia, exigir o órgão por inteiro.
  const orgAliases={
    CTPM:['CTPM RMBH','Colégio Tiradentes RMBH','Colégio Tiradentes'],
    'Fundação SALVAR':['SALVAR'],
    SENASP:['SENASP/MJSP','SENASP-MJSP']
  };
  const orgTerms=new Map(Object.keys(grouped).map(org=>[
    org,[org,orgDisplay[org],...(orgAliases[org]||[])].filter(Boolean).map(normalize)
  ]));
  const orgByTerm=new Map();
  for(const [org,terms] of orgTerms) for(const term of terms) orgByTerm.set(term,org);

  function findPersonnel(query){
    const q=normalize(query).replace(/\s+/g,' ');
    if(!q) return [];
    const chiefQuery=q.match(/^(?:chefes?|chefias?)(?: (.+))?$/);
    if(chiefQuery){
      const term=chiefQuery[1];
      const list=term ? (grouped[orgByTerm.get(term)]||[]) : personnel;
      return list.filter(p=>p.chefe===true).sort(rosterOrder);
    }
    // A sigla OGE, por exemplo, também ocorre dentro de um nome próprio.
    if(orgByTerm.has(q)) return grouped[orgByTerm.get(q)];
    const digits=/^[+\d\s().-]+$/.test(q) ? q.replace(/\D/g,'') : '';
    return personnel.filter(p=>{
      const raw=contacts[p.name]||'';
      if(digits && (normalizeWhatsApp(raw).includes(digits) || raw.replace(/\D/g,'').includes(digits))) return true;
      const fields=[p.rank,p.name,p.org,p.subunit,raw,classifyRank(p.rank)];
      return normalize(fields.join(' ')).includes(q) || orgTerms.get(p.org).some(label=>label.includes(q));
    }).sort(rosterOrder);
  }

  function bindSearch(){
    const input=$('#searchInput'),out=$('#searchResult');
    const run=()=>{
      if(!input.value.trim()) return clear(out);
      renderSearchResults(out,findPersonnel(input.value));
    };
    $('#searchButton')?.addEventListener('click',run);
    input?.addEventListener('keydown',e=>{if(e.key==='Enter')run();});
    input?.addEventListener('input',()=>clear(out));
    $('#rankButton')?.addEventListener('click',()=>{const rank=$('#rankSelect').value,root=$('#claroResult');clear(root);if(!rank){const p=el('p','','Selecione um posto/graduação.');p.style.color='#b3261e';root.appendChild(p);return;}const rows=Object.keys(chartMap).map(org=>{const p=Number(metrics[org].grades[rank]||0),e=Number(metrics[org].existingByRank[rank]||0);return{org,p,e,c:Math.max(p-e,0)};}).filter(x=>x.c>0).sort((a,b)=>b.c-a.c||a.org.localeCompare(b.org,'pt-BR'));if(!rows.length){root.appendChild(el('p','','Não há claro aberto para este posto/graduação.'));return;}rows.forEach(x=>{const p=el('p');p.append(el('strong','',orgDisplay[x.org]||x.org),document.createTextNode(`: Previsto = ${x.p}, Existente = ${x.e}, Claro = ${x.c}`));root.appendChild(p);});});
  }

  function renderLegal(){const root=$('#normasContent');clear(root);root.appendChild(el('p','norma-intro','Síntese gerencial dos fundamentos e instrumentos correlatos por órgão. O ato individual vigente e a fonte primária prevalecem.'));const grid=el('div','normas-grid');Object.entries(legalDB).forEach(([title,group])=>{const section=el('section','norma-group');section.appendChild(el('h5','',title));if(group.intro)section.appendChild(el('p','norma-intro',group.intro));(group.items||[]).forEach(item=>{const itemEl=el('div','norma-item');itemEl.appendChild(el('strong','',orgDisplay[item.orgao]||item.orgao));if(item.fundamento)itemEl.appendChild(el('p','',`Referência: ${item.fundamento}`));if(item.base)itemEl.appendChild(el('p','',item.base));if(item.adicional)itemEl.appendChild(el('p','',`Adicional: ${item.adicional}`));section.appendChild(itemEl);});grid.appendChild(section);});root.appendChild(grid);}

  function renderTpb(){
    const root=$('#tpbContent'),current=tpbMeta.current||{};
    clear(root);
    const hero=el('section','tpb-overview');
    hero.append(
      el('span','tpb-eyebrow',`POSIÇÃO ADMINISTRATIVA · ${current.asOf||'—'}`),
      el('strong','',current.statusLabel||'TPB 2026 — situação a confirmar'),
      el('p','',current.conclusionLabel||''),
      el('p','',current.sourceSummary||'')
    );
    root.appendChild(hero);
    const cards=el('div','tpb-current-metrics');
    const pending=el('section','tpb-current-stat is-success');
    pending.append(el('strong','',String(current.pendingDeclared??'—')),el('span','','Pendências declaradas no efetivo ativo da DAI'));
    const completion=el('section','tpb-current-stat');
    completion.append(el('strong','','Todos'),el('span','','Militares ativos declarados concluintes (sem quantitativo nominal no ofício)'));
    cards.append(pending,completion);root.appendChild(cards);
    const source=el('section','tpb-documentary-note');
    source.append(
      el('strong','','Fonte e alcance da informação'),
      el('p','',`${current.source||'—'} · SEI ${current.sourceSei||'—'} · posição de ${current.asOf||'—'}.`),
      el('p','',current.limitation||''),
      el('p','',`Série estatística anterior (${tpbMeta.historicCutoff||'—'}) arquivada no controle interno. Não corresponde à situação atual.`)
    );
    root.appendChild(source);
  }

  function scheduleCharts(){if(resizeFrame)return;resizeFrame=requestAnimationFrame(()=>{resizeFrame=0;$$('.block').forEach(block=>drawDonut($('canvas',block),metrics[block.dataset.orgao],block.dataset.orgao));});}
  function bindBlocks(){$$('.block').forEach(block=>{const run=()=>openOrg(block.dataset.orgao);block.addEventListener('click',run);block.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();run();}});});}
  function initPage(){if(initialized)return;initialized=true;renderGeneral();renderDdqodList();bindBlocks();bindSearch();$('#showListBtn')?.addEventListener('click',()=>{const list=$('#militaryList'),shown=getComputedStyle(list).display!=='none';list.style.display=shown?'none':'block';$('#showListBtn').setAttribute('aria-expanded',String(!shown));});bindModal($('#modal'),$('#modalClose'));bindModal($('#normasModal'),$('#normasModalClose'));bindModal($('#tpbModal'),$('#tpbModalClose'));$('#normasToggleBtn')?.addEventListener('click',()=>{if(!legalRendered){renderLegal();legalRendered=true;}openModal($('#normasModal'));});$('#tpbToggleBtn')?.addEventListener('click',()=>{renderTpb();openModal($('#tpbModal'));});document.addEventListener('keydown',e=>{if(e.key==='Escape'&&activeModal){e.preventDefault();if(activeModal===$('#onboarding'))showMain();else closeModal(activeModal);return;}trapFocus(e);});window.addEventListener('resize',scheduleCharts,{passive:true});}
  document.addEventListener('DOMContentLoaded',()=>{initPage();initOnboarding();});
})();
