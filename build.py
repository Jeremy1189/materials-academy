from pathlib import Path
import json,re,html,sys
base=Path(__file__).resolve().parent
def esc(t):return html.escape(str(t))
def write(name,v): (base/name).write_text(v,encoding='utf8')
def local(path):
    if not re.fullmatch(r'[A-Za-z0-9_.\-/]+',path) or not path.startswith(('assets/','media/','evidence/')) or '..' in path or not (base/path).resolve().is_relative_to(base) or not (base/path).is_file():raise ValueError('缺少资源或路径无效 '+path)
def validate(x):
    for k in ('title','summary','slug','question','answer'):
        if not isinstance(x.get(k),str) or not x[k].strip():raise ValueError(k+' 缺失')
    if not re.fullmatch('[a-z][a-z0-9-]{0,44}',x['slug']):raise ValueError('slug 请用小写英文、数字和短横线')
    if type(x['order'])!=int or not x['steps'] or not all(isinstance(s,str) and s.strip() for s in x['steps']):raise ValueError('检查顺序与步骤')
    if x.get('image'):local(x['image'])
    for f in x.get('source',[]):local('evidence/'+f)
    if x.get('widget','') not in ('','rate','clock','scale','profile'):raise ValueError('未知组件')
    if any(len(r)!=len(x.get('headers',[])) for r in x.get('rows',[])):raise ValueError('表头与数据列数不一致')
    if x.get('widget') in ('clock','scale','profile') and (not x.get('rows') or not all(len(r)==4 and all(type(v) in (int,float) for v in r) for r in x['rows'])):raise ValueError('交互表需要四列数值')
def page(title,body,sub=False):
    a='../' if sub else ''
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · 材料模拟实验室</title><link rel="stylesheet" href="{a}theme/style.css"><header data-base="{a}"><a href="{a}index.html">SEAKMC　材料模拟实验室</a><a href="{a}index.html#course">原子事件</a><a href="{a}tungsten.html">纯钨跨尺度</a><a href="{a}practice.html">复现实验</a><a href="{a}author.html">创建课程</a></header><main>{body}<footer>离线课程 · 原版 SEAKMC 示例与后续 mlkmc 研发分开记录。归档数据不代表新一轮求力。　<a href="{a}guide.html">维护教程</a></footer></main><script src="{a}theme/catalog.js"></script><script src="{a}theme/plans.js"></script><script src="{a}theme/platform.js"></script></html>'''
def lesson(x,i,allx):
    title=esc(x['title']);widget=x.get('widget','')
    img='<img alt="归档演示动画" src="../'+esc(x['image'])+'">' if x.get('image') else ''
    steps='<ol>'+''.join('<li>'+esc(z)+'</li>' for z in x['steps'])+'</ol>'
    content=f'<div class="eyebrow">原子事件课程　/　{(i+1):02d}　共 {len(allx)} 节</div><h1>{title}</h1><p>{esc(x["summary"])}</p>'
    if x.get('byline'):content+='<p>贡献者　'+esc(x['byline'])+'</p>'
    pane='<section class="panel"><h2>跟着做</h2>'+steps+'</section>'
    if img:
        caption='纯钨交接示意，两个保存端点' if x['slug'] in ['start','bridge'] else '归档画面，播放速度不代表真实时间'
        pane=f'<div class="split">{pane}<div>{img}<small>{caption}</small></div></div>'
    content+=pane
    if widget or x.get('rows'):
        content+='<section class="panel"><h2>动手核对</h2>'
        if widget:
            content+=f'<div id="experiment" data-kind="{widget}"><label for="slide" id="unit"></label><input id="slide" type="range"><output id="reading"></output><div id="graph"></div></div>'
        if x.get('rows'):
            content+='<div class="wide"><table><thead><tr>'+''.join('<th>'+esc(c)+'</th>' for c in x['headers'])+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(c)+'</td>' for c in r)+'</tr>' for r in x['rows'])+'</tbody></table></div>'
        content+='</section>'
    content+='<details><summary>先想一想　'+esc(x['question'])+'</summary><p>'+esc(x['answer'])+'</p></details>'
    if x.get('source'):content+='<h2>查原始记录与程序</h2>'
    for f in x.get('source',[]):
        src=(base/'evidence'/f).read_text(encoding='utf-8-sig')
        content+=f'<details><summary>{esc(f)}</summary><a href="../evidence/{esc(f)}" download>保存原文件</a><pre>{esc(src)}</pre></details>'
    prev=allx[i-1]['slug']+'.html' if i else '../index.html'
    nxt=allx[i+1]['slug']+'.html' if i+1<len(allx) else '../practice.html'
    return page(title,content+f'<div class="links"><a href="{prev}">← 上一页</a><a href="../practice.html">运行复现脚本</a><a href="{nxt}">下一页 →</a></div><script src="../theme/experiment.js"></script>',True)
def build():
    modules=[]
    for f in (base/'modules').glob('*.json'):
        try:x=json.loads(f.read_text(encoding='utf-8-sig'));validate(x)
        except Exception as e:raise ValueError(f'{f.name} / {e}') from e
        if any(a['slug']==x['slug'] for a in modules):raise ValueError('重复 slug '+x['slug'])
        modules.append(x)
    modules.sort(key=lambda x:(x['order'],x['slug']))
    if not modules:raise ValueError('至少保留一节课')
    groups=json.loads((base/'theme/groups.json').read_text(encoding='utf8'))
    for group in groups:group['items']=[]
    for x in modules:
        target=x.get('group') or next((g['id'] for g in groups if x['slug'] in g['cases']),'atomic')
        g=next((g for g in groups if g['id']==target),None)
        if not g:raise ValueError('未知模块 '+target)
        g['items'].append(dict(title=x['title'],href='pages/'+x['slug']+'.html',text=x['summary']+' '+' '.join(x['steps'])))
    for g in groups:g['items']+=g.pop('lessons')
    write('theme/catalog.js','window.platformGroups='+json.dumps(groups,ensure_ascii=False)+';')
    cards='' 
    for i,x in enumerate(modules):
        write('pages/'+x['slug']+'.html',lesson(x,i,modules))
        cards+=f'<a href="pages/{x["slug"]}.html"><span class="eyebrow">第 {i+1:02d} 节　↗</span><h3>{esc(x["title"])}</h3><p>{esc(x["summary"])}</p></a>'
    for name,title in [('index','课程首页'),('practice','复现实验'),('author','创建课程'),('guide','课程维护教程')]:
        text=(base/'theme'/(name+'.html')).read_text(encoding='utf-8-sig').replace('@@cards@@',cards).replace('@@count@@',str(len(modules)))
        write(name+'.html',page(title,text))
    demo=json.loads((base/'template.json').read_text(encoding='utf-8-sig'))
    write('example.html',lesson(demo,0,[demo]).replace('../','').replace('原子事件课程','模板示例'))
    print('PASS',len(modules),'modules')
if __name__=='__main__':build()
