'use strict';
let sectionType='video', lessons, teacher='all';
function chooseType(button){
  sectionType=button.dataset.kind;byId('chapterFilter').value='';
  const online=sectionType==='youtube';
  for(const node of document.querySelectorAll('#fileTypes button')){
    node.classList.toggle('active',node===button);
    node.setAttribute('aria-pressed',String(node===button));
  }
  for(const id of ['yearPills','subjectPills','yearSearch','chapterFilter','listActions','mediaGrid']){
    document.getElementById(id).style.display=online?'none':id==='listActions'?'flex':'';
  }
  document.getElementById('onlineLessons').hidden=!online;
  if(online)loadLessons();else renderMediaList();
}
async function loadLessons(){
  if(lessons)return showLessons();
  const status=document.getElementById('ytCount');
  status.textContent='Loading channel library…';
  try{
    const response=await fetch('/static/assets/lectures.json');
    if(!response.ok)throw Error();
    lessons=(await response.json()).map(classify).sort(studyOrder);
    showLessons();
  }catch{
    status.innerHTML='Channel library unavailable. <button class="lab-btn" onclick="loadLessons()">Retry</button>';
  }
}
function showLessons(limit=24){
  if(!lessons)return;
  const query=normalizeTerm(byId('ytQuery').value);
  let rows=lessons.filter(l=>(teacher==='all'||l.author===teacher)&&
    normalizeTerm([l.title,l.author,l.subject,l.chapter].join(' ')).includes(query)&&(!byId('withNotes').checked||l.links.length));
  const subject=choices('ytSubject',rows,'subject','All subjects');
  if(subject)rows=rows.filter(x=>x.subject===subject);
  const chapter=choices('ytChapter',rows,'chapter','All chapters');
  if(chapter)rows=rows.filter(x=>x.chapter===chapter);
  byId('ytCount').textContent=rows.length+' videos';
  const grid=byId('ytGrid');
  grid.replaceChildren();
  let last='';
  for(const l of rows.slice(0,limit)){
    const group=l.subject+' · '+l.chapter;
    if(group!==last){
      const heading=document.createElement('h3');
      heading.className='section-title';heading.style.cssText='grid-column:1/-1;color:var(--cyan);margin:12px 0 0';
      heading.textContent=last=group;grid.append(heading);
    }
    const card=document.createElement('button');
    card.className='card lesson-card';
    card.innerHTML='<img loading="lazy" alt=""><span><strong></strong><small></small></span>';
    card.querySelector('img').src='https://i.ytimg.com/vi/'+l.id+'/mqdefault.jpg';
    card.querySelector('strong').textContent=l.title;
    card.querySelector('small').textContent=[l.number!=null?'No. '+l.number:'',l.author,durationLabel(l),l.links.length?'Resources':''].filter(Boolean).join(' · ');
    card.onclick=()=>playLesson(l);
    grid.append(card);
  }
  byId('moreLessons').hidden=rows.length<=limit;
  byId('moreLessons').onclick=()=>showLessons(limit+24);
}
function playLesson(l){
  clearPlayer();
  state.activeItem=null;
  byId('playerOverlay').classList.add('open');
  byId('playerTitle').textContent=l.title;
  byId('playerMeta').textContent=[l.subject,l.chapter,l.author].join(' · ');
  deck.style.display='none';
  byId('offlineStatus').style.display='none';
  byId('localNotes').hidden=true;
  byId('onlinePlayer').hidden=false;
  const frame=document.createElement('iframe');
  frame.title=l.title;
  frame.allow='encrypted-media; fullscreen; picture-in-picture';
  frame.allowFullscreen=true;
  frame.referrerPolicy='strict-origin-when-cross-origin';
  frame.src='https://www.youtube-nocookie.com/embed/'+l.id+'?playsinline=1';
  byId('embedSlot').replaceChildren(frame);
  byId('externalVideo').href='https://www.youtube.com/watch?v='+l.id;
  const links=byId('lessonLinks');
  links.replaceChildren();
  for(const [label,url] of l.links){
    if(!/^https:\/\//i.test(url))continue;
    const a=document.createElement('a');
    a.href=url;a.rel='noopener noreferrer';a.target='_blank';
    a.textContent=label+' ↗';a.className='btn btn-outline';
    links.append(a);
  }
  byId('sourceNote').textContent=l.links.length?'Creator resources · Some links may require a login or purchase.':'Open the video description on YouTube for any additional resources.';
}
// Keep the source record and download identifier intact.
const chapters={
  Anatomy:[
    ['Embryology',/embryo|developmen|foetal|fetal|placenta|gametogen|fertili|gastrul/],
    ['Histology',/histol|microanatom|epitheli|collagen fibr/],
    ['Upper limb',/upper limb|brachial|clavicle|scapula|humerus|radius|ulna|carpal|axilla|forearm|shoulder|elbow|wrist/],
    ['Lower limb',/lower limb|thigh|femor|saphenous|popliteal|lumbar plex|glute|hip joint|knee|tibia|fibula|patella|ankle|foot|sciatic|adductor|plantar/],
    ['Head & neck',/head.{0,8}neck|cranial|cervical|cavernous|fac[ei]|subclavian|pharynx|larynx|mastication|parotid|thyroid|tongue|orbit|scalp|skull|tmj|trigeminal/],
    ['Neuroanatomy',/neuro|brain|spinal cord|cerebr|cerebell/],
    ['Thorax',/thorax|thoracic|lung|heart|mediastin|pleura|pericard|coronary|respiratory/],
    ['Abdomen & pelvis',/abdom|pelvi|scrot|spermatic|perine|genitourinary|urethr|kidney|prostate|periton|inguinal|intestin|stomach|liver|pancrea|rectum|bladder|uterus|duodenum/],
    ['Osteology',/osteology|bones?|vertebral|ribs|axial skeleton/],
    ['Cadaveric anatomy',/cadaver/]
  ],
  Physiology:[
    ['Respiration',/pulmonary|respirat|breathing|lung|oxygen|gases|hypoxia/],
    ['Blood',/ha?emat|blood cell|ha?emoglob|ana?emia|platelet|coagulation|blood group|erythro/],
    ['Cardiovascular system',/cardia|blood pressure|ecg|heart|circula/],
    ['Gastrointestinal system',/intestin|gastro|digest|gastric|saliva|stomach|liver|bile|pancrea/],
    ['Nerve & muscle',/nerve|muscle|synap|neuron|action potential/],
    ['Renal physiology',/kidney|renal|urin/]
  ],
  Biochemistry:[
    ['Vitamins & minerals',/vitamin|\bvit[ .-]|mineral|zinc|iron |calcium|folate|niacin|thiamin/],
    ['Molecular biology',/dna|rna|genetic|translation|replication|transcription|protein biosynthesis|nucleotid|purine|pyrimidine|pcr/],
    ['Lipids',/lipid|fatty|lipoprotein|cholesterol|ketone|hdl|ldl|prostaglandin|triglycer|beta oxidation/],
    ['Carbohydrates',/carbohyd|glyco|gluco|glyca|diabet|krebs|tca |hmp |fructose|galactose|pyruvate|g6pd/],
    ['Enzymes',/enzyme|cofactor|isozyme/],
    ['Proteins & amino acids',/protein|amino|urea cycle|tyrosin|phenyl|tryptophan|methion|peptide|collagen/],
    ['Clinical biochemistry',/acid.base|buffer|liver|bilirubin|jaundice|renal|kidney|chromatograph|electrophoresis|labora|sample collection|function test/],
    ['Heme metabolism',/ha?emoglob|porphyr|ha?eme\b/],
    ['Nutrition',/nutriti|diet|obesity/]
  ]
};
function classify(x,index){
  const online=!!x.author;
  const t=x.title.replace(/^KLEZ\s*⚡\s*/i,'').replace(/\s+Topic\s*:.*/i,'').replace(/\.(mp4|mkv|pdf)$/i,'').trim();
  const subject=online?(/wishes|subscribers|toppers talk|interview|behind the screen|journey|best of luck/i.test(t)?'Study guidance':
    /Rajesh/.test(x.author)||/biochem|glycolysis|ketone bodies/i.test(t)?'Biochemistry':
    /physiology/i.test(t)?'Physiology':/anatom|limb|cadaver|histology|embryology/i.test(t)?'Anatomy':'Study guidance'):x.subject;
  const part=t.match(/^(?:lecture|lec|part|l)?\s*[-.:#]?\s*(\d{1,3})(?=[.)\s-]|$)/i)||
    t.match(/\b(?:lecture|lec|part|l|volume)\s*[-.:#]?\s*(\d{1,3})\b/i)||t.match(/[-–—]\s*(\d{1,3})$/);
  let chapter=x.chapter?.split(/\s+Subject\s*:/i)[0]?.trim();
  if(/^clinical punch/i.test(t))chapter='Clinical Punch';
  else if(/head.{0,8}neck anatomy/i.test(t))chapter='Head & neck';
  else if(/lower limb anatomy/i.test(t))chapter='Lower limb';
  else if(/upper limb anatomy/i.test(t))chapter='Upper limb';
  else if(!chapter||/^general$|^\d+$/i.test(chapter)||/^head,? neck/i.test(chapter)){
    chapter=chapters[subject]?.find(([,pattern])=>pattern.test(t+' '+(chapter||'')))?.[0]||
      (subject==='Study guidance'?'Updates & exam preparation':/^DOC-|^\d+\.?$|^subject\s*:/i.test(t)?'Unclassified':'General');
  }
  return {...x,subject,chapter,number:part?+part[1]:null,sourceOrder:index};
}
function studyOrder(a,b){
 const cmp=compareText.compare;
 return (a.year||0)-(b.year||0)||cmp(a.subject,b.subject)||cmp(a.chapter,b.chapter)||
   cmp(a.author||'',b.author||'')||(a.number??Infinity)-(b.number??Infinity)||
   (a.author?b.sourceOrder-a.sourceOrder:cmp(a.title,b.title)||a.id-b.id);
}
function choices(id,rows,field,label){
 const el=byId(id),previous=el.value;
 const values=[...new Set(rows.map(x=>x[field]))].sort(compareText.compare);
 el.replaceChildren(new Option(label,''),...values.map(v=>new Option(v,v)));
 if(values.includes(previous))el.value=previous;
 return el.value;
}
