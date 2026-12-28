# Manual de usuario de ADIAN

Actualizado: 26 dic 2026

ADIAN es una aplicación web para analizar datos de principio a fin: cargarlos, explorarlos, limpiarlos, transformarlos, entrenar modelos de aprendizaje automático y presentar resultados en tableros, sin escribir código.

## 1. Introducción

Este manual explica cada pestaña de la aplicación en el orden en que normalmente se usa. Al final hay un glosario con los términos técnicos.

- **Para quién:** analistas, estudiantes y equipos que trabajan con tablas de datos.
- **Qué se necesita:** un navegador actual en computadora o celular. No hay que instalar nada.
- **Idioma y tema:** español e inglés, con tema claro, oscuro o automático (sección 9).
- **Módulos:** Data Analyzer, para analizar datos, y Equipos, para organizar el trabajo en tableros (sección 10). Recepción registra la materia prima que llega e imprime etiquetas (sección 11). Laboratorio registra los análisis de las muestras y su trazabilidad (sección 12). Procesos primarios registra los controles de calidad por sala y módulo (sección 13). Órdenes de producción y Valor agregado están en construcción y por ahora solo muestran una pantalla vacía.
- **Flujo recomendado en Data Analyzer:** Cargar, Análisis, Limpiar, Transformar, Combinar, Entrenar, Modelos, Dashboard, Exportar o imprimir.

**Inicio de sesión.** Al abrir ADIAN se pide usuario y contraseña. La sesión dura 12 horas y tras 5 intentos fallidos se bloquea el acceso unos minutos. Cada persona ve únicamente sus propios datasets y modelos. Las cuentas las crea el administrador y cada una requiere un correo electrónico válido y único.

En el engranaje, **Cuenta y usuarios** permite cambiar la contraseña, cambiar el correo, activar o desactivar los avisos por correo, enviarte un correo de prueba (si el servidor tiene correo configurado) y cerrar sesión. Los administradores también crean, desactivan, eliminan y restablecen la contraseña de otras cuentas. Las pestañas SQL y Código solo están disponibles para administradores. Los administradores ven además la sección **Almacenamiento**, que indica qué base de datos y qué almacén de archivos usa el servidor y, si hay Google Drive activo, si la conexión funciona, cuántos archivos hay y cuántos faltan por subir. **Verificar conexión** consulta Drive en ese momento y **Abrir carpeta en Drive** abre la carpeta donde se guardan los archivos.

**Sala de módulos.** Después de iniciar sesión se abre la sala, con una tarjeta por módulo. El botón **Inicio** de cada módulo vuelve a la sala, y al recargar la página sigues en el módulo donde estabas.

## 2. Interfaz y primeros pasos

La pantalla tiene tres zonas: el panel lateral para cargar y elegir datasets, la barra superior con las pestañas de trabajo, y el área central donde se muestra cada herramienta.

| Zona | Para qué sirve |
| --- | --- |
| Panel lateral | Cargar archivos, ZIP o RAR, ver la lista de datasets cargados y elegir con cuál trabajar. |
| Pestañas | Análisis, Limpiar, Transformar, Combinar, Entrenar, Agrupar, Modelos, Dashboard, Gráficas, Kaggle y SQL. |
| Datos del dataset | Nombre, número de filas y de columnas del dataset activo. |
| Imprimir y Exportar | Imprimir el análisis, exportar el análisis completo o convertir el dataset a otro formato. |
| Inicio | Vuelve a la sala de módulos. |
| Engranaje | Menú de ajustes: tema, idioma, modelo de IA, Info y Cuenta y usuarios. |

El botón de tres rayas de la barra superior contrae y expande el panel lateral; en escritorio la preferencia se recuerda. En el celular el panel se abre como un cajón y las pestañas se desplazan horizontalmente. En pantallas táctiles, deslizar hacia abajo desde el borde superior de la pantalla recarga la página.

**Primer uso en tres pasos**

1. Pulsa **Seleccionar archivos** en el panel lateral y elige un CSV o Excel.
2. Haz clic en el dataset en la lista para activarlo.
3. Abre la pestaña **Análisis** para ver el resumen de tus datos.

Todas las pestañas trabajan sobre el dataset activo. Las operaciones de limpieza y transformación modifican ese dataset y quedan registradas en su historial.

## 3. Cargar datos

ADIAN acepta datos desde archivos, comprimidos, direcciones web, Kaggle y bases de datos SQL.

**Archivos locales.** El botón **Seleccionar archivos** admite CSV, TSV, Excel (xlsx, xlsm, xls), OpenDocument (ods), JSON, JSON Lines, Parquet, XML, bases SQLite y scripts SQL. Los formatos permitidos aparecen debajo del botón. En un libro de Excel o una base SQLite, cada hoja o tabla se carga como un dataset independiente.

**Archivos comprimidos.** El botón **Archivo Comprimido** recibe ZIP o RAR. Si contiene varios archivos, puedes elegir cuáles extraer.

**Dirección web o API.** En la sección **Cargar desde URL / API** pega un enlace que devuelva CSV o JSON. Para JSON puedes indicar la ruta interna donde está la lista de registros. Por seguridad se bloquean direcciones privadas o locales.

**Kaggle.** La pestaña Kaggle permite buscar datasets públicos y descargarlos. Requiere que el administrador haya configurado las credenciales de Kaggle en el servidor.

**SQL.** La pestaña SQL conecta a un gestor de base de datos (TiDB, MySQL o MariaDB), muestra sus tablas y permite ejecutar consultas cuyo resultado se carga como dataset. Pide una clave de acceso configurada por el administrador. Sobre el editor hay un asistente de IA: describe lo que necesitas y **Sugerir con IA** escribe la consulta en el editor; si una consulta falla, **Corregir error con IA** propone la versión corregida. El asistente solo recibe los nombres y tipos de tablas y columnas, no los datos, y nunca ejecuta nada: revisas la consulta y pulsas Ejecutar.

Al cargar un CSV, la aplicación detecta automáticamente el separador, la codificación y si la primera fila es la cabecera, y lo informa en una nota de lectura.

## 4. Análisis exploratorio

La pestaña **Análisis** resume el dataset activo en cinco secciones.

| Sección | Qué muestra |
| --- | --- |
| Resumen | Filas, columnas, duplicados, valores nulos y la lista de columnas con su tipo y porcentaje de nulos. |
| Numérico | Media, mediana, desviación estándar, mínimo, máximo, cuartiles, asimetría y curtosis, más un histograma por columna. |
| Categórico | Valores más frecuentes de cada columna de texto. |
| Correlación | Matriz de Pearson: rojo indica correlación positiva, azul negativa y blanco ninguna. |
| Muestra | Primeras filas, últimas o una selección aleatoria. |

En **Muestra** eliges cuántas filas ver (5, 10, 15, 25, 50, 100 o un valor propio) y si son las primeras, las últimas o aleatorias. El valor inicial es 15 y se puede cambiar desde la configuración del servidor.

## 5. Limpiar y transformar

**Limpiar.** La pestaña Limpiar reúne las reglas de limpieza; se aplican todas juntas con **Aplicar Limpieza**.

- **Vacíos y símbolos como nulos:** convierte en nulo las celdas vacías, con solo espacios o con símbolos como `-`, `--` o `?` (la lista se edita), en todas las columnas o en las que elijas; si la columna queda solo con números, pasa a numérica.
- **Reemplazar o eliminar valores:** cambia un valor por otro (igual a o contiene) en una columna o en todas; si dejas el reemplazo vacío, el valor se vuelve nulo y después puedes rellenarlo o eliminar esas filas. Estas dos reglas se aplican antes que las demás.
- Eliminar duplicados.
- Eliminar filas con nulos, en todas las columnas o solo en algunas, o rellenarlos con una regla por columna o para **todas las columnas** a la vez (la media y la mediana solo se aplican a las numéricas, y un valor fijo de texto solo a las de texto).
- Eliminar o renombrar columnas.
- Filtrar filas con una condición sobre una columna.
- Convertir tipos de dato.

Puedes guardar el resultado como un dataset nuevo (con el nombre que indiques) o sobrescribir el original. Al terminar se muestra un resumen de filas, columnas, nulos y duplicados, y las operaciones realizadas.

**Transformar.** La pestaña Transformar prepara los datos para modelar.

- Escalado numérico de las columnas elegidas.
- Codificación categórica.
- Agrupar y agregar con una función como suma o promedio.
- Binning: dividir una columna numérica en intervalos.
- Extraer partes de una fecha (año, mes, día y similares).
- Transformación logarítmica.
- Ventana deslizante (rolling) y variables de rezago (lag).
- Concatenar datasets, apilando filas o uniendo columnas.
- Eliminar valores atípicos (outliers) según un umbral.
- Tabla pivote.

**Código.** La pestaña Código ejecuta Python (pandas y numpy) sobre el dataset activo, que llega en la variable `df`. Si asignas una tabla a la variable `resultado`, se muestra y puedes guardarla como dataset nuevo con **Ejecutar y guardar como dataset**. La ejecución corre aislada, con límite de tiempo y memoria, sin red ni acceso a archivos, y solo permite los módulos que aparecen listados en la pestaña. Pide una clave de acceso configurada por el administrador.

**Script del análisis.** En la pestaña Código, la opción **Script del análisis** muestra el código .py o .ipynb del dataset activo con las secciones y la gráfica elegidas, y permite copiarlo o descargarlo. La primera línea (`adian-spec`) está sincronizada con las opciones: si la editas (tipo de gráfica, columnas o secciones), las opciones de la aplicación cambian; si cambias las opciones o la gráfica, el código se regenera y reemplaza las ediciones manuales. La clave de acceso se recuerda mientras la sesión siga abierta y una clave incorrecta ya no cierra tu sesión.

## 6. Combinar datasets

La pestaña **Combinar** une dos datasets con una operación JOIN, como en una base de datos.

1. Elige el dataset izquierdo y el derecho. Las columnas compartidas aparecen resaltadas.
2. Elige el tipo de JOIN (interno, izquierdo, derecho o completo).
3. Indica la columna de unión: la misma en ambos datasets o una distinta en cada uno.
4. Escribe un nombre para el resultado y pulsa **Ejecutar Merge**.

El resultado muestra las filas de cada lado, las filas finales y el porcentaje descartado, para que detectes uniones que pierden datos. Para apilar filas o unir columnas sin una clave usa **Concatenar datasets** en Transformar.

## 7. Entrenar, agrupar y usar modelos

**Entrenar.** En la pestaña Entrenar eliges la columna objetivo (target) y el tipo de tarea: clasificación si predices una categoría, regresión si predices un número. También defines:

- El tamaño de muestra: todas las filas, una cantidad fija o un porcentaje.
- La proporción de prueba (test) y los folds de validación cruzada.
- Si se escalan las variables y los modelos a comparar.

La comparación muestra métricas de cada modelo: Accuracy, F1, Precision, Recall y ROC-AUC en clasificación; R², MAE, RMSE y MAPE en regresión. Además ofrece importancia de variables, matriz de confusión y valores SHAP para explicar qué variables pesan más en las predicciones.

**Optimizar hiperparámetros.** Activa la optimización para buscar la mejor configuración de cada modelo por búsqueda aleatoria o en malla. Defines las combinaciones por modelo y la métrica a optimizar. Con más combinaciones el resultado puede mejorar, pero tarda más.

**Agrupar (clustering) y PCA.** En Agrupar eliges las columnas, el escalado y el algoritmo. El botón **Evaluar** calcula el número de grupos recomendado con el coeficiente de silhouette y el método del codo. El resultado puede guardarse como dataset con una columna de grupo. **Reducir dimensiones (PCA)** resume muchas columnas en pocos componentes y muestra la varianza explicada.

**Modelos.** La pestaña Modelos lista los modelos guardados, separados en clasificación y regresión. Con **Predecir** aplicas un modelo a un dataset cargado, a un archivo nuevo o a una fila escrita a mano. Las columnas que falten en una fila manual se rellenan con la mediana. Puedes guardar las predicciones como dataset, descargar o eliminar modelos.

## 8. Dashboard, asistente de IA y gráficas

**Dashboard.** Un tablero se arma con widgets: indicador (KPI), barras, pastel, histograma, línea, dispersión, mapa de puntos y mapa de países. Los filtros compartidos (por categoría, rango numérico o fechas) afectan a todos los widgets a la vez. Las columnas de fecha se detectan automáticamente.

**Base de datos en vivo.** Arriba del Dashboard, la opción **Base de datos en vivo** permite usar una tabla de TiDB, MySQL o MariaDB como fuente (solo administradores, con la clave `SQL_ACCESS_KEY`). Escribe la clave, pulsa Conectar, elige la conexión y la tabla, y pulsa **Usar tabla**. El tablero se actualiza con **Actualizar ahora** o automáticamente cada 15, 30, 60 o 300 segundos, conservando tus filtros y widgets. Se cargan hasta 50.000 filas, y los intervalos y el máximo se ajustan en `dashboard.live` de la configuración. La tabla queda también en la lista de datasets.

**Asistente de IA.** En el Dashboard escribes una petición en lenguaje natural, por ejemplo “ventas por país en 2024”, y el asistente propone filtros y widgets. La propuesta se valida contra las columnas reales del dataset antes de mostrarse. Si el proveedor de IA está saturado, la aplicación reintenta y usa un modelo de respaldo. El modelo puede cambiarse en el menú de ajustes.

**Gráficas.** La pestaña Gráficas crea gráficos individuales eligiendo tipo de gráfico y columnas de categoría o valores.

## 9. Exportar, imprimir y ajustes

**Imprimir.** El botón **Imprimir** de la barra superior abre el cuadro de impresión del navegador. En Análisis imprime las cinco secciones seguidas; en las demás pestañas imprime lo que ves. El encabezado incluye dataset, pestaña, fecha y dimensiones. Para obtener un PDF, elige “Guardar como PDF” como destino de impresión.

**Exportar análisis.** Descarga un script reproducible (.py o .ipynb) que repite la carga y todos los pasos aplicados: limpieza, transformación, combinación, entrenamiento y gráficos.

**Convertir y exportar datos.** El selector **Convertir / Exportar como** guarda el dataset activo en CSV, TSV, Excel, ODS, JSON, JSON Lines, Parquet, XML, SQLite o script SQL.

**Ajustes (engranaje).**

| Opción | Valores |
| --- | --- |
| Tema | Sistema, claro u oscuro |
| Idioma | Español o inglés |
| Modelo de IA | Lista de modelos que ofrece el proveedor |
| Info | Abre este manual |
| Cuenta y usuarios | Contraseña, correo, avisos, administración de usuarios y cierre de sesión |

Tema, idioma y modelo se guardan en el navegador de cada persona.

## 10. Equipos

El módulo **Equipos** organiza el trabajo en tableros tipo kanban. Requiere que el inicio de sesión esté activo.

- **Equipos.** Creas un equipo y agregas miembros por su nombre de usuario. Quien lo crea es el propietario: solo él, o un administrador, gestiona miembros y puede eliminar el equipo o sus tableros. Cualquier miembro puede salir del equipo.
- **Tableros.** Cada equipo tiene tableros, que nacen con las listas Por hacer, En curso y Hecho. Puedes agregar, renombrar, eliminar y reordenar listas con las flechas.
- **Tarjetas.** Escribe el título en el campo de la lista y pulsa Enter. Arrastra las tarjetas entre listas y posiciones; en el celular, cámbialas de lista desde la propia tarjeta.
- **Detalle de la tarjeta.** Título, descripción, responsable, fecha de inicio, fecha límite (se marca en rojo si ya venció), avance de 0 a 100, etiquetas de color y comentarios.
- **Vistas del tablero.** Sobre el tablero hay tres pestañas: **Tablero** (kanban), **Cronograma** y **Gantt**.
- **Cronograma.** Lista las actividades con fechas agrupadas por mes de inicio, con responsable, lista, fechas, duración y avance. Se filtra por responsable y lista, se pueden ocultar las completadas y un resumen cuenta las actividades atrasadas, en curso, próximas y completadas. Las tarjetas sin fechas aparecen aparte. Al tocar una actividad se abre su tarjeta.
- **Diagrama de Gantt.** Muestra cada actividad como una barra en una línea de tiempo, con una línea roja en el día de hoy y el avance en tono más oscuro. La escala se cambia entre día, semana y mes. Arrastra una barra para moverla de fecha, arrastra su borde derecho para cambiar la duración, o tócala sin arrastrar para abrir la tarjeta. En el celular la línea de tiempo se desplaza horizontalmente.
- **Avisos por correo.** Cuando alguien te asigna una tarjeta recibes un correo, salvo que hayas desactivado los avisos en Cuenta y usuarios.
- **Actualización.** El tablero se actualiza solo cada pocos segundos, mientras no tengas una tarjeta abierta.

## 11. Recepción

El módulo **Recepción** registra la materia prima que llega a planta e imprime sus etiquetas.

- **Datos de cada recepción.** Lote, fecha y hora de llegada, materia prima, procedencia (propio o tercero), proveedor o lugar, estación y piscina de origen, peso en libras o kilos, cantidad y tipo de contenedor (bin o contenedor) y observaciones.
- **Lote.** Si lo dejas vacío se asigna uno automático con el formato año-mes-día y un consecutivo (por ejemplo 261227-001). El botón **Sugerir lote** lo propone en el formulario. No puede repetirse.
- **Reglas.** El proveedor o lugar es obligatorio cuando la procedencia es de un tercero. Se debe indicar al menos la estación o la piscina. El peso debe ser mayor que cero y el peso en libras se convierte a kilos para los totales.
- **Listado.** Muestra las recepciones más recientes primero, con totales de recepciones, peso (en kilos y libras) y contenedores. Se filtra por rango de fechas, procedencia y texto (lote, materia prima, proveedor, estación o piscina).
- **Editar y eliminar.** Cualquier usuario puede editar una recepción. Eliminar está reservado a los administradores.
- **Certificaciones y condiciones.** Cada una tiene su propia casilla para poder analizarla después: certificación ASC, certificación BAP (2, 3 o 4 estrellas), sulfito (con o sin) y libre de contaminación. El cuadro de observaciones queda solo para comentarios adicionales.
- **Enviar al análisis.** El botón **Enviar al análisis** crea un dataset con todas las recepciones, una columna por dato, para abrirlo en Data Analyzer.
- **Etiquetas.** **Guardar e imprimir etiquetas** guarda la recepción y abre el cuadro de impresión; el botón **Etiquetas** de cada fila reimprime. Cada etiqueta lleva el lote, el contenedor (por ejemplo Bin 2/6), materia prima, procedencia, estación o piscina, peso, fecha y hora de llegada y un código QR con el lote y el número de contenedor. El selector **Etiquetas** permite imprimir una por contenedor o una sola por recepción.
- **Tamaño de la etiqueta.** Por defecto 100 x 60 mm. En el cuadro de impresión elige tu impresora de etiquetas, sin márgenes y a escala 100 %. El tamaño se cambia en la configuración del servidor (`reception.label`).

## 12. Laboratorio

El módulo **Laboratorio** registra los análisis de las muestras que Recepción y Procesos primarios envían a cada área, y conserva la trazabilidad de cada una.

- **Envío de muestras.** En Recepción, cada fila tiene el selector **Enviar muestra a laboratorio**: elige el método y se crea la muestra con el lote y los datos de la recepción. También se pueden registrar muestras desde la pestaña de cada método, indicando el área de origen (Recepción o Procesos primarios) y el lote. Cada muestra recibe un código con el prefijo del método, la fecha y un consecutivo.
- **Pestañas.** Una por método, con el número de muestras pendientes.
- **Organoléptico.** Incluye los datos de la recepción más calidad del producto, olor, sabor y color; peso y unidades de la muestra, de donde se calcula la talla (unidades por libra); uniformidad; pruebas de choque de temperatura y de resistencia; defectos encontrados, con su total en unidades y en porcentaje; y la certificación con la que llega y si aún la mantiene.
- **Kjeldahl.** Recibe muestras pequeñas de Procesos primarios. Mide el metabisulfito residual y compara con el límite según el tipo de producto: en producto orgánico no debe haber metabisulfito. También calcula la proteína a partir del nitrógeno.
- **Microbiología.** Registra recuentos de microorganismos y presencia o ausencia de patógenos contra límites de referencia. Los límites son valores de ejemplo y se ajustan en la configuración según la norma aplicable.
- **Knudsen.** Mide la sal de los productos que pasan por salmuera a partir del volumen de titulante y su normalidad, y la compara con el rango permitido.
- **Conformidad.** Al escribir, la pantalla calcula los valores derivados y marca cada campo como conforme o no conforme frente a su límite. Al guardar, la muestra queda **Completada** con una conclusión: conforme, no conforme o incompleta.
- **Trazabilidad.** Cada muestra guarda su historial: quién la registró, cuándo y cada vez que se registró o modificó el resultado.
- **Certificaciones y condiciones.** En organoléptico, ASC, BAP, otra certificación, sulfito y libre de contaminación van en casillas separadas.
- **Enviar al análisis.** Crea un dataset con las muestras del método elegido y sus resultados, una columna por dato.
- **Eliminar.** Solo los administradores pueden eliminar muestras.
- **Configuración.** Métodos, campos, límites, tallas, defectos y formato del código se ajustan en la sección `laboratory` de la configuración del servidor.

## 13. Procesos primarios

El módulo **Procesos primarios** registra los controles de calidad que hacen los controladores en las salas de pelado, por módulo o línea.

- **Nuevo registro.** Fecha y hora, turno, sala, módulo, lote, orden de producción (OP), número de termómetro y analista. El lote se puede elegir de los de Recepción. El lote, la OP, la sala, el módulo y el tipo de producto son obligatorios.
- **Producto.** Tipo de producto (PUD, PYD, PPV, PTO, Butterfly, Tail-on, EZ-Peel, Shell-on, HOTO o Pomada), talla, uniformidad y unidades revisadas.
- **Temperaturas y cloro.** Temperatura de entero, cola, pelado, tolvas y ambiente, y cloro en ppm. Las temperaturas controladas deben estar entre 0 y 4 grados.
- **Defectos.** Se anotan las unidades de cada defecto según el tipo de producto. La pantalla calcula el total de unidades, el porcentaje total y el porcentaje de cada defecto frente a su máximo permitido.
- **Certificaciones y condiciones.** Casillas separadas para ASC, BAP, sulfito y libre de contaminación, además de acción correctiva y observaciones.
- **Conclusión.** Conforme, no conforme (si una temperatura, la uniformidad o un defecto supera su límite) o incompleto.
- **Listado y análisis.** Filtra por sala, conclusión, fechas, lote u OP, y envía los registros al análisis: cada defecto queda en dos columnas, unidades y porcentaje.
- **Configuración.** Salas, módulos, turnos, tipos de producto, límites y defectos se ajustan en la sección `primary` de la configuración del servidor. Los máximos de defectos son valores de referencia tomados del formato de calidad y se deben validar con el estándar vigente.

## 14. Configuración del servidor para administradores

Estas variables se definen en el servicio del backend. Las claves y contraseñas nunca se escriben en el código ni en el repositorio.

| Variable | Para qué sirve |
| --- | --- |
| APP_DB | Almacenamiento de usuarios y equipos: `sqlite` (por defecto, se pierde si el servidor no tiene volumen) o `tidb` (persistente). Con `tidb` se usan las variables DB_HOST, DB_PORT, DB_USERNAME, DB_PASSWORD y DB_DATABASE, y las tablas se crean solas. |
| APP_DB_DATABASE | Opcional: nombre de una base exclusiva para la aplicación (letras, números y guion bajo). Si no existe se crea sola, siempre que el usuario tenga permiso CREATE; si no, créala a mano. Sin esta variable se usa DB_DATABASE. |
| FILE_STORAGE | `local` (por defecto) o `drive`. Con `drive`, los datasets, historiales y modelos se respaldan en Google Drive y se restauran tras cada despliegue. Con `APP_DB=tidb` el catálogo de datasets también queda en TiDB. |
| GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN | Acceso a Drive con una cuenta personal (OAuth con permiso `drive.file`). Los archivos quedan en una carpeta `ADIAN` creada por la aplicación. |
| GOOGLE_SERVICE_ACCOUNT_JSON, DRIVE_FOLDER_ID | Alternativa con cuenta de servicio (JSON, o JSON en base64). Requiere un Drive compartido o una carpeta compartida con la cuenta, cuyo ID va en DRIVE_FOLDER_ID. Una cuenta de servicio no tiene espacio propio en Drive personal. |
| APP_DB_SSL | Opcional: `true` o `false` para forzar el uso de SSL en la conexión. |
| ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_EMAIL | Crean el primer administrador cuando aún no hay usuarios. El correo es opcional. |
| AUTH_SECRET | Clave larga y aleatoria con la que se firman las sesiones. |
| AUTH_ENABLED | `false` desactiva el inicio de sesión; sin él no funciona Equipos. |
| MAIL_PROVIDER, MAIL_API_KEY, MAIL_FROM | Envío de correo por API HTTPS (`brevo` o `resend`). Es la opción para hosts que bloquean el SMTP, como Railway en los planes Free, Trial y Hobby. |
| SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY | Envío de correo por SMTP, cuando el host lo permite. |
| APP_URL | Enlace que se agrega a los correos. |
| PRIMARY_DB_PATH | Ruta del archivo SQLite de Procesos primarios cuando no se usa TiDB. |
| LAB_DB_PATH | Ruta del archivo SQLite de Laboratorio cuando no se usa TiDB. Con `APP_DB=tidb` las muestras se guardan en TiDB. |
| RECEPTION_DB_PATH | Ruta del archivo SQLite de Recepción cuando no se usa TiDB. Con `APP_DB=tidb` las recepciones se guardan en TiDB. |
| SQL_ACCESS_KEY, CODE_ACCESS_KEY | Claves adicionales para las pestañas SQL y Código. |
| GEMINI_API_KEY, GEMINI_MODEL | Asistente de IA y modelo por defecto. |
| KAGGLE_USERNAME, api_token_kaggle | Credenciales de Kaggle. |
| DB_HOST, DB_PORT, DB_USERNAME, DB_PASSWORD, DB_DATABASE | Conexión a TiDB. |
| DATA_DIR, DB_PATH, AUTH_DB_PATH, TEAMS_DB_PATH | Rutas de datasets, catálogo, usuarios y equipos. Apúntalas a un volumen persistente para no perder datos en cada despliegue. |
| VITE_API_URL | En el frontend: dirección pública del backend, sin barra final. |

## 15. Problemas frecuentes

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| El CSV no carga desde el celular | El navegador no reconoce el tipo de archivo | Selecciona el archivo desde el gestor de archivos y verifica que termine en .csv |
| La nota de lectura muestra un separador o codificación inesperados | Detección automática equivocada en un archivo atípico | Revisa el archivo en un editor de texto y guárdalo como CSV estándar |
| El asistente de IA responde con error 429 o 503 | El proveedor está saturado o se alcanzó el límite de peticiones | Espera un minuto y repite, o elige otro modelo en Ajustes |
| Kaggle indica error de autenticación | Credenciales ausentes o incorrectas en el servidor | Avisa al administrador para que las revise |
| SQL rechaza la conexión | Clave de acceso ausente o datos de conexión incorrectos | Verifica la clave de acceso y la configuración con el administrador |
| La URL o API no carga | Dirección privada bloqueada, respuesta demasiado grande o tiempo agotado | Usa una dirección pública y verifica que devuelva CSV o JSON |
| Un gráfico sale cortado al imprimir | Ancho de página insuficiente | Imprime en horizontal o reduce la escala en el cuadro de impresión |
| Al iniciar sesión aparece "Demasiados intentos fallidos" | Se superaron 5 intentos en pocos minutos | Espera unos minutos; si olvidaste la contraseña, pide al administrador que la restablezca |
| La app vuelve a la pantalla de inicio de sesión | La sesión venció (12 horas) o se cambió la contraseña | Inicia sesión de nuevo |
| El correo de prueba falla con "Network is unreachable" | El host bloquea el SMTP saliente | Usa MAIL_PROVIDER=brevo o resend con una clave de API |
| El correo de prueba falla con "sender not verified" | El remitente no está verificado en el proveedor | Verifica en el proveedor el correo definido en MAIL_FROM |
| Las pestañas SQL y Código no aparecen o rechazan la petición | Tu cuenta no es administrador | Pide al administrador que cambie tu rol |

## 16. Glosario

| Término | Definición |
| --- | --- |
| Analista | Rol de usuario sin acceso a las pestañas SQL y Código ni a la administración de usuarios. |
| API key (clave de API) | Clave secreta con la que un servicio externo, como Gemini, Kaggle o Brevo, identifica a la aplicación. |
| Etiqueta | Marca de color que se agrega a una tarjeta para clasificarla. |
| Gantt | Diagrama de barras sobre una línea de tiempo que muestra cuándo empieza y termina cada actividad. |
| Bin | Contenedor en el que llega la materia prima a planta. |
| Lote | Código que identifica una partida de materia prima recibida. |
| Procedencia | Origen de la materia prima: propio o de un tercero. |
| QR | Código de barras bidimensional que se lee con la cámara; en las etiquetas contiene el lote y el contenedor. |
| Kanban | Método visual que organiza el trabajo en columnas, como Por hacer, En curso y Hecho. |
| Lista | Columna de un tablero que agrupa tarjetas. |
| Módulo | Parte independiente de ADIAN, como Data Analyzer o Equipos. |
| Propietario | Persona que creó un equipo y lo administra. |
| Rol | Nivel de permisos de un usuario: administrador o analista. |
| Sesión | Periodo durante el cual la cuenta permanece iniciada, 12 horas por defecto. |
| SMTP | Protocolo estándar para enviar correo. Algunos servidores en la nube lo bloquean. |
| Tablero | Conjunto de listas y tarjetas de un equipo. |
| Tarjeta | Tarea o elemento de trabajo dentro de una lista. |
| Accuracy | Proporción de predicciones correctas en clasificación. |
| API | Servicio web que entrega datos a otros programas, normalmente en formato JSON. |
| Asimetría (skewness) | Medida de cuánto se inclina una distribución hacia un lado. Cero indica simetría. |
| Binning | Dividir una variable numérica en intervalos. |
| Clasificación | Tarea que predice una categoría, como sí o no. |
| Clustering (agrupamiento) | Técnica que reparte las filas en grupos de elementos parecidos, sin una etiqueta previa. |
| Codificación categórica | Conversión de columnas de texto a números para que un modelo las use. |
| Columna objetivo (target) | Variable que el modelo debe predecir. |
| Correlación | Relación entre dos variables numéricas, de -1 a 1. No implica causalidad. |
| CSV | Archivo de texto donde cada línea es una fila y los valores se separan por un delimitador. |
| Curtosis | Medida de qué tan pesadas son las colas de una distribución. |
| Dataset | Conjunto de datos organizado en filas y columnas. |
| Duplicado | Fila idéntica a otra del mismo dataset. |
| EDA | Análisis exploratorio de datos: revisar un dataset antes de modelar. |
| F1 | Equilibrio entre Precision y Recall en un solo número. |
| Feature (variable) | Columna que el modelo usa como entrada. |
| Fold | Cada una de las partes en que se divide el dataset en la validación cruzada. |
| Hiperparámetro | Ajuste de un modelo que se define antes de entrenar, como la profundidad de un árbol. |
| Histograma | Gráfico de barras que muestra cómo se distribuyen los valores de una columna. |
| Inercia | Suma de distancias de las filas al centro de su grupo. Se usa en el método del codo. |
| JOIN (merge) | Unión de dos tablas a partir de una columna común. |
| KPI | Indicador clave: una cifra resumen, como el total de ventas. |
| Lag | Valor de una columna en un periodo anterior, usado en series de tiempo. |
| MAE | Error absoluto medio: promedio de cuánto se equivoca la predicción, en las unidades de los datos. |
| MAPE | Error porcentual absoluto medio. |
| Método del codo | Gráfica de inercia que ayuda a elegir el número de grupos. |
| Mediana | Valor central de una columna ordenada. |
| Nulo | Celda sin valor. |
| Outlier (atípico) | Valor muy alejado del resto de la columna. |
| Parquet | Formato binario y comprimido para tablas grandes. |
| PCA | Análisis de componentes principales: resume muchas columnas en pocos componentes. |
| Pearson | Coeficiente que mide la correlación lineal entre dos variables. |
| Pivot (tabla pivote) | Tabla que reorganiza los datos con una columna como filas y otra como columnas. |
| Precision | De lo que el modelo marcó como positivo, cuánto lo era realmente. |
| Cuartil (Q25, Q75) | Valores que dejan por debajo el 25% o el 75% de los datos. |
| R² | Proporción de la variación que el modelo explica en regresión. Más cerca de 1 es mejor. |
| Recall | De los casos realmente positivos, cuántos detectó el modelo. |
| Regresión | Tarea que predice un número. |
| RMSE | Raíz del error cuadrático medio. Penaliza más los errores grandes. |
| ROC-AUC | Capacidad del modelo para separar clases. 0,5 equivale al azar y 1 es perfecto. |
| Rolling (ventana deslizante) | Cálculo sobre las últimas N filas, como un promedio móvil. |
| Escalado | Cambio de la escala de las columnas para que sean comparables. |
| SHAP | Método que explica cuánto aporta cada variable a una predicción. |
| Silhouette | Medida de qué tan bien separados quedan los grupos. Más alto es mejor. |
| Test (prueba) | Parte de los datos reservada para evaluar el modelo, que no se usa al entrenar. |
| Validación cruzada | Evaluación repetida con distintas partes de los datos para obtener un resultado más estable. |
| Varianza explicada | Porcentaje de la información original que conserva un componente de PCA. |
| Conforme | Resultado que cumple el límite o la norma establecidos para el análisis. |
| Kjeldahl | Método de laboratorio que determina el nitrógeno, y con él la proteína, de una muestra. |
| Knudsen | Método de titulación para medir la sal de productos en salmuera. |
| Metabisulfito | Conservador que se aplica al camarón; se verifica su residuo en el producto. |
| Muestra | Porción pequeña de un lote enviada a laboratorio para analizarla. |
| Organoléptico | Análisis que evalúa el producto con los sentidos: olor, sabor, color y aspecto. |
| Trazabilidad | Registro que permite seguir un producto o muestra desde su origen hasta su resultado. |
