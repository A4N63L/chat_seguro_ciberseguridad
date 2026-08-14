"""FastAPI backend for the secure chat web application."""

import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import database


BASE_DIR = Path(__file__).resolve().parent
CIA_API_URL = "http://127.0.0.1:8000"
USERS = ("Usuario A", "Usuario B")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database.initialize_database()
    yield


app = FastAPI(title="Chat Seguro", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


class MessageRequest(BaseModel):
    sender: str
    recipient: str
    message: str = Field(min_length=1, max_length=2000)


def _other_user(user: str) -> str:
    if user not in USERS:
        raise HTTPException(status_code=400, detail="Usuario no válido.")
    return USERS[1] if user == USERS[0] else USERS[0]


def _validate_pair(sender: str, recipient: str) -> None:
    if sender not in USERS or recipient not in USERS or sender == recipient:
        raise HTTPException(
            status_code=400,
            detail="El remitente y destinatario deben ser los dos usuarios del chat.",
        )


def _cia_post(path: str, payload: dict) -> dict:
    """Call the professor-provided CIA API using only the standard library."""
    request = Request(
        f"{CIA_API_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise HTTPException(
            status_code=502,
            detail=f"La CIA API rechazó la operación ({error.code}).",
        ) from error
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=502,
            detail="No se pudo comunicar correctamente con la CIA API.",
        ) from error


def _get_message_or_404(message_id: int) -> dict:
    message = database.get_message(message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="Mensaje no encontrado.")
    return message


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/messages")
def list_messages(user: str = Query(...)):
    """Read conversation metadata from SQLite; no in-memory message list exists."""
    other_user = _other_user(user)
    return {"messages": database.get_conversation(user, other_user)}


@app.post("/api/messages", status_code=201)
def send_message(payload: MessageRequest):
    _validate_pair(payload.sender, payload.recipient)
    plaintext = payload.message.strip()
    if not plaintext:
        raise HTTPException(status_code=400, detail="El mensaje no puede estar vacío.")

    # CIFRADO: the chat backend sends the temporary plaintext to the CIA API.
    encrypted = _cia_post(
        "/confidentiality/encrypt",
        {"message": plaintext},
    )

    # FIRMA: HMAC-SHA256 is also produced by the CIA API, over the plaintext.
    signed = _cia_post(
        "/integrity/sign",
        {"message": plaintext},
    )

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # ALMACENAMIENTO SQLITE: only ciphertext and signature are persisted.
    message_id = database.save_message(
        payload.sender,
        payload.recipient,
        encrypted["ciphertext"],
        signed["signature"],
        timestamp,
    )
    return {"id": message_id, "timestamp": timestamp}


@app.get("/api/messages/{message_id}/content")
def decrypt_message(message_id: int):
    message = _get_message_or_404(message_id)

    # DESCIFRADO: the ciphertext comes from SQLite and is sent to the CIA API.
    decrypted = _cia_post(
        "/confidentiality/decrypt",
        {"ciphertext": message["ciphertext"]},
    )
    return {"plaintext": decrypted["plaintext"]}


@app.post("/api/messages/{message_id}/verify")
def verify_message(message_id: int):
    message = _get_message_or_404(message_id)

    # The corresponding plaintext is recovered from the SQLite ciphertext.
    decrypted = _cia_post(
        "/confidentiality/decrypt",
        {"ciphertext": message["ciphertext"]},
    )

    # VERIFICACIÓN: the recovered message and stored signature go to CIA API.
    verification = _cia_post(
        "/integrity/verify",
        {
            "message": decrypted["plaintext"],
            "signature": message["signature"],
        },
    )
    return {"valid": verification["valid"]}


@app.post("/api/demo/messages/{message_id}/tamper", status_code=201)
def create_tampered_demo(message_id: int):
    """DEMONSTRATION: create one altered copy while preserving the original."""
    original = _get_message_or_404(message_id)
    if original["is_demo"]:
        raise HTTPException(status_code=400, detail="El mensaje ya es una copia DEMO.")

    decrypted = _cia_post(
        "/confidentiality/decrypt",
        {"ciphertext": original["ciphertext"]},
    )
    altered_plaintext = f'{decrypted["plaintext"]} [ALTERADO - DEMO]'
    altered_encrypted = _cia_post(
        "/confidentiality/encrypt",
        {"message": altered_plaintext},
    )

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # DEMO: save altered ciphertext with the ORIGINAL signature. The plaintext
    # is not stored, and the source record remains unchanged.
    demo_id = database.save_message(
        original["sender"],
        original["recipient"],
        altered_encrypted["ciphertext"],
        original["signature"],
        timestamp,
        is_demo=True,
        source_message_id=original["id"],
    )
    return {"id": demo_id, "source_message_id": original["id"]}
