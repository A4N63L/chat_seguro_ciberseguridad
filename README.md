# Chat Seguro

Práctica universitaria que simula una conversación entre **Usuario A** y
**Usuario B**. Los mensajes se cifran y firman mediante la CIA API antes de
guardarse en SQLite. Al mostrarlos, se descifran y se verifica su integridad.

## Arquitectura

El proyecto ejecuta dos aplicaciones independientes:

- `cia_api.py`, en `http://127.0.0.1:8000`: proporciona cifrado Fernet,
  descifrado, firma HMAC-SHA256 y verificación.
- `chat_app.py`, en `http://127.0.0.1:8001`: sirve la interfaz, consume la CIA
  API mediante HTTP y consulta o guarda mensajes en SQLite.
- `database.py`: contiene el esquema y las operaciones sencillas de SQLite.
- `static/`: contiene HTML, CSS, JavaScript vanilla y Bootstrap local.

El navegador solo se comunica con `chat_app.py`. El backend del chat es quien
realiza todas las llamadas HTTP a la CIA API.

## Confidencialidad

Antes de guardar un mensaje, `chat_app.py` envía temporalmente el texto plano a
`POST /confidentiality/encrypt`. SQLite recibe únicamente el ciphertext Fernet.
Para mostrar el mensaje, el ciphertext leído desde SQLite se envía a
`POST /confidentiality/decrypt`.

La clave Fernet se conserva en `.keys/encryption.key`. Se crea automáticamente
la primera vez y se reutiliza en los siguientes arranques.

## Integridad

El texto original se envía a `POST /integrity/sign`, que genera una firma
HMAC-SHA256. La firma se guarda junto al ciphertext. Después de recuperar y
descifrar un registro, el chat envía el plaintext recuperado y su firma a
`POST /integrity/verify`.

La interfaz muestra primero `No verificado` y después cambia a `Mensaje
verificado` o `Integridad comprometida`. La clave HMAC se conserva en
`.keys/signing.key`.

## SQLite

`database.py` crea automáticamente `chat.db` y la tabla `messages`. Sus campos
principales son:

- `id`
- `sender`
- `recipient`
- `ciphertext`
- `signature`
- `timestamp`
- `is_demo` y `source_message_id`, usados solamente para identificar copias de
  la demostración

El texto plano nunca se guarda en SQLite. Solo existe temporalmente mientras se
envía a la CIA API o se muestra en el navegador.

## Instalación y ejecución

El entorno virtual ya está incluido en el entorno de la práctica. Para
activarlo:

```bash
source .venv/bin/activate
```

Si fuera necesario recrear las dependencias:

```bash
python -m pip install -r requirements.txt
```

Abre una primera terminal, activa el entorno e inicia la CIA API:

```bash
uvicorn cia_api:app --host 127.0.0.1 --port 8000
```

Abre una segunda terminal, activa el entorno e inicia el chat:

```bash
uvicorn chat_app:app --host 127.0.0.1 --port 8001
```

Abre en el navegador:

```text
http://127.0.0.1:8001
```

La documentación interactiva de la CIA API está disponible en:

```text
http://127.0.0.1:8000/docs
```

## Probar los dos usuarios

1. Abre `http://127.0.0.1:8001` en dos pestañas.
2. Selecciona **Usuario A** en la primera pestaña.
3. Selecciona **Usuario B** en la segunda pestaña.
4. Envía mensajes desde ambas pestañas.
5. Espera hasta 2,5 segundos para observar la actualización automática.
6. Observa la transición de `No verificado` a `Mensaje verificado`.

La selección se guarda en `sessionStorage`, por lo que cada pestaña puede usar
un usuario diferente.

## Demostración de alteración

Cada mensaje normal muestra el botón **DEMO: crear copia alterada**.

1. Envía un mensaje y comprueba que aparece como `Mensaje verificado`.
2. Pulsa el botón de demostración bajo ese mensaje.
3. El backend descifra el registro original y añade la marca
   `[ALTERADO - DEMO]` temporalmente.
4. Cifra el contenido alterado, pero conserva intencionadamente la firma del
   mensaje original.
5. Guarda una copia nueva sin modificar ni eliminar el mensaje original.
6. La copia se descifra correctamente, pero la CIA API responde `valid: false`
   y la interfaz muestra `Integridad comprometida`.

Esta función solo afecta al mensaje seleccionado y está separada bajo la ruta
`POST /api/demo/messages/{id}/tamper`.

## Recorrido de un mensaje

1. El navegador envía remitente, destinatario y texto a `chat_app.py`.
2. El chat llama por HTTP a `/confidentiality/encrypt`.
3. El chat llama por HTTP a `/integrity/sign`.
4. `database.py` guarda ciphertext, firma, usuarios y fecha en SQLite.
5. El navegador consulta la conversación y recibe metadatos leídos de SQLite.
6. La interfaz crea la burbuja con el estado `No verificado`.
7. El chat lee el registro y llama a `/confidentiality/decrypt` para mostrarlo.
8. El chat vuelve a leer el registro y llama a `/integrity/verify`.
9. La interfaz muestra el resultado de integridad.
