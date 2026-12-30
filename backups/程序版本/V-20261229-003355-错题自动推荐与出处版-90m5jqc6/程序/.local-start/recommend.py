import sys,json,os,re,hashlib,tempfile,base64,io,unicodedata
from pathlib import Path
from PIL import Image
import pypdfium2 as pdf
import bank
store=Path(sys.argv[1])
root=Path(sys.argv[2])
config=json.load(sys.stdin)
cache=store/'.推荐索引-v1'
cache.mkdir(exist_ok=True)
def read(p):return json.loads(p.read_text())
def write(p,val):
 with tempfile.NamedTemporaryFile(mode='w',dir=cache,delete=False) as f:
  json.dump(val,f,ensure_ascii=False)
 os.replace(f.name,p)
def clean(s):
 return re.sub(r'\s','',unicodedata.normalize('NFKC',str(s)))
def label(s):
 return re.sub(r'副本|拖移项目|\d{12,}|[\W_]','',clean(Path(s).stem))
def hashfile(f):
 with f.open('rb') as fp:
  h=hashlib.sha256()
  for block in iter(lambda:fp.read(1048576),b''):h.update(block)
 return h.hexdigest()
def safe(root,name):
 p=(root/name).resolve()
 if root.resolve() not in p.parents or p.suffix.lower()!='.pdf' or not p.is_file():return None
 return p
extra='钝角 直角三角形 等腰 中点 交点 坐标轴 圆的方程 弦长 圆周角 空间几何体 法向量 线面垂直 线面平行 点到平面 异面直线 正四面体 四棱锥 三棱锥 长方体 四面体 夹角 动点 点到直线 内切圆 外接圆 对称轴 共线 充分不必要 充要条件 极大值 极小值 零点个数 递推公式 前项和 二项分布 数学期望 方程的根 模长 虚部 实部 并集 交集 焦点三角形 基本不等式 正弦定理 余弦定理 韦达定理 勾股定理 向量法 建立空间直角坐标系 数形结合'.split()
def tags(s):
 res={k for k in bank.terms+extra if k in s}
 if re.search(r'是圆|在圆|圆上|与圆|圆的|圆心|圆过|圆和|圆[CO]|已知圆|设圆',s) and '椭圆' not in s:res.add('圆')
 if '△' in s:res.add('三角形')
 if '⊥' in s:res.add('垂直')
 if '∥' in s:res.add('平行')
 return res
def features(path,items,preview=None):
 result={}
 withpic=preview is not None
 doc=pdf.PdfDocument(str(path))
 def text(rows):
  buf=''
  for p,x,y,r,b in rows:
   page=doc[p-1];w,h=page.get_size();tp=page.get_textpage()
   buf+=tp.get_text_bounded(w*x,h*(1-b),w*r,h*(1-y));tp.close();page.close()
  return clean(buf)
 try:
  for n,t in items.items():
   if not t['q']:continue
   s=text(t['q']);sol=text(t['a'][:1])[:320]
   topic=tags(s)|set(t['tags'])
   methods=tags(sol)-topic
   kind='选择' if re.search(r'A[.、:]|\(A\)',s) and re.search(r'C[.、:]|\(C\)',s) else '填空' if '__' in s or '____' in s else '解答' if re.search(r'\(1\)|求证|证明|\(I\)',s) else ''
   raw=re.sub(r'^(?:第)?\(?\d+[.)、题]','',s)
   fp=hashlib.sha256(raw.encode()).hexdigest() if len(raw)>15 else ''
   row=dict(tags=sorted(topic),method=sorted(methods),kind=kind,fp=fp)
   if withpic:
    row['pics']=[]
    for p,x,y,r,b in t['q'][:5]:
     with Image.open(preview/(str(p)+'.jpg')) as im:
      w,h=im.size;pic=im.crop((round(x*w),round(y*h),round(r*w),round(b*h)));pic.thumbnail((980,1500))
      buf=io.BytesIO();pic.save(buf,'JPEG',quality=90);row['pics'].append('data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode())
   result[n]=row
 finally:doc.close()
 return result
def source():
 name=Path(config['pdf']).name
 p=safe(root/'pdf',name)
 if not p:return '',{}
 code=hashfile(p);cached=cache/('src-'+code+'.json')
 if cached.exists():return code,read(cached)
 with tempfile.TemporaryDirectory() as folder:
  data=bank.parse(p,Path(folder))
  info=features(p,data['items'],Path(folder));write(cached,info)
 return code,info
try:code,original=source()
except Exception:code,original='',{}
books=read(store/'index.json')['books']
used=set(config['used']);done=set()
for name in set(config['files']):
 p=safe(root/'pdf',Path(name).name)
 if not p:continue
 st=p.stat();token=hashlib.sha256((str(p)+str(st.st_size)+str(st.st_mtime_ns)).encode()).hexdigest()
 cf=cache/('file-'+token+'.json')
 if not cf.exists():write(cf,hashfile(p))
 done.add(read(cf))
done.add(code)
pool=[]
for book in books:
 key=book['id'];d=store/key
 if not re.fullmatch('[0-9a-f]{64}',key):continue
 data=read(d/'data.json')['items']
 edits=read(d/'edits.json') if (d/'edits.json').exists() else {}
 data.update(edits)
 f=cache/(key+'.json')
 try:
  ver=(d/'edits.json').stat().st_mtime_ns if edits else 0
  saved=read(f) if f.exists() else {}
  if saved.get('version')!=ver:
   pdfpath=safe(store.parent,book['name'])
   if not pdfpath or hashfile(pdfpath)!=key:continue
   saved=dict(version=ver,rows=features(pdfpath,data));write(f,saved)
  info=saved['rows']
 except Exception:info={}
 for n,t in data.items():
  if not t['q'] or not t['a']:continue
  obj=info.get(n,{})
  pool.append(dict(id=key,key=int(n),name=book['name'],tags=sorted(set(t['tags'])|set(obj.get('tags',[]))),kind=obj.get('kind',''),checked=bool(t.get('checked')),fp=obj.get('fp',''),method=obj.get('method',[]),exclude=key in done or key+':'+n in used or label(book['name'])==label(config['pdf'])))
excluded={x['fp'] for x in pool if x['exclude'] and x['fp']}
core='正方体 长方体 双曲线 椭圆 抛物线 数列 二面角 复数 导数 集合 概率 圆 棱锥 棱柱 离心率 渐近线 圆锥曲线 所成角 三角函数 分布列 直方图 钝角 数量积 三角形 向量'.split()
broad=set('最大值 最小值 体积 直线 平面 面积 单调性 中点 平行 垂直 定义域 值域 参数 交点 三角形 夹角 动点 焦点 轨迹 最值'.split())
out={}
for n in config['numbers']:
 src=original.get(str(n),{})
 topic=set(src.get('tags',[]))|set(config['tags'].get(str(n),[]))
 kind=src.get('kind') or ('选择' if n<=config['mc'] else '')
 method=set(src.get('method',[]));results=[]
 for x in pool:
  if x['exclude'] or x['fp'] and (x['fp']==src.get('fp') or x['fp'] in excluded):continue
  tt=set(x['tags']);common=topic&tt;similar=(method&set(x['method']))-broad
  important=common-set(broad);why=sorted(common,key=lambda z:(z in broad,z))
  same=kind and x['kind']==kind
  score=sum(6 if k in core and k not in broad else 1 if k in broad else 4 for k in common)+min(4,2*len(similar))+(3 if same else 0)+(1 if x['checked'] else 0)-.08*len(tt-topic)
  family={'双曲线','椭圆','抛物线','正方体','圆','数列','复数','集合','概率','导数'}
  relevant=bool(important or len(common)>=2 or common and similar) and (not topic&family or bool(topic&family&tt))
  if topic&{'圆','双曲线','椭圆','抛物线'} and not topic&tt&{'圆','双曲线','椭圆','抛物线'}:relevant=False
  if kind and x['kind'] and not same:score-=2
  if not relevant:score-=100
  results.append((score,dict(id=x['id'],key=x['key'],why=why,tags=x['tags'],method=sorted(similar)[:3],kind=x['kind'],strong=bool(relevant and score>=6 and (not kind or not x['kind'] or same)),fp=x['fp'])))
 results.sort(key=lambda z:(z[1]['strong'],z[0]),reverse=True)
 seen=set();rank=[]
 for _,v in results:
  fp=v.pop('fp')
  if fp and fp in seen:continue
  if fp:seen.add(fp)
  rank.append(v)
 out[str(n)]=dict(tags=sorted(topic),kind=kind,pics=src.get('pics',[]),rank=rank)
print(json.dumps(out,ensure_ascii=False))
