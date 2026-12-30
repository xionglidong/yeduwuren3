#!/usr/bin/env python3
import json, sqlite3, subprocess, sys, time, uuid, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT = Path('/Users/yeduwuren/Desktop/yeduwuren_nest-main_副本')
DB = PROJECT / 'prisma' / 'database.db'
PDF_DIR = PROJECT / 'pdf'
UPLOAD_DIR = PROJECT / 'uploads' / 'wrong-questions'
HTML = PROJECT / '个人错题PDF_双击版.html'
TOOL = PROJECT / 'wrong_question_pdf_tool.py'
PORT = 8765

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.executescript('''CREATE TABLE IF NOT EXISTS pdf_question_maps(id TEXT PRIMARY KEY,paperId TEXT NOT NULL,questionNumber INTEGER NOT NULL,questionRegions TEXT NOT NULL,solutionRegions TEXT NOT NULL,sourcePdf TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'draft',sourceFingerprint TEXT,createdAt TEXT DEFAULT CURRENT_TIMESTAMP,updatedAt TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(paperId,questionNumber)); CREATE TABLE IF NOT EXISTS wrong_question_retry_cards(id TEXT PRIMARY KEY,studentId TEXT NOT NULL,sourcePaperId TEXT NOT NULL,sourceSubmissionId TEXT,questionNumbers TEXT NOT NULL,answers TEXT NOT NULL DEFAULT '[]',answerStatus TEXT NOT NULL DEFAULT 'pending',createdAt TEXT DEFAULT CURRENT_TIMESTAMP,updatedAt TEXT DEFAULT CURRENT_TIMESTAMP);'''); c.commit(); return c
def js(v, fallback):
    try: return json.loads(v) if v else fallback
    except Exception: return fallback
def parse_body(h): return json.loads(h.rfile.read(int(h.headers.get('Content-Length','0'))) or b'{}')
def send_json(h, value, code=200):
    raw=json.dumps(value,ensure_ascii=False).encode(); h.send_response(code); h.send_header('Content-Type','application/json; charset=utf-8'); h.send_header('Access-Control-Allow-Origin','*'); h.send_header('Content-Length',str(len(raw))); h.end_headers(); h.wfile.write(raw)
def pdf_for(paper):
    name=str(js(paper['options'],{}).get('pdfFile','')).replace('\\','/').split('/')[-1]; p=PDF_DIR/name
    if not name or not p.is_file(): raise FileNotFoundError('找不到试卷关联的 PDF：'+name)
    return p
def run_tool(payload):
    p=subprocess.run([sys.executable,str(TOOL)],input=json.dumps(payload,ensure_ascii=False).encode(),capture_output=True,cwd=PROJECT)
    if p.returncode: raise RuntimeError(p.stderr.decode('utf8','replace') or p.stdout.decode('utf8','replace'))
    d=json.loads(p.stdout.decode('utf8')); 
    if d.get('error'): raise RuntimeError(d['error'])
    return d
def format_map(r):
    d=dict(r); d['questionRegions']=js(d.get('questionRegions'),[]); d['solutionRegions']=js(d.get('solutionRegions'),[]); return d

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_OPTIONS(self): self.send_response(204); self.send_header('Access-Control-Allow-Origin','*'); self.send_header('Access-Control-Allow-Headers','Content-Type'); self.end_headers()
    def do_GET(self):
        try:
            path=urllib.parse.unquote(self.path.split('?',1)[0])
            if path in ('/','/个人错题PDF_双击版.html'):
                raw=HTML.read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            if path.startswith('/pdf/') or path.startswith('/uploads/'):
                f=PROJECT/path.lstrip('/'); raw=f.read_bytes(); kind='image/png' if f.suffix.lower()=='.png' else 'application/pdf'; self.send_response(200); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            c=db()
            if path=='/api/v1/papers': send_json(self,[dict(x) for x in c.execute('SELECT * FROM papers ORDER BY createdAt DESC')]); return
            if path=='/api/v1/students/map': send_json(self,{x['id']:dict(x) for x in c.execute('SELECT * FROM students ORDER BY name')}); return
            if path=='/api/v1/papers/submissions/records': send_json(self,[dict(x) for x in c.execute('SELECT * FROM student_answers ORDER BY createdAt DESC')]); return
            if path.startswith('/api/v1/wrong-questions/papers/') and path.endswith('/maps'):
                pid=path.split('/')[5]; send_json(self,[format_map(x) for x in c.execute('SELECT * FROM pdf_question_maps WHERE paperId=? ORDER BY questionNumber',(pid,))]); return
            if path.startswith('/api/v1/wrong-questions/papers/') and path.endswith('/preview'):
                pid=path.split('/')[5]; page=int(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('page',['0'])[0]); paper=c.execute('SELECT * FROM papers WHERE id=?',(pid,)).fetchone(); p=pdf_for(paper); preview_dir=UPLOAD_DIR/'previews'; preview_dir.mkdir(parents=True,exist_ok=True); out=preview_dir/f'{pid}_{page}.png'
                if not out.exists(): subprocess.run(['pdftoppm','-png','-r','120','-f',str(page+1),'-l',str(page+1),'-singlefile',str(p),str(out.with_suffix(''))],check=True,capture_output=True)
                try:
                    import pdfplumber
                    with pdfplumber.open(p) as pdf: page_obj=pdf.pages[page]; width=float(page_obj.width); height=float(page_obj.height)
                except Exception: width=595.32; height=841.92
                if urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('image') == ['1']:
                    raw=out.read_bytes(); self.send_response(200); self.send_header('Content-Type','image/png'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
                send_json(self,{'url':'/uploads/wrong-questions/previews/'+out.name,'pageWidth':width,'pageHeight':height}); return
            self.send_error(404)
        except Exception as e: send_json(self,{'message':str(e)},500)
    def do_PUT(self):
        try:
            c=db(); path=urllib.parse.unquote(self.path.split('?',1)[0]); data=parse_body(self)
            if path.startswith('/api/v1/wrong-questions/maps/'):
                mid=path.rsplit('/',1)[-1]; cur=c.execute('UPDATE pdf_question_maps SET questionRegions=?,solutionRegions=?,status=?,updatedAt=CURRENT_TIMESTAMP WHERE id=?',(json.dumps(data.get('questionRegions',[]),ensure_ascii=False),json.dumps(data.get('solutionRegions',[]),ensure_ascii=False),'confirmed' if data.get('status')=='confirmed' else 'draft',mid)); c.commit(); r=c.execute('SELECT * FROM pdf_question_maps WHERE id=?',(mid,)).fetchone(); send_json(self,format_map(r) if cur.rowcount else {'message':'映射不存在'},200 if cur.rowcount else 404); return
            self.send_error(404)
        except Exception as e: send_json(self,{'message':str(e)},500)
    def do_POST(self):
        try:
            c=db(); path=urllib.parse.unquote(self.path.split('?',1)[0]); data=parse_body(self)
            if path.startswith('/api/v1/wrong-questions/papers/') and path.endswith('/analyze'):
                pid=path.split('/')[5]; paper=c.execute('SELECT * FROM papers WHERE id=?',(pid,)).fetchone(); p=pdf_for(paper); a=run_tool({'command':'analyze','pdfPath':str(p),'questionCount':paper['questionCount']})
                for x in a['maps']:
                    c.execute('''INSERT INTO pdf_question_maps(id,paperId,questionNumber,questionRegions,solutionRegions,sourcePdf,sourceFingerprint,status) VALUES(?,?,?,?,?,?,?,'draft') ON CONFLICT(paperId,questionNumber) DO UPDATE SET questionRegions=excluded.questionRegions,solutionRegions=excluded.solutionRegions,sourcePdf=excluded.sourcePdf,sourceFingerprint=excluded.sourceFingerprint,status='draft',updatedAt=CURRENT_TIMESTAMP''',(str(uuid.uuid4()),pid,x['questionNumber'],json.dumps(x['questionRegions'],ensure_ascii=False),json.dumps(x['solutionRegions'],ensure_ascii=False),str(p.relative_to(PROJECT)),a['fingerprint']))
                c.commit(); send_json(self,{'paperId':pid,'maps':[format_map(x) for x in c.execute('SELECT * FROM pdf_question_maps WHERE paperId=? ORDER BY questionNumber',(pid,))],'pageCount':a['pageCount']}); return
            if path=='/api/v1/wrong-questions/export':
                pid=str(data.get('paperId')); sid=str(data.get('studentId')); paper=c.execute('SELECT * FROM papers WHERE id=?',(pid,)).fetchone(); sub=c.execute('SELECT * FROM student_answers WHERE id=?',(data['submissionId'],)).fetchone() if data.get('submissionId') else c.execute('SELECT * FROM student_answers WHERE paperId=? AND studentId=? ORDER BY createdAt DESC LIMIT 1',(pid,sid)).fetchone(); std=js(paper['answers'],[]); act=js(sub['answers'] if sub else '[]',[]); nums=data.get('questionNumbers') or [i+1 for i,x in enumerate(std) if i>=len(act) or str(act[i]).strip().upper()!=str(x.get('answer',x) if isinstance(x,dict) else x).strip().upper()]; nums=sorted(set(int(x) for x in nums)); qs=','.join('?'*len(nums)); maps=[format_map(x) for x in c.execute(f'SELECT * FROM pdf_question_maps WHERE paperId=? AND questionNumber IN ({qs}) ORDER BY questionNumber',(pid,*nums))];
                if len(maps)!=len(nums): raise RuntimeError('仍有错题没有完成 PDF 区域映射，请先自动识别并保存确认')
                UPLOAD_DIR.mkdir(parents=True,exist_ok=True); name=f'wrong_questions_{sid}_{int(time.time()*1000)}.pdf'; out=UPLOAD_DIR/name; run_tool({'command':'export','pdfPath':str(pdf_for(paper)),'outputPath':str(out),'questionNumbers':nums,'maps':maps}); raw=out.read_bytes(); self.send_response(200); self.send_header('Content-Type','application/pdf'); self.send_header('Content-Disposition','attachment; filename="wrong_questions.pdf"'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            if path=='/api/v1/wrong-questions/retry-cards':
                cid=str(uuid.uuid4()); nums=data.get('questionNumbers') or []; c.execute('INSERT INTO wrong_question_retry_cards(id,studentId,sourcePaperId,sourceSubmissionId,questionNumbers) VALUES(?,?,?,?,?)',(cid,str(data.get('studentId')),str(data.get('paperId')),data.get('submissionId'),json.dumps(nums))); c.commit(); send_json(self,{'id':cid,'questionNumbers':nums}); return
            self.send_error(404)
        except Exception as e: send_json(self,{'message':str(e)},500)
if __name__=='__main__':
    print(f'个人错题 PDF 服务已启动：http://localhost:{PORT}/个人错题PDF_双击版.html',flush=True); ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
