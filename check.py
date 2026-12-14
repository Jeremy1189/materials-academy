import build,json,tempfile,shutil
from html.parser import HTMLParser
from pathlib import Path
class Links(HTMLParser):
    def handle_starttag(self,tag,attrs):
        for key,v in attrs:
            if key in ('href','src') and v and not v.startswith(('#','http','mailto:','data:')):
                if not (self.page.parent/v.split('#')[0]).is_file():raise ValueError(str(self.page)+' '+v)
base=build.base
for f in [base/n for n in ['index.html','author.html','practice.html','example.html','guide.html','tungsten.html']]+list((base/'pages').glob('*.html')):
    parser=Links();parser.page=f;parser.feed(f.read_text(encoding='utf8'))
with tempfile.TemporaryDirectory() as d:
    build.base=Path(d).resolve()
    for folder in ['theme','modules','evidence','assets','media','pages']:
        shutil.copytree(base/folder,build.base/folder)
    shutil.copy(base/'template.json',build.base/'template.json')
    demo=json.loads((base/'template.json').read_text(encoding='utf-8-sig'))
    demo['slug']='temp-test-case-1823'
    (build.base/'modules/test.json').write_text(json.dumps(demo))
    build.build()
    name='pages/'+demo['slug']+'.html'
    if name not in (build.base/'index.html').read_text(encoding='utf8') or not (build.base/name).exists():raise ValueError('navigation')
    for bad in [dict(slug='../unsafe'),dict(image='assets/missing-123.png'),dict(rows=[[1]])]:
        try:build.validate(dict(demo,**bad))
        except ValueError:continue
        raise ValueError('Invalid input accepted')
print('PASS links + temporary extension + 3 negative tests')


catalog=json.loads((base/'theme/catalog.js').read_text(encoding='utf8').split('=',1)[1].rstrip(';'))
items=[v['href'] for g in catalog for v in g['items']]
if len(items)!=len(set(items)):raise ValueError('duplicate lesson')
for item in items:
    if not (base/item.split('?')[0]).is_file():raise ValueError(item)
if not all('tungsten.html?lesson='+str(i) in items for i in range(1,39)):raise ValueError('course missing')
print('PASS',len(catalog),'groups',len(items),'lessons')
