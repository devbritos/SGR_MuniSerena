from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree

root=Path(__file__).resolve().parent.parent
src=root/'Presentacion_Municipalidad_Actualizada.pptx'
dst=root/'Presentacion_Municipalidad_Colores_Proyecto.pptx'
# Palette taken from templates/base.html. Screenshots remain untouched.
palette={
 '17324D':'7A2021', '8D2D35':'AD0000', 'B68C45':'D4AF37',
 'F5F7FA':'F8F9FA', '24374A':'343A40', '5B6B7A':'5F6872',
 'DEE5EC':'E9ECEF', 'EBF0F5':'FFF1F1', 'F2E8EA':'FFF1F1',
 '226A53':'7A2021', '936321':'805400',
}
ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
modified=0
with ZipFile(src) as zin, ZipFile(dst,'w',ZIP_DEFLATED) as zout:
    for info in zin.infolist():
        content=zin.read(info.filename)
        if info.filename.endswith('.xml'):
            doc=etree.fromstring(content)
            for element in doc.findall('.//a:srgbClr',ns):
                value=element.get('val','').upper()
                if value in palette:
                    element.set('val',palette[value]);modified+=1
            content=etree.tostring(doc,xml_declaration=True,encoding='UTF-8',standalone=True)
        zout.writestr(info,content)
with ZipFile(src) as a, ZipFile(dst) as b:
    for name in a.namelist():
        if name.startswith('ppt/media/'):
            assert a.read(name)==b.read(name)
    texts=lambda z:[etree.fromstring(z.read(n)).xpath('//*[local-name()="t"]/text()') for n in z.namelist() if n.startswith('ppt/slides/') and n.endswith('.xml')]
    assert texts(a)==texts(b)
(root/'entregables'/'Sistema_de_Gestion_Municipalidad_La_Serena.pptx').write_bytes(dst.read_bytes())
print(f'Updated {modified} color values; text and images unchanged. File: {dst}')
