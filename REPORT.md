# Reporte de cambios — Transcriptor de audio

> Este documento se actualiza cada vez que se hace un cambio en el código.
> Antes de cada nueva edición se revisa lo ya escrito para evitar repeticiones.

## 0. Estado inicial (antes de cualquier cambio)

- Proyecto: `D:\workspaces-tech\python_workspace\transcriptor`
- Archivo principal: `main.py` (865 líneas)
- Python: 3.12 (`.python-version`)
- Dependencias: `faster-whisper>=1.2.1`, `pillow>=12.3.0` (pyproject.toml)
- Arquitectura: capas → utilidades → iconos → worker (hilo) → widgets → App (Tkinter)
- Transcripción: `Worker.run()` llama a `model.transcribe(...)` de faster-whisper.
- Decodificación: si PyAV (`av`) está bloqueado, se usa `ffmpeg` vía `decode_with_ffmpeg()`; si no, se pasa la ruta del archivo directamente a faster-whisper.

## 1. Errores encontrados en el código (análisis estático)

### 1.1 `self._duration` no se inicializa en `App.__init__` — CONFIRMADO (BUG)

- `App.__init__` (líneas 454-476) nunca asigna `self._duration`.
- El manejador `_handle` usa `self._duration` en dos lugares:
  - evento `"info"` (línea 804): `self._duration = max(duration, 0.001)` → lo **define**.
  - evento `"segment"` (línea 815): `seg.end / self._duration * 100` → lo **lee**.
- Riesgo: si por cualquier razón llega un evento `"segment"` antes que `"info"` (o `info` falla), se lanza `AttributeError` dentro de `_handle`, la barra de progreso deja de actualizarse y la transcripción puede parecer que "no avanza" o "no termina correctamente".
- En ejecución normal el worker emite `"info"` antes que los segmentos, por eso no falla siempre, pero es un defecto latente.

### 1.2 Dependencia ambiental: `ffmpeg` no está garantizado

- `decode_with_ffmpeg()` lanza `RuntimeError("No se encontró ffmpeg en el PATH...")` cuando PyAV está bloqueado y `ffmpeg` no está instalado (documentado en README, pero es una causa frecuente de "no transcribe").
- Si PyAV está disponible, se pasa la ruta del archivo a `model.transcribe()` y faster-whisper decodía con PyAV internamente; si PyAV no puede con cierto códec, no hay fallback automático a `ffmpeg`.

### 1.3 VAD puede descartar voz real

- `vad_filter=o.vad` está activado por defecto (`self.var_vad = True`). En audios con voz baja o mucho ruido de fondo, el filtro de silencios puede recortar segmentos legítimos, dando una transcripción incompleta o vacía ("no transcribe correctamente").

### 1.4 Modelo muy pequeño para el idioma/audio

- Modelo por defecto `"small"`; en idiomas no ingleses o audio ruidoso puede imprecisión. No es un bug, pero afecta la calidad percibida.

## 2. Cambios aplicados

| # | Cambio | Archivo | Líneas aprox. | Motivo | Estado |
|---|--------|---------|---------------|--------|--------|
| 1 | Inicializar `self._duration = 0.0` en `App.__init__` | `main.py` | 469 | Evita `AttributeError` si un segmento llega antes que `info`. | ✅ Aplicado y verificado |
| 2 | Proteger la división de progreso por `self._duration` | `main.py` | 816+ | Evita `ZeroDivisionError` si `_duration` sigue en 0. | ✅ Aplicado y verificado |
| 3 | Agregar `MODEL_SIZES_MB` con tamaños aproximados por modelo | `main.py` | tras `MODELS` | Permite mostrar cuánto se va a descargar antes de iniciar. | ✅ Aplicado y verificado |
| 4 | Agregar utilidades de caché: `hf_cache_dir`, `installed_whisper_models`, `remove_model_folder` | `main.py` | tras `get_model` | Detecta modelos ya descargados y permite borrarlos del disco. | ✅ Aplicado y verificado |
| 5 | Agregar `_is_model_cached` y advertencia de descarga en `start()` | `main.py` | antes de crear `Worker` | Pregunta al usuario si quiere descargar el modelo (con tamaño) antes de empezar. | ✅ Aplicado y verificado |
| 6 | Agregar tarjeta "Modelos instalados" con Listbox y botón "Eliminar seleccionado" | `main.py` | panel izquierdo, tras "Opciones" | Apartado para ver y eliminar modelos locales y liberar espacio. | ✅ Aplicado y verificado |
| 7 | Agregar `refresh_models_list` y `remove_selected_model` | `main.py` | tras `_save` | Lógica de refresco y eliminación de modelos en caché. | ✅ Aplicado y verificado |
| 8 | Refrescar lista de modelos al terminar transcripción (`kind == "done"`) | `main.py` | `_handle` | El modelo recién descargado aparece automáticamente en la lista. | ✅ Aplicado y verificado |
| 9 | Restaurar `VARIANTS` en `IconButton` y corregir el bloqueo de arranque | `main.py` | clase `IconButton` | Corrige el `IndentationError` que impedía importar y ejecutar la aplicación. | ✅ Aplicado |
| 10 | Desactivar VAD por defecto y añadir ayuda explicativa | `main.py` | opción VAD | Evita que el filtro recorte voz baja o con ruido por defecto. | ✅ Aplicado |
| 11 | Mostrar el tamaño estimado al cambiar de modelo | `main.py` | `model_hint` | Reduce incertidumbre antes de elegir o descargar un modelo. | ✅ Aplicado |
| 12 | Deshabilitar eliminar modelo sin selección y durante la transcripción | `main.py` | `_refresh_model_delete` | Evita acciones vacías o cambios concurrentes con un trabajo activo. | ✅ Aplicado |
| 13 | Inicializar `_duration` al iniciar y corregir la caché de HuggingFace | `main.py` | `start()` y `hf_cache_dir()` | Evita progreso obsoleto y reconoce correctamente cachés configuradas con `HF_HOME` o `HF_HUB_CACHE`. | ✅ Aplicado |
| 14 | Mejorar navegación móvil y devolución del foco con Escape | `docs/script.js` | menú móvil | Mantiene una navegación de teclado predecible en la página web. | ✅ Aplicado |
| 15 | Cargar la revisión local de Whisper y comprobar la remota antes de actualizar | `main.py` | `Worker.run()` | Reutiliza el snapshot ya descargado y pregunta al usuario solo si la revisión remota cambió; si responde No, mantiene la copia local. | ✅ Aplicado |
| 16 | Reconocer snapshots completos en la caché real de HuggingFace | `main.py` | `hf_cache_dir()` y `installed_whisper_models()` | Respeta `HF_HUB_CACHE`, `HF_HOME` y `XDG_CACHE_HOME`, identifica revisión y omite cachés incompletas. | ✅ Aplicado |
| 17 | Mantener siempre visibles Iniciar y Cancelar con lista lateral desplazable | `main.py` | `_build_ui()` | Evita que el contenido vertical comprima el botón a 1×1 cuando la ventana es más baja que el tamaño preferido. | ✅ Aplicado |
| 18 | Restringir PyAV a versiones compatibles con `faster-whisper` | `pyproject.toml`, `uv.lock` | dependencia `av` | PyAV 19 rechaza `metadata_errors`, argumento que `faster-whisper` pasa a `av.open`; PyAV 17.1 acepta la llamada. | ✅ Aplicado |
| 19 | Regenerar el ejecutable Windows con PyAV compatible | `dist/Transcriptor.exe` | build PyInstaller | Evita que una copia empaquetada antigua siga incluyendo PyAV 19. | ✅ Aplicado |
| 20 | Incrementar la versión menor a 0.2.0 | `main.py`, `pyproject.toml`, `.github/workflows/release.yml` | versión de aplicación y paquete | Publica las funciones nuevas en la siguiente versión SemVer tras `v0.1.1`; el comentario del workflow ya no usa un tag obsoleto. | ✅ Aplicado |
| 21 | Agregar botón para refrescar modelos y admitir snapshots sin preprocessor config | `main.py` | tarjeta de modelos y caché | Permite actualizar la lista manualmente y evita pedir descarga para snapshots válidos que omiten un archivo opcional. | ✅ Aplicado |
| 22 | Desplegar la web después de publicar la Release y validar tag/versión | `.github/workflows/release.yml`, `docs/script.js` | Pages y detección de artefactos | Publica `docs/` tras la Release, valida que `vX.Y.Z` coincida con el paquete y empareja los tres nombres de artefacto exactos. | ✅ Aplicado |
| 23 | Cambiar GitHub Pages de origen legacy a GitHub Actions | configuración de Pages del repositorio | publicación web | Permite que el nuevo job despliegue la página después de crear la Release. | ✅ Aplicado |

### Verificación de los cambios aplicados

- `self._duration = 0.0` en `main.py` dentro de `App.__init__`.
- División protegida en `_handle`, evento `"segment"`.
- `MODEL_SIZES_MB` definido tras el diccionario `MODELS`.
- Funciones de caché definidas tras `get_model`: `hf_cache_dir`, `installed_whisper_models`, `remove_model_folder`.
- `start()` muestra `messagebox.askyesno` con el tamaño en MB si el modelo no está en caché.
- Tarjeta "Modelos instalados" creada en el panel izquierdo con `self.model_list` y botón eliminar.
- Métodos `refresh_models_list` y `remove_selected_model` implementados.
- `self.refresh_models_list()` llamado al final del evento `"done"` en `_handle`.
- Sintaxis válida (`py_compile` OK).
- La comprobación de geometría en ventana 1120×780 confirma los dos botones visibles a tamaño 192×53.
- Las revisiones instaladas se cargan desde sus snapshots locales y la actualización requiere consentimiento explícito.
- El decodificador de `faster-whisper` completa una prueba con audio WAV al usar PyAV 17.1.0.
- Las seis pruebas de regresión pasan y PyInstaller generó `dist/Transcriptor.exe`.
- `APP_VERSION` y `project.version` están sincronizados en `0.2.0`.
- El refresco manual de la lista está disponible y detecta snapshots válidos sin `preprocessor_config.json`.
- El workflow compila tres plataformas y publica Pages tras la Release; la web identifica los nombres que genera la matriz.
- El ejecutable Windows reconstruido tiene `FileVersion` y `ProductVersion` 0.2.0 e incluye PyAV 17.1.0.
- No se introdujeron repeticiones: cada cambio aparece una sola vez en el código y una sola vez en esta tabla.

## 3. Próximos pasos pendientes (no aplicados aún — pruebas de usuario)

- [ ] Verificar instalación de `ffmpeg` en el equipo del usuario (`ffmpeg -version`).
- [ ] Probar transcripción con VAD desactivado para descartar recorte de voz.
- [ ] Probar con modelo `medium` o `turbo` si el idioma no es inglés.

---

*Última revisión: cambios 1 a 23 aplicados y verificados según las pruebas indicadas.*
