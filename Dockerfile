# ----------------------------------------------------
# FASE 1: BASE DE PYTHON
# ----------------------------------------------------
# ATENCIÓN: Eliminamos "-slim". Usamos la imagen completa y estable.
FROM python:3.10-bookworm

# ----------------------------------------------------
# FASE 2: INSTALACIÓN DE DEPENDENCIAS (LibreOffice)
# ----------------------------------------------------
# La imagen completa ya tiene los repositorios correctos.
# Solo necesitamos actualizar e instalar.
RUN apt-get update && apt-get install -y \
    libreoffice \
    libmagic-dev \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# ----------------------------------------------------
# FASE 3: CONFIGURACIÓN DE LA APLICACIÓN
# ----------------------------------------------------
# Establecemos un directorio de trabajo dentro del contenedor
WORKDIR /app

# Copiamos primero el archivo de requisitos.
COPY requirements.txt .

# Instalamos las dependencias de Python
RUN pip install --no-cache-dir -r requirements.txt

# Copiamos el resto del código de nuestra aplicación (main.py)
COPY . .

# ----------------------------------------------------
# FASE 4: EJECUCIÓN
# ----------------------------------------------------
# Exponemos el puerto 8080
EXPOSE 8080

# El comando para iniciar la aplicación
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]