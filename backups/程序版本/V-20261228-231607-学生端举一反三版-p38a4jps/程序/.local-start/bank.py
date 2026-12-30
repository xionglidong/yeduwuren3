import re,sys,os,json,hashlib,tempfile,shutil
from pathlib import Path
import pypdfium2 as pdf
from PIL import ImageChops,Image
terms='集合 复数 命题 充分条件 必要条件 量词 不等式 基本不等式 绝对值 定义域 值域 单调性 奇偶性 奇函数 偶函数 零点 周期 指数函数 对数函数 幂函数 分段函数 导数 极值 切线 最值 最大值 最小值 恒成立 参数 存在性 数列 等差数列 等比数列 前n项和 递推 三角函数 正弦 余弦 正切 锐角三角形 三角形 平面向量 向量 数量积 空间向量 二面角 线面角 所成角 直线与平面 平面 平行 垂直 棱锥 棱柱 正方体 圆锥 圆柱 外接球 球面 体积 表面积 直线 斜率 圆心 相切 圆锥曲线 椭圆 抛物线 双曲线 离心率 渐近线 焦点 焦距 准线 弦长 面积之比 面积 轨迹 定值 定点 排列 组合 二项式 展开式 概率 期望 分布列 方差 独立 正态分布 频率 直方图 样本 中位数 平均数 随机变量 回归方程 新定义'.split()
def parse(src,dst):
 doc=pdf.PdfDocument(str(src))
 N=len(doc)
 markers=[];bounds=[];tables={};lines=[];split=None;limits=[]
 for i in range(N):
  pg=doc[i];w,h=pg.get_size();tp=pg.get_textpage();s=''.join(chr(pdf.raw.FPDFText_GetUnicode(tp,k)) for k in range(tp.count_chars()))
  def char(k):
   j=k
   return tp.get_charbox(j if j>=0 else k)
  im=pg.render(scale=min(2.2,2200/max(w,h))).to_pil().convert('RGB')
  im.save(dst/(str(i+1)+'.jpg'),quality=93)
  small=im.convert('L').resize((360,510)).point(lambda v:255 if v<208 else 0)
  start=.035;end=.966;nums=[]
  inline=[]
  for match in re.finditer(r'[^\r\n]+',s):
   raw=match[0];v=re.sub(r'\s','',raw)
   if not v:continue
   k=match.start()+len(raw)-len(raw.lstrip())
   try:x,b,_,t=char(k)
   except:continue
   top=1-t/h;bottom=1-b/h
   if re.search('答案第1页|参考答案|答案解析|答案及解析|参考解答|试题解析',v) and split is None:split=i+(.01 if top>.6 or v.startswith("答案第") else max(0,top-.01))
   if re.match(r'^(?:试卷|答案|数学（北京卷）)?第\d+页|^\d+/\d+$|^\{#',v):
    if top<.1:start=max(start,bottom+.003)
    if top>.87:end=min(end,top-.005)
    continue
   if re.match('^[一二三四五六七八九十]+[、．.:：]|^第[一二三]部分',v):bounds.append(i+max(0,top-.009))
   if v.startswith('题号'):
    nums=[(int(z[0]),char(match.start()+z.start())[0]/w) for z in re.finditer(r'\d+',raw)]
    tabtop=top
   if nums and v.startswith('答案'):
    letters=list(re.finditer('[ABCD]+',raw))
    if len(letters)==len(nums):
     for (n,xx),l in zip(nums,letters):
      lx,_,rx,_=char(match.start()+l.start())
      tables[n]=[i+1,max(.01,min(lx/w,xx)-.015),max(0,tabtop-.009),min(.99,max(rx/w,xx)+.028),min(1,bottom+.012)]
    if split is None:split=i+tabtop-.01
   lines.append((i+top,v))
   for m in re.finditer(r'(?:[（]([1-9]\d?)[）]|(?:第)?([1-9]\d?)(?:[．、]|[.](?!\d)|题|(?=【答案】)))',raw):
    off=m.start()
    if raw[:off].strip() and '．' not in m[0]:continue
    if raw[:off].strip() and raw[off-1].isdigit():continue
    try:left,bot,_,hi=char(match.start()+off)
    except:continue
    if m[1] and int(m[1])>=11 and split!=None and i>=int(split):
     inline.append((int(m[1]),left/w,1-hi/h))
    if left/w>.275 or hi<=0:continue
    markers.append((i+1-hi/h,int(m[1] or m[2]),bool(m[1]),raw[off:].strip()))
  for n,x,y in inline:
   row=sorted((u,v) for u,v,z in inline if abs(z-y)<.009)
   if len(row)>1:
    right=next((v for u,v in row if u>n),.975)
    endy=min([z-.005 for u,v,z in inline if z>y+.012]+[y+.031])
    tables[n]=[i+1,max(0,x-.008),y-.007,right-.005,endy]
    markers=[m for m in markers if not (m[1]==n and abs(m[0]-i-y)<.01)]
  limits.append((start,end,small))
  tp.close();pg.close()
 doc.close()
 markers.sort()
 if split is None:
  split=next((pos-.008 for pos,n,par,s in markers if n==1 and len(s)>2 and any(x[1]>4 and x[0]<pos for x in markers)),N)
 def sequence(lo,hi,answers=False):
  out={};last=0;par=None
  for pos,n,br,s in markers:
   if pos<lo or pos>=hi or n<=last:continue
   if not answers and par!=None and par!=br:continue
   if answers and n>len(q)+4 and q:continue
   if n>last+4 and not (answers and (n<=max(tables,default=0)+2 or last==0)):continue
   if answers and br and n<10 and tables:continue
   if answers and n==1 and br and any(x[0]>=lo and x[1]==1 and not x[2] for x in markers):continue
   out[n]=pos;last=n;par=br
  return out
 q=sequence(0,split);a=sequence(split,N,True)
 def cutline(pos):
  i=int(pos)
  if i>=N:return pos
  mask=limits[i][2];row=int((pos-i)*510)
  for y in range(row-6,max(1,row-15),-1):
   if not mask.crop((10,y-1,350,y+1)).getbbox():return i+y/510
  return i+max(0,row-6)/510
 def cuts(seq,n,stop):
  if n not in seq:return []
  pos=seq[n];nxt=next((v for k,v in seq.items() if k>n),stop)
  nxt=min(nxt,next((v for v in bounds if v>pos+.012),stop))
  boundary=cutline(nxt) if nxt in seq.values() else nxt
  out=[]
  for i in range(int(pos),min(N,int(nxt)+1)):
   low,up,mask=limits[i]
   t=max(.001,cutline(pos)-i) if i==int(pos) else low
   b=min(up,boundary-i)
   if b-t<.009:continue
   box=mask.crop((10,round(t*510),350,round(b*510))).getbbox()
   if not box:continue
   top=max(t,t+box[1]/510-.008);bottom=min(b,t+box[3]/510+.008)
   if bottom-top>.005:out.append([i+1,.025,round(top,5),.975,round(bottom,5)])
  return out
 items={}
 for n in sorted(set(q)|set(a)|set(tables)):
  text=''.join(v for pos,v in lines if n in q and q[n]-.001<=pos<q.get(n+1,split)-.001)
  items[str(n)]={'q':cuts(q,n,split),'a':cuts(a,n,N) or ([tables[n]] if n in tables else []),'tags':[t for t in terms if t in text]}
 return dict(pages=N,items=items)
def write(file,v):
 tmp=file.with_suffix('.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False));tmp.replace(file)
def scan(base,storage):
 storage.mkdir(parents=True,exist_ok=True)
 records=[];issues=[];seen=set()
 for f in sorted(base.rglob('*')):
  if f.suffix.lower()!='.pdf' or f.is_symlink() or not f.is_file() or any(p.startswith('.') for p in f.relative_to(base).parts):continue
  rel=f.relative_to(base).as_posix()
  if getattr(f.stat(),'st_flags',0)&0x40000000:issues.append(rel+' 尚未下载');continue
  try:
   with f.open('rb') as stream:
    h=hashlib.sha256()
    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
   key=h.hexdigest()
   if key in seen:issues.append(rel+' 内容重复，已合并');continue
   folder=storage/key
   if not folder.exists():
    temp=Path(tempfile.mkdtemp(dir=storage))
    try:
     v=parse(f,temp);write(temp/'data.json',v);temp.rename(folder)
    finally:
     if temp.exists():shutil.rmtree(temp)
   v=json.loads((folder/'data.json').read_text())
   records.append(dict(id=key,name=rel,pages=v['pages']));seen.add(key)
   print(rel[:25],len(v['items']),[k+side for k,z in v['items'].items() for side in ['q','a'] if not z[side]],flush=True)
  except Exception as e:issues.append(rel+' 无法读取');print(type(e).__name__,str(e)[:90],flush=True)
 write(storage/'index.json',dict(books=records,issues=issues))
if __name__=='__main__':scan(Path(sys.argv[1]),Path(sys.argv[2]))
