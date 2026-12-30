// Two independent views: illustration and Human Reference Atlas segmentation.
const lab = (() => {
  const $ = id => document.getElementById(id);
  const keys = ['heart','lungs','brain','kidney','eye','bone','stomach','microbe'];
  const stage = document.querySelector('.lab-stage');
  const plate = $('plate'), canvas = $('threeCanvas'), parts = $('parts');
  let renderer, camera, scene, orbit, model, meshes = [], current, generation = 0;
  let cut = false, scale = 1, moving = false;
  const styles = {heart:0xbd4941, lungs:0xde9489, brain:0xe6af99, kidney:0xa33f39, bone:0xe9d5ae};
  function draw() {
    if (!model || !stage.clientWidth) return;
    renderer.render(scene,camera);
  }
  function resize() {
    if (!renderer || !stage.clientWidth) return;
    camera.aspect = stage.clientWidth / stage.clientHeight;
    renderer.setSize(stage.clientWidth,stage.clientHeight,false);
    camera.updateProjectionMatrix();
    draw();
  }
  function frame() {
    if (!model || !orbit.autoRotate || !stage.clientWidth || document.hidden) {
      moving = false;
      return;
    }
    orbit.update();
    requestAnimationFrame(frame);
  }
  function animate() {
    if (!moving && model && orbit.autoRotate) { moving = true; frame(); }
  }
  function init() {
    if (renderer) return;
    renderer = new THREE.WebGLRenderer({canvas,alpha:true,antialias:true});
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.localClippingEnabled = true;
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(36,1,0.01,100);
    orbit = new THREE.OrbitControls(camera,canvas);
    orbit.enablePan = false;
    orbit.minDistance = 1.3;
    orbit.maxDistance = 10;
    orbit.autoRotateSpeed = 1.2;
    orbit.addEventListener('change',draw);
    orbit.addEventListener('start',()=>rotate(false));
    scene.add(new THREE.HemisphereLight(0xfff6ef,0x9494b0,.82));
    for (const [x,y,z,intensity] of [[4,5,5,.86],[-3,1,-3,.65]]) {
      const lamp = new THREE.DirectionalLight(0xffffff,intensity);
      lamp.position.set(x,y,z);
      scene.add(lamp);
    }
    new ResizeObserver(()=>{resize();animate()}).observe(stage);
    document.addEventListener('visibilitychange',animate);
  }
  function rotate(on) {
    if (orbit) orbit.autoRotate = on;
    $('btnAutoRot').classList.toggle('active',on);
    animate();
  }
  function layers() {
    const selected = Number(parts.value);
    const plane = new THREE.Plane(new THREE.Vector3(0,0,-1),0);
    meshes.forEach((mesh,i)=>{
      mesh.visible = selected === -1 || i === selected;
      mesh.material.clippingPlanes = cut ? [plane] : [];
    });
    $('xrayBadge').textContent = cut ? 'Cross section' : 'Surface';
    $('btnXray').classList.toggle('active',cut);
    draw();
  }
  parts.onchange = ()=>{cut=false;layers()};
  function reset() {
    plate.style.transform = 'none';
    scale = 1;
    if (!model) return;
    rotate(false);
    camera.position.set(0,0,3.9 / Math.min(1,camera.aspect));
    orbit.target.set(0,0,0);
    orbit.update();
    parts.value = '-1';
    cut = false;
    layers();
  }
  function release(root) {
    root?.traverse(node=>{
      if (!node.isMesh) return;
      node.geometry.dispose();
      node.material.dispose();
    });
  }
  function showPlate(key) {
    generation++;
    if (model) { scene.remove(model); release(model); }
    meshes = [];
    model = null;
    current = key;
    const idx = keys.indexOf(key);
    [...$('modelPills').children].forEach((el,i)=>el.classList.toggle('active',i===idx));
    $('modelPills').children[idx].scrollIntoView({block:'nearest',inline:'nearest'});
    plate.style.backgroundPosition = (idx%3*50)+'% '+(Math.floor(idx/3)*50)+'%';
    plate.hidden = false;
    canvas.style.display = 'none';
    parts.hidden = true;
    $('btnAutoRot').hidden = $('btnXray').hidden = true;
    $('viewMode').hidden = idx >= 6;
    $('viewMode').textContent = key === 'bone' ? 'Pelvis 3D' : 'Explore 3D';
    $('modelBadge').textContent = (key==='bone'?'Femur':key).toUpperCase();
    $('xrayBadge').textContent = 'Illustration';
    $('labStatus').textContent = 'AI illustration · For visual orientation only';
    $('modelInfoBox').textContent = 'Zoom to inspect the plate. Open a 3D model to rotate it, cut a section or isolate a structure.';
    if(idx>=6) $('modelInfoBox').textContent = 'Illustration only · Use + and − to zoom.';
    reset();
  }
  async function explore() {
    if (model || $('viewMode').textContent==='Cancel') return showPlate(current);
    const key = current, id = ++generation;
    $('viewMode').textContent = 'Cancel';
    $('xrayBadge').textContent = 'Loading 3D…';
    try {
      init();
      const data = (await (await fetch('/static/assets/models.json')).json())[key];
      const object = await new THREE.GLTFLoader().loadAsync('/static/assets/'+key+'.glb');
      if (id !== generation) return release(object.scene);
      model = new THREE.Group();
      model.add(object.scene);
      const box = new THREE.Box3().setFromObject(model);
      const sphere = box.getBoundingSphere(new THREE.Sphere());
      object.scene.position.sub(sphere.center);
      model.scale.setScalar(1/sphere.radius);
      parts.replaceChildren(new Option('All structures','-1'));
      model.traverse(node=>{
        if (!node.isMesh) return;
        const name = node.name.replace(/^(VH_F_|Allen_)/,'').replace(/_/g,' ');
        parts.add(new Option(name, String(meshes.length)));
        meshes.push(node);
        const material = node.material.clone();
        if (styles[key]) material.color.setHex(styles[key]).convertSRGBToLinear().offsetHSL(0,0,(meshes.length%5-2)*.017);
        material.metalness = 0;
        material.roughness = .72;
        material.side = THREE.DoubleSide;
        node.material = material;
      });
      scene.add(model);
      plate.hidden = true;
      canvas.style.display = 'block';
      $('viewMode').textContent = 'Illustration';
      $('modelBadge').textContent = (key==='bone'?'Pelvis':key).toUpperCase()+' · 3D';
      $('btnAutoRot').hidden = $('btnXray').hidden = parts.hidden = false;
      $('labStatus').innerHTML = '<a href="'+data.doi+'" target="_blank" rel="noopener">Human Reference Atlas · Browne & Schlehlein</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · Study colors';
      resize();reset();
    } catch(error) {
      if (id !== generation) return;
      showPlate(key);
      $('labStatus').textContent = '3D unavailable. Check WebGL or your connection and retry. Showing AI illustration.';
      console.warn(error);
    }
  }
  function zoom(delta) {
    if (!model) {
      scale = Math.min(2.2,Math.max(.75,scale-delta/3));
      plate.style.transform='scale('+scale+')';
    } else {
      camera.position.multiplyScalar(delta>0?1.2:1/1.2);
      orbit.update();
    }
  }
  return {showPlate, explore, zoom, reset, rotate:()=>rotate(!orbit.autoRotate),
    slice:()=>{cut=!cut;layers()}, open:()=>current ? (resize(),animate()) : showPlate('heart')};
})();
