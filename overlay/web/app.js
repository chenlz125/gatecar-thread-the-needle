import * as THREE from 'three';
import {GLTFLoader} from './vendor/GLTFLoader.js';
import {OrbitControls} from './vendor/OrbitControls.js';

const $=id=>document.getElementById(id);
const sessionId=crypto.randomUUID();document.querySelector('.download').href='/api/log.csv?session='+sessionId;
let info,state,config,courseData,running=false,inflight=false,viewMode='orbit',samples=[],lastWall=performance.now(),accum=0,refreshingRoute=false,lastFieldKey=null,fieldRequest=0;
const fields=['gate_mode','field_mode','start_mode','course','controller','speed_scale','start_y','start_yaw_deg','gate_ampere_turns','receiver_gain','mag_min_sum','noise_adc','sensor_delay_ms','gap_length','gate_width','coil_forward','coil_height','servo_units_per_degree','gate_timeout_ms','mag_sign','gain_mismatch','manual_speed','manual_steer_deg','frequency_khz','coil_yaw_deg','coil_turns','coil_area_mm2','counts_per_m','camera_delay_ms','custom_order','custom_signal'];
const terminal=new Set(['passed','collision','off_track','stopped','timeout']);
const names={ready:'准备测试',running:'仿真运行',passed:'通过当前测试段',collision:'碰撞停止',off_track:'驶离测试区',stopped:'故障停车',timeout:'仿真超时'};
let toastTimer;
function toast(text){$('toast').textContent=text;$('toast').classList.add('visible');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('visible'),5000);}
async function api(path,data){const headers={'X-Sim-Session':sessionId};const r=await fetch(path,data===undefined?{headers}:{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(data)});const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j;}
function showFields(){
 const custom=config.course==='custom';
 $('customSettings').hidden=!custom;
 $('demo').textContent=custom?'演示规划路线':'快速整圈演示';
 for(const id of ['gate_mode','start_mode','field_mode','gate_width','gap_length','frequency_khz'])$(id).disabled=custom;
 for(const id of fields){$(id).value=config[id];const o=document.querySelector(`[data-for="${id}"]`);if(o)o.value=String(config[id]);}}
function collect(){const c={...config};for(const id of fields)c[id]=['controller','course','gate_mode','field_mode','start_mode','custom_order','custom_signal'].includes(id)?$(id).value:Number($(id).value);return c;}
function scenario(name){config={...info.defaults,custom_map:config.custom_map,custom_order:config.custom_order,custom_signal:config.custom_signal,controller:$('controller').value,course:$('course').value};const cases={nominal:{},offset:{start_y:.08,start_yaw_deg:7},weak:{field_off_s:3.0},saturation:{receiver_gain:80,mag_min_sum:160},delay:{sensor_delay_ms:200,speed_scale:1.7},camera:{camera_dropout_s:2},kill:{kill_s:2},defaults:{receiver_gain:55,mag_min_sum:160}};Object.assign(config,cases[name]||{});showFields();}
for(const id of fields)$(id).addEventListener('input',()=>{const o=document.querySelector(`[data-for="${id}"]`);if(o)o.value=$(id).value;});
$('scenario').addEventListener('change',()=>{scenario($('scenario').value);reset();});
$('controller').addEventListener('change',()=>{config.controller=$('controller').value;reset();});
$('course').addEventListener('change',()=>reset({...collect(),seed:$('course').value==='custom'&&$('custom_order').value==='random'?randomSeed():config.seed}));
$('custom_order').addEventListener('change',()=>reset({...collect(),seed:$('custom_order').value==='random'?randomSeed():config.seed}));
$('custom_signal').addEventListener('change',()=>reset());
function randomSeed(){return crypto.getRandomValues(new Uint32Array(1))[0]%1000000;}
function importMap(layout){return reset({...collect(),course:'custom',custom_order:'fixed',controller:'route_demo',start_y:0,start_yaw_deg:0,custom_map:layout});}
$('mapFile').addEventListener('change',async event=>{
 const input=event.target,file=input.files[0];
 if(!file)return;
 input.disabled=true;
 try{
  if(file.size>64000)throw Error('地图文件不能超过 64 KB');
  const layout=JSON.parse((await file.text()).replace(/^\uFEFF/,''));
  if(!layout || typeof layout!=='object' || layout.version!==1)throw Error('请选择版本 1 的地图文件');
  if(await importMap(layout))toast('场地已导入，可开始仿真');
 }catch(error){toast(error.message);}
 finally{input.disabled=false;input.value='';}
});
for(const id of ['gate_mode','field_mode','start_mode'])$(id).addEventListener('change',()=>reset());
for(const [id,value] of [['speedNormal',1],['speedFast',1.6]])$(id).addEventListener('click',()=>{config=collect();config.speed_scale=value;showFields();reset(config);});
$('demo').addEventListener('click',async()=>{config={...collect(),course:$('course').value==='gate_only'?'room':$('course').value,controller:'route_demo'};showFields();if(!await reset(config))return;running=true;lastWall=performance.now();$('start').textContent='暂停仿真';$('timeScale').value='1';});
$('showField').addEventListener('change',()=>field());$('mapStyle').addEventListener('change',()=>{buildTrack();$('mapLegend').textContent=$('mapStyle').value==='bluewhite'?'蓝底白道':'黑白线图';});
$('apply').addEventListener('click',()=>reset());$('reset').addEventListener('click',()=>reset());
$('start').addEventListener('click',async()=>{try{if(terminal.has(state.status))await reset();running=!running;lastWall=performance.now();accum=0;$('start').textContent=running?'暂停仿真':'继续仿真';}catch(e){toast(e.message);}});
$('step').addEventListener('click',async()=>{running=false;$('start').textContent='继续仿真';if(!inflight)await advance(1);});
$('kill').addEventListener('click',async()=>{running=false;try{while(inflight)await new Promise(r=>setTimeout(r,15));const r=await api('/api/kill',{});state=r.state;samples.push(...r.samples);update(state);$('start').textContent='重新测试';}catch(e){toast(e.message);}});
$('rebuild').addEventListener('click',async()=>{running=false;$('rebuild').disabled=true;try{const r=await api('/api/rebuild',{});info.core=r.core;state=r.state;samples=[];config=state.config;showFields();update(state);toast('C核心已重新编译并加载，仿真已复位');}catch(e){toast(e.message);}finally{$('rebuild').disabled=false;}});
$('controllerFile').addEventListener('change',async e=>{const file=e.target.files?.[0];if(!file)return;running=false;const button=$('controllerFile');button.disabled=true;try{while(inflight)await new Promise(r=>setTimeout(r,15));if(file.size>2000000)throw Error('代码包不能超过2 MB');const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});const result=await api('/api/controller/import',{filename:file.name,content_base64:encoded});state=result;config=state.config;showFields();samples=[];update(state);$('start').textContent='开始代码测试';toast('代码已导入，点击开始代码测试');}catch(error){toast(error.message);}finally{button.disabled=false;button.value='';}});
$('removeController').addEventListener('click',async()=>{running=false;try{while(inflight)await new Promise(r=>setTimeout(r,15));state=await api('/api/controller/remove',{});config=state.config;showFields();samples=[];update(state);$('start').textContent='开始仿真';}catch(error){toast(error.message);}});
$('calibrationFile').addEventListener('change',async e=>{try{const text=await e.target.files[0].text();const lines=text.trim().replace(/^\uFEFF/,'').split(/\r?\n/);const header=lines.shift().split(',').map(s=>s.trim());const required=['bx_uT','by_uT','bz_uT','adc_l','adc_r'];if(!required.every(k=>header.includes(k)))throw Error('CSV缺少必需列');const rows=lines.filter(Boolean).map(s=>Object.fromEntries(s.split(',').map((v,i)=>[header[i],Number(v)])));config=collect();config.calibration_data=rows;config.calibration='measured';await reset(config);$('calibrationLabel').textContent=`已加载 ${rows.length} 行标定数据。使用局部线性拟合，仅在测量范围附近有效。`;toast('标定数据已加载');}catch(err){toast(err.message);}});
$('clearCalibration').addEventListener('click',()=>{config.calibration='analytic';config.calibration_data=[];reset(config);$('calibrationLabel').textContent='已恢复解析场与线圈包络模型。';});

let renderer,scene,camera,controls,car,frontLeft,frontRight,roadGroup,fieldGroup,traceLine,gateGroup,platform,legacyModel,miniCar;
let modelLoaded=false,lastTraceLength=-1;
const canvas=$('scene'),qaMode=new URLSearchParams(location.search).has('qa');
try{
 renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:false});renderer.setPixelRatio(qaMode?.8:Math.min(devicePixelRatio,1.7));renderer.setClearColor(0xe8edf2);renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.shadowMap.enabled=!qaMode;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
 scene=new THREE.Scene();scene.fog=new THREE.Fog(0xe8edf2,25,60);camera=new THREE.PerspectiveCamera(43,1,.01,80);controls=new OrbitControls(camera,canvas);controls.enableDamping=true;controls.minDistance=.5;controls.maxDistance=28;controls.maxPolarAngle=Math.PI*.49;
 scene.add(new THREE.HemisphereLight(0xf4faff,0x536878,2.7));const sun=new THREE.DirectionalLight(0xffffff,3.1);sun.position.set(2,7,3);sun.castShadow=true;sun.shadow.mapSize.set(1024,1024);sun.shadow.camera.left=-6;sun.shadow.camera.right=6;sun.shadow.camera.top=6;sun.shadow.camera.bottom=-6;scene.add(sun);scene.add(sun.target);
 const floor=new THREE.Mesh(new THREE.PlaneGeometry(60,60),new THREE.MeshStandardMaterial({color:0xe8edf2,roughness:1}));floor.rotation.x=-Math.PI/2;floor.position.y=-.006;floor.receiveShadow=true;scene.add(floor);
 platform=new THREE.Mesh(new THREE.BoxGeometry(19,.035,13),new THREE.MeshBasicMaterial({color:0x374373}));platform.position.set(8,-.02,-4);scene.add(platform);
 car=new THREE.Group();scene.add(car);miniCar=buildMiniCar();car.add(miniCar);miniCar.visible=false;roadGroup=new THREE.Group();fieldGroup=new THREE.Group();gateGroup=new THREE.Group();scene.add(roadGroup,fieldGroup,gateGroup);
 traceLine=new THREE.Line(new THREE.BufferGeometry(),new THREE.LineBasicMaterial({color:0xffd23f}));scene.add(traceLine);
 new GLTFLoader().load('./assets/vehicle.glb',g=>{legacyModel=g.scene;legacyModel.visible=config?.course!=='custom';car.add(g.scene);g.scene.traverse(o=>{if(o.isMesh){o.castShadow=true;o.receiveShadow=true;}if(o.name==='front_wheel_left')frontLeft=o;if(o.name==='front_wheel_right')frontRight=o;});modelLoaded=true;$('modelState').textContent='最新车模已载入';window.__simTest.modelLoaded=true;},undefined,e=>{toast('车模载入失败，请检查完整模型包');console.error(e);});
 new ResizeObserver(()=>{const r=$('viewport').getBoundingClientRect();renderer.setSize(r.width,r.height,false);camera.aspect=r.width/r.height;camera.updateProjectionMatrix();}).observe($('viewport'));
 renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();running=false;toast('WebGL上下文丢失，请刷新页面');});
}catch(e){$('webglError').hidden=false;$('webglError').textContent='3D显示不可用：'+e.message;console.error(e);}

function buildMiniCar(){
 const model=new THREE.Group();
 const body=new THREE.Mesh(new THREE.BoxGeometry(.135,.035,.078),new THREE.MeshStandardMaterial({color:0x6cc7cb}));
 body.position.set(.044,.029,0);model.add(body);
 const tyreMat=new THREE.MeshStandardMaterial({color:0x132437});
 for(const x of [0,.105])for(const z of [-.045,.045]){
  const wheel=new THREE.Mesh(new THREE.CylinderGeometry(.018,.018,.012,12),tyreMat);
  wheel.rotation.x=Math.PI/2;wheel.position.set(x,.018,z);model.add(wheel);
  if(x===.105)wheel.name='mini_front';
 }
 return model;
}
function disposeGroup(g){for(const c of [...g.children]){g.remove(c);c.traverse(o=>{o.geometry?.dispose();if(o.material){for(const m of Array.isArray(o.material)?o.material:[o.material])m.dispose();}});}}
function resetView(mode){viewMode=mode;document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===mode));if(!camera)return;const x=config?.gate_x||3.8;if(config?.course==='custom'&&courseData?.layout){
 const {width,height}=courseData.layout,x=width/2,z=-height/2,distance=Math.max(width,height)*1.52;
 if(mode==='top'){camera.position.set(x,distance,z+.002);controls.target.set(x,0,z);}
 else{camera.position.set(x+2.3,3.8,z+4.1);controls.target.set(x,0,z);}
 }else if(config?.course==='room'){if(mode==='top'){camera.position.set(4.46,7.6,-2.49);controls.target.set(4.46,0,-2.491);}else{camera.position.set(7,9,6);controls.target.set(4.46,.05,-2.49);}}else if(config?.course==='reference_2026'){if(mode==='top'){camera.position.set(3.2,10,-2.72);controls.target.set(3.2,0,-2.721);}else{camera.position.set(6.8,7.2,5.7);controls.target.set(3.2,.05,-2.7);}}else if(config?.course==='closed'){if(mode==='top'){camera.position.set(8,20,-4.2);controls.target.set(8,0,-4.201);}else{camera.position.set(10,14,10);controls.target.set(8,0,-3.6);}}else if(mode==='top'){camera.position.set(x*.66,6.1,.001);controls.target.set(x*.66,0,0);}else{camera.position.set(x*.6+1.1,3.4,3.5);controls.target.set(x*.63,.05,0);}controls.update();}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>resetView(b.dataset.view)));
function buildTrack(){if(!scene)return;disposeGroup(roadGroup);disposeGroup(gateGroup);const c=config;
 gateGroup.position.set(0,0,0);gateGroup.rotation.set(0,0,0);
 miniCar.visible=c.course==='custom';
 if(legacyModel)legacyModel.visible=!miniCar.visible;
 if(c.course==='custom'){buildCustomTrack();return;}
 if(c.course==='room'){buildRoomTrack();return;}
 platform.rotation.set(0,0,0);platform.material.color.set(0x374373);
 const gate=courseData.gate,gx=gate.centre[0],gy=gate.centre[1],gh=gate.heading,tangent=[Math.cos(gh),Math.sin(gh)],normal=[-Math.sin(gh),Math.cos(gh)];
 const inGap=p=>{const dx=p[0]-gx,dy=p[1]-gy;return Math.abs(dx*tangent[0]+dy*tangent[1])<c.gap_length/2&&Math.abs(dx*normal[0]+dy*normal[1])<.26;};
 const roadHeight=(x,y)=>{let h=0;for(const f of courseData.features||[]){if(f.kind!=='ramp')continue;const dx=x-f.centre[0],dy=y-f.centre[1],u=dx*Math.cos(f.heading)+dy*Math.sin(f.heading),v=-dx*Math.sin(f.heading)+dy*Math.cos(f.heading);if(Math.abs(u)<f.length/2&&Math.abs(v)<f.width/2+.01)h=f.height*(1+Math.cos(Math.PI*u/(f.length/2)))/2;}return h;};
 const white=new THREE.MeshBasicMaterial({color:0xf8faf6,side:THREE.DoubleSide});const ps=courseData.points,vertices=[];
 const normalAt=i=>{const a=ps[Math.max(0,i-1)],b=ps[Math.min(ps.length-1,i+1)],dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy)||1;return [-dy/len*c.road_width/2,dx/len*c.road_width/2];};
 for(let i=0;i<ps.length-1;i++){const a=ps[i],b=ps[i+1],mid=[(a[0]+b[0])/2,(a[1]+b[1])/2];if(inGap(mid))continue;const na=normalAt(i),nb=normalAt(i+1);const v=[[a[0]+na[0],.005+roadHeight(...a),-a[1]-na[1]],[a[0]-na[0],.005+roadHeight(...a),-a[1]+na[1]],[b[0]+nb[0],.005+roadHeight(...b),-b[1]-nb[1]],[b[0]-nb[0],.005+roadHeight(...b),-b[1]+nb[1]]];for(const j of [0,1,2,2,1,3])vertices.push(...v[j]);}
 const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));geometry.computeVertexNormals();const track=new THREE.Mesh(geometry,white);track.receiveShadow=true;roadGroup.add(track);
 platform.geometry.dispose();platform.geometry=new THREE.BoxGeometry(c.course==='reference_2026'?7.2:c.course==='closed'?19:9,.035,c.course==='reference_2026'?6.3:c.course==='closed'?13:2);platform.position.set(c.course==='reference_2026'?3.2:c.course==='closed'?8:3.7,-.02,c.course==='reference_2026'?-2.725:c.course==='closed'?-4:0);
 for(const marker of courseData.markers){const cv=document.createElement('canvas');cv.width=256;cv.height=64;const ctx=cv.getContext('2d');ctx.fillStyle='#d5e2e6';ctx.font='29px Microsoft YaHei';ctx.textAlign='center';ctx.fillText(marker.name,128,43);const texture=new THREE.CanvasTexture(cv);const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false}));sprite.position.set(marker.x,.04,-marker.y-(c.course==='reference_2026'?.18:.45));sprite.scale.set(c.course==='reference_2026'?.65:1.65,c.course==='reference_2026'?.1625:.41,1);roadGroup.add(sprite);}
 if(c.course==='closed'){for(let i=0;i<7;i++){const stripe=new THREE.Mesh(new THREE.PlaneGeometry(.05,c.road_width),new THREE.MeshBasicMaterial({color:i%2?0x1263c6:0xffffff,side:THREE.DoubleSide}));stripe.rotation.x=-Math.PI/2;stripe.position.set(1.2+(i-3)*.05,.009,0);roadGroup.add(stripe);}}
 if(c.course==='reference_2026'){for(let i=0;i<11;i++){const stripe=new THREE.Mesh(new THREE.PlaneGeometry(c.road_width,.018),new THREE.MeshBasicMaterial({color:i%2?0x1263c6:0xffffff,side:THREE.DoubleSide}));stripe.rotation.x=-Math.PI/2;stripe.position.set(courseData.points[0][0],.009,-courseData.points[0][1]+(i-5)*.025);roadGroup.add(stripe);}}
 for(const f of courseData.features||[]){if(f.kind==='obstacle'){const obstacle=new THREE.Mesh(new THREE.BoxGeometry(f.length,f.height,f.width),new THREE.MeshStandardMaterial({color:0xe14e40}));obstacle.position.set(f.centre[0],f.height/2,-f.centre[1]);roadGroup.add(obstacle);}else if(f.kind==='ramp'){const patch=new THREE.Mesh(new THREE.PlaneGeometry(f.length,f.width+.065),new THREE.MeshBasicMaterial({color:0x29c85d,side:THREE.DoubleSide}));patch.rotation.x=-Math.PI/2;patch.rotation.z=f.heading;patch.position.set(f.centre[0],.0038,-f.centre[1]);roadGroup.add(patch);}}
 for(const [x,y] of []){const sign=new THREE.Mesh(new THREE.BoxGeometry(.10,.045,.10),new THREE.MeshStandardMaterial({color:0xe2e5dd}));sign.position.set(x,.0225,-y);roadGroup.add(sign);}
 gateGroup.position.set(gx,0,-gy);gateGroup.rotation.y=gh;
 const material=new THREE.MeshStandardMaterial({color:0x19828c,metalness:.1,roughness:.55});for(const side of [-1,1]){const post=new THREE.Mesh(new THREE.CylinderGeometry(.012,.012,c.gate_height,12),material.clone());post.position.set(0,c.gate_height/2,side*c.gate_width/2);post.castShadow=true;gateGroup.add(post);}const top=new THREE.Mesh(new THREE.CylinderGeometry(.012,.012,c.gate_width,12),material.clone());top.rotation.x=Math.PI/2;top.position.set(0,c.gate_height,0);top.castShadow=true;gateGroup.add(top);
 const coil=new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0,.015,-c.gate_width/2),new THREE.Vector3(0,c.gate_height,-c.gate_width/2),new THREE.Vector3(0,c.gate_height,c.gate_width/2),new THREE.Vector3(0,.015,c.gate_width/2)]),new THREE.LineBasicMaterial({color:0xc6a45c}));gateGroup.add(coil);
 for(const sign of [-1,1]){const geometry=new THREE.RingGeometry(.035,.046,32);const mark=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({color:0xb9cbce,side:THREE.DoubleSide}));mark.rotation.x=-Math.PI/2;mark.position.set(gx+sign*c.gap_length/2*tangent[0]+normal[0]*.36,.008,-gy-sign*c.gap_length/2*tangent[1]-normal[1]*.36);roadGroup.add(mark);}
}
function buildRoomTrack(){
 const c=config,shape=new THREE.Shape();courseData.room.forEach((p,i)=>i?shape.lineTo(p[0],p[1]):shape.moveTo(p[0],p[1]));shape.closePath();
 platform.geometry.dispose();platform.geometry=new THREE.ShapeGeometry(shape);platform.rotation.x=-Math.PI/2;platform.position.set(0,-.001,0);platform.material.color.set($('mapStyle').value==='bluewhite'?0x374373:0xffffff);
 if($('mapStyle').value==='bluewhite')addFilledRoad(courseData.boundary_rings);
 for(const ring of courseData.boundary_rings){const pts=ring.map(([x,y])=>new THREE.Vector3(x,.006,-y));roadGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:$('mapStyle').value==='bluewhite'?0xffffff:0x101820})));}
 const outline=courseData.room.concat([courseData.room[0]]).map(([x,y])=>new THREE.Vector3(x,.005,-y));roadGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(outline),new THREE.LineBasicMaterial({color:0x8c9da5})));
 for(let i=0;i<8;i++){const stripe=new THREE.Mesh(new THREE.PlaneGeometry(.0175,.45),new THREE.MeshBasicMaterial({color:$('mapStyle').value==='bluewhite'?0x374373:0x101820,side:THREE.DoubleSide}));stripe.rotation.x=-Math.PI/2;stripe.position.set(2.4+(i-3.5)*.035,.008,-.4);roadGroup.add(stripe);}
 for(const marker of courseData.markers){addMapLabel(marker.name,marker.x,marker.y,.58);}
 for(const f of courseData.features||[]){if(f.kind==='obstacle'){const mesh=new THREE.Mesh(new THREE.BoxGeometry(f.length,f.height,f.width),new THREE.MeshStandardMaterial({color:0x5e6570}));mesh.position.set(f.centre[0],f.height/2,-f.centre[1]);roadGroup.add(mesh);}else{for(const side of [-1,1]){const pts=[new THREE.Vector3(f.centre[0]-.6,.01,-f.centre[1]+side*.23),new THREE.Vector3(f.centre[0]+.6,.01,-f.centre[1]+side*.23)];roadGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),new THREE.LineBasicMaterial({color:0x737b84})));}}}
 gateGroup.position.set(0,0,0);gateGroup.rotation.set(0,0,0);
 for(const [index,gate] of courseData.gates.entries()){
  gateGroup.add(makeGateModel(gate,c.gate_width,c.gate_height));
  addMapLabel('G'+(index+1),gate.centre[0],gate.centre[1]-.13,.70);
 }
}
function makeGateModel(gate,width,height,clearOpening=false){
 const group=new THREE.Group();
 group.position.set(gate.centre[0],0,-gate.centre[1]);group.rotation.y=gate.heading;
 const model=new THREE.MeshStandardMaterial({color:0x168591,roughness:.5});
 for(const side of [-1,1]){
  const post=new THREE.Mesh(new THREE.CylinderGeometry(.012,.012,height,12),model);
  post.position.set(0,height/2,side*(width/2+(clearOpening?.012:0)));group.add(post);
  const foot=new THREE.Mesh(new THREE.CylinderGeometry(.025,.025,.012,16),model);
  foot.position.set(0,.006,side*(width/2+(clearOpening?.025:0)));group.add(foot);
 }
 const top=new THREE.Mesh(new THREE.CylinderGeometry(.012,.012,width+(clearOpening?.048:0),12),model);
 top.rotation.x=Math.PI/2;top.position.y=height+(clearOpening?.012:0);group.add(top);
 if(clearOpening){
  const span=width/2+.012;
  const points=[[0,.015,-span],[0,height+.012,-span],[0,height+.012,span],[0,.015,span]];
  const wire=new THREE.BufferGeometry().setFromPoints(points.map(p=>new THREE.Vector3(...p)));
  group.add(new THREE.Line(wire,new THREE.LineBasicMaterial({color:0xc6a45c})));
  model.color.set(state?.active_gate_index===gate.index&&!state.signal_off?0x48c3ae:0x168591);
 }
 return group;
}
function buildCustomTrack(){
 const {width,height,objects}=courseData.layout;
 platform.geometry.dispose();platform.geometry=new THREE.BoxGeometry(width,.035,height);
 platform.rotation.set(0,0,0);platform.position.set(width/2,-.018,-height/2);
 platform.material.color.set(0x132b4a);
 const outline=[[0,0],[width,0],[width,height],[0,height],[0,0]];
 const drawLine=(points,color,y=.007)=>{
  const geometry=new THREE.BufferGeometry().setFromPoints(points.map(([x,z])=>new THREE.Vector3(x,y,-z)));
  roadGroup.add(new THREE.Line(geometry,new THREE.LineBasicMaterial({color})));
 };
 drawLine(outline,0x86a7c9);
 drawLine(courseData.points,0x71f6c7,.013);
 for(const object of objects){
  const {type,x,y,radius,length,width,height,angle}=object;
  if(type==='cylinder'){
   const mesh=new THREE.Mesh(new THREE.CylinderGeometry(radius,radius,height,24),new THREE.MeshStandardMaterial({color:0xf6f8fc}));
   mesh.position.set(x,height/2,-y);mesh.name=object.id;roadGroup.add(mesh);
  }else if(type==='bump'){
   const profile=Array.from({length:21},(_,i)=>{
    const t=i/20;return new THREE.Vector2(t*radius,height*(1+Math.cos(t*Math.PI))/2);
   });
   const mesh=new THREE.Mesh(new THREE.LatheGeometry(profile,32),new THREE.MeshStandardMaterial({color:0x294969,side:THREE.DoubleSide}));
   mesh.position.set(x,0,-y);roadGroup.add(mesh);
  }else if(type==='grid'){
   const group=new THREE.Group();
   group.position.set(x,.004,-y);group.rotation.y=angle*Math.PI/180;
   const ground=new THREE.Mesh(new THREE.BoxGeometry(length,.006,width),new THREE.MeshBasicMaterial({color:0x576e86}));
   group.add(ground);
   const lines=[],pitch=object.pitch+.002;
   for(let dx=-length/2;dx<=length/2;dx+=pitch)lines.push(dx,.005,-width/2,dx,.005,width/2);
   for(let dz=-width/2;dz<=width/2;dz+=pitch)lines.push(-length/2,.005,dz,length/2,.005,dz);
   const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.Float32BufferAttribute(lines,3));
   group.add(new THREE.LineSegments(geo,new THREE.LineBasicMaterial({color:0x91a8bc})));roadGroup.add(group);
  }else if(type==='start'){
   const group=new THREE.Group();group.position.set(x,.009,-y);group.rotation.y=angle*Math.PI/180;
   const edges=new THREE.EdgesGeometry(new THREE.BoxGeometry(.15,.004,.15));
   const box=new THREE.LineSegments(edges,new THREE.LineBasicMaterial({color:0x9ad9f7}));
   box.position.x=.05;group.add(box);roadGroup.add(group);
  }
 }
 for(const [index,gate] of courseData.gates.entries()){
  const [x,y]=gate.centre;
  const group=makeGateModel({...gate,index},gate.width,gate.height,true);
  group.name='gate-'+index;gateGroup.add(group);addMapLabel(gate.name,x,y-.11,.44);
 }
}
function addFilledRoad(rings){
 const signed=ring=>ring.reduce((sum,p,i)=>{const q=ring[(i+1)%ring.length];return sum+p[0]*q[1]-q[0]*p[1];},0)/2;
 const contains=(ring,p)=>{let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const a=ring[i],b=ring[j];if((a[1]>p[1])!==(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])inside=!inside;}return inside;};
 const outside=rings.filter(r=>signed(r)<0),inside=rings.filter(r=>signed(r)>=0);
 for(const ring of outside){const shape=new THREE.Shape(ring.map(([x,y])=>new THREE.Vector2(x,y)));for(const hole of inside){if(contains(ring,hole[0]))shape.holes.push(new THREE.Path(hole.map(([x,y])=>new THREE.Vector2(x,y))));}const mesh=new THREE.Mesh(new THREE.ShapeGeometry(shape),new THREE.MeshBasicMaterial({color:0xffffff,side:THREE.DoubleSide}));mesh.rotation.x=-Math.PI/2;mesh.position.y=.004;roadGroup.add(mesh);}
}
function addMapLabel(name,x,y,width){const cv=document.createElement('canvas');cv.width=256;cv.height=64;const ctx=cv.getContext('2d');ctx.fillStyle=$('mapStyle').value==='bluewhite'?'#dbe4ff':'#304752';ctx.font='28px Microsoft YaHei';ctx.textAlign='center';ctx.fillText(name,128,43);const texture=new THREE.CanvasTexture(cv);const sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,transparent:true,depthTest:false}));sprite.position.set(x,.065,-y);sprite.scale.set(width,width/4,1);roadGroup.add(sprite);}
async function field(){if(!fieldGroup)return;const request=++fieldRequest;disposeGroup(fieldGroup);if(!$('showField').checked)return;const rows=await api('/api/field'),vertices=[];if(request!==fieldRequest)return;for(const [x,y,bx,by,m] of rows){if(m<.015)continue;const d=new THREE.Vector3(bx,0,-by).normalize(),length=Math.max(.015,Math.min(.09,Math.log1p(m)*.035)),a=new THREE.Vector3(x,.02,-y),b=a.clone().addScaledVector(d,length),normal=new THREE.Vector3(-d.z,0,d.x);vertices.push(...a.toArray(),...b.toArray());for(const sign of [-1,1]){const wing=b.clone().addScaledVector(d,-length*.3).addScaledVector(normal,sign*length*.15);vertices.push(...b.toArray(),...wing.toArray());}}const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));fieldGroup.add(new THREE.LineSegments(g,new THREE.LineBasicMaterial({color:0x3da5ae,transparent:true,opacity:.48})));}

async function reset(given){try{running=false;while(inflight)await new Promise(r=>setTimeout(r,15));accum=0;lastTraceLength=-1;$('start').textContent='开始仿真';const candidate=given||collect();state=await api('/api/reset',candidate);config=state.config;courseData=await api('/api/course');samples=[];showFields();buildTrack();await field();update(state);$('courseTitle').textContent=config.course==='custom'?courseData.layout.name:config.course==='room'?'房间蓝白地图 · 多元素门位':config.course==='reference_2026'?'参考赛道复建 + 断路电磁门':config.course==='closed'?'自由闭环完整赛道':'独立电磁门';if(viewMode!=='follow')resetView(viewMode);return true;}catch(e){showFields();toast(e.message);return false;}}
async function advance(ticks){if(inflight)return;inflight=true;try{const r=await api('/api/step',{ticks});state=r.state;samples.push(...r.samples);if(samples.length>1200)samples=samples.slice(-1200);update(state);if(terminal.has(state.status)){running=false;$('start').textContent='重新测试';}}catch(e){running=false;toast(e.message);}finally{inflight=false;}}
function update(s){if(!s)return;window.__simTest.state=s;const imported=s.user_controller;$('controller').querySelector('[value=user_code]').disabled=!imported;$('controllerImportStatus').textContent=s.controller_error?'运行错误：'+s.controller_error:imported?`已导入 ${imported.name} · ${imported.language} · SHA256 ${imported.sha256.slice(0,12)}`:'尚未导入。代码在本机运行，请选择你信任的源文件。';$('runStatus').textContent=s.status==='passed'&&s.config.course==='custom'?'穿完全部电磁门':s.status==='passed'&&!s.local_gate_test&&s.config.course!=='gate_only'?'完成闭环整圈':names[s.status]||s.status;$('gateStatus').textContent=s.gate_label;$('gateCounter').textContent=`${s.passed_gates} / ${s.gate_count}`;$('activeGate').textContent=s.active_gate;$('maxSpeed').textContent=s.max_speed.toFixed(2)+' m/s';
 $('time').innerHTML=`${s.t.toFixed(2)} <small>s</small>`;$('speed').innerHTML=`${s.speed.toFixed(2)} <small>m/s</small>`;$('steer').innerHTML=`${s.steer_deg.toFixed(1)} <small>°</small>`;$('offset').innerHTML=`${s.y.toFixed(3)} <small>m</small>`;$('fault').textContent=s.fault_label;$('fault').style.color=s.fault?'#b06553':'#23495a';
 $('adcValues').textContent=`L ${s.adc_l} / R ${s.adc_r}`;$('lineValid').textContent=s.line_valid?'是':'否';$('gapHint').textContent=s.gap_hint?'是':'否';$('magValid').textContent=s.mag_valid?'有效':'无效';$('magError').textContent=s.mag_error;$('targets').textContent=`${s.target_l} / ${s.target_r}`;$('fanCmd').textContent=s.fan_command;$('fieldStrength').textContent=Math.hypot(s.bx_uT,s.by_uT,s.bz_uT).toFixed(2)+' μT';
 $('courseElement').textContent=s.course_element;$('lapProgress').textContent=(s.lap_progress*100).toFixed(1)+'%';$('controlCoverage').textContent=s.controller==='user_code'?'用户代码运行：仅提供传感器输入':s.controller==='route_demo'?'理想路线演示，未调用 C 控制输出':s.controller==='native_c'?'C核心运行：元素类别由场景提供':s.controller==='manual'?'手动输入测试':'传感器参考控制器';
 const events=s.events;const list=$('events');list.replaceChildren();if(!events.length){const li=document.createElement('li');li.textContent='等待状态切换';list.append(li);}for(const ev of events){const li=document.createElement('li');const t=document.createElement('time');t.textContent=ev.t.toFixed(3)+'s';li.append(t,document.createTextNode(ev.event+(ev.fault&&ev.fault!=='无'?' / '+ev.fault:'')));list.append(li);}
 const custom=s.config.course==='custom';
 $('mapScore').hidden=!custom;
 if(custom){
  if(!refreshingRoute&&courseData?.route_version!==s.route_version){
   refreshingRoute=true;
   api('/api/course').then(next=>{if(state.config.course==='custom'&&next.route_version===state.route_version){courseData=next;buildTrack();}}).catch(e=>toast(e.message)).finally(()=>{refreshingRoute=false;});
  }
  const signalKey=[s.active_gate_index,s.signal_off,s.status==='passed'].join(':');
  if(lastFieldKey!==signalKey){
   lastFieldKey=signalKey;
   if($('showField').checked)field().catch(e=>toast(e.message));
  }
  $('activeGate').textContent=s.signal_off&&s.status!=='passed'?s.active_gate+' · 暂停发射':s.active_gate;
  $('mapScore').textContent=`罚时 ${s.penalty_seconds}s · 总计 ${s.total_seconds.toFixed(2)}s · 抓地 ${Math.round(s.grip*100)}% · 负压保留 ${Math.round(s.suction_factor*100)}%`;
  if(gateGroup)for(const [index,group] of gateGroup.children.entries()){
   for(const mesh of group.children)if(mesh.isMesh)mesh.material.color.set(index===s.active_gate_index&&!s.signal_off?0x48c3ae:0x168591);
  }
  if(roadGroup)for(const object of s.cylinders||[]){const mesh=roadGroup.getObjectByName(object.id);if(mesh){mesh.position.x=object.x;mesh.position.z=-object.y;}}
  if(miniCar)for(const wheel of miniCar.children.filter(mesh=>mesh.name==='mini_front'))wheel.rotation.y=s.steer_deg*Math.PI/180;
 }
 if(car){car.position.set(s.x,(custom?.003:.015077)+(s.terrain_visual_height||0),-s.y);car.rotation.y=s.yaw_deg*Math.PI/180;car.rotation.z=(s.terrain_visual_pitch_deg||0)*Math.PI/180;car.rotation.x=(s.terrain_visual_roll_deg||0)*Math.PI/180;if(frontLeft)frontLeft.rotation.y=s.steer_deg*Math.PI/180;if(frontRight)frontRight.rotation.y=s.steer_deg*Math.PI/180;}
 if(traceLine&&lastTraceLength!==s.trace.length){const pts=s.trace.map(([x,y])=>new THREE.Vector3(x,.011,-y));traceLine.geometry.dispose();traceLine.geometry=new THREE.BufferGeometry().setFromPoints(pts);lastTraceLength=s.trace.length;}
 if(s.camera){const c=$('cameraMask'),ctx=c.getContext('2d'),im=ctx.createImageData(80,60);for(let r=0;r<60;r++)for(let x=0;x<80;x++){const i=(r*80+x)*4;im.data[i]=im.data[i+1]=im.data[i+2]=s.camera[r][x];im.data[i+3]=255;}const off=document.createElement('canvas');off.width=80;off.height=60;off.getContext('2d').putImageData(im,0,0);ctx.imageSmoothingEnabled=false;ctx.drawImage(off,0,0,c.width,c.height);}
 plot($('signals'),samples,[['adc_l','#2b9d9b'],['adc_r','#c29751']],Math.max(300,...samples.map(r=>Math.max(r.adc_l,r.adc_r)))*1.1,0);
 plot($('motion'),samples,[['steer_deg','#6f88a2'],['speed','#b99452']],35,-35);
}
function plot(canvas,rows,series,max,min){const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.font='12px Microsoft YaHei';ctx.fillStyle='#91a3ad';ctx.strokeStyle='#dce5eb';ctx.lineWidth=1;const left=32,top=7,bottom=h-20,span=bottom-top;for(let j=0;j<4;j++){const y=top+span*j/3;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w,y);ctx.stroke();ctx.fillText((max-(max-min)*j/3).toFixed(max>100?0:1),0,y+5);}if(!rows.length)return;const end=rows.at(-1).t,start=Math.max(0,end-12);for(const [key,col] of series){ctx.strokeStyle=col;ctx.lineWidth=2;ctx.beginPath();let first=true;for(const r of rows){if(r.t<start)continue;const x=left+(r.t-start)/Math.max(1,end-start)*(w-left),y=bottom-(r[key]-min)/(max-min)*span;if(first){ctx.moveTo(x,y);first=false;}else ctx.lineTo(x,y);}ctx.stroke();}ctx.fillText(start.toFixed(1)+' s',left,h-2);ctx.fillText(end.toFixed(1)+' s',w-45,h-2);}

window.__simTest={modelLoaded:false,state:null,suspendRender:false,reset:async cfg=>{config={...info.defaults,...cfg};showFields();await reset(config);return state;},advance:async n=>{await advance(n);return state;},fastRun:async ticks=>{running=false;window.__simTest.suspendRender=true;try{const r=await api('/api/run',{ticks});state=r.state;samples=r.samples;update(state);return state;}finally{window.__simTest.suspendRender=false;}},pause:()=>{running=false;},info:()=>info};
async function boot(){try{info=await api('/api/info');config={...info.defaults};showFields();$('coreState').textContent='本地仿真已就绪';$('sourcePath').textContent='源码：'+info.core.source_directory;const query=new URLSearchParams(location.search);
 let loaded=false;
 if(query.get('map')==='import'){
  const saved=sessionStorage.getItem('gatecar-layout');sessionStorage.removeItem('gatecar-layout');
  if(saved)loaded=await importMap(JSON.parse(saved));
 }
 if(!loaded)await reset({...config,course:'custom',custom_order:'fixed'});
 resetView(new URLSearchParams(location.search).get('view')==='top'?'top':'orbit');window.__simTest.ready=true;if(new URLSearchParams(location.search).has('demo'))$('demo').click();}catch(e){toast(e.message);$('coreState').textContent='连接失败';}}
boot();
let lastRender=0;
function frame(now){requestAnimationFrame(frame);if(renderer&&!window.__simTest.suspendRender&&now-lastRender>(qaMode?160:30)){lastRender=now;if(viewMode==='follow'&&state){const target=new THREE.Vector3(state.x,.09,-state.y);controls.target.lerp(target,.18);const desired=new THREE.Vector3(state.x-1.1,.9,-state.y+1.1);camera.position.lerp(desired,.12);}controls.update();renderer.render(scene,camera);}
 const elapsed=Math.min((now-lastWall)/1000,.25);lastWall=now;if(running&&!inflight){accum+=elapsed*Number($('timeScale').value);if(accum>=.025){const ticks=Math.max(1,Math.min(100,Math.floor(accum/.005)));accum-=ticks*.005;advance(ticks);}}}
requestAnimationFrame(frame);
