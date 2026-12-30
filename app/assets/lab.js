// The picking pass renders exact part IDs, including the current clipping plane.
const lab = (() => {
  const $ = id => document.getElementById(id);
  const keys = ['heart','lungs','brain','kidney','eye','bone','stomach','microbe'];
  const stage = document.querySelector('.lab-stage'), canvas = $('threeCanvas');
  const names = {bone:'Pelvis', microbe:'Bacterial cell'};
  const swatches = ['#F4BC52','#FD917B','#E34D6C','#5FC7ED','#517DE8','#70DBAC',
    '#CE88E7','#FFA052','#79D6CD','#E392BF','#FFDB74','#A7DB58','#BDA6FF','#38BFB4'];
  let renderer, camera, scene, controls, model, pickTarget, current, requestId=0;
  let parts=[], selected=-1, alone=false, cut=false, mode='loading', zoomLevel=1;
  let frameId, pinTimer, startPoint, abort;
  const size=128, pixels=new Uint8Array(size*size*4);
  const idOf=(x,y)=>{const p=(x+y*size)*4;return pixels[p+2]+256*pixels[p+1]-1};
  function color(index) {
    if (index<swatches.length) return swatches[index];
    const c=new THREE.Color().setHSL((index*.618034)%1,.58+(index%4)*.085,.53+(index%5)*.045);
    return '#'+c.getHexString().toUpperCase();
  }
  function render() {
    if (!model || !stage.clientWidth) return;
    renderer.render(scene,camera);
    $('pins').hidden=true;
    $('visibleParts').style.visibility='hidden';
    clearTimeout(pinTimer);
    if (!controls.autoRotate) pinTimer=setTimeout(pick,110);
  }
  function rotate(on) {
    if (!controls) return;
    cancelAnimationFrame(frameId);
    controls.autoRotate=on;
    $('btnAutoRot').classList.toggle('active',on);
    $('visibleParts').hidden=on;
    function tick(){
      if (!model || !stage.clientWidth || document.hidden || !controls.autoRotate) return;
      controls.update();
      frameId=requestAnimationFrame(tick);
    }
    if (on) tick(); else render();
  }
  function resize(){
    if (!renderer || !stage.clientWidth) return;
    camera.aspect=stage.clientWidth/stage.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(stage.clientWidth,stage.clientHeight,false);
    render();
  }
  function init(){
    if (renderer) return;
    renderer=new THREE.WebGLRenderer({canvas,alpha:true,antialias:true});
    renderer.outputEncoding=THREE.sRGBEncoding;
    renderer.localClippingEnabled=true;
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));
    pickTarget=new THREE.WebGLRenderTarget(size,size);
    scene=new THREE.Scene();
    camera=new THREE.PerspectiveCamera(36,1,.001,50);
    controls=new THREE.OrbitControls(camera,canvas);
    controls.enablePan=false;
    controls.autoRotateSpeed=1.3;
    controls.addEventListener('change',render);
    controls.addEventListener('start',()=>rotate(false));
    scene.add(new THREE.HemisphereLight(0xffffff,0xaeb9d2,.82));
    for (const [x,y,z,power] of [[3,5,6,.87],[-4,1,-4,.6]]) {
      const lamp=new THREE.DirectionalLight(0xffffff,power);
      lamp.position.set(x,y,z);
      scene.add(lamp);
    }
    new ResizeObserver(resize).observe(stage);
    document.addEventListener('visibilitychange',()=>rotate(controls.autoRotate));
    canvas.addEventListener('pointerdown',e=>{startPoint=e.isPrimary?[e.clientX,e.clientY]:null});
    canvas.addEventListener('pointerup',e=>{
      if (!startPoint || !model || Math.hypot(e.clientX-startPoint[0],e.clientY-startPoint[1])>5) return;
      startPoint=null;
      const box=canvas.getBoundingClientRect();
      pick();
      const x=Math.floor((e.clientX-box.left)*size/box.width);
      const y=size-1-Math.floor((e.clientY-box.top)*size/box.height);
      const id=idOf(x,y);
      if (parts[id]) select(id);
    });
  }
  function row(part,number){
    const el=document.createElement('button');
    el.type='button';el.className='partRow';
    el.style.setProperty('--sw',part.hex);
    el.dataset.index=part.id;
    const sw=document.createElement(number?'b':'i');
    if (number) sw.textContent=number;
    const name=document.createElement('span');
    name.textContent=part.name;
    el.append(sw,name);
    if (!number) {
      const hex=document.createElement('code');
      hex.textContent=part.hex;
      el.append(hex);
    }
    el.onclick=()=>select(part.id);
    return el;
  }
  function catalog(){
    const query=$('findPart').value.toLowerCase().trim().split(/\s+/);
    const matches=parts.filter(p=>query.every(q=>(p.name+' '+p.hex).toLowerCase().includes(q)));
    $('partCount').textContent=(matches.length===parts.length?'':matches.length+' / ')+parts.length+' parts';
    $('parts').replaceChildren(...matches.map(p=>p.row));
    if (!matches.length) $('parts').textContent='No matching part. Try a shorter name.';
  }
  $('findPart').oninput=catalog;
  function pick(){
    if (!model || !stage.clientWidth || controls.autoRotate) return;
    for (const p of parts) for (const node of p.nodes) node.material=p.idMaterial;
    try {
      renderer.setRenderTarget(pickTarget);
      renderer.render(scene,camera);
      renderer.readRenderTargetPixels(pickTarget,0,0,size,size,pixels);
    } finally {
      renderer.setRenderTarget(null);
      for (const p of parts) for (const node of p.nodes) node.material=p.material;
    }
    // Pick interior pixels of the largest visible structures. Never label an occluded mesh.
    const areas=new Map();
    for(let y=2;y<size-2;y++) for(let x=2;x<size-2;x++){
      const id=idOf(x,y);
      if (!parts[id] || (selected!==-1 && id!==selected)) continue;
      if (!areas.has(id)) areas.set(id,{id,points:[],x:0,y:0});
      const a=areas.get(id);
      a.x+=x;a.y+=y;a.points.push([x,y]);
    }
    const used=[];
    $('pins').replaceChildren();$('visibleParts').replaceChildren();
    const sorted=[...areas.values()].sort((a,b)=>b.points.length-a.points.length);
    for(const a of sorted){
      if (used.length===4 || (a.points.length<28 && selected===-1)) break;
      let best, min=Infinity;
      for(const [x,y] of a.points){
        if (used.some(([u,v])=>Math.hypot(x-u,y-v)<17)) continue;
        let score=Math.hypot(x-a.x/a.points.length,y-a.y/a.points.length);
        for(const [u,v] of [[-2,0],[2,0],[0,-2],[0,2]]) if(idOf(x+u,y+v)!==a.id) score+=20;
        if(score<min){best=[x,y];min=score}
      }
      if (!best) continue;
      used.push(best);
      const p=parts[a.id], pin=document.createElement('button');
      pin.className='partPin';
      pin.textContent=used.length;
      pin.title=p.name;
      pin.setAttribute('aria-label',p.name);
      pin.style.setProperty('--sw',p.hex);
      pin.style.left=(best[0]+.5)/size*100+'%';
      pin.style.top=(1-(best[1]+.5)/size)*100+'%';
      pin.onclick=()=>select(a.id);
      $('pins').append(pin);
      if (selected===-1) $('visibleParts').append(row(p,used.length));
    }
    $('pins').hidden=false;
    $('visibleParts').style.visibility='visible';
  }
  function fit(){
    const bounds=new THREE.Box3();
    if(alone) parts[selected].nodes.forEach(node=>bounds.expandByObject(node));
    else bounds.setFromObject(model);
    const center=bounds.getCenter(new THREE.Vector3()), ext=bounds.getSize(new THREE.Vector3());
    const r=Math.max(.005, Math.max(ext.x/camera.aspect,ext.y,ext.z)*.5);
    controls.target.copy(center);
    controls.minDistance=r*.65;
    controls.maxDistance=r*12;
    camera.position.copy(center).add(new THREE.Vector3(0,0,3.95*r));
    camera.near=r*.005; camera.far=Math.max(20,20*r);
    camera.updateProjectionMatrix();
    controls.update();
  }
  function layers(){
    const plane=new THREE.Plane(new THREE.Vector3(0,0,-1),controls.target.z);
    for(const p of parts){
      const dim=selected!==-1 && p.id!==selected;
      for(const node of p.nodes) node.visible=!(alone&&dim);
      p.material.transparent=dim;
      p.material.opacity=dim ? .06 : 1;
      p.material.depthWrite=!dim;
      p.material.side=dim?THREE.FrontSide:THREE.DoubleSide;
      p.idMaterial.visible=!dim;
      p.idMaterial.clippingPlanes=p.material.clippingPlanes=cut?[plane]:[];
      p.row.setAttribute('aria-pressed',String(p.id===selected));
    }
    $('xrayBadge').textContent=cut?'Section':alone?'Isolated':selected!==-1?'Highlighted':'All parts';
    $('btnXray').classList.toggle('active',cut);
    $('selectedPart').hidden=selected===-1;
    $('isolate').textContent=alone?'Show in context':'Isolate & zoom';
    if(selected!==-1) {
      const p=parts[selected];
      $('partTitle').style.setProperty('--sw',p.hex);
      $('partTitle').replaceChildren(...[...p.row.children].map(n=>n.cloneNode(true)));
    }
    render();
  }
  function select(i){
    if(!parts[i]) return;
    if (mode==='preview') {
      $('labStatus').textContent=parts[i].name+' · '+parts[i].hex+' · Preview only. Retry 3D to isolate a structure.';
      parts.forEach(p=>p.row.setAttribute('aria-pressed',String(p.id===i)));
      return;
    }
    rotate(false);
    selected=i;
    cut=false;
    if (alone) fit();
    $('visibleParts').replaceChildren();
    layers();
    if(stage.getBoundingClientRect().top<0) stage.scrollIntoView({block:'center'});
  }
  function reset(){
    zoomLevel=1;
    $('plate').style.transform=$('preview3d').style.transform='';
    if (!model) return;
    rotate(false);
    selected=-1;alone=cut=false;
    $('findPart').value='';
    catalog();
    $('parts').scrollTop=0;
    fit();layers();
  }
  function dispose(){
    clearTimeout(pinTimer);
    cancelAnimationFrame(frameId);
    if(model){
      scene.remove(model);
      model.traverse(n=>{if(n.isMesh)n.geometry.dispose()});
    }
    parts.forEach(p=>{p.material?.dispose();p.idMaterial?.dispose()});
    model=null;parts=[];
    $('parts').replaceChildren();$('pins').replaceChildren();$('visibleParts').replaceChildren();
  }
  function view(next) {
    mode=next;
    if(mode!=='3d') $('pins').hidden=true;
    const active=mode==='3d';
    $('preview3d').hidden=true;
    document.querySelector('.lab-hud-top').hidden=false;
    canvas.style.display=active?'block':'none';
    $('plateFrame').hidden=active;
    $('anatomyPanel').hidden=$('btnAutoRot').hidden=$('btnXray').hidden=!active;
    $('viewMode').textContent=active?'Illustration':mode==='loading'?'Cancel':'Explore 3D';
    const title=(current==='bone'&&!active)?'Femur':names[current]||current;
    $('modelBadge').textContent=title.toUpperCase()+(active?' · 3D':'');
    $('xrayBadge').textContent=active?'All parts':mode==='loading'?'Loading 3D…':'Illustration';
    $('labStatus').textContent=active?'Study colors · Select a part to isolate it.':mode==='loading'?'Opening 3D model…':'AI illustration · For orientation only';
  }
  function addPart(name,nodes){
    const id=parts.length;
    const cardiac={'Left atrium':'#FD917B','Left ventricle':'#E34D6C','Right atrium':'#5FC7ED','Right ventricle':'#517DE8'};
    const hex=cardiac[name] || color(id);
    const material=new THREE.MeshStandardMaterial({color:new THREE.Color(hex).convertSRGBToLinear(),roughness:.72,side:THREE.DoubleSide});
    const idMaterial=new THREE.MeshBasicMaterial({color:id+1,side:THREE.DoubleSide,toneMapped:false});
    for(const node of nodes){
      node.material.dispose();
      node.material=material;
    }
    const part={name,nodes,id,hex,material,idMaterial};
    part.row=row(part);
    parts.push(part);
  }
  // The offline fallback is a rendered view of the same model, with the same IDs.
  function preview(key) {
    if (typeof atlasViews==='undefined' || !atlasViews[key]) return;
    const data=atlasViews[key];
    mode='preview';
    $('visibleParts').style.visibility='visible';
    $('anatomyPanel').hidden=$('visibleParts').hidden=false;
    $('plateFrame').hidden=$('selectedPart').hidden=true;
    document.querySelector('.lab-hud-top').hidden=true;
    $('preview3d').src=data.image;
    $('preview3d').hidden=false;
    $('viewMode').textContent='Retry 3D';
    $('findPart').value='';
    parts=data.rows.map(([name,hex],id)=>{
      const p={name,hex,id};
      p.row=row(p);
      return p;
    });
    $('visibleParts').replaceChildren(...data.shown.map((id,i)=>row(parts[id],i+1)));
    catalog();
  }
  async function load(key,plateOnly=false){
    if(!keys.includes(key)) return;
    const version=++requestId;
    abort?.abort();
    abort=new AbortController();
    dispose();
    current=key;
    const idx=keys.indexOf(key);
    const pills=$('modelPills');
    [...pills.children].forEach((el,i)=>el.classList.toggle('active',i===idx));
    const btn=pills.children[idx];
    pills.scrollLeft=btn.offsetLeft-pills.children[0].offsetLeft-(pills.clientWidth-btn.offsetWidth)/2;
    $('plate').style.backgroundPosition=(idx%3*50)+'% '+(Math.floor(idx/3)*50)+'%';
    $('modelInfoBox').hidden=true;
    $('btnAutoRot').classList.remove('active');
    reset();
    if(plateOnly===true){view('plate');return}
    view('loading');
    const timer=setTimeout(()=>{if (version===requestId) abort.abort()},45000);
    try {
      init();
      let root, metadata;
      if (atlasNames[key]){
        const options={signal:abort.signal};
        const [manifest,res]=await Promise.all([fetch('/static/assets/models.json',options),fetch('/static/assets/'+key+'.glb',options)]);
        if (!res.ok) throw Error('Model HTTP '+res.status);
        if(manifest.ok) metadata=(await manifest.json())[key];
        const buffer=await res.arrayBuffer();
        if(version!==requestId) return;
        const data=await new Promise((ok,fail)=>new THREE.GLTFLoader().parse(buffer,'',ok,fail));
        root=data.scene;
      } else root=teachingSpecimen(key);
      if(version!==requestId){root.traverse(n=>{if(n.isMesh){n.geometry.dispose();n.material.dispose()}});return}
      model=new THREE.Group();
      model.add(root);
      if (atlasNames[key]){
        root.traverse(n=>{if(n.isMesh) addPart(atlasNames[key][n.name]||n.name.replaceAll('_',' '),[n])});
      } else root.children.forEach(group=>addPart(group.name,group.children));
      if (!parts.length) throw Error('No parts in model');
      const bbox=new THREE.Box3().setFromObject(root);
      root.position.sub(bbox.getCenter(new THREE.Vector3()));
      model.scale.setScalar(1/bbox.getBoundingSphere(new THREE.Sphere()).radius);
      scene.add(model);
      view('3d');
      resize();reset();
      if (key==='kidney'||key==='eye') {cut=true;layers();}
      const status=$('labStatus');
      status.textContent='Study colors for identification · ';
      if(metadata){
        const link=document.createElement('a');
        link.href=metadata.doi;link.textContent='Human Reference Atlas · Browne & Schlehlein';
        link.target='_blank';link.rel='noopener';
        status.append(link);
        status.insertAdjacentHTML('beforeend',' · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>');
      } else status.append('Teaching schematic · Not to scale');
    } catch(error){
      if(version!==requestId) return;
      dispose();view('plate');
      $('labStatus').textContent='Showing illustration. '+(error.message.startsWith('Model HTTP')?error.message:'3D could not load')+'. Tap Explore 3D to retry.';
      preview(key);
      if(mode==='preview') $('labStatus').textContent='Static preview · '+(error.message.startsWith('Model HTTP')?error.message:'3D unavailable')+'. The full color key is below.';
      console.warn(error);
    } finally {clearTimeout(timer)}
  }
  return {
    load, reset, open(){if(!current)load('heart');else{resize();if(model)rotate(controls.autoRotate)}},
    explore(){load(current,mode==='3d'||mode==='loading')},
    rotate(){rotate(!controls.autoRotate)},
    slice(){cut=!cut;layers()},
    isolate(){alone=!alone;cut=false;fit();layers()},
    zoom(delta){
      if(!model){
        zoomLevel=Math.max(.75,Math.min(2.25,zoomLevel-delta*.25));
        $(mode==='preview'?'preview3d':'plate').style.transform='scale('+zoomLevel+')';
      }else{
        camera.position.sub(controls.target).multiplyScalar(delta>0?1.22:1/1.22).add(controls.target);
        controls.update();
      }
    }
  };
})();
