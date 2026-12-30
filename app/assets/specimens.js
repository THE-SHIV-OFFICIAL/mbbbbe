// Teaching schematics, not segmented imaging. Each object is a selectable structure.
function teachingSpecimen(key) {
  const root = new THREE.Group();
  const vec = (x,y,z=0)=>new THREE.Vector3(x,y,z);
  const mesh = (group,geom)=>group.add(new THREE.Mesh(geom,new THREE.MeshBasicMaterial()));
  function part(name) {
    const g=new THREE.Group();
    g.name=name;
    root.add(g);
    return g;
  }
  function tube(group,points,radius) {
    mesh(group,new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points),Math.max(24,points.length*2),radius,8,false));
  }
  if (key==='microbe') {
    // Half-open nested shells around the longitudinal axis.
    for (const [i,name] of ['Capsule','Cell wall','Cell membrane','Cytoplasm'].entries()) {
      const r=.65-.055*i;
      const section=[vec(0,-1.45)];
      for(let j=1;j<=12;j++) section.push(vec(r*Math.sin(j*Math.PI/24),-.80-r*Math.cos(j*Math.PI/24)));
      for(let j=0;j<=12;j++) section.push(vec(r*Math.cos(j*Math.PI/24),.8+r*Math.sin(j*Math.PI/24)));
      const shape=new THREE.LatheGeometry(section,64,.85+i*.23,Math.PI*2-1.7+i*.12);
      shape.rotateZ(Math.PI/2);
      mesh(part(name),shape);
    }
    const ribosomes=part('Ribosomes');
    for(let i=0;i<42;i++){
      const g=new THREE.SphereGeometry(.042,10,7);
      g.translate(.96*Math.sin(i*7.16),.38*Math.sin(i*1.41),.2*Math.cos(i*1.41));
      mesh(ribosomes,g);
    }
    tube(part('Nucleoid · DNA'),Array.from({length:220},(_,i)=>{
      const t=i/219*Math.PI*2;
      return vec(.65*Math.cos(t)+.14*Math.sin(9*t),.17*Math.sin(12*t),.18*Math.cos(13*t)+.03);
    }),.028);
    const ring = new THREE.TorusGeometry(.12,.018,8,40);
    ring.translate(-.96,.02,.17);
    mesh(part('Plasmid'),ring);
    const pili=part('Fimbriae');
    for (let i=0;i<36;i++) {
      const a=i*2.4, x=Math.sin(i*4)*.8;
      if(Math.cos(a)>.65) continue;
      tube(pili,[.64,.75,.85].map((r,j)=>vec(x+j*.04,r*Math.sin(a),r*Math.cos(a))),.012);
    }
    tube(part('Flagellum'),Array.from({length:80},(_,i)=>vec(1.38+i/52,.17*Math.sin(i*.2),.17*Math.cos(i*.2))),.032);
    root.rotation.z=.38;
  } else {
    // A curving gastric wall with a small inlet and narrowing distal canal.
    const profile=[
      [-.2,1.7,.135],[-.2,1.05,.135],[-.13,.84,.2],[.15,.79,.41],
      [.57,.7,.65],[.69,.36,.72],[.61,-.09,.74],[.35,-.49,.66],
      [-.09,-.76,.50],[-.5,-.77,.34],[-.86,-.62,.24],[-1.04,-.5,.16],
      [-1.18,-.48,.15],[-1.43,-.53,.16],[-1.61,-.83,.16]];
    const path=new THREE.CatmullRomCurve3(profile.map(([x,y])=>vec(x,y)));
    const radius=new THREE.CatmullRomCurve3(profile.map(([,,r],i)=>vec(i,r)));
    function surface(name,from,to) {
      const vertices=[], indices=[], steps=(to-from)*10;
      for(let i=0;i<=steps;i++) {
        const t=(from+(to-from)*i/steps)/14, p=path.getPoint(t), d=path.getTangent(t);
        const r=radius.getPoint(t).y;
        for(let j=0;j<48;j++) {
          const a=2*Math.PI*j/48;
          vertices.push(p.x-d.y*r*Math.cos(a),p.y+d.x*r*Math.cos(a),r*.80*Math.sin(a));
          if(i) {
            const u=i*48+j,v=i*48+(j+1)%48;
            indices.push(u-48,v-48,u,v-48,v,u);
          }
        }
      }
      const g=new THREE.BufferGeometry();
      g.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
      g.setIndex(indices);g.computeVertexNormals();
      mesh(part(name),g);
    }
    surface('Esophagus',0,2);
    surface('Cardia',2,3);
    surface('Fundus',3,5);
    surface('Body of stomach',5,8);
    surface('Pyloric antrum',8,10);
    surface('Pyloric canal',10,11);
    surface('Pylorus',11,12);
    surface('Duodenum',12,14);
  }
  return root;
}
