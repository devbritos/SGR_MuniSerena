from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as E
from PIL import Image, ImageOps, ImageDraw

out=Path(__file__).parent
assets=out/'assets'; assets.mkdir(exist_ok=True)
ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
with ZipFile(r'C:\Users\HP\Downloads\Informe proyecto.docx') as z:
    rel={x.attrib['Id']:x.attrib['Target'] for x in E.fromstring(z.read('word/_rels/document.xml.rels'))}
    root=E.fromstring(z.read('word/document.xml'))
    lines=[]
    for i,p in enumerate(root.findall('.//w:body/w:p',ns)):
        t=''.join(p.itertext()) if False else ''.join(x.text or '' for x in p.findall('.//w:t',ns))
        imgs=[rel[x.attrib['{'+ns['r']+'}embed']] for x in p.findall('.//a:blip',ns) if '{'+ns['r']+'}embed' in x.attrib]
        if t or imgs: lines.append(f'P{i}: {t}'+(' [IMAGES: '+', '.join(imgs)+']' if imgs else ''))
    for i,tab in enumerate(root.findall('.//w:tbl',ns)):
        lines.append(f'\nTABLE {i}')
        for row in tab.findall('w:tr',ns):
            lines.append(' | '.join(' '.join(x.text or '' for x in cell.findall('.//w:t',ns)) for cell in row.findall('w:tc',ns)))
    (out/'document_text.txt').write_text('\n'.join(lines),encoding='utf-8')
    for name in z.namelist():
        if name.startswith('word/media/'):
            (assets/Path(name).name).write_bytes(z.read(name))
files=[]
for f in assets.iterdir():
    try:
        im=Image.open(f); files.append((f,im.copy().convert('RGB')))
    except Exception: pass
for start in range(0,len(files),16):
    sheet=Image.new('RGB',(1600,1100),'#e7edf2'); d=ImageDraw.Draw(sheet)
    for k,(f,im) in enumerate(files[start:start+16]):
        x=(k%4)*400;y=(k//4)*275
        thumb=ImageOps.contain(im,(390,240))
        sheet.paste(thumb,(x+(400-thumb.width)//2,y+25))
        d.text((x+8,y+6),f'{f.name}  {im.width}x{im.height}',fill='black')
    sheet.save(out/f'contact_{start//16}.jpg')
print(f'{len(files)} images extracted')
