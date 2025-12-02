import os
import shutil
import subprocess
import uuid
import magic  # <--- (NEW) IMPORTAR MAGIC
from typing import List
from fastapi import FastAPI, File, UploadFile, HTTPException, BackgroundTasks, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# ... (Tu configuración de CORS va aquí) ...

origins = [
    # Tu frontend de Bun/Vite en desarrollo local
    "http://localhost:5173",
    # (OPCIONAL) El default de create-react-app
    "http://localhost:3000",

    # (MUY IMPORTANTE) La URL de tu frontend en producción
    # ¡DEBES CAMBIAR ESTO por tu URL de Vercel cuando la tengas!
    "https://tu-frontend.vercel.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,       # Permite los orígenes en tu lista
    allow_credentials=True,    # Permite cookies/autenticación
    allow_methods=["*"],         # Permite todos los métodos (GET, POST, etc.)
    allow_headers=["*"],         # Permite todos los headers
)

# ----------------------------------------------------
# 2. MAPA DE MIME Y MAPA DE CONVERSIONES
# ----------------------------------------------------

# (NEW) Mapa para traducir el TIPO REAL (MIME) a nuestra extensión lógica
MIME_TO_EXT_MAP = {
    # Documentos
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
    'application/msword': 'doc',
    'application/vnd.oasis.opendocument.text': 'odt',
    'application/rtf': 'rtf',
    'text/rtf': 'rtf',
    'text/plain': 'txt',

    # Hojas de Cálculo
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
    'application/vnd.ms-excel': 'xls',
    'application/vnd.oasis.opendocument.spreadsheet': 'ods',
    'text/csv': 'csv',

    # Presentaciones
    'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx',
    'application/vnd.ms-powerpoint': 'ppt',
    'application/vnd.oasis.opendocument.presentation': 'odp',

    # Imágenes y PDF
    'application/pdf': 'pdf',
    'image/png': 'png',
    'image/jpeg': 'jpg',
    'image/svg+xml': 'svg',
    'application/vnd.oasis.opendocument.graphics': 'odg',

    # NOTA: DOCX, XLSX, PPTX son archivos ZIP.
    # 'application/zip' es ambiguo, por eso confiamos en los tipos MIME largos de arriba.
}

# Mapa de Lógica (Nivel 2) - Este no cambia
DOC_FORMATS = ["pdf", "docx", "doc", "odt", "rtf", "txt", "html", "epub", "png", "jpg"]
SHEET_FORMATS = ["pdf", "xlsx", "xls", "ods", "csv", "html"]
PRES_FORMATS = ["pdf", "pptx", "ppt", "odp", "gif", "png", "jpg"]
DRAW_FORMATS = ["pdf", "png", "jpg", "svg", "odg"]

VALID_CONVERSIONS = {
    "docx": DOC_FORMATS, "doc": DOC_FORMATS, "odt": DOC_FORMATS, "rtf": DOC_FORMATS,
    "txt": ["pdf", "docx", "odt", "rtf"],
    "xlsx": SHEET_FORMATS, "xls": SHEET_FORMATS, "ods": SHEET_FORMATS,
    "csv": ["pdf", "xlsx", "xls", "ods"],
    "pptx": PRES_FORMATS, "ppt": PRES_FORMATS, "odp": PRES_FORMATS,
    "pdf": ["png", "jpg", "txt", "rtf"],  # Mantenemos RTF como opción de PDF
    "png": ["pdf"], "jpg": ["pdf"], "svg": ["pdf", "png"], "odg": DRAW_FORMATS,
}

# ----------------------------------------------------
# 3. LÓGICA DE DIRECTORIOS Y LIMPIEZA
# ----------------------------------------------------
TEMP_DIR = "/tmp/file_converter"
os.makedirs(TEMP_DIR, exist_ok=True)


def cleanup_files(paths: List[str]):
    for path in paths:
        if os.path.exists(path):
            os.remove(path)
            print(f"Limpiado: {path}")


# ----------------------------------------------------
# 4. ENDPOINT DE CONVERSIÓN (MODIFICADO)
# ----------------------------------------------------
@app.post("/convert")
async def convert_file(
        background_tasks: BackgroundTasks,
        to_format: str = Form(...),
        file: UploadFile = File(...)
):
    # --- 1. (NEW) Validación de Archivo (Nivel 3) ---

    # Leemos los primeros 2048 bytes para identificar el archivo
    try:
        file_head = await file.read(2048)
        # MUY IMPORTANTE: Regresamos el "puntero" al inicio del archivo
        await file.seek(0)
    except Exception:
        raise HTTPException(status_code=400, detail="No se pudo leer el archivo.")

    # Obtenemos el tipo MIME real
    mime_type = magic.Magic(mime=True).from_buffer(file_head)

    # Traducimos el MIME a nuestra extensión lógica
    try:
        true_input_ext = MIME_TO_EXT_MAP[mime_type]
        print(f"Archivo detectado: {file.filename}, Tipo real (MIME): {mime_type}, Extensión lógica: {true_input_ext}")
    except KeyError:
        # Si el tipo MIME no está en nuestro mapa, lo rechazamos.
        print(f"Rechazado: {file.filename}, Tipo MIME desconocido: {mime_type}")
        raise HTTPException(
            status_code=400,
            detail=f"Tipo de archivo no soportado. (Detectado: {mime_type})"
        )

    # --- 2. Validación de Lógica (Nivel 2) ---

    original_filename = file.filename
    to_format = to_format.lower().strip(".")

    # ¡AHORA USAMOS 'true_input_ext' (el tipo real) para la validación!
    # No confiamos en la extensión del nombre del archivo.
    if true_input_ext not in VALID_CONVERSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Conversión desde '{true_input_ext}' no está soportada (MIME: {mime_type})."
        )

    if to_format not in VALID_CONVERSIONS[true_input_ext]:
        raise HTTPException(
            status_code=400,
            detail=f"Conversión de '{true_input_ext}' a '{to_format}' no está permitida."
        )

    # --- 3. Lógica de Archivos y Conversión ---

    original_name_only = os.path.splitext(original_filename)[0]
    unique_id = str(uuid.uuid4())
    # Guardamos el archivo con su extensión VERDADERA, no la del nombre
    input_path = os.path.join(TEMP_DIR, f"{unique_id}.{true_input_ext}")

    try:
        # Ahora que el archivo fue "leído" (seek), lo guardamos
        with open(input_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al guardar el archivo: {e}")
    finally:
        file.file.close()

    # ... (El resto del código de subprocess, try/except, y FileResponse es el mismo) ...
    output_filename = f"{unique_id}.{to_format}"
    output_path = os.path.join(TEMP_DIR, output_filename)

    command = ['libreoffice', '--headless', '--convert-to', to_format, '--outdir', TEMP_DIR, input_path]

    try:
        print(f"Ejecutando: {' '.join(command)}")
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=60)

        expected_output_path = os.path.join(TEMP_DIR, f"{unique_id}.{to_format}")

        if not os.path.exists(expected_output_path):
            raise HTTPException(status_code=500, detail="Error de LibreOffice: El archivo convertido no se encontró.")

    except subprocess.CalledProcessError as e:
        print(f"Error de LibreOffice: {e.stderr}")
        cleanup_files([input_path])
        raise HTTPException(status_code=500, detail=f"Error de LibreOffice: {e.stderr}")
    except subprocess.TimeoutExpired:
        cleanup_files([input_path])
        raise HTTPException(status_code=504, detail="La conversión tardó demasiado (timeout).")

    download_name = f"{original_name_only}.{to_format}"
    background_tasks.add_task(cleanup_files, [input_path, expected_output_path])

    headers = {'Content-Disposition': f'attachment; filename="{download_name}"', 'X-Filename': download_name}

    return FileResponse(
        path=expected_output_path,
        media_type='application/octet-stream',
        filename=download_name,
        headers=headers
    )