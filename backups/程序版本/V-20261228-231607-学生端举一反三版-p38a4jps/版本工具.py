import os,sys,shutil,hashlib,tempfile,json,datetime
from pathlib import Path
here=Path(__file__).resolve().parent
restore=here.name.startswith('V-') and (here/'清单.json').is_file()
base=here.parent if restore else here
root=base.parent.parent
def check(ok,msg):
 if not ok:raise SystemExit(msg)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def allowed(k):
 p=Path(k)
 return '..' not in p.parts and not p.is_absolute() and (k in ['prisma/schema.prisma','package.json','package-lock.json','tsconfig.json','启动答题系统.command'] or (len(p.parts)==1 and p.suffix in ['.html','.js','.py']) or p.parts[0] in ['js','src','dist','.local-start'])
def dest(k):return root.parent/k if k=='启动答题系统.command' else root/k
def save(label):
 v=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('V-%Y%m%d-%H%M%S-')+label+'-',dir=base))
 files=[p for p in root.iterdir() if p.is_file() and allowed(p.name) and p.name!='启动答题系统.command']
 files.append(root/'prisma/schema.prisma')
 for folder in ['js','src','dist','.local-start']:
  files.extend(p for p in (root/folder).rglob('*') if p.is_file() and p.name!='.DS_Store')
 files.append(root.parent/'启动答题系统.command')
 manifest={}
 for p in files:
  k=p.relative_to(root).as_posix() if root in p.parents else p.name
  check(allowed(k) and not p.is_symlink(),'检测到异常文件，备份已暂停')
  out=v/'程序'/k
  out.parent.mkdir(exist_ok=True,parents=True)
  shutil.copy2(p,out)
  manifest[k]=digest(p)
  check(digest(out)==manifest[k],'备份校验失败')
 (v/'清单.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
 shutil.copy2(base/'版本工具.py',v/'版本工具.py')
 cmd=v/'退回此版本.command'
 cmd.write_text('#!/bin/bash\ncd "$(dirname "$0")" || exit 1\nexec /usr/bin/python3 版本工具.py\n')
 cmd.chmod(0o755)
 print('已保存并核对',len(manifest),'个文件',v)
 return v
def rollback():
 import socket
 m=json.loads((here/'清单.json').read_text())
 for k,h in m.items():
  check(allowed(k) and digest(here/'程序'/k)==h,'备份内容有变化，已停止')
  check(not dest(k).is_symlink(),'文件位置已更改，已停止')
 for k in ['prisma/schema.prisma','package-lock.json']:
  check(digest(dest(k))==m[k],'数据结构或运行环境已有变化，请先核对兼容性。未做修改。')
 with socket.socket() as sock:
  check(sock.connect_ex(('127.0.0.1',18002))!=0,'请先关闭答题系统的启动窗口，再双击退回此版本。')
 print('将恢复',here.name,'的程序文件。不会替换学生数据和上传资料。')
 if input('输入 YES 并回车确认，直接回车取消。').strip()!='YES':return
 save('回退前')
 for k,h in m.items():
  p=dest(k)
  if p.is_file() and digest(p)==h:continue
  p.parent.mkdir(parents=True,exist_ok=True)
  with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:tmp=Path(f.name)
  shutil.copy2(here/'程序'/k,tmp)
  check(digest(tmp)==h,'复制失败')
  os.replace(tmp,p)
 print('已恢复，请双击桌面的启动答题系统。')
check((root/'admin.html').is_file() and (root/'prisma/database.db').is_file(),'请保留原有文件夹位置。')
if restore:rollback()
else:save(sys.argv[1] if len(sys.argv)>1 else '手动保存')
