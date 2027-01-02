'use strict';
let sectionType='video', lessons, teacher='all';
function chooseType(button){
  sectionType=button.dataset.kind;
  const online=sectionType==='youtube';
  for(const node of document.querySelectorAll('#fileTypes button')){
    node.classList.toggle('active',node===button);
    node.setAttribute('aria-pressed',String(node===button));
  }
  for(const id of ['yearPills','subjectPills','yearSearch','listActions','mediaGrid']){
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
    lessons=await response.json();
    showLessons();
  }catch{
    status.innerHTML='Channel library unavailable. <button class="lab-btn" onclick="loadLessons()">Retry</button>';
  }
}
function showLessons(limit=24){
  if(!lessons)return;
  const query=normalizeTerm(byId('ytQuery').value);
  const rows=lessons.filter(l=>(teacher==='all'||l.author===teacher)&&
    normalizeTerm([l.title,l.author].join(' ')).includes(query)&&(!byId('withNotes').checked||l.links.length));
  byId('ytCount').textContent=rows.length+' videos';
  const grid=byId('ytGrid');
  grid.replaceChildren();
  for(const l of rows.slice(0,limit)){
    const card=document.createElement('button');
    card.className='card lesson-card';
    card.innerHTML='<img loading="lazy" alt=""><span><strong></strong><small></small></span>';
    card.querySelector('img').src='https://i.ytimg.com/vi/'+l.id+'/mqdefault.jpg';
    card.querySelector('strong').textContent=l.title;
    card.querySelector('small').textContent=[l.author,durationLabel(l),l.links.length?'Resources':''].filter(Boolean).join(' · ');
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
  byId('playerMeta').textContent=l.author;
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
