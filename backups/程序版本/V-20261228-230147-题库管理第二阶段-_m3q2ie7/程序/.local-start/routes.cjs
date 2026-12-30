module.exports=function(app,base,store){
 const fs=require('fs'),path=require('path'),crypto=require('crypto'),{execFile}=require('child_process')
 let running=false
 const read=f=>JSON.parse(fs.readFileSync(f,'utf8'))
 const manifest=()=>fs.existsSync(path.join(store,'index.json'))?read(path.join(store,'index.json')):{books:[],issues:[]}
 const getBook=id=>{
  if(!/^[a-f0-9]{64}$/.test(id)||!manifest().books.some(b=>b.id===id))throw Error()
  const dir=path.join(store,id),edits=path.join(dir,'edits.json')
  return {dir,edits,doc:read(path.join(dir,'data.json')),changes:fs.existsSync(edits)?read(edits):{}}
 }
 app.use('/teacher-bank',(req,res,next)=>{
  res.set('Cache-Control','no-store');res.set('X-Frame-Options','SAMEORIGIN')
  if(req.method!=='GET'&&(req.headers.origin!=='http://'+req.headers.host||!req.is('application/json')))return res.sendStatus(403)
  next()
 })
 app.get('/teacher-bank/home',(req,res)=>res.sendFile(path.join(__dirname,'bank.html'),{dotfiles:'allow'}))
 app.get('/teacher-bank/index',(req,res)=>res.json({...manifest(),running}))
 app.post('/teacher-bank/update',(req,res)=>{
  if(running)return res.status(409).json({error:'正在更新，请稍候再试。'})
  if(!fs.existsSync(base))return res.status(404).json({error:'未找到数学总题库文件夹。'})
  running=true
  execFile('/usr/bin/python3',[path.join(__dirname,'bank.py'),base,store],{maxBuffer:1024*1024*32},err=>{
   running=false
   if(err)return res.status(500).json({error:'题库更新未完成，请检查文件夹读取权限、磁盘空间和 PDF 读取组件。'})
   res.json(manifest())
  })
 })
 app.get('/teacher-bank/candidates/:id/:n',(req,res)=>{
  try{
   const id=req.params.id,n=req.params.n,root=getBook(id)
   const tags=(root.changes[n]||root.doc.items[n]).tags
   const rows=[]
   for(const book of manifest().books){
    if(book.id===id)continue
    const folder=path.join(store,book.id),file=path.join(folder,'edits.json')
    const items={...read(path.join(folder,'data.json')).items,...(fs.existsSync(file)?read(file):{})}
    for(const [key,v] of Object.entries(items)){
     const match=tags.filter(x=>v.tags.includes(x))
     if(!match.length||!v.q.length||!v.a.length||['椭圆','双曲线','抛物线'].some(x=>tags.includes(x)&&!match.includes(x)))continue
     rows.push({id:book.id,key,match,checked:!!v.checked})
    }
   }
   rows.sort((a,b)=>b.match.length-a.match.length||Number(b.checked)-Number(a.checked))
   res.json(rows.slice(0,40))
  }catch{res.status(500).json({error:'无法读取同类题。'})}
 })
 app.get('/teacher-bank/book/:id',(req,res)=>{
  try{let {doc,changes}=getBook(req.params.id);res.json({...doc,changes})}catch{res.sendStatus(404)}
 })
 app.get('/teacher-bank/page/:id/:page',(req,res)=>{
  try{const {doc,dir}=getBook(req.params.id),p=Number(req.params.page)
   if(!Number.isInteger(p)||p<1||p>doc.pages)return res.sendStatus(400)
   res.sendFile(path.join(dir,p+'.jpg'),{dotfiles:'allow'})
  }catch{res.sendStatus(404)}
 })
 app.post('/teacher-bank/save/:id',(req,res)=>{
  try{
   const {doc,changes,edits}=getBook(req.params.id)
   const {n,q,a,tags,checked,rev}=req.body
   const valid=list=>Array.isArray(list)&&list.length<=Math.max(doc.pages*3,100)&&list.every(r=>{
    if(!Array.isArray(r)||r.length!==5||!r.every(Number.isFinite))return false
    const [p,x,y,b,c]=r;return Number.isInteger(p)&&p>=1&&p<=doc.pages&&x>=0&&y>=0&&b<=1&&c<=1&&b>x&&c>y
   })
   if(!Number.isInteger(n)||n<1||n>999||!valid(q)||!valid(a)||!Array.isArray(tags)||tags.length>120||!tags.every(t=>typeof t==='string'&&t.length<=80)||typeof checked!=='boolean'||(checked&&!(q.length&&a.length)))return res.status(400).json({error:'请检查题号、题目、解析选区和标签。'})
   if((changes[n]?.rev||0)!==rev)return res.status(409).json({error:'该题已在其他页面修改，请重新打开核对。'})
   const entry={q,a,tags,checked,rev:rev+1}
   changes[n]=entry
   const tmp=edits+'.'+crypto.randomUUID()
   fs.writeFileSync(tmp,JSON.stringify(changes),{flag:'wx'})
   if(fs.existsSync(edits))fs.copyFileSync(edits,edits+'.previous')
   fs.renameSync(tmp,edits)
   res.json(entry)
  }catch{res.status(500).json({error:'未能保存，当前修改仍保留在页面上。'})}
 })
}
