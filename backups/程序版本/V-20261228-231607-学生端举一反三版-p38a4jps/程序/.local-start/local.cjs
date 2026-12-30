const fs = require('node:fs')
const path = require('node:path')
const root = process.cwd()
const local = require('node:module').createRequire(path.join(root,'package.json'))
const db = path.join(root,'prisma/database.db')
if (!fs.statSync(db).size) throw Error('找不到原数据库')
process.env.DATABASE_URL = 'file:' + db
process.env.PRISMA_QUERY_ENGINE_LIBRARY = path.join(__dirname,'engine.node')
const playwright = local.resolve('playwright')
require.cache[playwright] = {loaded:true,exports:require('/Users/yeduwuren/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright')}
const { NestFactory } = local('@nestjs/core')
const { ValidationPipe } = local('@nestjs/common')
const express = local('express')
const { AppModule } = local('./dist/app.module')
const { HttpExceptionFilter } = local('./dist/common/filters/http-exception.filter')
const { TransformInterceptor } = local('./dist/common/interceptors/transform.interceptor')
async function start(){
  const app = await NestFactory.create(AppModule,{logger:['error','warn']})
  app.use((req,res,next)=>{
    if(req.headers.host!=='127.0.0.1:18002')return res.sendStatus(403)
    if(req.headers.origin && req.headers.origin!=='http://127.0.0.1:18002')return res.sendStatus(403)
    if(req.path==='/local-ready')return res.send('yeduwuren-local')
    const name=req.path==='/'?'index.html':req.path.slice(1)
    if(/^[a-zA-Z0-9_-]+\.(html|js|css)$/.test(name))return res.sendFile(path.join(root,name))
    next()
  })
  app.use(express.json({limit:'50mb'}))
  app.use(express.urlencoded({limit:'50mb',extended:true}))
  app.getHttpAdapter().getInstance().delete('/api/v1/upload/pdf', (req,res)=>{
    const fail=(code,message)=>res.status(code).json({message})
    if(req.headers.origin!=='http://127.0.0.1:18002'||!/^http:\/\/127\.0\.0\.1:18002\/admin\.html(?:[?#]|$)/.test(req.headers.referer||'')||!req.is('application/json'))return fail(403,'请从本机教师端操作。')
    const {name,size,mtime}=req.body||{}
    if(typeof name!=='string'||!/^([^./\\\0])[^/\\\0]*\.pdf$/i.test(name))return fail(400,'请选择有效的 PDF。')
    try{
      const dir=path.join(root,'pdf'),file=path.join(dir,name)
      if(!fs.lstatSync(dir).isDirectory()||!fs.readdirSync(dir).includes(name))return fail(404,'找不到文件，请刷新列表。')
      const st=fs.lstatSync(file)
      if(!st.isFile()||st.size!==size||Math.abs(st.mtimeMs-mtime)>1||!Number.isFinite(mtime))return fail(409,'文件已变化，请刷新后再试。')
      const conn=new (require('node:sqlite').DatabaseSync)(db,{readOnly:true})
      try{
        const norm=s=>s.normalize('NFC').toLowerCase()
        const key=norm(name)
        function linked(value){
          if(typeof value!=='string')return false
          try{value=decodeURIComponent(value)}catch{}
          return norm(value.split(/[?#]/)[0].split(/[\\/]/).pop())===key
        }
        for(const row of conn.prepare('SELECT name,options FROM papers WHERE options IS NOT NULL').iterate()){
          if(!row.options)continue
          const options=JSON.parse(row.options)
          if(linked(options?.pdfFile))return fail(409,'试卷《'+row.name+'》正在使用这份 PDF，请先更换或解除关联。')
        }
        for(const sql of ['SELECT title,fileUrl AS file FROM self_learning_contents','SELECT title,file FROM forum_resource_materials']){
          for(const row of conn.prepare(sql).iterate())if(linked(row.file))return fail(409,'资料《'+row.title+'》正在使用这份 PDF，请先更换或解除关联。')
        }
      }finally{conn.close()}
      const trash=path.join(root,'backups','PDF回收站')
      fs.mkdirSync(trash,{recursive:true})
      const folder=fs.mkdtempSync(path.join(trash,new Date().toISOString().replace(/[:.]/g,'-')+'-'))
      fs.renameSync(file,path.join(folder,name))
      return res.json({removed:true})
    }catch(err){
      console.error('PDF removal failed',err.code||err.name)
      return fail(500,'无法核对关联或移动文件，未删除，请重试。')
    }
  })
  const questionBank=path.join(path.dirname(root),'数学总题库')
  require('./routes.cjs')(app.getHttpAdapter().getInstance(),questionBank,path.join(questionBank,'.题库数据'))
  require('./practice.cjs')(app.getHttpAdapter().getInstance(),root,path.join(questionBank,'.题库数据'),db)
  app.useGlobalPipes(new ValidationPipe({whitelist:true,transform:true,forbidNonWhitelisted:false}))
  app.useGlobalFilters(new HttpExceptionFilter())
  app.useGlobalInterceptors(new TransformInterceptor())
  await app.listen(18002,'127.0.0.1')
  console.log('答题系统已就绪。使用期间请保留此窗口。')
}
start().catch(e=>{console.error(e);process.exit(1)})
