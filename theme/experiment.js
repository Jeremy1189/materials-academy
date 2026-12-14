const by=id=>document.getElementById(id),ex=by('experiment')
if(ex){
const kind=ex.dataset.kind,s=by('slide'),rs=[...document.querySelectorAll('tbody tr')],vals=rs.map(r=>[...r.cells].map(v=>+v.textContent))
s.min=kind=='rate'?300:0;s.max=kind=='rate'?1500:rs.length-1;s.step=kind=='rate'?10:1;s.value=kind=='rate'?900:kind=='profile'?Math.min(1,rs.length-1):0
by('unit').textContent={rate:'拖动温度，比较本通道的速率和平均等待',clock:'逐步核对时钟（动画独立循环）',scale:'拖动切换卡数，查看搜索与整阶段耗时',profile:'拖动图像序号，橙点标出当前路径图像'}[kind]
function paint(){
 let j=+s.value,n=vals[j],t=''
 rs.forEach((r,i)=>r.classList.toggle('active',i==j))
 if(kind=='rate'){
 let rate=1e13*Math.exp(-0.11602003270240857/(8.617333262145e-5*j))
 t=j+' K　速率 '+rate.toExponential(4)+' s⁻¹　平均等待 '+(1e12/rate).toFixed(4)+' ps'
 }else if(kind=='clock')t='第 '+n[0]+' 步　前次累计 '+(j?vals[j-1][3]:0)+' + 本次 '+n[2]+' ≈ '+n[3]+'　单位见表头'
 else if(kind=='scale')t=n[0]+' 卡　搜索 '+n[3]+' 倍　整阶段 '+(vals[0][2]/n[2]).toFixed(3)+' 倍（相对首行）'
 else{
 t='图像 '+n[0]+'　相对能量 '+n[2]+' eV　最大力 '+n[3]+' eV/Å'
 let ys=vals.map(v=>v[2]),a=Math.min(...ys),b=Math.max(...ys),xy=ys.map((y,i)=>[55+590*i/Math.max(1,ys.length-1),154-105*(y-a)/(b-a||1)])
 by('graph').innerHTML='<svg viewBox="0 0 700 200" role="img" aria-label="图像相对能量"><text x="12" y="23" fill="white">相对能量 / eV</text><polyline stroke="#65d5d0" stroke-width="3" fill="none" points="'+xy.join(' ')+'"/>'+xy.map(([x,y],i)=>'<circle cx="'+x+'" cy="'+y+'" r="'+(i==j?9:5)+'" fill="'+(i==j?'#ffab64':'#64d5d0')+'"/><text x="'+x+'" y="184" text-anchor="middle" fill="white">'+vals[i][0]+'</text><text x="'+x+'" y="'+(y-12)+'" text-anchor="middle" fill="white">'+ys[i].toFixed(3)+'</text>').join('')+'</svg>'
 }
 by('reading').textContent=t
}
s.oninput=paint;paint()
}
