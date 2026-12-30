from pathlib import Path
import json,sys
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
folder=Path(sys.argv[1]);store=Path(sys.argv[2]);task=json.load(open(folder/'task.json'))
def render(side):
 c=Canvas(str(folder/(side+'.pdf')),pagesize=A4)
 W,H=A4
 for j,row in enumerate(task['questions']):
  for k,(page,x,y,r,b) in enumerate(row[side]):
   with Image.open(store/row['id']/(str(page)+'.jpg')) as src:
    w,h=src.size
    im=src.crop((round(x*w),round(y*h),round(r*w),round(b*h)))
   path=folder/f'{side}-{j}-{k}.png';im.save(path)
   c.setFont('STSong-Light',14)
   c.drawString(32,H-40,('举一反三练习' if side=='q' else '教师参考解析')+'    第 '+str(j+1)+' 题'+('（续）' if k else ''))
   src='出处  '+row['name']+'  ·  原第 '+str(row['key'])+' 题  ·  第 '+str(page)+' 页'
   c.setFont('STSong-Light',min(10,(W-64)/max(1,pdfmetrics.stringWidth(src,'STSong-Light',1))))
   c.drawString(32,H-56,src)
   ratio=min((W-60)/im.width,(H-100)/im.height,1.2)
   c.drawImage(str(path),30,H-64-im.height*ratio,im.width*ratio,im.height*ratio)
   c.showPage()
 c.save()
for side in ['q','a']:render(side)
