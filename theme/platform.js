(()=> {
const groups=window.platformGroups,all=groups.flatMap(g=>g.items.map(x=>({...x,g}))),header=document.querySelector('header[data-base]'),base=header.dataset.base,hub=document.querySelector('#hub')
const style=document.createElement('link');style.rel='stylesheet';style.href=base+'theme/platform.css';document.head.append(style)
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const home=base+'index.html',pad=n=>String(n).padStart(2,'0'),link=(u,t)=>'<a href="'+esc(u)+'">'+esc(t)+'</a>'
const scene={dpa:'DPA4C 势函数验证',potential:'势垒与跳跃速率',cascade:'碰撞级联与缺陷',kmc:'原子跳跃到体元',anneal:'同源退火比较',pulse:'三次辐照注入',boundary:'界面吸收',traps:'双陷阱捕获',obstacle:'团簇影响位错',ring:'真实位错环',hardness:'实测硬度对照',volume:'缺陷与体积'}
const space=(id='',lesson='')=>window.collabURL?window.collabURL+'?group='+encodeURIComponent(id)+'&lesson='+encodeURIComponent(lesson):'mailto:xubiao1189@163.com?subject='+encodeURIComponent('研究协作 · '+(lesson||id||'材料模拟平台'))
function plan(g,title=''){
 const [tag,target,task,proof]=window.studyPlans[g.id]||['研究协作','复核数据','补充真实算例','提供输入与结果']
 return '<section class="road"><b>模块联系与共建　·　徐彪</b>　'+link('mailto:xubiao1189@163.com','xubiao1189@163.com')+'<p>'+esc(tag)+'</p><details><summary>下一步计划　·　'+esc(target)+'</summary><p>可参与的工作　'+esc(task)+'</p><p>建议提供　'+esc(proof)+'</p></details>'+link(space(g.id,title||g.name),window.collabURL?'查看成果 / 参与本模块 →':'联系发起人参与本模块 →')+'</section>'
}
header.className='topbar'
header.innerHTML=link(home,'SEAKMC　材料模拟实验室')+[['#course','课程模块'],['#demos','交互演示'],['#library','资料与复现'],['#search','搜索']].map(([k,t])=>link(home+k,t)).join('')+link(space(),window.collabURL?'登录 / 个人空间':'联系共建')
let savekey='academy-last-v2'
function store(h){try{localStorage.setItem(savekey,h)}catch{}}
const route=g=>home+'#module/'+g.id
function step(h){
 let i=all.findIndex(x=>x.href===h)
 if(i<0)return
 let {g,title}=all[i];store(h);document.title=title+' · 材料模拟实验室'
 document.querySelector('.road')?.remove()
 const host=document.querySelector('article')||document.querySelector('main')
 host.insertAdjacentHTML('beforeend',plan(g,title))
 let bar=document.querySelector('#lessonbar')
 if(!bar){bar=document.createElement('div');bar.id='lessonbar';header.after(bar)}
 bar.innerHTML=link(route(g),'‹ '+g.name)+'<span>全站 '+(i+1)+' / '+all.length+'</span>'+link(i?base+all[i-1].href:home,'← 上一课')+link(i+1<all.length?base+all[i+1].href:home+'#library',i+1<all.length?'下一课 →':'复现实验')
 bar.insertAdjacentHTML('beforeend',link(space(g.id,title),'参与本课'))
 document.querySelector('main>.links')?.remove()
 const label=document.querySelector('main>.eyebrow')
 if(label&&base)label.textContent=g.name+'　/　全站第 '+(i+1)+' 课'

}
if(!hub){
 if(base)step('pages/'+location.pathname.split('/').pop())
 if(document.querySelector('#old')){
 document.body.classList.add('wcourse')
 const jump=document.getElementById('jump')
 Array.from(jump.options).forEach((v,i)=>{
 const j=all.findIndex(x=>x.href==='tungsten.html?lesson='+(i+1))
 const btn=document.querySelectorAll('#nav button')[i]
 if(j>=0){v.textContent=pad(j+1)+' · '+all[j].title;btn.textContent=pad(j+1)+'　'+all[j].title}
 })

 window.platformStep=n=>{let u='tungsten.html?lesson='+n;history.replaceState(null,'',u);step(u)}
 step('tungsten.html?lesson='+(Math.max(1,Math.min(38,Number(new URLSearchParams(location.search).get('lesson'))||1))))
 }
 return
}
const rows=list=>'<div class="lessonList">'+list.map(x=>'<a href="'+esc(x.href)+'"><b>'+pad(all.findIndex(y=>y.href===x.href)+1)+'</b><span>'+esc(x.title)+'</span><small>'+esc(x.g.name)+'</small></a>').join('')+'</div>'
const demos=ids=>'<div class="chips">'+ids.map(id=>link('scenes.html#'+id,scene[id])).join('')+'</div>'
const resources='<p><a class="cta" href="https://github.com/Jeremy1189/materials-academy/archive/refs/heads/main.zip">下载完整源码和复现数据</a></p><div class="cards"><a href="practice.html"><b>计算复现教程</b><p>从原子事件回放开始，再运行 C1 退火和三维位错计算。</p></a><a href="'+space()+'"><b>研究成果共建</b><p>参与模块计划，联系徐彪 · xubiao1189@163.com</p></a></div><h2>按用途下载课件</h2><div class="chips">'+link('W_Platform_Brief.pptx','领导简报 · 7 页')+link('W_multiscale_20261212.pptx','科研汇报 · 22 页')+link('Tungsten_Lesson.pptx','教学课件 · 39 页')+'</div><h2>直接查看数据</h2><div class="chips">'+link('evidence/catalog.json','事件目录')+link('data/inputs.json','退火输入')+link('data/ensemble-summary.csv','32 次统计')+link('data/ddd-ensemble.csv','位错响应')+link('data/hardness.csv','硬度实测')+link('reproduce.py','计算入口')+'</div>'
function render(){
 const path=location.hash.slice(1),group=groups.find(g=>path==='module/'+g.id)
 let last;try{last=all.find(x=>x.href===localStorage.getItem(savekey))}catch{}
 let k='<div class="eyebrow">'+link(home,'首页')+'　 /　'
 let content=''
 if(group){
 content=k+'主题 '+pad(groups.indexOf(group)+1)+'</div><h1>'+esc(group.name)+'</h1><p>'+esc(group.desc)+'</p>'+demos(group.scenes)+rows(all.filter(x=>x.g===group))+plan(group)+(group.id==='practice'?resources:'')+'<div class="links">'+link('#course','← 全部模块')+(groups.indexOf(group)<groups.length-1?link(route(groups[groups.indexOf(group)+1]),'下个模块 →'):'')+'</div>'
 }else if(path==='search'){
 content=k+'全站检索</div><h1>查找课程</h1><input id="query" aria-label="搜索课程" placeholder="输入鞍点、V₇、晶界、GPU、硬度或模型名称"><p id="hits"></p><div id="matches"></div>'
 }else if(path==='library')content=k+'资料与复现</div><h1>课件、程序与结果</h1>'+resources
 else if(path==='demos'){
 content=k+'交互演示</div><h1>从碰撞到材料性能</h1><p>选择一个物理过程，切换工况、拖动时间轴，核对输入与输出。</p>'+demos(Object.keys(scene))+'<div class="cards"><a href="anneal.html"><img src="media/2_0a.gif" alt="碰撞级联"><h3>三维退火与位错响应</h3>旋转观察同一份级联如何进入三种求解器。</a><a href="lineage.html"><img src="media/8_4a.gif" alt="位错运动"><h3>七空位团簇的反应谱系</h3>追踪 V₇ 的来源、形成时间与位错障碍。</a></div>'
 }else{
 content=(path==='course'?'':'<div class="hero"><section><div class="eyebrow">'+groups.length+' 个学习模块　 /　'+all.length+' 节课　 /　12 个演示场景</div><h1>从原子跳跃到材料性能</h1><p>先看一次原子跃迁，再跟着真实计算追踪缺陷如何相遇、聚集，最终改变位错的运动。</p><a class="cta" href="pages/start.html">从第一课开始 →</a><a class="cta" href="#demos">看交互演示</a></section><div><img src="media/8_4a.gif" alt="三维位错响应"><span>两条位错与一个七空位团簇</span></div></div>')+(last?'<p class="hint">'+link(last.href,'继续上次学习　'+last.title+' →')+'</p>':'')+'<div class="links"><h2>选择学习模块</h2>'+link('#search','搜索全部课程 →')+'</div><div class="deck">'+groups.map((g,i)=>'<a href="#module/'+g.id+'"><small>'+pad(i+1)+'　/　'+g.items.length+' 节</small><h3>'+esc(g.name)+'</h3><p>'+esc(g.desc)+'</p><b>进入模块 →</b></a>').join('')+'</div>'
 }
 hub.innerHTML=content
 if(path==='search'){
 const q=document.getElementById('query')
 q.oninput=()=>{let key=q.value.trim().toLowerCase();let list=all.filter(x=>(x.g.name+x.title+x.text).toLowerCase().includes(key));document.getElementById('hits').textContent='找到 '+list.length+' 节课';document.getElementById('matches').innerHTML=rows(list)}
 q.oninput();q.focus()
 }
 window.scrollTo(0,0)
}
window.addEventListener('hashchange',render);render()
})()

const entryPoint=document.querySelector('#join')
if(entryPoint&&window.collabURL)entryPoint.innerHTML='<a class="cta" href="'+window.collabURL+'">注册 / 登录研究空间</a>　注册后请老师确认入组，保存草稿后提交审核。'
