"""Generate original artwork atlases for the six rotating carton faces."""
from cartons import plates,Plate,stocks,chemistry,cream,dark,M,K,B,ROOT
from PIL import Image

def atlas(n):
    front,top,side=plates(n);name,speed,base,ink,accent=stocks[n-1]
    rear=Plate(920,800,cream);rear.rect(0,0,920,132,ink);rear.brand(36,25,1,cream)
    rear.text(616,37,260,55,'135 / 36',cream,K);rear.text(43,178,745,67,name.upper()+'  '+speed,dark,K)
    rear.text(44,278,615,24,'PRISM   /   '+chemistry(n)[1]+'   /   '+chemistry(n)[0],dark,M)
    for i,t in enumerate(['EXPOSE AT BOX SPEED','KEEP COOL AND DRY','PROCESS PROMPTLY']):
        rear.rect(48,361+i*53,10,24,ink);rear.text(74,361+i*53,395,24,t,dark,B)
    rear.code(501,342,370,195,n);rear.rect(0,578,920,28,accent)
    rear.text(44,655,784,40,'PRISM  LABORATORY    /    SERIES   '+str(n).zfill(2),dark,K)
    rear.text(45,728,550,18,'DIGITAL FILM EMULATION   •   35 mm',dark,M)
    out=Image.new('RGB',(1840,1160),base)
    for image,pos in [(front.im,(0,0)),(rear.im,(920,0)),(top.im.resize((920,360)),(0,800)),(side.im.transpose(Image.Transpose.ROTATE_90),(920,800))]:out.paste(image,pos)
    return out

if __name__=='__main__':
    target=ROOT/'boxes'/'faces';target.mkdir(exist_ok=True)
    for n in range(1,25):
        f=target/f'{n}.jpg';atlas(n).save(f,quality=91,subsampling=0,optimize=True)
        with Image.open(f) as picture:assert picture.size==(1840,1160);picture.verify()
    print('24 complete artwork atlases',sum(p.stat().st_size for p in target.glob('*.jpg')))
