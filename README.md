# Nexus Legal & Files 1.2.0 Preview

Expedientes, actuaciones, vencimientos manuales, índice de documentos y duplicados por hash. Búsqueda sin distinguir acentos, copia del índice/expedientes y exportación de CSV. El índice y la base de datos NO están cifrados. No calcula términos procesales.

## Referencias
[Paperless-ngx](https://github.com/paperless-ngx/paperless-ngx) y [SQLite](https://sqlite.org/). Implementación original.

## Estado
Versión preliminar, sin firma. Código fuente separado de Nexus Work Suite. Pruebas automáticas del motor en Linux; interfaz probada en Chromium. Falta la prueba en Windows. No se instala ningún servicio ni se requiere acceso a internet en uso normal. No se modifica el original.
   
## Ejecutar
Instala Python 3.12 y las dependencias de requirements.txt en un entorno virtual. Ejecuta `python server.py` (o `Ejecutar.cmd` con Python en PATH). El navegador se abre en 127.0.0.1. Cierra el motor al terminar. 
   
Si prefieres una descarga portable con todo incluido, usa la [edición conjunta Nexus Work Suite](https://github.com/andresleonvabogado-blip/nexus-work-suite/releases/tag/v1.2.0-preview). 

## Revisión 1.2

Al abrir un expediente nuevo se limpia el identificador de edición. Los textos demasiado largos se rechazan sin truncarlos. Añadimos descarga binaria del respaldo, un índice de duplicados y un control para vaciar el índice sin borrar archivos originales ni expedientes. El respaldo SQLite contiene datos en claro.
