import {$,$$,num,round,dialog,download,csv} from './common.js'

export const design=[
 ['轮廓成形',.30,.30,'零件相对于自身基准的单边偏差'],
 ['定位和游隙',.50,.50,'安装孔、轴心与支座定位的合成偏差'],
 ['止挡和桥座',.50,.50,'转角超差 0.5° 时轮缘外移约 0.2 mm，其余分给桥座'],
 ['轮毂与轴端',.30,.50,'含端部紧固件的外伸量'],
 ['轮胎变形',.60,.60,'检查胎径、侧鼓和跳动'],
 ['插接件与护罩',1.20,1.20,'接头与热缩套外伸量'],
 ['线束和软管',2.50,2.50,'扎紧后的摆幅，避让轮组和连杆'],
 ['网格误差',.10,.10,'含圆弧离散误差']
]
export function budget(length,width,items){
 const total=[length,width]
 for(const pair of items){
   if(pair.length!==2||pair.some(x=>!Number.isFinite(x)||x<0||x>150))throw Error('单边预留量应在 0 到 150 mm 之间')
   total[0]+=pair[0]*2;total[1]+=pair[1]*2
 }
 const left=total.map(t=>150-t)
 const status=left.some(t=>t<-.0005)?'超限':left.some(t=>t<.0005)?'临界':'范围内'
 return {total,left,status}
}
export function dimensionReview(app,report){
 const b=app.cfg.car,kind=app.cfg.camera.kind
 const original=app.presets[kind]?.car
 const stock=!!(app.known&&!app.custom&&original&&['source','axle','r','track','limit','toe','k','tread','arm'].every(k=>original[k]===b[k])&&b.limit===32&&b.revision==='C')
 // Stock front tyre is bounded by a cylinder Ø32×12 mm with a 9 mm kingpin offset.
 const L=Math.max(report.length*1000,stock?135.9:0),W=Math.max(report.width*1000,stock?84+2*(15*Math.cos(32*Math.PI/180)+16*Math.sin(32*Math.PI/180)):0)
 const label=stock?'Rev C 连续包络保守上界':'当前模型网格扫掠值'
 const where=dialog('长宽与尺寸余量','<p>'+label+'为 '+num(L,3)+' × '+num(W,3)+' mm。'+(stock?'按直径 32 mm、胎宽 12 mm 的整圆柱计算两端限位，覆盖支架俯仰和吸口升降。':'当前模型按离散位置计算，需另核实连续运动边界。')+
 '每项填单边最大外伸，合计按两侧同时外伸计算。下表为设计分配示例，需替换成实测值。</p>'+
 '<div class="note" id="dim-total" role="status"></div><div class="scrollbox" style="max-height:49vh">'+
 '<table id="allowances"><thead><tr><th>尺寸链</th><th>每端 X · mm</th><th>每侧 Y · mm</th><th>核对位置</th></tr></thead><tbody>'+
 design.map(([k,x,y,t],i)=>'<tr><td>'+k+'</td>'+[x,y].map((v,j)=>'<td><input style="max-width:90px" aria-label="'+k+' '+(j?'Y':'X')+'" type="number" required min="0" max="150" step="any" value="'+v+'"></td>').join('')+'<td style="white-space:normal;text-align:left">'+t+'</td></tr>').join('')+
 '</tbody></table></div><div class="toolbar"><button id="dim-reset">恢复示例</button><button id="dim-save" class="strong">导出尺寸链</button></div><p>只做尺寸预检，不能代替实车检录或内部配合检查。调整内容仅保留到对话框关闭，需保存请先导出。</p>',true)
 const inputs=$$('#allowances input',where),summary=$('#dim-total'),save=$('#dim-save')
 const reset=()=>inputs.forEach(input=>input.value=input.defaultValue)
 const update=()=>{
   const items=design.map((v,i)=>[inputs[2*i].valueAsNumber,inputs[2*i+1].valueAsNumber])
   save.disabled=true;summary.className='note warn'
   try{
     const {total,left,status}=budget(L,W,items)
     summary.textContent=status+'　长 '+num(total[0],3)+' mm，宽 '+num(total[1],3)+' mm　｜　距 150 mm 分别余 '+num(left[0],3)+' 和 '+num(left[1],3)+' mm'
     if(status==='范围内')summary.className='note'
     save.disabled=false
     save.onclick=()=>download('NeedleMini-'+kind+'-allowances.csv',csv([['配置',kind,'仅供设计预检',status],['模型 SHA-256',b.source],['基准','总长 mm','总宽 mm'],[label,round(L,6),round(W,6)],
       ['尺寸链','每端 X mm','每侧 Y mm','核对位置'],...items.map((q,i)=>[design[i][0],...q,design[i][3]]),['计入后 mm',...total.map(v=>round(v,6))],['距 150 mm',...left.map(v=>round(v,6))]]),'text/csv')
   }catch(e){summary.textContent=e.message}
 }
 inputs.forEach(i=>i.oninput=update)
 $('#dim-reset').onclick=()=>{reset();update()}
 update()
}
