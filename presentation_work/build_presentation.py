from pathlib import Path
from zipfile import ZipFile
import xml.etree.ElementTree as ET
from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

ROOT=Path(__file__).resolve().parent
ASSETS=ROOT/'assets'
OUT=ROOT.parent/'entregables'
OUT.mkdir(exist_ok=True)
prs=Presentation(); prs.slide_width=Inches(13.333333); prs.slide_height=Inches(7.5)
NAVY='17324D'; RED='8D2D35'; GOLD='B68C45'; BG='F5F7FA'; INK='24374A'; GRAY='5B6B7A'; WHITE='FFFFFF'; LINE='DEE5EC'; GREEN='226A53'; AMBER='936321'
slides=[]; bounds=[]
def color(s): return RGBColor.from_string(s)
def rect(s,x,y,w,h,fill=WHITE,line=None,radius=False):
    sh=s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb=color(fill)
    if line: sh.line.color.rgb=color(line)
    else: sh.line.fill.background()
    return sh
def txt(s,x,y,w,h,text,size=18,fg=INK,bold=False,font='Aptos',align=None):
    sh=s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf=sh.text_frame; tf.clear(); tf.word_wrap=True
    tf.margin_left=0;tf.margin_right=0;tf.margin_top=0;tf.margin_bottom=0
    for i,line in enumerate(text.split('\n')):
        p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
        p.text=line;p.font.name=font;p.font.size=Pt(size);p.font.bold=bold;p.font.color.rgb=color(fg)
        p.space_after=Pt(6)
        if align is not None:p.alignment=align
    bounds.append((len(slides),x,y,w,h,text[:60]))
    return sh
def note(s,text):s.notes_slide.notes_text_frame.text=text
def slide(title,section='PROTOTIPO Y REQUERIMIENTOS',sub=None,source='Informe proyecto.docx · elaboración a partir del informe y sus figuras'):
    s=prs.slides.add_slide(prs.slide_layouts[6]);slides.append(s)
    s.background.fill.solid();s.background.fill.fore_color.rgb=color(BG)
    rect(s,0,0,13.333,.09,RED);txt(s,.55,.27,11,.28,section,11,RED,True)
    txt(s,.55,.78,12.2,.7,title,29,NAVY,True)
    if sub: txt(s,.55,1.49,12.15,.46,sub,14,GRAY)
    rect(s,.55,6.99,12.22,.012,LINE)
    txt(s,.55,7.12,11.6,.18,source,8.5,GRAY)
    txt(s,12.25,7.06,.5,.27,f'{len(slides):02}',11,RED,True,align=PP_ALIGN.RIGHT)
    return s
def label(s,x,y,w,text,fg=RED,fill='F2E8EA'):
    rect(s,x,y,w,.31,fill,radius=True);txt(s,x+.1,y+.035,w-.2,.25,text,10,fg,True)
def card(s,x,y,w,h,title,body,accent=RED,size=18):
    rect(s,x,y,w,h,WHITE,LINE,True);rect(s,x,y,.045,h,accent)
    compact=h<=1.5
    txt(s,x+.21,y+.16 if compact else y+.2,w-.42,.38 if compact else .48,title,15 if compact else 19,accent,True)
    txt(s,x+.21,y+.63 if compact else y+.83,w-.42,h-.69 if compact else h-.95,body,size,INK)
def band(s,text,y=6.35,fill=NAVY):
    rect(s,.55,y,12.22,.43,fill,radius=True);txt(s,.72,y+.09,11.9,.28,text,12,WHITE)
def pic(s,name,x,y,w,h,crop=None):
    path=ASSETS/name
    if crop:
        dest=ASSETS/(path.stem+'_crop.png');Image.open(path).crop(crop).save(dest);path=dest
    with Image.open(path) as im:iw,ih=im.size
    scale=min(w/iw,h/ih);pw=iw*scale;ph=ih*scale
    return s.shapes.add_picture(str(path), Inches(x+(w-pw)/2), Inches(y+(h-ph)/2),width=Inches(pw),height=Inches(ph))
def table(s,headers,rows,widths,x=.55,y=2.0,row_h=.55,size=14):
    cx=x
    for h,w in zip(headers,widths):
        rect(s,cx,y,w,.42,NAVY);txt(s,cx+.1,y+.085,w-.2,.3,h,11.5,WHITE,True);cx+=w
    yy=y+.42
    for i,row in enumerate(rows):
        hh=row_h[i] if isinstance(row_h,list) else row_h
        cx=x
        for j,(v,w) in enumerate(zip(row,widths)):
            rect(s,cx,yy,w,hh,WHITE if i%2==0 else 'EBF0F5')
            txt(s,cx+.1,yy+.1,w-.2,hh-.13,str(v),size,RED if j==0 else INK,j==0)
            cx+=w
        yy+=hh
    return yy
def steps(s,items,y=2.2):
    width=12.22/len(items)
    for i,(title,body) in enumerate(items):
        x=.55+i*width
        rect(s,x,y,width-.14,2.45,WHITE,LINE,True)
        txt(s,x+.18,y+.16,.6,.55,f'{i+1:02}',26,GOLD,True)
        txt(s,x+.18,y+.86,width-.5,.58,title,19,NAVY,True)
        txt(s,x+.18,y+1.55,width-.5,.8,body,14,GRAY)

# 01
s=slide('','PRESENTACIÓN DE PROYECTO',source='Ingeniería de Software · Alan Rodríguez y Lukas Villagra')
rect(s,0,.09,4.05,6.9,NAVY)
txt(s,.6,.7,2.9,.6,'SGR',30,WHITE,True)
txt(s,.6,1.4,2.8,1.5,'Seguimiento de\nGestión por\nResultados',23,WHITE)
rect(s,.6,3.25,.8,.055,GOLD)
txt(s,.6,3.65,2.85,1.4,'Delegación Rural\nMunicipalidad de\nLa Serena',20,WHITE)
txt(s,4.65,1.0,7.9,1.75,'Sistema de Gestión\nMunicipalidad La Serena',34,NAVY,True)
txt(s,4.68,3.05,7.4,.9,'Requerimientos, metodología, calidad,\nseguridad y casos de uso en el prototipo',20,GRAY)
txt(s,4.68,4.52,7.4,.55,'Alan Rodríguez  ·  Lukas Villagra',23,RED,True)
txt(s,4.68,5.34,7.4,.9,'Asignatura: Ingeniería de Software\nProfesor: Francisco Caiceo',19,INK)
note(s,'Presentación basada en Informe proyecto.docx. Los nombres de los integrantes y del profesor se ajustan a lo solicitado por el usuario. Las capturas son las incluidas en el Word, sin simular pantallas adicionales.')
# 02
s=slide('Los cinco puntos de la evaluación','RUTA DE LA PRESENTACIÓN')
table(s,['Punto solicitado','Cómo se presenta'],[
('1. Requerimientos funcionales y no funcionales','RF y RNF identificados; reglas de negocio y criterios de verificación.'),
('2. Metodología tradicional y/o Scrum','Selección de Scrum, backlog, seis sprints y ejemplo de aplicación.'),
('3. Estándares de calidad','Modelo ISO/IEC 25010, trazabilidad y definición de terminado.'),
('4. Estándares de seguridad','Controles del código, referencia OWASP ASVS y verificaciones pendientes.'),
('5. Casos de uso reflejados en el prototipo','Diagramas originales junto a pantallas y relaciones CU → RF → interfaz.')],[5.0,7.22],row_h=.77,size=16)
note(s,'La evidencia se distingue de forma explícita: una captura demuestra elementos visibles, el código permite identificar controles y el informe documenta objetivos o flujos. Ninguna de estas fuentes reemplaza una prueba de aceptación ejecutada.')
# 03
s=slide('De la matriz de planillas a una gestión centralizada','CONTEXTO Y ALCANCE')
card(s,.55,2.05,3.95,3.45,'Situación inicial','Registro manual en planillas.\nSeguimiento disperso de actividades, compromisos y verificadores.',size=19)
card(s,4.7,2.05,3.95,3.45,'Respuesta del sistema','Aplicación web para registrar, consultar, validar evidencias y medir la gestión de la delegación.',accent=NAVY,size=19)
card(s,8.85,2.05,3.92,3.45,'Resultado esperado','Información trazable por funcionario y período; apoyo al control y a los informes municipales.',accent=GREEN,size=19)
band(s,'Alcance: aplicación web responsive · sin integración con otros sistemas ni aplicación móvil nativa.')
note(s,'Fuente: secciones 1.1 a 1.4 del informe. El sistema conserva la lógica municipal de metas, ponderadores, verificadores y tubo de trabajo. Se habla de beneficios esperados, sin atribuir mediciones de impacto no documentadas.')
# 04
s=slide('Actores y casos de uso del sistema','CASOS DE USO · VISIÓN GENERAL',sub='Nueve casos de uso generales y 18 casos de uso específicos conservan la numeración del Word.')
pic(s,'image2.png',.55,2.0,4.4,4.76)
card(s,5.2,2.05,7.55,1.35,'Funcionario','G1 Acceso · G2 Actividades · G3 Tubo · G4 Cumplimiento personal',size=15)
card(s,5.2,3.55,7.55,1.35,'Delegado','G3 Tubo · G5 Monitoreo · G6 Evidencias · G7 Informes',accent=NAVY,size=15)
card(s,5.2,5.05,7.55,1.35,'Administrador','G8 Usuarios y cargos · G9 Parámetros; acceso mediante G1',accent=GREEN,size=15)
note(s,'Figura 2 y tabla 24 del Word. Los casos específicos son 1+3+3+1+3+1+2+1+3=18. Gestor Social es una especialización del Funcionario. La visibilidad real de cada función depende de los permisos de la cuenta, no solo del menú mostrado en una captura de administrador.')
# 05
s=slide('Trazabilidad entre requisitos, casos de uso y pantallas',sub='Los códigos originales permiten identificar cada función durante la demostración.')
table(s,['Grupo','Requisitos del Word','Casos de uso','Evidencia en el Word'],[
('Acceso','RF-01','CU-1.1','Diagrama G1; sin captura de inicio de sesión'),
('Gestión diaria','RF-05, 06, 07, 09, 10','CU-2.1 a CU-2.3','Captura de actividades + diagrama G2'),
('Tubo de trabajo','RF-12 a RF-15','CU-3.1 a CU-3.3','Captura de agenda + diagrama G3'),
('Cumplimiento','RF-08, 16 a 20','CU-4.1; CU-5.1 a 5.3','Diagrama G4/G5; indicador del tubo'),
('Evidencias e informes','RF-11, 21, 22','CU-6.1; CU-7.1 y 7.2','Diagrama G6/G7; estado en actividades'),
('Administración','RF-02, 03, 04','CU-8.1; CU-9.1 a 9.3','Captura de ponderaciones + G8/G9')],[2.1,2.6,2.5,5.02],row_h=.61,size=13)
band(s,'CU-9.3 también apoya RF-06: el catálogo de tipos y subtipos se utiliza al registrar atenciones.')
note(s,'Matriz reconstruida con los requisitos y las fichas descriptivas del Word. Los requisitos se conservan con su código RF original. La relación se completa por coherencia funcional cuando falta una captura específica; no equivale a declarar que el flujo ha sido probado.')
# 06
s=slide('G1 · Autenticarse y acceder según el rol',sub='RF-01 → CU-1.1 Iniciar sesión')
pic(s,'image3.png',.65,2.0,6.15,3.3)
card(s,7.05,2.0,5.7,3.55,'Flujo del caso de uso','1. Ingresar credenciales.\n2. Validar usuario activo.\n3. Identificar rol y cargo.\n4. Mostrar funciones autorizadas.',size=19)
band(s,'Código: LoginRequiredMixin y control por roles · no hay captura del login en el Word.')
note(s,'Fuente: G1 y CU-1.1 del informe. Inspección estática: core/mixins.py, core/role_access.py y config/settings.py muestran autenticación y control de roles. El bloqueo tras cinco intentos figura en el flujo alternativo del Word; no se encontró evidencia suficiente para afirmarlo en el inicio de sesión. Debe verificarse por separado del límite de intentos de recuperación de contraseña.')
# 07
s=slide('G2 · Registrar actividades diarias',sub='RF-05, RF-07 y RF-09 → CU-2.1 · RF-10 → CU-2.2')
pic(s,'image4.png',.55,2.02,6.2,2.9)
pic(s,'image15.png',7.0,2.02,5.76,3.25)
txt(s,.65,5.2,5.9,.9,'Diseño: actividad con datos de contacto, ítem de medición y extensiones opcionales.',17,INK)
txt(s,7.05,5.45,5.5,.65,'Pantalla: listado, “Nueva actividad”, ítem, cantidad y estado.',17,INK)
band(s,'Correspondencia: registrar actividad → clasificar por ítem → adjuntar respaldo → validar.')
note(s,'Figura 4 y captura image15 del Word. El registro de actividad se vincula con una evidencia opcional y, si corresponde, con el tubo de trabajo. La captura muestra el acceso al registro y el listado; no muestra el formulario completo, el código único ni los indicadores de visita. Estos últimos provienen de la ficha CU-2.1.')
# 08
s=slide('En el sistema · Actividades diarias',sub='Captura original del Word: los números señalan los elementos que debe reconocer el profesor.')
pic(s,'image15.png',.6,1.97,9.1,4.9)
for n,x,y in [(1,8.1,2.64),(2,4.45,3.43),(3,7.7,4.68)]:
    rect(s,x,y,.32,.32,RED,radius=True);txt(s,x,y+.03,.32,.25,str(n),12,WHITE,True,align=PP_ALIGN.CENTER)
card(s,9.95,2.06,2.8,1.28,'1 · Registrar','“Nueva actividad”\nCU-2.1 · RF-05',size=13)
card(s,9.95,3.53,2.8,1.28,'2 · Clasificar','Ítem y cantidad\nCU-2.1 · RF-05',accent=NAVY,size=13)
card(s,9.95,5.0,2.8,1.28,'3 · Revisar estado','Pendiente / Validado\nApoya CU-6.1 · RF-11',accent=GREEN,size=13)
note(s,'Se inserta la captura original sin recrear su interfaz. El menú lateral aparece abierto y tapa una parte del encabezado en el original. El estado Validado es un indicio visual del resultado de validación; por sí solo no demuestra la asignación correcta del puntaje ni la ejecución de todo CU-6.1.')
# 09
s=slide('G2 · Atención social y evidencia verificadora',sub='RF-06 → CU-2.3 · RF-09 y RF-10 → CU-2.2 · RF-11 → CU-6.1')
steps(s,[('Registrar atención','Tipo, subtipo, nombre, RUT y teléfono del vecino.'),('Agregar gestiones','Hasta tres gestiones sucesivas según la ficha del Word.'),('Adjuntar evidencia','Fotografía asociada al código; validar formato y tamaño.'),('Revisar respaldo','El Delegado acepta o rechaza; solo lo validado aporta al logro.')])
txt(s,.7,5.0,11.9,.8,'Dependencia: CU-9.3 prepara el catálogo utilizado por CU-2.3. CU-2.2 extiende el registro cuando se adjunta una imagen.',20,NAVY)
band(s,'Flujo documentado y relacionado con G2/G6 · el Word no incluye capturas específicas de atención o carga.')
note(s,'Se completan las relaciones a partir de los nombres y fichas de los casos de uso, sin inventar imágenes del sistema. La pantalla de actividades permite identificar el módulo Evidencias y los estados. Las reglas de hasta tres gestiones y de archivos admitidos requieren validación funcional; no se presentan como pruebas ejecutadas.')
# 10
s=slide('G3 · Gestionar el tubo de trabajo',sub='RF-12 → CU-3.1 · RF-13 y RF-16 → CU-3.2 · RF-14 y RF-15 → CU-3.3')
pic(s,'image5.png',.6,2.0,5.6,3.55)
card(s,6.5,2.0,6.25,3.55,'Del compromiso al seguimiento','Registrar responsable, fecha y territorio.\nActualizar el estado y los avances.\nConsultar filtros y alertas de plazo.\nRevisar el cumplimiento del tubo.',size=19)
band(s,'Estados del Word: Ingresado → Pendiente → En proceso → Realizado.')
note(s,'Figura 5 y fichas CU-3.1 a CU-3.3. CU-3.2 también contribuye a RF-16, ya que los cambios de estado alimentan el cálculo. El historial, la justificación de reprogramación y la restricción para reabrir un compromiso deben comprobarse en una demostración funcional; la captura no los acredita por sí sola.')
# 11
s=slide('En el sistema · Agenda colectiva',sub='Recorte de la captura original del Word para ampliar los controles y las primeras filas.')
pic(s,'image16.png',.6,2.0,9.2,3.95,crop=(0,85,1917,730))
for n,x,y in [(1,8.0,2.62),(2,4.3,3.9),(3,9.3,5.4),(4,1.9,3.25)]:
    rect(s,x,y,.32,.32,RED,radius=True);txt(s,x,y+.03,.32,.25,str(n),12,WHITE,True,align=PP_ALIGN.CENTER)
txt(s,10.05,2.13,2.65,3.9,'1  Nuevo compromiso\nCU-3.1 · RF-12\n\n2  Filtros de consulta\nCU-3.3 · RF-14\n\n3  Edición y estado\nCU-3.2 · RF-13\n\n4  Indicadores\nRF-15 y RF-16',15,INK)
band(s,'La captura muestra 3 pendientes y 0 vencidos; no demuestra el comportamiento con un vencimiento real.')
note(s,'Fuente: image16 del informe. Se recorta el encabezado, los controles y las primeras filas para hacerlos legibles. El botón de edición vincula la pantalla con la actualización de estado. El indicador de vencidos es visible, pero falta ejecutar un escenario de vencimiento para verificar el resaltado exigido por RF-15.')
# 12
s=slide('G4 y G5 · Medir y monitorear el cumplimiento',sub='RF-08, RF-16, RF-17, RF-18, RF-19 y RF-20')
pic(s,'image6.png',.55,2.0,5.1,4.45)
table(s,['Caso de uso','Resultado esperado'],[
('CU-4.1','Cumplimiento personal por ítem y total.'),
('CU-5.1','Semáforo: avance logrado frente al esperado al día.'),
('CU-5.2','Resumen de la delegación y cumplimiento del tubo.'),
('CU-5.3','Felicitaciones y reclamos que ajustan el puntaje.')],[1.55,5.25],x=5.95,y=2.08,row_h=.76,size=15)
txt(s,6.05,5.73,6.5,.75,'Reglas: meta trimestral, ponderación y mínimo de 80 % definidos en el informe.',17,RED,True)
note(s,'Figura 6 y fichas CU-4.1, CU-5.1, CU-5.2 y CU-5.3. No se dispone de una captura del semáforo o de la pantalla de reconocimientos en el Word. La imagen17 se reasigna a G9 porque muestra metas y ponderaciones. Ejemplo conceptual: 5 actividades validadas / meta 10 = 50 %; con peso 40 %, aporta 20 puntos porcentuales antes de otras reglas. Este ejemplo no corresponde a una medición de la captura.')
# 13
s=slide('G6 y G7 · Verificar evidencias y generar informes',sub='RF-11 → CU-6.1 · RF-21 → CU-7.1 · RF-22 → CU-7.2')
pic(s,'image7.png',.55,2.05,6.35,3.5)
card(s,7.15,2.05,5.6,1.77,'Verificar evidencias','Aceptar o rechazar con observaciones. La validación habilita el punto de logro.',size=16)
card(s,7.15,4.02,5.6,1.95,'Informar y exportar','Elegir período y alcance; consolidar datos; exportar a PDF o Excel como extensión del informe.',accent=NAVY,size=16)
band(s,'El Word aporta el diagrama y las fichas; no contiene capturas de validación ni de exportación.')
note(s,'Figura 7. CU-7.2 extiende CU-7.1 cuando el Delegado decide descargar el informe. El rechazo debe incluir una observación y dar lugar a corrección. La captura de actividades muestra un estado Validado, pero no demuestra las notificaciones, la regla de puntaje ni el contenido de los archivos exportados.')
# 14
s=slide('G8 y G9 · Administrar y configurar el sistema',sub='RF-02 → CU-8.1 · RF-03 → CU-9.1 · RF-04 → CU-9.2 · RF-03/06 → CU-9.3')
pic(s,'image8.png',.6,2.0,5.25,4.4)
card(s,6.1,2.0,6.65,1.75,'G8 · Usuarios y cargos','Crear, editar y desactivar; asignar delegación, cargo y rol. Se relaciona con “Funcionarios” en el menú.',size=16)
card(s,6.1,3.95,6.65,2.15,'G9 · Parámetros de medición','Configurar ítems, metas, ponderadores y períodos. Administrar el catálogo de atenciones. La pantalla disponible corresponde a ponderaciones.',accent=NAVY,size=16)
note(s,'Figura 8 y fichas CU-8.1, CU-9.1, CU-9.2 y CU-9.3. La asociación de Usuarios con Funcionarios se basa en la responsabilidad funcional descrita y el menú de la captura de actividades. No existe una captura de la administración del catálogo. Se respetan los identificadores, incluso cuando una función apoya más de un RF.')
# 15
s=slide('En el sistema · Ponderaciones por cargo',sub='Correspondencia corregida: esta captura refleja CU-9.1 y CU-9.2; RF-03 y RF-04.')
pic(s,'image17.png',.6,2.03,9.1,3.8,crop=(0,80,1917,550))
txt(s,10.0,2.13,2.7,3.8,'Nueva meta\nConfigurar objetivo e ítem.\n\nNuevo período\nDefinir fechas de medición.\n\nRegla visible\nTotal 40 % y aviso: la suma no llega al 100 %.',16,INK)
band(s,'La alerta demuestra detección de una configuración incompleta; falta comprobar el bloqueo exigido por CU-9.1.')
note(s,'La Figura 14 del informe está titulada WF-03 Semáforo de avance diario, pero la imagen real muestra Ponderaciones por cargo. Se corrige su relación funcional a G9, sin modificar la captura. El total de 40 % no debe interpretarse como cumplimiento de un funcionario. La alerta es evidencia de validación visible; no permite afirmar que el sistema rechaza guardar una suma distinta de 100 %.')
# 16
s=slide('Un recorrido que conecta el modelo con el prototipo','DEMOSTRACIÓN DEL SISTEMA',sub='Secuencia sugerida para la exposición; verificar cada transición durante la demostración.')
steps(s,[('Configurar','Administrador: cargo, meta, ponderador y período.\nCU-9.1 / CU-9.2'),('Registrar','Funcionario: actividad, ítem y evidencia opcional.\nCU-2.1 / CU-2.2'),('Dar seguimiento','Compromiso con responsable, fecha y estado.\nCU-3.1 / CU-3.2'),('Medir e informar','Delegado: validación, cumplimiento e informe.\nCU-6.1 / CU-5.2 / CU-7.1')])
band(s,'Tres pantallas documentadas: Actividades → Tubo de trabajo → Ponderaciones por cargo.')
note(s,'Este recorrido organiza una demostración y completa conexiones entre casos de uso sin afirmar que se ejecutó una prueba de punta a punta. Se recomienda usar datos de demostración y preparar al menos una evidencia aceptada, un compromiso vencido y una configuración válida.')
# 17
s=slide('Scrum como metodología seleccionada','METODOLOGÍA DEL PROYECTO',sub='El informe elige un desarrollo iterativo e incremental frente a una matriz que cambia con frecuencia.')
card(s,.55,2.05,3.95,3.5,'Por qué Scrum','Requisitos que evolucionan.\nIncrementos por módulos.\nRevisión frecuente con el representante municipal.',size=19)
card(s,4.7,2.05,3.95,3.5,'Artefactos del proyecto','7 épicas.\n21 historias de usuario.\n109 puntos de historia.\n418 horas estimadas.',accent=NAVY,size=20)
card(s,8.85,2.05,3.92,3.5,'Documentación de apoyo','Requisitos y fichas CU.\nDiagramas UML.\nPlan de sprints y wireframes.\nTrazabilidad de entregables.',accent=GREEN,size=18)
band(s,'La documentación apoya Scrum; el informe no selecciona Cascada como metodología de ejecución.')
note(s,'Fuente: secciones 3.1 a 3.4 del informe y Scrum Guide 2020, https://scrumguides.org/scrum-guide.html. Los 109 SP y 418 h son estimaciones, no esfuerzo real ejecutado. La existencia del plan no acredita que se hayan celebrado todos los eventos o completado los seis sprints.')
# 18
s=slide('Plan de seis sprints de dos semanas','METODOLOGÍA · PLANIFICACIÓN',sub='Distribución original del informe: 12 semanas planificadas, 109 SP y 418 horas estimadas.')
table(s,['Sprint','Incremento planificado','Historias de usuario','SP','Horas'],[
('1','Base, acceso y configuración','HU-01, 18, 19, 20','19','83'),
('2','Actividades, código y evidencias','HU-21, 02, 03, 04','19','77'),
('3','Atenciones, validación y tubo I','HU-05, 15, 06, 07','21','83'),
('4','Tubo II y cumplimiento personal','HU-08, 09, 11, 10','21','75'),
('5','Semáforo, resumen y reconocimientos','HU-12, 13, 14','16','59'),
('6','Informes y aceptación','HU-16, 17','13','41')],[1.05,5.0,3.95,.8,1.42],row_h=.59,size=14)
band(s,'Dependencias: catálogo → atención · compromiso → cálculo del tubo · informe → exportación.')
note(s,'Tabla 20 del Word. Las horas de cada sprint suman 418 y los puntos suman 109. El informe plantea velocidades de 13 a 21 SP. Esta diapositiva conserva un plan, no un burndown real ni resultados históricos.')
# 19
s=slide('Aplicación de Scrum en una historia del proyecto','METODOLOGÍA · EJEMPLO DE TRABAJO',sub='HU-06: registrar un compromiso · 5 SP · RF-12 · CU-3.1')
table(s,['Momento','Aplicación concreta'],[
('Planificación','Seleccionar la historia y sus tareas: modelo, lógica, formulario y pruebas.'),
('Desarrollo y seguimiento','Construir el registro con responsable y fecha; revisar avances e impedimentos.'),
('Revisión','Demostrar “Nuevo compromiso” y verificar que aparece en la agenda colectiva.'),
('Retrospectiva','Identificar errores de fechas o validación y ajustar el trabajo del siguiente sprint.')],[2.4,9.82],row_h=.76,size=16)
txt(s,.7,5.75,11.8,.7,'Equipo de esta presentación: Alan Rodríguez y Lukas Villagra. Desarrollo y pruebas compartidos; facilitación rotativa propuesta.',17,NAVY)
note(s,'Aplicación ilustrativa basada en HU-06 y los eventos del informe. No se atribuyen reuniones realizadas ni aprobaciones del cliente sin evidencia. El Word menciona tres desarrolladores; se adapta la identificación a los dos integrantes indicados por el usuario. Product Owner propuesto: Delegado o representante municipal, sin afirmar una designación efectiva.')
# 20
s=slide('Aplicación de criterios de calidad al producto','ESTÁNDARES DE CALIDAD',sub='ISO/IEC 25010 como referencia para definir atributos y criterios verificables; sin atribuir certificación.')
table(s,['Criterio de calidad','Aplicación en el proyecto','Evidencia / validación'],[
('Adecuación funcional','Conservar RF → HU → CU → pantalla.','Diagramas y matriz de trazabilidad.'),
('Interacción y uso','Listas, filtros y mensajes comprensibles.','Capturas de agenda y ponderaciones.'),
('Fiabilidad e integridad','Preservar datos e historial; respaldar.','RNF-01 y RNF-05: comprobar operación.'),
('Eficiencia y compatibilidad','Respuesta ágil en navegador y móvil.','RNF-02 y RNF-07: medir y probar.'),
('Seguridad y mantenibilidad','Roles, validaciones y módulos separados.','Código Django y revisiones de cambios.')],[2.6,5.1,4.52],row_h=.7,size=14)
note(s,'El informe cita ISO/IEC 25010:2011. Se mantiene como antecedente y se complementa con ISO/IEC 25010:2023, que define un modelo de calidad del producto: https://www.iso.org/standard/78176.html. Los rótulos de esta tabla son criterios didácticos, no una reproducción literal exhaustiva de la taxonomía de una edición. No se declara certificación ni cumplimiento integral.')
# 21
s=slide('Calidad en el desarrollo y en la gestión','ESTÁNDARES DE CALIDAD · VERIFICACIÓN',sub='Definición de terminado propuesta: revisión, aceptación, pruebas y demostración del incremento.')
table(s,['Escenario','Resultado que debe verificarse','Vínculo'],[
('Datos obligatorios vacíos','Impedir guardar y explicar el error.','RF-05 · CU-2.1'),
('Ponderadores suman 40 %','Advertir y comprobar la restricción de guardado.','RF-03 · CU-9.1'),
('Evidencia rechazada','No aportar logro y conservar la observación.','RF-11 · CU-6.1'),
('Usuario sin rol autorizado','Denegar la acción también al acceder por URL.','RNF-03 · RF-01'),
('Filtro sin resultados','Mostrar estado vacío sin producir errores.','RF-14 · CU-3.3')],[3.1,6.3,2.82],row_h=.69,size=14)
band(s,'Gestión: versionar cambios, mantener trazabilidad y registrar decisiones y defectos por sprint.')
note(s,'Los escenarios se proponen como evidencia de aceptación que el equipo debe registrar. No se ejecutaron pruebas funcionales del sistema para preparar la presentación. Se inspeccionaron archivos del repositorio y existen pruebas, pero su existencia no se presenta como una ejecución aprobada. El Word define terminado como código revisado, pruebas aprobadas y criterios cumplidos.')
# 22
s=slide('Requerimientos no funcionales · Operación y uso','REQUERIMIENTOS NO FUNCIONALES',sub='Se conservan los identificadores RNF del informe y se indica cómo comprobarlos.')
table(s,['RNF','Exigencia del informe','Cómo se aplica o valida'],[
('RNF-01','Disponibilidad ≥ 99 % en horario laboral, propuesta.','Monitoreo y registro de interrupciones; falta medición.'),
('RNF-02','Carga < 3 s con hasta 50 usuarios, propuesta.','Prueba de carga; falta resultado cuantitativo.'),
('RNF-06','Interfaz conocida, listas y validaciones.','Filtros y alerta visibles en las capturas.'),
('RNF-07','Navegadores actuales y dispositivos móviles.','Diseño web responsive; probar tamaños y carga móvil.'),
('RNF-08','Parámetros modificables sin cambiar código.','Ponderaciones: botones de nueva meta y período.'),
('RNF-09','Trabajo simultáneo y cambios inmediatos.','Verificar edición concurrente y actualización en sesiones.')],[1.25,5.4,5.57],row_h=.61,size=13.5)
note(s,'Tabla 6 del Word. Los objetivos de disponibilidad y rendimiento se encuentran expresamente marcados como propuestos. Las capturas no pueden demostrar porcentajes de disponibilidad, tiempos de carga o concurrencia. La presencia de controles de configuración tampoco demuestra que todas las reglas sean correctas.')
# 23
s=slide('Requerimientos no funcionales · Datos y protección','REQUERIMIENTOS NO FUNCIONALES',sub='Una pantalla demuestra controles visibles; la protección y la integridad requieren pruebas adicionales.')
table(s,['RNF','Exigencia del informe','Evidencia y verificación'],[
('RNF-03','Autenticación, roles, hash de contraseñas y HTTPS.','Autenticación y roles en código; comprobar cifrado en despliegue.'),
('RNF-04','Auditoría de quién modifica cada dato y cuándo.','Modelo de auditoría; comprobar cobertura y registro de eventos.'),
('RNF-05','Anular sin eliminar, conservando el historial.','Revisar todas las operaciones de baja; no acreditado por capturas.'),
('RNF-10','Resguardar RUT, teléfonos y datos de vecinos.','Permisos por rol y minimización; verificar acceso a datos y archivos.'),
('RNF-11','Imágenes JPG/PNG con máximo definido: 5 MB propuestos.','Comprobar formato, contenido y tamaño antes de almacenar.')],[1.25,5.5,5.47],row_h=.74,size=13.5)
note(s,'RNF-10 se presenta como exigencia de protección de datos del documento, que menciona la Ley 19.628; esta presentación no emite una conclusión de cumplimiento normativo. RNF-11: en la revisión estática de EvidenceForm no se identificó un método específico clean_file que acredite todos los límites. Deben verificarse modelo, almacenamiento y configuración antes de afirmar su cumplimiento. RNF-05 debe revisarse de forma transversal, sin confundir PROTECT en llaves foráneas con borrado lógico de todo el sistema.')
# 24
s=slide('Controles de seguridad en la construcción','ESTÁNDARES DE SEGURIDAD',sub='OWASP ASVS como referencia de verificación; controles identificados mediante inspección estática.')
table(s,['Área','Control identificado en el repositorio','Comprobación pendiente'],[
('Identidad y acceso','LoginRequiredMixin y control de roles.','Acceso por URL, cuenta inactiva y separación de permisos.'),
('Formularios y sesión','CsrfViewMiddleware y tokens CSRF en formularios.','Rechazo de solicitudes sin token; sesión y cierre de sesión.'),
('Credenciales','Validadores de contraseña y autenticación Django.','Confirmar hash, políticas y bloqueo de intentos de login.'),
('Transporte y despliegue','Opciones HTTPS, cookies seguras y HSTS configurables.','Verificar valores activos y certificado del entorno real.'),
('Archivos y privacidad','Vista de evidencias con autenticación y modelo de auditoría.','Acceso al archivo por rol, tamaño, formato y trazabilidad.')],[2.05,5.7,4.47],row_h=.73,size=13.5)
note(s,'Referencia OWASP ASVS 5.0.0: https://asvs.owasp.org/downloads/ y https://asvs.owasp.org/. Archivos inspeccionados: config/settings.py; core/mixins.py; core/role_access.py; templates/registration/login.html; activities/views.py; activities/forms.py; auditory/models.py. Las opciones SECURE_SSL_REDIRECT, SESSION_COOKIE_SECURE, CSRF_COOKIE_SECURE y HSTS dependen del entorno y tienen valores predeterminados que no prueban endurecimiento de producción. No se leyó ni se divulga .env. No se declara una auditoría ASVS ni seguridad certificada.')
# 25
s=slide('Arquitectura y despliegue previstos','CONSTRUCCIÓN DEL SISTEMA',sub='El diagrama del informe concreta las responsabilidades de infraestructura y la comunicación entre capas.')
pic(s,'image14.png',.6,2.0,7.1,4.25)
card(s,8.0,2.0,4.75,1.75,'Aplicación y datos','Nginx → Gunicorn → Django.\nPersistencia prevista en MariaDB.',size=16)
card(s,8.0,3.98,4.75,2.05,'Aplicación de seguridad','HTTPS para el navegador.\nSSH para administrar el servidor.\nAcceso restringido y respaldos por verificar.',accent=NAVY,size=16)
band(s,'Infraestructura diseñada en el informe; el diagrama no acredita por sí solo un despliegue en producción.')
note(s,'Figura 11 y sección 4.5 del Word. AWS EC2 con Amazon Linux; Nginx recibe HTTPS 443; SSH 22 para administración y MariaDB 3306 para acceso desde la aplicación. No se hicieron conexiones al servidor ni se verificaron reglas de red, respaldos o certificados. La configuración local del repositorio admite otros entornos y no debe confundirse con este diseño de despliegue.')
# 26
s=slide('Qué queda demostrado y qué falta validar','CIERRE DE LA PRESENTACIÓN')
card(s,.55,2.05,3.95,3.6,'Evidencia visual','Registro de actividades.\nAgenda y filtros.\nEstados e indicadores.\nMetas, períodos y alerta de ponderadores.',size=18)
card(s,4.7,2.05,3.95,3.6,'Coherencia del diseño','22 RF y 11 RNF.\n9 grupos de casos de uso.\n18 casos específicos.\nScrum y criterios de calidad y seguridad.',accent=NAVY,size=18)
card(s,8.85,2.05,3.92,3.6,'Siguiente validación','Demostrar flujos sin captura.\nEjecutar pruebas de aceptación, carga y seguridad.\nRegistrar resultados y revisión del cliente.',accent=GREEN,size=18)
band(s,'La trazabilidad permite explicar cómo cada necesidad municipal se convierte en una función del sistema.')
note(s,'Cierre sugerido: el prototipo evidencia funciones concretas y mantiene coherencia con los requisitos y los casos de uso. Se conserva la distinción entre pantalla visible, diseño documentado e implementación revisada. Las limitaciones de evidencia se presentan como trabajo de validación y no se rellenan con resultados inventados.')
# 27
s=slide('Fuentes y criterios utilizados','REFERENCIAS',sub='El informe es la fuente principal de requisitos, diagramas, planificación y capturas.')
refs=[('Informe proyecto.docx','Secciones 2.4–2.8, 3 y 4: requisitos, historias, Scrum, UML y figuras del prototipo.',None),
('Scrum Guide · Schwaber y Sutherland (2020)','Marco de trabajo, eventos, artefactos y definición de terminado.','https://scrumguides.org/scrum-guide.html'),
('ISO/IEC 25010','El informe cita la edición 2011; se consulta también el modelo de producto de 2023.','https://www.iso.org/standard/78176.html'),
('OWASP ASVS 5.0.0','Referencia para verificar controles técnicos de aplicaciones web.','https://asvs.owasp.org/downloads/'),
('Repositorio Django_Back · inspección estática','Configuración, autenticación, roles, formularios, evidencias y modelo de auditoría.',None)]
for i,(title,body,url) in enumerate(refs):
    y=2.02+i*.87
    sh=txt(s,.7,y,11.9,.29,title,17,RED,True)
    if url:sh.text_frame.paragraphs[0].runs[0].hyperlink.address=url
    txt(s,.7,y+.34,11.9,.4,body,13.5,GRAY)
note(s,'Las referencias externas respaldan el enfoque de Scrum, calidad y seguridad. No agregan evidencia de ejecución al proyecto. Los estándares se usan como referencias de desarrollo y comprobación, no como certificaciones.')

# Annex: literal functional requirements, extracted from source.
ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
with ZipFile(r'C:\Users\HP\Downloads\Informe proyecto.docx') as z:
    doc=ET.fromstring(z.read('word/document.xml'))
    tab=doc.findall('.//w:tbl',ns)[4]
    req=[]
    for tr in tab.findall('w:tr',ns)[1:]:
        cols=[' '.join(x.text or '' for x in c.findall('.//w:t',ns)) for c in tr.findall('w:tc',ns)]
        req.append(cols)
cu={
1:'CU-1.1',2:'CU-8.1',3:'CU-9.1 / 9.3',4:'CU-9.2',5:'CU-2.1',6:'CU-2.3 / 9.3',7:'CU-2.1',8:'CU-4.1',9:'CU-2.1 / 2.2',10:'CU-2.2',11:'CU-6.1',12:'CU-3.1',13:'CU-3.2',14:'CU-3.3',15:'CU-3.3',16:'CU-3.2 / 5.2',17:'CU-4.1',18:'CU-5.1',19:'CU-5.2',20:'CU-5.3',21:'CU-7.1',22:'CU-7.2'}
for k,(a,b) in enumerate([(0,6),(6,12),(12,17),(17,22)]):
    s=slide(f'Requisitos funcionales · RF-{a+1:02} a RF-{b:02}','ANEXO · REQUISITOS ORIGINALES',sub='Redacción literal del Word; se añade la columna de correspondencia con los casos de uso.')
    rows=[(r[0],r[2],cu[i+1]) for i,r in enumerate(req[a:b],start=a)]
    heights=[.71 if len(r[1])<135 else .83 for r in rows]
    table(s,['Código','Requerimiento funcional del informe','Caso de uso'],rows,[1.1,8.9,2.22],row_h=heights,size=13)
    note(s,'Los textos de esta diapositiva se extraen literalmente de la Tabla 5 de Informe proyecto.docx. La columna de casos de uso se obtiene de los cuadros descriptivos y completa relaciones funcionales coherentes. El anexo conserva todos los RF-01 a RF-22 sin renumeración ni sustituciones.')

# Metadata and final audit.
prs.core_properties.title='Sistema de Gestión Municipalidad La Serena'
prs.core_properties.subject='Ingeniería de Software: prototipo, requisitos, Scrum, calidad, seguridad y UML'
prs.core_properties.author='Alan Rodríguez; Lukas Villagra'
prs.core_properties.keywords='Municipalidad La Serena, SGR, RF, RNF, casos de uso, Scrum'
path=OUT/'Sistema_de_Gestion_Municipalidad_La_Serena.pptx'
prs.save(path)
for n,x,y,w,h,t in bounds:
    assert x>=0 and y>=0 and x+w<=13.34 and y+h<=7.51,(n,t,x,y,w,h)
# Verify each functional requirement is present verbatim in the annex.
all_text='\n'.join(sh.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
for r in req: assert r[2] in all_text,r[0]
for i in range(1,12):assert f'RNF-{i:02}' in all_text
for sl in prs.slides:assert sl.has_notes_slide
(ROOT/'slide_text.txt').write_text('\n\n'.join(f'SLIDE {i+1}\n'+'\n'.join(sh.text for sh in sl.shapes if sh.has_text_frame) for i,sl in enumerate(prs.slides)),encoding='utf-8')
print(f'Created {path}; {len(prs.slides)} slides; {len(req)} RF verbatim; 11 RNF; notes on every slide.')
