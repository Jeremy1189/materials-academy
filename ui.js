const $=s=>document.getElementById(s),put=(s,v)=>$(s).textContent=v,html=(s,v)=>$(s).innerHTML=v,fmt=(v,n=3)=>Number(v).toFixed(n),sci=n=>Number(n).toExponential(3),data=JSON.parse(sources.inputs)
let chapter=0,timer=0,tab=0,state=0,model='okmc'
const paths=k=>['samples','inputs'].includes(k)?'data/'+k+'.json':['hardness','ddd-ensemble','ensemble-summary','handoff-summary'].includes(k)?'data/'+k+'.csv':k=='reproduce'?'reproduce.py':'solver/'+k+'.py'
html('file',Object.keys(sources).map(k=>'<option value="'+k+'">'+paths(k)+'</option>').join(''))
function view(){let k=$('file').value;put('src',sources[k]);$('get').href=paths(k);$('src').scrollTop=0}
$('file').onchange=view
html('nav',lessons.map(([k,t],i)=>(i===0||k!==lessons[i-1][0]?'<h4>'+k+'</h4>':'')+'<button onclick="go('+i+')">'+(i+1)+'　'+t+'</button>').join(''))
html('jump',lessons.map(([k,t],i)=>'<option>'+(i+1)+' · '+k+' · '+t+'</option>').join(''))
$('jump').onchange=()=>go($('jump').selectedIndex)
$('prev').onclick=()=>go(chapter-1);$('next').onclick=()=>go(chapter+1)
function go(i){
 chapter=Math.min(37,Math.max(0,i));let [k,t,id,a,b,c,r,n,f]=lessons[chapter]
 put('title',t);put('lead',a);put('op',b);put('eq',c);put('tip',tips[chapter]);explain();put('result',r);put('note',n)
 $('pic').src='media/'+id+'.gif';$('pic').alt=t+' · 归档动画';$('progress').value=chapter+1
 put('count',k+'　/　第 '+(chapter+1)+' 节，共 38 节');$('jump').selectedIndex=chapter
 $('file').value=f;view();$('symbols').open=true
 let buttons=$('nav').querySelectorAll('button');buttons.forEach((b,j)=>b.classList.toggle('on',j==chapter))
 $('nav').scrollTop=buttons[chapter].offsetTop-190
 $('prev').disabled=chapter===0;$('next').disabled=chapter===37
 model=k==='SRSCD'?'srscd':'okmc'
 show(chapter===3||chapter===4||chapter===10?0:chapter<14?1:chapter<19?2:chapter<25?3:chapter<34?4:5)
 if(window.platformStep)window.platformStep(chapter+1);window.scrollTo(0,0)
}
const names=['速率与网格','事件显微镜','CD 丰度','库存对账','位错同屏','预测误差']
html('tabs',names.map((t,i)=>'<button onclick="show('+i+')">'+t+'</button>').join(''))
const range=(id,min,max,val,step=1)=>'<input aria-label="'+id+'" type="range" id="'+id+'" min="'+min+'" max="'+max+'" step="'+step+'" value="'+val+'">'
const table=(titles,rows)=>'<div class="wide"><table><tr>'+titles.map(x=>'<th>'+x+'</th>').join('')+'</tr>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table></div>'
function show(i){
 clearInterval(timer);timer=0;tab=i;state=0
 Array.from($('tabs').children).forEach((b,j)=>b.classList.toggle('on',j==i))
 let top=['<p>公式试算 · 独立调整温度与每轴格数。只重算速率和步长，退火轨迹不变。</p><label id="tl"></label>'+range('temp',300,1500,900,10)+'<label id="gl"></label>'+range('grid',6,36,12),
 '<p>逐次读取真实事件，圆点大小随团簇尺寸变化。选第 1 步并切换模型，比较 3 号间隙。</p><div class="line"><select id="model" aria-label="模型"><option value="okmc">OKMC</option><option value="srscd">SRSCD</option></select><button id="reaction">下一次反应 ↠</button></div>',
 '<p>拖动归档时间，对每个空位团簇的丰度乘以尺寸。总量使用全部尺寸，表中显示前四项。</p>',
 '<p>查看两组各 32 个种子的真实计算。柱长表示初始 11 个空位各自的去向。</p><label id="seedlabel"></label>'+range('seed',8399,8431,8399),
 '<p>同一时刻比较两组计算。虚线是无障碍基准，实线是选中的位错臂，紫色为障碍投影。图为局部 x–y 投影，长度单位 nm。</p><select id="arm" aria-label="位错构型"><option value="v7">三次注入 · V₇</option><option value="okmc">C1 · OKMC 的 4 个障碍</option><option value="srscd">C1 · SRSCD 的 2 个障碍</option><option value="clean">无障碍 / C1 的 CD 空抽样</option></select>',
 '<p>独立实验 · 先选一条实测工况，估计模型能否命中，再揭示残差。</p><select id="case" aria-label="实验工况">'+sources.hardness.trim().split('\n').slice(1).map(x=>'<option>'+x.split(',')[0]+'</option>').join('')+'</select> <button id="reveal">查看预测</button>'][i]
 html('tools',top+([1,2,4].includes(i)?'<div class="line"><div><button id="back">−1</button> <button id="play">播放</button> <button id="inc">+1</button> <button id="reset">归零</button></div><b id="clock"></b></div>'+range('time',0,i==1?logs[model].length-1:i==2?80:100,0):'')+'<div id="read"></div>')
 if(i==0){$('temp').oninput=$('grid').oninput=rates;rates()}
 if(i==1){
 $('model').value=model
 $('model').onchange=()=>{model=$('model').value;$('time').max=logs[model].length-1;seek(Math.min(state,1))}
 $('reaction').onclick=()=>{let j=logs[model].findIndex((v,k)=>k>state&&v[1]!='hop');seek(j<0?0:j)}
 }
 if(i==3){$('seed').oninput=account;account()}
 if(i==4)$('arm').onchange=()=>seek(state)
 if(i==5){$('case').onchange=()=>hard(false);$('reveal').onclick=()=>hard(true);hard(false)}
 if($('time')){
 $('time').oninput=()=>seek(+$('time').value);$('back').onclick=()=>seek(state-1);$('inc').onclick=()=>seek(state+1);$('reset').onclick=()=>seek(0)
 $('play').onclick=()=>{if(timer){stop();return}if(state==+$('time').max)seek(0);put('play','暂停');timer=setInterval(()=>{seek(state+1);if(state==+$('time').max)stop()},i==1?380:85)}
 seek(0)}
}
function stop(){clearInterval(timer);timer=0;put('play','播放')}
function seek(x){
 state=Math.min(Math.max(x,0),+$('time').max);$('time').value=state
 if(tab==1)eventView();if(tab==2)cdView();if(tab==4)dddView()
}
function rates(){
 let T=+$('temp').value,g=+$('grid').value,h=63.304/g,l=Math.sqrt(3)*h,k=8.617333262e-5*T,I=6e12*Math.exp(-.013/k),V=8e13*Math.exp(-1.57132192534/k),G=I*(2.741143608/l)**2
 put('tl','温度 T = '+T+' K');put('gl','每轴 '+g+' 格，格宽 '+fmt(h)+' Å')
 html('read',table(['通道','步长 Å','总速率 s⁻¹','平均等待 s'],[['单空位',2.741,sci(V),sci(1/V)],['单间隙',2.741,sci(I),sci(1/I)],['间隙跨格',fmt(l),sci(G),sci(1/G)]])+'<p>总速率 = 前因子 × exp(−能垒 / 热能)。热能为玻尔兹曼常数乘温度，此时为 '+fmt(k,5)+' eV。体元速率再乘以原子步长与体元步长之比的平方。换网格只能保持这一位移统计量。</p>')
}
function canvas(){
 let cv=$('plot'),c=cv.getContext('2d');c.scale(2,2);c.font='14px Microsoft YaHei';c.lineWidth=1
 return c
}
function line(c,pts,color,dash=false){
 c.strokeStyle=color;c.setLineDash(dash?[5,5]:[]);c.beginPath();pts.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.stroke();c.setLineDash([])
}
function dot(c,x,y,r,col,label){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=col;c.fill();c.fillStyle='white';c.fillText(label,x+8,y-6)}
const cv='<canvas id="plot" width="900" height="620"></canvas>'
function eventView(){
 let ev=logs[model], [time,type,par,prod]=ev[state],objs=new Map()
 for(let i=0;i<=state;i++){let e=ev[i];for(let p of e[2])objs.delete(p);for(let x of e[3])objs.set(x[0],x)}
 let rows=Array.from(objs.values()).sort((a,b)=>a[0]-b[0])
 let name={initial:'初态',hop:'跳跃',aggregation:'团聚',recombination:'复合'}[type]
 put('clock',state+' / '+(ev.length-1)+'　'+fmt(time,5)+' ps')
 let label=(par.length?par.join(' + ')+' → ':'')+prod.map(x=>x[0]).join('、')
 html('read','<h3>'+name+'　对象编号 '+label+'</h3><div class="cols"><div>'+cv+'</div><div>'+table(['编号','种类','x','y','z'],rows.map(([i,s,...p])=>[i,(s<0?'V':'I')+Math.abs(s),...p.map(t=>fmt(t,2))]))+'</div></div><small>橙色为空位，青色为间隙。图为 x–y 投影，三维坐标见右表，单位 Å。体元边界只在 SRSCD 中显示。每帧一步，时间间隔不等。</small>')
 if(state<2)$('read').insertAdjacentHTML('beforeend',sampleRates());let c=canvas();c.strokeStyle='#5d7380';c.strokeRect(97,27,250,250)
 if(model=='srscd')for(let i=1;i<12;i++){let h=i*250/12;line(c,[[97+h,27],[97+h,277]],'#263d4b');line(c,[[97,27+h],[347,27+h]],'#263d4b')}
 for(let [id,s,x,y] of rows)dot(c,97+x/63.304*250,277-y/63.304*250,5*Math.cbrt(Math.abs(s)),s<0?'#ffad73':'#5ed9dc','#'+id)
 c.fillStyle='#fff';c.fillText('0',80,288);c.fillText('63.304 Å',316,297)
}
function cdView(){
 let f=cd[state];put('clock',fmt(f.time_s*1e9)+' ns')
 html('read','<div class="cols"><div>'+cv+'</div><div>'+table(['尺寸 n','团簇丰度','空位贡献'],[1,2,3,4].map(n=>[n,fmt(f.spectrum['V'+n]||0,5),fmt(n*(f.spectrum['V'+n]||0),5)]))+'<b>全部尺寸合计 '+fmt(f.V,6)+' 个等效空位</b></div></div>')
 let c=canvas();c.fillStyle='#fff';c.fillText('每盒空位数',19,24);c.fillText('退火时间 / ns',325,299)
 for(let i=0;i<=4;i++){let y=259-i*53;line(c,[[44,y],[424,y]],'#375463');c.fillText(i,20,y+4);c.fillText(i/2,42+i*95,278)}
 let pts=cd.map((f,j)=>[44+380*j/80,259-53*f.V]);line(c,pts,'#57768a');c.lineWidth=3;line(c,pts.slice(0,state+1),'#60e2dc');dot(c,...pts[state],5,'#ffad73','')
}
function account(){
 let s=+$('seed').value
 put('seedlabel',s===8399?'全部种子平均（向右滑动查看单个种子）':'随机种子 '+s)
 html('read',['okmc','srscd'].map(k=>{
 let x=stats[k],v=s==8399?x.reduce((a,b)=>a+b[1],0)/32:x[s-8400][1],r=s==8399?x.reduce((a,b)=>a+b[3],0)/32:x[s-8400][3],u=11-v-r
 return '<h3>'+k.toUpperCase()+'</h3><div style="display:flex;height:26px">'+[v,r,u].map((n,i)=>'<div style="background:'+['#1a8685','#e68947','#7663ac'][i]+';width:'+n*100/11+'%"></div>').join('')+'</div><p>青色留存 '+v+'　+　橙色复合 '+r+'　+　紫色被汇吸收 '+u+'　=　11</p>'}).join('')+'<small>同一编号不意味着两模型事件一一配对。平均值显示在滑块最左端。</small>')
}
function dddView(){
 let k=$('arm').value,r=ddd[k],b=ddd.clean
 put('clock',fmt(r.time_ns[state],4)+' ns')
 html('read','<div class="cols"><div>'+cv+'</div><div>'+table(['位错','当前','无障碍','差值'],[0,1].map(i=>[i?'B':'A',fmt(r.forward_nm[i][state],4),fmt(b.forward_nm[i][state],4),fmt(r.forward_nm[i][state]-b.forward_nm[i][state],4)]))+'<p>表中是当前帧每条臂向前移动最多的节点，单位 nm。拖动观察差值如何形成。</p></div></div>')
 let c=canvas();c.lineWidth=2.6
 let xy=([x,y])=>[225+31*x,165-39*y]
 for(let o of (obstacles[k]||[])){let [x,y]=xy(o.center_nm);dot(c,x,y,o.sigma_nm*20,'#9884da99','')}
 for(let i=0;i<2;i++){for(let t of [b,r])line(c,t.nodes_nm[state].slice(15*i,15*i+13).map(xy),t===b?'#c6ced7':i?'#ffab76':'#63e5e4',t===b)}
 c.fillStyle='white';c.fillText('青 A   /   橙 B   ·   虚线为无障碍',16,25);c.fillText('投影示意，障碍圆大小仅作区分',16,296)
}
function hard(reveal){
 let [id,m,p,r]=sources.hardness.trim().split('\n')[$('case').selectedIndex+1].split(',')
 html('read','<h3>'+id+' 实测增量 '+m+' GPa</h3>'+(reveal?'<p>模型 '+p+' GPa，残差 '+r+' GPa。残差为模型减实测。九组均低估，当前试样与 C1 独立。</p>':'<p>如果估计值比实测低，残差是正还是负？</p>'))
}
document.querySelector('a[href="#code"]').onclick=()=>{$('code').open=true}
const words=[
'keV 千电子伏,ns 纳秒,MD 分子动力学','a 晶格常数,Å 埃,WS 占位分析,BCC 体心立方','s 带符号尺寸,V 空位,I 间隙,Σ 求和','Γ 总跳跃速率,ν 总前因子,Eₘ 迁移能垒,kB 玻尔兹曼常数,T 温度,exp 自然指数','n 团簇尺寸,Γ 速率,√n 尺寸平方根','R 总速率,aᵢ 通道速率,Σ 求和','Δt 等待时间,u 均匀随机数,ln 自然对数,R 总速率,Pᵢ 事件概率','l 跳长,a 晶格常数,Rᵢⱼ 捕获半径','V₄ 四空位团簇,I₂ 双间隙团簇','h 体元边长,x 坐标,i 格号,floor 向下取整','L 体元跳长,l 原子跳长,h 体元边长,Γ格 格间速率','aᵢⱼ 反应速率,Rᵢⱼ 捕获半径,P 几何概率','55.6% 几何权重,59.8% 事件概率','V₃ 三空位团簇,I₃ 三间隙团簇','Yₛ 每盒丰度,s 带符号尺寸,i、j 反应物尺寸','D 扩散系数,Γ 跳跃率,R 捕获半径,K扩 扩散系数项,K接 接触系数项,K有效 有效反应系数','J 反应通量,Y 丰度,t 时间,DOP853 积分器','Nᵥ 空位总丰度,n 尺寸,Σ 求和','OKMC 对象模型,SRSCD 体元模型,CD 均匀模型','Γ汇 移除速率,k² 汇强度,D 扩散系数','ms 毫秒,C1 第一次级联','V剩 空位余量,P10 第10百分位,P90 第90百分位','A、B 空位陷阱,P未捕获 生存概率','Å 长度单位,V 空位','s 带符号尺寸,28 对象编号','Q 旋转矩阵,Δr 相对位移,nm 纳米','σ 高斯宽度,τ₀ 强度尺度,b 柏氏矢量大小,A 幅度,e 自然常数','F 节点力,σ 应力张量,b 柏氏矢量,ξ 线方向','v 速度,g 滑移方向,B 拖曳系数,Δt 时间步','ΔA 位错A位移变化,ΔB 位错B位移变化','A、B 两条位错,CD 连续丰度','C2 第二份级联,5601 抽样种子','after_last 末批后快照,overlap 同区注入','DXA 位错提取,a 晶格常数,GPa/nm 应力梯度','γ̇ 剪切应变率,ρₘ 可动位错密度,b 柏氏矢量大小,v̄ 平均速度,Δσ 屈服增量,M Taylor因子,α 障碍系数,μ 剪切模量,N 障碍数密度,d 平均直径','TEM 透射电镜,HFIR 标定来源,GPa 十亿帕','ε体积 体积应变,Ωₛ 弛豫体积,Nₛ 团簇数,V参考 参考体积,ppm 百万分之一','quick 快速核验,full 全链示例,ensemble 重复统计,PASS 数值通过']
function explain(){
 let items=words[chapter].split(',')
 html('keys',items.map((s,i)=>'<button onclick="focusWord('+i+')">'+s+'</button>').join(' '))
}
function focusWord(i){
 let item=words[chapter].split(',')[i],key=item.split(' ')[0]
 Array.from($('keys').children).forEach((b,j)=>b.classList.toggle('on',i==j))
 let parts=tips[chapter].split('。').filter(Boolean)
 let match=parts.filter(x=>x.includes(key))
 put('tip',item+'　'+(match.length?match:parts).join('。')+'。')
}
function sampleRates(){
 const a=JSON.parse(sources.samples)[model][state][0],total=a.reduce((x,y)=>x+y,0)
 let ids=[1,2,3,4,5].map(x=>'移动 '+x)
 for(let i=1;i<=5;i++)for(let j=i+1;j<=5;j++)ids.push('反应 '+i+' 与 '+j)
 return '<h3>当前状态的下一步候选</h3><p>总速率 '+sci(total)+' s⁻¹。各行概率是该速率除以总速率，省略零通道。</p>'+table(['通道','速率 s⁻¹','下一步概率'],a.map((v,i)=>v?[ids[i],sci(v),fmt(v*100/total,3)+'%']:null).filter(Boolean))
}
go((Number(new URLSearchParams(location.search).get("lesson"))||1)-1)
