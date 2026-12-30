const fs=require('fs'),path=require('path'),{DatabaseSync}=require('node:sqlite'),{randomUUID}=require('crypto'),{execFile}=require('child_process')
module.exports=(app,root,store,db)=>{
 const folder=path.join(root,'prisma','举一反三')
 const read=f=>JSON.parse(fs.readFileSync(f,'utf8'))
 const taskfile=id=>path.join(folder,id,'task.json')
 const write=t=>{
  const f=taskfile(t.id),tmp=f+'.'+randomUUID()
  fs.writeFileSync(tmp,JSON.stringify(t),{flag:'wx'})
  fs.renameSync(tmp,f)
 }
 function check(value,message){if(!value)throw Object.assign(Error(message),{safe:true})}
 function photosValid(arr){
  return Array.isArray(arr)&&arr.length>0&&arr.every(x=>typeof x==='string'&&/^\/uploads\/[a-z0-9_-]+\.(png|jpg|jpeg|webp|heic|gif)$/i.test(x)&&fs.existsSync(path.join(root,x)))
 }
 function redos(student){
  const conn=new DatabaseSync(db,{readOnly:true})
  try{
   const sql="SELECT s.id,s.studentId,s.studentName,p.id AS paperId,p.name,s.options FROM student_answers s JOIN papers p ON s.paperId=p.id WHERE s.options LIKE '%redoPhotos%'"+(student?' AND s.studentId=?':'')+' ORDER BY s.createdAt DESC'
   return conn.prepare(sql).all(...(student?[student]:[])).flatMap(({options,...s})=>{
    let o;try{o=JSON.parse(options)}catch{return []}
    if(!photosValid(o.redoPhotos)||!Array.isArray(o.redoNumbers))return []
    const nums=o.redoNumbers.filter(n=>Number.isInteger(n)&&n>0)
    return nums.length?[{...s,nums,at:o.redoUploadedAt||'',photos:o.redoPhotos}]:[]
   })
  }finally{conn.close()}
 }
 const tasks=()=>fs.existsSync(folder)?fs.readdirSync(folder).filter(id=>/^[a-f0-9-]{36}$/.test(id)&&fs.existsSync(taskfile(id))).map(id=>read(taskfile(id))).sort((a,b)=>b.time.localeCompare(a.time)):[]
 const match=(r,t)=>r.id===t.record&&r.studentId===t.student&&r.paperId===t.paper&&r.nums.includes(t.n)&&r.at===t.redoAt
 function allowed(req,teacher){
  const origin='http://'+req.headers.host
  check(req.headers.origin===origin&&req.is('application/json'),'请从本机答题页面操作。')
  if(teacher)check(req.headers.referer?.split(/[?#]/)[0]===origin+'/teacher-bank/home','请从教师端题库管理操作。')
 }
 let queue=Promise.resolve()
 function recommend(r,all){
  const conn=new DatabaseSync(db,{readOnly:true})
  const parse=(s)=>{try{return JSON.parse(s)||{}}catch{return {}}}
  let config
  try{
   const p=conn.prepare('select options,answers,fillInBlankConfig,questionCount from papers where id=?').get(r.paperId)
   const files=conn.prepare('select distinct p.options from student_answers s join papers p on s.paperId=p.id where s.studentId=? and s.status=1 and s.paperId<>?').all(r.studentId,r.paperId).map(x=>parse(x.options).pdfFile).filter(x=>typeof x==='string'&&x)
   const tags={},answers=parse(p.answers),fill=parse(p.fillInBlankConfig)
   for(const i of r.nums){
    const v=(i<=p.questionCount?answers[i-1]:fill[i-p.questionCount-1])?.tags||[]
    tags[i]=(typeof v==='string'?[v]:Object.values(v).flat()).filter(x=>typeof x==='string'&&x.trim())
   }
   config={pdf:String(parse(p.options).pdfFile||''),numbers:r.nums,files,tags,mc:p.questionCount,used:all.filter(t=>t.student===r.studentId).flatMap(t=>t.questions.map(q=>q.id+':'+q.key))}
  }finally{conn.close()}
  return compute(config)
 }
 function compute(config){
  config.db=db
  const result=queue.then(()=>new Promise((resolve,reject)=>{
   const child=execFile('/usr/bin/python3',['-B',path.join(__dirname,'recommend.py'),store,root],{maxBuffer:33554432,timeout:120000},(err,out)=>{
    if(err)return reject(err)
    try{resolve(JSON.parse(out))}catch(e){reject(e)}
   })
   child.stdin.on('error',reject);child.stdin.end(JSON.stringify(config))
  }))
  queue=result.catch(()=>{})
  return result
 }
 let issuing=false
 app.post('/practice/:op',async(req,res)=>{
  try{
   res.set('Cache-Control','no-store')
   const b=req.body,op=req.params.op,teacher=['review','issue','grade','recommend','levels','difficulty'].includes(op)
   allowed(req,teacher)
   if(!teacher)check(typeof b.student==='string'&&b.student,'请重新登录。')
   if(op==='levels')return res.json(await compute({onlyLevels:true,pdf:'',numbers:[],files:[],used:[]}))
   if(op==='difficulty'){
    const {id,key,value,previous}=b
    check(typeof id==='string'&&/^[0-9a-f]{64}$/.test(id)&&Number.isInteger(key)&&key>0&&key<=999&&Number.isInteger(value)&&value>=0&&value<=5,'难度设置无效。')
    const f=path.join(store,'教师难度.json'),tmp=f+'.'+randomUUID(),map=fs.existsSync(f)?read(f):{},k=id+':'+key
    check((map[k]||0)===previous,'其他页面已修改难度，请刷新。')
    if(value)map[k]=value
    else delete map[k]
    fs.writeFileSync(tmp,JSON.stringify(map),{flag:'wx'})
    if(fs.existsSync(f))fs.copyFileSync(f,f+'.previous')
    fs.renameSync(tmp,f)
    return res.json({ok:true})
   }
   const rows=redos(teacher?null:b.student)
   const all=tasks().filter(t=>rows.some(r=>match(r,t)))
   if(op==='review')return res.json({rows,all})
   if(op==='recommend'){
    const row=rows.find(r=>r.id===b.record)
    check(row,'重做记录有变，请刷新。')
    return res.json(await recommend(row,all))
   }
   if(op==='list')return res.json(all.map(({id,record,n,name,questions,state,attempts})=>({id,record,n,name,state,parts:questions.map(q=>q.q.length),note:attempts.at(-1)?.note||'',count:attempts.length})))
   if(op==='issue'){
    check(!issuing,'有任务正在生成，请稍后重试。')
    const r=rows.find(s=>s.id===b.record&&s.nums.includes(b.n))
    check(r,'先提交原题重做照片，才能布置练习。')
    check(!all.some(t=>t.record===r.id&&t.n===b.n),'该错题已布置，请勿重复发布。')
    check(Array.isArray(b.questions)&&b.questions.length>=1&&b.questions.length<=3,'请选择 1 至 3 道题。')
    const books=read(path.join(store,'index.json')).books
    const seen=new Set()
    const questions=b.questions.map(({id,key,rev})=>{
     const book=books.find(v=>v.id===id)
     check(book&&/^[0-9a-f]{64}$/.test(id)&&Number.isInteger(key)&&!seen.has(id+key),'请检查题目是否重复。')
     seen.add(id+key)
     const t=read(path.join(store,id,'edits.json'))[key]
     check(t?.checked&&t.rev===rev&&t.q.length&&t.a.length,'题目已变更或尚未校对，请重新选题。')
     return {id,key,name:book.name,q:t.q,a:t.a,tags:t.tags}
    })
    const t={id:randomUUID(),time:new Date().toISOString(),record:r.id,student:r.studentId,paper:r.paperId,name:r.name,n:b.n,redoAt:r.at,questions,state:'open',attempts:[]}
    issuing=true
    try{
     fs.mkdirSync(folder,{recursive:true})
     const tmp=fs.mkdtempSync(path.join(folder,'.生成中-'))
     fs.writeFileSync(path.join(tmp,'task.json'),JSON.stringify(t))
     await new Promise((ok,no)=>execFile('/usr/bin/python3',[path.join(__dirname,'practice.py'),tmp,store],err=>err?no(err):ok()))
     check(redos(t.student).some(r=>match(r,t)),'重做记录已变化，请刷新。')
     fs.renameSync(tmp,path.dirname(taskfile(t.id)))
    }finally{issuing=false}
    return res.json({ok:true})
   }
   const t=all.find(t=>t.id===b.id)
   check(t,'任务不可用，请刷新。')
   check(b.count===t.attempts.length,'提交记录已更新，请刷新查看。')
   if(op==='submit'){
    check(['open','retry'].includes(t.state)&&photosValid(b.photos),'请检查提交状态和作答图片。')
    t.attempts.push({photos:b.photos,time:new Date().toISOString()});t.state='pending'
   }else if(op==='grade'){
    check(t.state==='pending'&&['passed','retry'].includes(b.state),'仅可批改待审核的练习。')
    Object.assign(t.attempts.at(-1),{state:b.state,note:String(b.note||'').slice(0,500),reviewed:new Date().toISOString()})
    t.state=b.state
   }else throw Error()
   write(t);res.json({ok:true,state:t.state})
  }catch(e){res.status(400).json({error:e.safe?e.message:'操作未完成，请检查题库和本地服务。'})}
 })
 app.get('/practice/files/:id/:file',(req,res)=>{
  const {id,file}=req.params
  if(!/^[a-f0-9-]{36}$/.test(id)||!(/^[qa]\.pdf$/.test(file)||/^q-\d+-\d+\.png$/.test(file))||!fs.existsSync(taskfile(id)))return res.sendStatus(404)
  const t=read(taskfile(id))
  const teacher=req.headers.referer?.split(/[?#]/)[0]==='http://'+req.headers.host+'/teacher-bank/home'
  if(!teacher&&(file==='a.pdf'||req.query.student!==t.student||!redos(t.student).some(r=>match(r,t))))return res.sendStatus(403)
  res.set('Cache-Control','private, no-store')
  res.sendFile(path.join(folder,id,file),{dotfiles:'allow'})
 })
}
