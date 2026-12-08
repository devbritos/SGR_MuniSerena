import build_presentation as b
from pptx.util import Inches
from PIL import Image
from pathlib import Path
import hashlib

original=list(b.prs.slides)[:27]
# Replace all uses of the original system screenshots, retaining original UML.
mapping={hashlib.sha256((b.ASSETS/n).read_bytes()).hexdigest():v for n,v in [('image15.png','activities'),('image16.png','agenda'),('image17.png','goals')]}
for s in original:
    for sh in list(s.shapes):
        if sh.shape_type==13:
            key=hashlib.sha256(sh.image.blob).hexdigest()
            if key in mapping:
                path=b.ASSETS/'current'/(mapping[key]+'.png')
                x,y,w,h=[v/914400 for v in (sh.left,sh.top,sh.width,sh.height)]
                b.pic(s,'current/'+mapping[key]+'.png',x,y,w,h)
                sh._element.getparent().remove(sh._element)
        if sh.has_text_frame:
            replacements={
                'Informe proyecto.docx · elaboración a partir del informe y sus figuras':'Informe proyecto.docx · diagramas originales · pantallas del código actual con datos de demostración',
                'Captura de actividades + diagrama G2':'Pantalla actual de actividades + diagrama G2',
                'Captura de agenda + diagrama G3':'Pantalla actual de agenda + diagrama G3',
                'Captura de ponderaciones + G8/G9':'Pantalla actual de metas + G8/G9',
                'Diagrama G1; sin captura de inicio de sesión':'Diagrama G1 + pantalla actual de acceso',
                'Diagrama G4/G5; indicador del tubo':'Diagrama G4/G5 + pantalla actual del semáforo',
                'Diagrama G6/G7; estado en actividades':'Diagrama G6/G7 + pantalla actual de evidencias',
                'Código: LoginRequiredMixin y control por roles · no hay captura del login en el Word.':'RF-01: acceso mediante credenciales y permisos por rol; pantalla actual a continuación.',
                'El Word aporta el diagrama y las fichas; no contiene capturas de validación ni de exportación.':'Validación: pantalla actual de evidencias · Exportación PDF/Excel: alcance documentado por verificar.',
                'Flujo documentado y relacionado con G2/G6 · el Word no incluye capturas específicas de atención o carga.':'Flujo documentado en G2/G6, acompañado por pantallas actuales de atención ciudadana y evidencias.',
                'Tres pantallas documentadas: Actividades → Tubo de trabajo → Ponderaciones por cargo.':'Pantallas actuales: acceso, actividades, atención, agenda, evidencias, metas y semáforo.',
                'El informe es la fuente principal de requisitos, diagramas, planificación y capturas.':'Informe: requisitos, diagramas y planificación · Repositorio actual: pantallas con datos de demostración.',
                'Secciones 2.4–2.8, 3 y 4: requisitos, historias, Scrum, UML y figuras del prototipo.':'Secciones 2.4–2.8, 3 y 4: requisitos, historias, Scrum y diagramas UML originales.',
                'Ponderaciones: botones de nueva meta y período.':'Metas por cargo: nueva meta, períodos e indicadores.',
                'Ponderaciones por cargo':'Metas y ponderaciones por cargo',
                'La alerta demuestra detección de una configuración incompleta; falta comprobar el bloqueo exigido por CU-9.1.':'La configuración actual organiza períodos, indicadores y metas por cargo.',
            }
            for old,new in replacements.items():
                if old in sh.text:
                    for p in sh.text_frame.paragraphs:
                        for r in p.runs:r.text=r.text.replace(old,new)

def screenshot(title,key,link,explanation):
    s=b.slide(title,'SISTEMA ACTUAL · CAPTURA DEL PROTOTIPO',sub=link,source='Código actual del proyecto · entorno local aislado · datos de demostración')
    b.pic(s,'current/'+key+'.png',.55,1.98,9.2,4.85)
    b.txt(s,10.0,2.2,2.7,4.3,explanation,17,b.INK)
    b.note(s,'Captura real del código actual del repositorio, ejecutado en un entorno local aislado con SQLite y datos de demostración generados por los comandos del proyecto. No son datos ni métricas de producción. '+link+'. '+explanation)
    return s
screens={
6:screenshot('En el sistema · Inicio de sesión','login','RF-01 → CU-1.1','Credenciales de acceso.\n\nRecuperación de contraseña.\n\nIngreso a funciones según el rol.'),
8:screenshot('En el sistema · Actividades diarias','activities','RF-05, RF-07, RF-09 y RF-11 → CU-2.1 / CU-6.1','Nueva actividad.\n\nFiltros y búsqueda.\n\nÍtem, responsable y cantidad.\n\nEstado de validación.'),
9:screenshot('En el sistema · Atención ciudadana','attention','RF-06 → CU-2.3 · Relación con catálogo CU-9.3','Registro de atenciones.\n\nConsulta y seguimiento.\n\nTipos y subatenciones disponibles en el menú.'),
11:screenshot('En el sistema · Agenda colectiva','agenda','RF-12, RF-13, RF-14, RF-15 y RF-16 → CU-3.1 / 3.2 / 3.3','Nuevo compromiso.\n\nFiltros de consulta.\n\nResponsables y fechas.\n\nEstados e indicadores del tubo.'),
12:screenshot('En el sistema · Semáforo de gestión','semaforo','RF-08, RF-17, RF-18 y RF-19 → CU-4.1 / CU-5.1 / CU-5.2','Selección de período.\n\nConsulta por delegación.\n\nAvance y estado de cumplimiento.\n\nEscenario de demostración.'),
13:screenshot('En el sistema · Evidencias','evidence','RF-10 y RF-11 → CU-2.2 / CU-6.1','Listado de respaldos.\n\nActividad y funcionario asociados.\n\nEstados de revisión.\n\nFiltros para localizar evidencias.'),
14:screenshot('En el sistema · Funcionarios','users','RF-02 → CU-8.1','Gestión de funcionarios.\n\nDatos de cargo y delegación.\n\nAcceso a edición y administración según permisos.'),
15:screenshot('En el sistema · Metas y ponderaciones','goals','RF-03 y RF-04 → CU-9.1 / CU-9.2','1. Períodos.\n2. Indicadores.\n3. Metas por cargo.\n\nNueva meta y filtros.\n\nConfiguración del modelo de evaluación.')}

groups={6:('Acceso y seguridad',[1]),7:('Registro de actividades y atenciones',[5,6,7,9,10]),10:('Compromisos y agenda colectiva',[12,13,14,15]),12:('Medición del cumplimiento',[8,16,17,18,19,20]),13:('Verificación e informes',[11,21,22]),14:('Administración y configuración',[2,3,4])}
reqslides={}
for before,(topic,ids) in groups.items():
    s=b.slide('Requerimientos · '+topic,'REQUISITOS DEL TEMA',sub='Texto original del informe → casos de uso → pantallas actuales en las siguientes diapositivas.')
    rows=[(b.req[i-1][0],b.req[i-1][2],b.cu[i]) for i in ids]
    b.table(s,['Código','Requerimiento funcional del informe','Caso de uso'],rows,[1.1,8.9,2.22],row_h=[.72 if len(r[1])<135 else .83 for r in rows],size=13)
    b.note(s,'Requisitos funcionales originales agrupados por tema, manteniendo la redacción y la numeración RF del Word. Se presentan antes de los diagramas y las pantallas correspondientes.')
    reqslides[before]=s

ordered=[]
for i,s in enumerate(original,1):
    if i in reqslides:ordered.append(reqslides[i])
    if i in (8,11,15):ordered.append(screens[i])
    else:
        ordered.append(s)
        if i in screens:ordered.append(screens[i])
# Use an explicit thematic order; remove the former appendix.
lst=b.prs.slides._sldIdLst
by_id={e.id:e for e in list(lst)}
ordered_elements=[by_id[s.slide_id] for s in ordered]
for e in list(lst):lst.remove(e)
for n,(s,element) in enumerate(zip(ordered,ordered_elements),1):
    lst.append(element)
    for sh in s.shapes:
        if sh.has_text_frame and sh.text.isdigit() and sh.left>Inches(12):
            sh.text_frame.paragraphs[0].runs[0].text=f'{n:02}'
all_text='\n'.join(sh.text for s in ordered for sh in s.shapes if sh.has_text_frame)
for r in b.req:assert r[2] in all_text,r[0]
path=b.OUT/'Sistema_de_Gestion_Municipalidad_La_Serena.pptx'
b.prs.save(path)
print('REVISED:',len(ordered),'slides; 22 literal RF grouped by theme; 8 current screens; original diagrams preserved.')
