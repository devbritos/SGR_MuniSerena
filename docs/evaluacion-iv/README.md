# Evaluación IV · SGR La Serena

La evaluación se ejecutó el 7 de diciembre de 2026 sobre la versión de develop 7f95b3d, en una copia local con datos ficticios. El PPT original se conservó como referencia.

| Entregable | Archivo |
| --- | --- |
| Presentación ejecutiva, clips incorporados y notas del orador | SGR_La_Serena_Presentacion_IV.pptx |
| Informe final, manuales, pruebas y transferencia | SGR_La_Serena_Informe_Final.pdf |
| Clips independientes y detalle de duración | evidencias/*.mp4, evidencias/videos.json |
| Un video por funcionalidad | [Índice de siete videos](videos-por-funcion/README.md) |
| Guías explicativas con acercamientos | [Índice de videos largos](videos-explicativos/README.md) |
| Resultados y datos de prueba | evidencias/django.txt, javascript.txt, navegador.json, operacion.json, carga.csv, configuracion.txt |

## Ensayo de la exposición

Abrir la presentación antes de exponer y probar cada video desde PowerPoint. Los MP4 independientes permiten reproducirlos si el equipo de presentación tiene problemas de compatibilidad. Los videos forman parte de los 15 minutos máximos. Todos los integrantes deben explicar su contribución real. La asignación de secciones en las notas es una sugerencia para ensayar.

La pauta pide evidencia de una aplicación móvil. El equipo indicó que el SGR no tiene una aplicación móvil propia, por lo que ese criterio quedó sin evidencia. El perfil Coordinador se probó con su cuenta de ensayo. Configuración de metas y semáforo global se grabaron con una cuenta administradora, según los permisos observados.

## Reproducir el ensayo

1. Usar una copia aislada de la revisión 7f95b3d y un entorno virtual con requirements.txt. Configurar una clave de prueba, DEBUG=True y USE_SQLITE=True.
2. Ejecutar python manage.py migrate --noinput, python manage.py poblar_bd y python manage.py crear_demo_semaforo --with-commitments --with-attentions. El comando de semilla requiere SEED_USER_PASSWORD.
3. Ejecutar python manage.py test --verbosity 2. Se recomienda la ejecución en serie para conservar el detalle de los errores en Windows.
4. Ejecutar node --test atenciones/js_tests/attention_form.test.cjs core/js_tests/ui_preferences.test.cjs correspondence/js_tests/letter_form.test.cjs.
5. Iniciar Daphne en loopback. Revisar las rutas y el formato de la carga en evidencias/carga.csv. La matriz documenta controles de acceso, restauración y límites del ensayo, con valores crudos en operacion.json.
6. Para revisar opciones de despliegue, ejecutar python manage.py check --deploy con el perfil aislado de despliegue. Confirmar migraciones con python manage.py makemigrations --check --dry-run y dependencias con python -m pip check.

El informe usa como referencia la guía PDF de Evaluación IV, el PPT original, el repositorio y las fuentes oficiales enlazadas en su bibliografía. Los porcentajes de la demo pertenecen a un escenario ficticio.
