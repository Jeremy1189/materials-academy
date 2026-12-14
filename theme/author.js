let original=null;const form=document.querySelector('#editor'),preview=document.querySelector('#preview')
function refresh(){
 let x=Object.fromEntries(new FormData(form))
 x.order=Number(x.order);x.steps=x.steps.split('\n').map(v=>v.trim()).filter(Boolean)
 x.source=x.source.trim().split(/\s+/).filter(Boolean)
 let rows=x.data.trim().split('\n').filter(Boolean).map(r=>r.split(',').map(v=>v.trim()))
 delete x.data;x.headers=rows.shift()||[];x.rows=rows
 preview.replaceChildren()
 function put(parent,k,v){let n=document.createElement(k);n.textContent=v;parent.append(n);return n}
 if(original?.widget){x.widget=original.widget;if(x.widget!='rate')x.rows=x.rows.map(row=>row.map(Number))}
 put(preview,'h2',x.title);put(preview,'p',x.summary)
 let ol=put(preview,'ol','');x.steps.forEach(s=>put(ol,'li',s))
 let table=put(preview,'table','')
 ;[x.headers,...rows].forEach((r,i)=>{let tr=put(table,'tr','');r.forEach(v=>put(tr,i?'td':'th',v))})
 let det=put(preview,'details','');put(det,'summary',x.question);put(det,'p',x.answer)
 document.querySelector('#feedback').textContent=rows.some(r=>r.length!==x.headers.length)?'请检查每行的列数。':''
 return x
}
form.oninput=refresh;refresh()
form.onsubmit=e=>{e.preventDefault();let x=refresh();if(document.querySelector('#feedback').textContent)return
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(x,null,2)],{type:'application/json'}));a.download=x.slug+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
const edit=new URLSearchParams(location.search).get('edit'),gh='https://github.com/Jeremy1189/materials-academy/issues/new?',send=document.querySelector('#send')
if(edit&&/^w-([1-9]|[12][0-9]|3[0-8])$/.test(edit)){
 const u=new URL('tungsten.html?lesson='+edit.slice(2),location.href)
 form.parentElement.replaceChildren(Object.assign(document.createElement('a'),{className:'cta',textContent:'提出纯钨第 '+edit.slice(2)+' 节更新建议 ↗',href:gh+new URLSearchParams({title:'更新纯钨课程 '+edit.slice(2),body:u.href+'\n\n建议修改的位置和内容：\n\n可公开的出处和依据：'})}))
}else if(edit&&/^[a-z][a-z0-9-]{0,44}$/.test(edit)){
 send.disabled=true
 fetch('modules/'+edit+'.json').then(r=>r.json()).then(x=>{
 original=x
 for(let k of ['title','summary','slug','order','question','answer','byline','image'])form.elements[k].value=x[k]??''
 form.elements.slug.readOnly=true
 form.elements.steps.value=x.steps.join('\n')
 form.elements.source.value=(x.source||[]).join(' ')
 form.elements.data.value=x.headers?.length?[x.headers,...x.rows].map(r=>r.join(',')).join('\n'):''
 form.elements.group.value=x.group||window.platformGroups.find(g=>g.cases.includes(edit))?.id||'atomic'
 refresh();send.disabled=false
 }).catch(()=>{document.querySelector('#target').textContent='原课无法读取，请联网后从网站重新打开。'})
}
send.onclick=()=>{
 if(!form.reportValidity())return
 let x=refresh();if(document.querySelector('#feedback').textContent)return
 let title=(original?'更新 ':'新增 ')+x.title.slice(0,75)
 let body='课程文件 modules/'+x.slug+'.json\n\n```json\n'+JSON.stringify(x,null,2)+'\n```\n\n请补充资料出处和可公开的附件。'
 let url=gh+new URLSearchParams({title,body})
 if(url.length>6800){
 const box=document.querySelector('#target')
 box.textContent='内容较长。请先复制下方文字，再打开 GitHub 并粘贴至正文。'
 let text=document.createElement('textarea');text.value=body
 let a=document.createElement('a');a.href=gh+new URLSearchParams({title});a.textContent='打开 GitHub 投稿页';a.target='_blank';a.rel='noopener'
 box.append(text,a);text.select();return
 }
 window.open(url,'_blank','noopener,noreferrer')
}
