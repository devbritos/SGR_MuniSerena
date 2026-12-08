from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
p=Path(__file__).parent
files=sorted((p/'rendered').glob('*.PNG'), key=lambda f:int(''.join(c for c in f.stem if c.isdigit())))
for start in range(0,len(files),8):
    sh=Image.new('RGB',(1600,1000),'#d5dce4');d=ImageDraw.Draw(sh)
    for i,f in enumerate(files[start:start+8]):
        x=(i%2)*800;y=(i//2)*250
        im=ImageOps.contain(Image.open(f),(780,219))
        sh.paste(im,(x+10,y+26));d.text((x+12,y+8),f.stem,fill='black')
    sh.save(p/f'slides_contact_{start//8}.jpg')
print(f'{len(files)} rendered slides')
