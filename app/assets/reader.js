'use strict';
const reader = (() => {
  const el = id => document.getElementById(id);
  let loading, pdf, rendering, pageNo, zoom, generation=0, drawId=0, timer;
  const say = text => el('pageMessage').textContent=text;
  function close(){
    generation++;
    drawId++;
    clearTimeout(timer);
    rendering?.cancel();
    loading?.destroy().catch(()=>{});
    pdf=loading=rendering=null;
    el('paper').replaceChildren();
    el('reader').hidden=true;
    el('readerTools').hidden=true;
    el('readRetry').hidden=true;
    say('');
  }
  function fail(message) {
    say(message);
    el('readRetry').hidden=false;
  }
  async function draw(){
    if(!pdf)return;
    const id=++drawId;
    rendering?.cancel();
    try {
      const page=await pdf.getPage(pageNo);
      if(id!==drawId)return;
      const holder=el('paper');
      const fit=Math.max(100,holder.clientWidth-16)/page.getViewport({scale:1}).width;
      const view=page.getViewport({scale:fit*zoom});
      const density=Math.min(devicePixelRatio||1,2,Math.sqrt(8000000/(view.width*view.height)),8192/Math.max(view.width,view.height));
      const canvas=document.createElement('canvas');
      canvas.width=Math.floor(view.width*density);canvas.height=Math.floor(view.height*density);
      canvas.style.width=view.width+'px';canvas.style.height=view.height+'px';
      say('Rendering page '+pageNo+'…');
      rendering=page.render({canvasContext:canvas.getContext('2d'),viewport:view,transform:[density,0,0,density,0,0]});
      await rendering.promise;
      if(id!==drawId)return;
      holder.replaceChildren(canvas);
      holder.scrollTo(0,0);
      el('pageNumber').value=pageNo;
      el('pageBack').disabled=pageNo===1;
      el('pageNext').disabled=pageNo===pdf.numPages;
      el('fitPaper').textContent=Math.round(zoom*100)+'%';
      say('');
      page.cleanup();
    } catch(e) {
      if(id===drawId && e.name!=='RenderingCancelledException')fail('Could not display this page. Retry or download the PDF.');
    }
  }
  async function open(url){
    close();
    const id=generation;
    el('reader').hidden=false;
    say('Opening PDF…');
    try {
      const lib=await import('/static/assets/pdf.js');
      if(id!==generation)return;
      lib.GlobalWorkerOptions.workerSrc='/static/assets/pdf.worker.js';
      loading=lib.getDocument({url,isEvalSupported:false,disableAutoFetch:true,disableStream:true,rangeChunkSize:1048576});
      const doc=await loading.promise;
      if(id!==generation)return;
      pdf=doc;pageNo=1;zoom=1;
      el('pageNumber').max=doc.numPages;
      el('pageTotal').textContent='/ '+doc.numPages;
      el('readerTools').hidden=false;
      await draw();
    }catch(e){
      if(id!==generation)return;
      fail(e.name==='PasswordException'?'Password-protected PDF. Download it to open with your password.':
        e.name==='InvalidPDFException'?'This file is not a readable PDF.':'PDF temporarily unavailable. Check your connection or retry shortly.');
    }
  }
  function go(number){
    if(!pdf)return;
    pageNo=Math.min(pdf.numPages,Math.max(1,parseInt(number,10)||1));draw();
  }
  function scale(step){zoom=step?Math.max(.5,Math.min(3,zoom+step)):1;draw()}
  el('pageBack').onclick=()=>go(pageNo-1);
  el('pageNext').onclick=()=>go(pageNo+1);
  el('pageNumber').onchange=e=>go(e.target.value);
  el('fitPaper').onclick=()=>scale(0);
  el('smaller').onclick=()=>scale(-.25);
  el('bigger').onclick=()=>scale(.25);
  window.addEventListener('resize',()=>{clearTimeout(timer);timer=setTimeout(draw,200)});
  return {open,close};
})();
