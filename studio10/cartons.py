"""PRISM original film cartons. Run with Pillow 11.3 and numpy on Windows."""
from pathlib import Path
import sys, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np
ROOT=Path(__file__).resolve().parent
OUT=ROOT/'boxes'
OUT.mkdir(exist_ok=True)
FONT=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
B='arialbd'; K='ariblk'; M='consolab'; G='georgiab'; I='impact'
cream='#fff7e2'; dark='#17161a'; gold='#ffbd0b'; white='#f7f6ec'
# emulsion, speed, stock colour, identifying ink, secondary ink
stocks=[('Portrait','160','#ffbf13','#8f203a','#ed6d24'),('Portrait','400','#ffb30a','#723354','#c74768'),('Portrait','800','#ffa715','#552342','#b42d30'),('Golden','200','#ffce13','#b31421','#ff6409'),('Cinema','50D','#151618','#ffce15','#16b3b9'),('Cinema','250D','#1a191b','#ffc10d','#f76623'),('Cinema','500T','#14151b','#ffbe13','#5286ee'),('Vivid','50','#008452','#bb1752','#80cf46'),('Chrome','100','#006a49','#17396d','#00c4ad'),('Fine','100','#f3f1e8','#165b82','#8cbbca'),('Classic','400','#151516','#18a267','#9fd5ac'),('Silver','3200','#28272c','#e74a39','#bfbec0')]
stocks += [
 ('Meadow','400','#e9f1ad','#125847','#84bd45'),
 ('Everyday','200','#ffdb52','#b52e19','#ff8224'),
 ('Neon','800T','#171335','#d52572','#45f5ff'),
 ('Dawn','100','#ffd3ae','#922748','#ff7950'),
 ('Cinema','200T','#191621','#ffc20a','#c28dff'),
 ('Pastel','100','#fce1eb','#524883','#8cd7c9'),
 ('Alpine','100','#124965','#153359','#28cadd'),
 ('Desert','50','#813823','#882520','#f9aa34'),
 ('Infra','400','#231e22','#be163a','#ff513e'),
 ('Report','125','#eeeae1','#29363e','#e58e21'),
 ('Noir','1600','#111115','#484954','#cac8d4'),
 ('Sepia','100','#f2ddb4','#5e3426','#b9854d')]

def chemistry(n):
 if n in (5,6,7,17): return 'ECN-2','MOTION PICTURE'
 if n in (8,9,19,20): return 'E-6','COLOR REVERSAL'
 if n in (10,11,12) or n>=21: return 'B&W','BLACK & WHITE'
 return 'C-41','COLOR NEGATIVE'

class Plate:
 def __init__(self,w,h,c):
  self.im=Image.new('RGB',(w,h),c); self.d=ImageDraw.Draw(self.im)
 def rect(self,x,y,w,h,c): self.d.rectangle((x,y,x+w-1,y+h-1),fill=c)
 def poly(self,pts,c): self.d.polygon(pts,c)
 def text(self,x,y,w,h,s,c,f=B):
  # Measure actual ink, not the font em box. All dimensions in plate pixels.
  font=ImageFont.truetype(str(FONT/(f+'.ttf')),max(60,int(h*1.45)))
  a,b,r,t=font.getbbox(s); mask=Image.new('L',(r-a,t-b)); ImageDraw.Draw(mask).text((-a,-b),s,font=font,fill=255)
  assert 0<=x<=self.im.width-w and 0<=y<=self.im.height-h,(x,y,w,h,s)
  self.im.paste(c,(x,y,x+w,y+h),mask.crop(mask.getbbox()).resize((w,h),Image.Resampling.LANCZOS))
 def brand(self,x,y,k,c):
  for j in range(3):
   u=x+j*22*k; self.poly([(u,y+58*k),(u+31*k,y),(u+47*k,y),(u+16*k,y+58*k)],c)
  self.text(x+103*k,y,260*k,58*k,'PRISM',c,K)
 def code(self,x,y,w,h,n):
  self.rect(x,y,w,h,white); rng=np.random.default_rng(n+152)
  u=x+10
  while u<x+w-15:
   z=int(rng.choice([2,2,3,4,6,8])); self.rect(u,y+8,z,h-36,dark); u+=z+int(rng.choice([2,3,4,6]))
  self.text(x+12,y+h-22,w-24,15,f'DX  135  {n:02d}  036',dark,M)

def plates(n):
 name,s,base,ink,accent=stocks[n-1]; p=Plate(920,800,base); t=p.text; r=p.rect
 light=n in (5,6,7,8,9,11,12,15,17,19,20,21,23); fg=white if light else dark
 process,desc=chemistry(n)
 if n in (13,14,15,16,18):
  main=accent if n==15 else ink
  p.brand(45,44,1,main); t(600,59,264,29,'TUNGSTEN  3200K' if n==15 else 'DAYLIGHT  5500K',fg,M)
  t(43,155,565,112,name.upper() if n in (14,15) else name,main,K if n in (14,15) else G)
  if n==13:
   for j in range(3):
    u=645+75*j; y=180-25*j
    p.d.chord((u,y,u+70,y+120),90,270,ink);p.d.chord((u,y-30,u+70,y+90),270,90,accent)
  elif n==14:
   for j,c in enumerate((white,accent,ink)):
    u=630+66*j;p.poly([(u,278),(u+72,143),(u+127,143),(u+55,278)],c)
  elif n==15:
   for j in range(5):
    u=630+j*37;p.d.line([(u,275),(u+64,207),(u+19,207),(u+83,139)],accent if j%2 else ink,12)
  elif n==16:
   p.d.ellipse((674,126,846,298),accent)
   for j in range(5):r(664,212+j*17,190,4+j*2,base)
  else:
   for j,c in enumerate((accent,cream,'#ed94aa',ink)):
    u=650+j*27;p.d.arc((u,135+j*15,u+146,281+j*15),180,360,c,22);r(u,208+j*15,22,75-j*15,c)
  r(0,309,920,10,accent);r(0,325,920,4,ink)
  t(45,376,138,53,'ISO',main,K);t(45,461,138,24,'35 mm',fg,M)
  for j in range(3): r(45,537+j*36,138,27,(ink,accent,fg)[j])
  t(218,365,651,284,s,main,I if n==15 else K)
 elif n<=3:
  p.brand(46,47,1,'#ac1827'); t(584,52,283,23,'PROFESSIONAL',ink,K); t(651,87,216,16,'COLOR NEGATIVE',ink,M)
  r(0,152,920,165,ink); r(0,321,920,17,accent); r(0,341,920,6,cream)
  t(45,183,572,101,'PORTRAIT',cream,K)
  for j in range(n): p.poly([(839-39*j,152),(873-39*j,152),(806-39*j,317),(772-39*j,317)],accent)
  t(36,378,617,270,s,ink,K); t(704,406,141,45,'ISO',ink,K); r(706,476,148,4,ink)
  t(707,501,141,31,'DAYLIGHT',ink,B); t(710,562,139,53,'36',ink,K)
 elif n==4:
  p.brand(46,44,1,ink); t(650,59,218,32,'COLOR PRINT',ink)
  for j,c in enumerate([cream,accent,ink]):
   y=316+j*22; p.poly([(0,y+106),(920,y-20),(920,y+9),(0,y+135)],c)
  t(52,170,696,130,'Golden',dark,G); t(352,481,508,181,s,ink,K); t(101,591,170,58,'ISO',dark,K)
 elif process=='ECN-2':
  r(0,0,920,146,ink); p.brand(43,44,1,dark); t(594,47,279,53,'CINEMA',dark,K)
  r(0,157,920,8,ink); r(0,187,920,63,accent)
  for j in range(13): p.d.rounded_rectangle((16+70*j,199,54+70*j,237),6,fill=base)
  t(42,284,294,28,'MOTION PICTURE',white,B); t(598,284,273,28,'TUNGSTEN  3200K' if s.endswith('T') else 'DAYLIGHT  5500K',accent,B)
  t(34,352,844,301,s,ink,I); t(396,284,128,28,'EI / ISO',white,M)
 elif n in (19,20):
  p.brand(45,46,1,white);t(568,58,302,30,'PROFESSIONAL',white,K)
  r(0,149,920,532,white);t(46,208,497,108,name.upper(),ink,K)
  if n==19:
   p.poly([(557,322),(672,186),(790,322)],accent);p.poly([(644,322),(776,161),(920,322)],ink)
   p.poly([(734,213),(776,161),(823,214),(783,199),(772,219),(762,201)],white)
  else:
   p.d.ellipse((684,168,823,307),accent)
   for j,c in enumerate((ink,accent,base)):
    y=252+23*j;p.poly([(562,y+37),(680,y),(788,y+18),(920,y-19),(920,345),(562,345)],c)
  r(0,337,920,12,accent);t(48,411,166,57,'ISO',ink,K);t(49,511,166,24,'DAYLIGHT',ink,M)
  t(265,384,603,251,s,dark,K)
 elif n<=9:
  p.brand(45,46,1,white); t(565,59,304,29,'PROFESSIONAL',white,K)
  for j,c in enumerate([accent,ink,white]):
   y=155+j*21;p.poly([(0,y+68),(920,y-42),(920,675-j*18),(0,688-j*18)],c)
  t(50,281,611 if n==8 else 787,119,name.upper(),ink,K)
  t(66,461,201,69,'ISO',base,K); t(65,553,210,25,'DAYLIGHT',dark,M); t(366,429,489,189,s,dark,K)
 else:
  p.brand(44,44,1,fg); t(616,53,248,33,'INFRARED' if n==21 else 'PAN FILM',fg,K)
  r(0,148,920,144,ink); t(44,175,574,91,name.upper(),white,G if n==24 else K)
  if n==21:
   for j in range(5):p.d.ellipse((700+j*12,160+j*12,820-j*12,280-j*12),outline=white,width=5)
  elif n==22:
   for j in range(6):r(675,164+j*20,147+40*(j%2),10,white)
  elif n==23:
   for j in range(6):
    u=650+34*j;p.poly([(u,291),(u+54,148),(u+72,148),(u+18,291)],white if j%2 else base)
  elif n==24:
   for j in range(4):p.d.rectangle((681+j*12,164+j*12,862-j*12,276-j*12),outline=cream,width=4)
  else:
   for j in range(6): r(703+29*j,148,6+j*3,144,base)
  r(0,305,920,5,accent); t(43,352,153,55,'ISO',fg,K)
  for j in range(8):r(46,444+j*26,145,19,'#'+('%02x'%(30+j*28))*3)
  t(225,343,647,305,s,fg,I if n in (12,23) else K)
 if process=='C-41': footer,fc=ink,cream
 elif process=='B&W': footer,fc=fg,base
 else: footer,fc=base,white
 r(0,691,920,109,footer); r(0,690,920,4,accent)
 t(44,722,226,47,'135-36',fc,K); t(326,720,262,21,desc,fc,B); t(327,753,252,14,'35 mm   /   36 EXPOSURES',fc,M)
 t(628,732,111,29,process,fc,B); p.d.rounded_rectangle((771,716,872,773),7,outline=fc,width=3);t(784,728,75,33,'DX',fc,K)
 top=Plate(920,270,base); top.brand(47,86,1,fg); top.text(503,83,372,62,name.upper()+' '+s,fg,K); top.rect(0,207,920,15,ink); top.rect(0,229,920,6,accent)
 side=Plate(360,800,base); side.text(36,48,283,59,'PRISM',fg,K); side.rect(0,148,360,158,ink);side.text(23,186,311,74,s,dark if process=='ECN-2' else white,K);side.rect(0,316,360,15,accent)
 side.text(34,376,296,37,name.upper(),fg,K);side.text(36,437,284,22,desc,fg); side.text(36,491,282,26,'135-36   /   '+process,fg,M); side.code(24,557,311,146,n);side.text(42,732,270,21,'LOT  P35-'+str(2600+n)+'  A',fg,M)
 return p,top,side

def render(n):
 front,top,side=plates(n); size=(1150,1000); out=Image.new('RGBA',size); rng=np.random.default_rng(210+n)
 for blur,alpha,dy in [(17,62,9),(5,90,4)]:
  shade=Image.new('L',size); ImageDraw.Draw(shade).polygon([(57,883+dy),(965,923+dy),(1102,848+dy),(240,828+dy)],alpha)
  shadow=Image.new('RGBA',size,(27,16,12)); shadow.putalpha(shade.filter(ImageFilter.GaussianBlur(blur)));out=Image.alpha_composite(out,shadow)
 a=(47,100); b=(967,137); c=(1096,60); d=(176,23); e=(47,890); f=(967,927); g=(1096,850)
 for plate,org,right,bottom,level in [(top,a,b,d,1.05),(side,b,c,f,.66),(front,a,b,e,1.)]:
  w,h=plate.im.size; y,x=np.mgrid[:h,:w].astype(np.float32); x/=w;y/=h
  gain=level*(1.035-.067*x-.045*y+.038*np.exp(-((x+.38*y-.25)/.36)**2))
  noise=rng.normal(0,3,(h,w))+rng.normal(0,.55,(h,1)); pix=np.array(plate.im)*gain[:,:,None]+noise[:,:,None]+(10 if plate is top else 0)
  img=Image.fromarray(np.uint8(np.clip(pix,0,255))).convert('RGBA'); o=np.array(org); m=np.eye(3); m[:2,:]=np.stack(((np.array(right)-o)/w,(np.array(bottom)-o)/h,o),axis=1)
  layer=img.transform(size,Image.Transform.AFFINE,np.linalg.inv(m)[:2].flatten(),Image.Resampling.BICUBIC);out.alpha_composite(layer)
 # Creased board, compressed folds and lid tuck seam
 draw=ImageDraw.Draw(out); edges=Image.new('RGBA',size); z=ImageDraw.Draw(edges)
 def line(v,col,width=1):z.line(v,col,width,joint='curve')
 line([e,a,d,c,g,f,e],(35,18,7,102),2);line([a,b,f],(45,23,11,68),5);line([a,b,f],(255,248,212,148),2);line([b,c],(255,249,228,104),2)
 line([(51,103),(51,886),(963,923)],(255,254,233,75),2);line([(971,139),(971,920)],(0,0,0,60),3)
 line([(65,89),(980,126),(1092,61)],(42,21,10,108),2);line([(65,87),(980,124)],(255,255,245,124))
 line([(1079,77),(1079,854),(971,919)],(20,13,10,124),3);line([(1082,76),(1082,854)],(255,255,232,68),2)
 for u,v in [a,b,c,d,e,f,g]:
  z.ellipse((u-2,v-2,u+2,v+2),fill=(240,224,197,135))
 for j in range(110):
  u=int(rng.integers(55,948));v=int(100+(u-47)*37/920);line([(u,v),(u+int(rng.integers(1,9)),v)],(255,249,220,172))
 out.alpha_composite(edges); return out

def verify(n):
 with Image.open(OUT/f'{n}.png') as im:
  assert im.mode=='RGBA' and im.size==(1150,1000); a=im.getchannel('A');l,t,r,b=a.getbbox();assert min(l,t,1150-r,1000-b)>0
  assert a.crop((60,150,950,880)).getextrema()==(255,255)
  small=im.resize((110,96),Image.Resampling.LANCZOS);assert small.getchannel('A').getextrema()==(0,255)
  x,y,w,h=([(36,378,617,270)]*3+[(352,481,508,181)]+[(34,352,844,301)]*3+[(366,429,489,189)]*2+[(225,343,647,305)]*3)[n-1] if n<=12 else {'C-41':(218,365,651,284),'ECN-2':(34,352,844,301),'E-6':(265,384,603,251),'B&W':(225,343,647,305)}[chemistry(n)[0]]
  x0=int((47+x)*110/1150);y0=int((100+y*.9875+x*37/920)*.096)
  roi=small.convert('L').crop((x0,y0,x0+round(w*110/1150),y0+round(h*.0948)))
  contrast=int(np.ptp(np.asarray(roi))); assert contrast>95
  print(n,stocks[n-1][:2],im.size,im.mode,'bounds',a.getbbox(),'110px ISO region',roi.size,'contrast',contrast)

def catalogue():
 page=Plate(2760,4360,'#edeae2');t=page.text;r=page.rect
 page.brand(110,93,2,dark);t(905,93,665,111,'Film Library',dark,G)
 t(2240,103,403,36,'35 mm  /  135-36',dark,M); t(2240,167,402,26,'EMULSION INDEX    01-24',dark,M)
 r(110,267,2540,4,dark)
 for j,(name,s,base,ink,accent) in enumerate(stocks):
  x=110+j%4*650; y=327+j//4*653
  with Image.open(OUT/f'{j+1}.png') as src:
   im=src.resize((575,500),Image.Resampling.LANCZOS);page.im.paste(im,(x+7,y),im)
  r(x+28,y+519,48,8,ink); t(x+28,y+544,48,29,f'{j+1:02d}',dark,M)
  label=name+' '+s;t(x+109,y+536,min(340,round(ImageFont.truetype(str(FONT/'arialbd.ttf'),51).getlength(label))),38,label,dark,B)
  t(x+471,y+545,87,24,chemistry(j+1)[0],dark,M)
 r(110,4230,2540,3,dark);t(110,4270,690,22,'PRISM   /   PHOTOGRAPHIC FILM COLLECTION',dark,M)
 for i,(_,_,base,ink,accent) in enumerate(stocks):
  r(1220+60*i,4268,50,28,accent)
 path=ROOT.parent/'FilmBoxes24.png';page.im.save(path)
 with Image.open(path) as check:
  check.load();assert check.size==(2760,4360);print(path,check.size,check.mode)
if __name__=='__main__':
 for n in ([13] if '--proof' in sys.argv else range(1,25)):
  if n>=13: render(n).save(OUT/f'{n}.png')
  verify(n)
 if '--proof' not in sys.argv: catalogue()
