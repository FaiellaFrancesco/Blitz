"""Archivio cifrato di Blitz (vault.blitz).
 
password + salt --Argon2id--> chiave della password
chiave della password --AES-GCM--> apre la chiave dei dati (data_key)
data_key --AES-GCM--> apre i dati (l'Excel)
 
Password, chiavi e dati in chiaro non vengono mai scritti sul disco.
"""
import json
import os
 
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from platformdirs import user_data_path
 
VAULT_FILE = user_data_path("Blitz", appauthor=False) / "vault.blitz"
VERSION = 1
SALT_SIZE = 16   # byte
NONCE_SIZE = 12  # byte, la misura consigliata per AES-GCM
KEY_SIZE = 32    # byte = 256 bit
PASSWORD_MIN_LENGTH = 5 # caratteri, non byte
 
class WrongPassword(Exception):
    """La password non apre l'archivio."""
 
 
class DamagedVault(Exception):
    """L'archivio e' rovinato o e' stato modificato."""
 
 
# ---------- Crittografia ----------
 
def derive_key(password, salt):
    """Trasforma la password in una chiave. E' lenta apposta."""
    kdf = Argon2id(
        salt=salt,
        length=KEY_SIZE,
        iterations=2,
        lanes=8,
        memory_cost=102400,  # 100 MiB
    )
    return kdf.derive(password.encode("utf-8"))
 
 
def encrypt(data, key):
    """Cifra i byte. Il nonce e' nuovo ogni volta e sta all'inizio."""
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(key).encrypt(nonce, data, None)
 
 
def decrypt(blob, key):
    """Decifra i byte. Da' InvalidTag se la chiave o i dati non tornano."""
    nonce, ciphertext = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    return AESGCM(key).decrypt(nonce, ciphertext, None)
 
 
# ---------- File ----------
 
def _read_vault(vault_file):
    try:
        vault = json.loads(vault_file.read_text(encoding="utf-8"))
        version = vault["version"]
        fields = {name: bytes.fromhex(vault[name])
                  for name in ("salt", "password_key", "data")}
    except (ValueError, KeyError, TypeError) as error:
        raise DamagedVault("Il file non e' un archivio di Blitz valido.") from error
    if version != VERSION:
        raise DamagedVault(f"Versione dell'archivio non supportata: {version}")
    return fields
 
 
def _write_vault(fields, vault_file):
    """Scrive un file nuovo e poi lo scambia: mai un archivio a meta'."""
    vault = {"version": VERSION}
    vault.update({name: value.hex() for name, value in fields.items()})
    vault_file.parent.mkdir(parents=True, exist_ok=True)
    temp_file = vault_file.with_suffix(".tmp")
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(vault, file)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temp_file, vault_file)
 
 
# ---------- Funzioni da usare nel resto di Blitz ----------
 
def vault_exists(vault_file=VAULT_FILE):
    """False = primo avvio, bisogna creare la password."""
    return vault_file.exists()
 
 
def create_vault(password, data, vault_file=VAULT_FILE):
    """Primo avvio: crea l'archivio con dentro data (byte). Restituisce data_key."""
    if not password:
        raise ValueError("La password non puo' essere vuota.")
    if vault_file.exists():
        raise FileExistsError(f"L'archivio esiste gia': {vault_file}")
    salt = os.urandom(SALT_SIZE)
    data_key = os.urandom(KEY_SIZE)
    _write_vault({
        "salt": salt,
        "password_key": encrypt(data_key, derive_key(password, salt)),
        "data": encrypt(data, data_key),
    }, vault_file)
    return data_key
 
 
def open_vault(password, vault_file=VAULT_FILE):
    """Avvii successivi: restituisce (data, data_key)."""
    fields = _read_vault(vault_file)
    try:
        data_key = decrypt(fields["password_key"], derive_key(password, fields["salt"]))
    except InvalidTag as error:
        raise WrongPassword("Password sbagliata.") from error
    try:
        data = decrypt(fields["data"], data_key)
    except InvalidTag as error:
        raise DamagedVault("I dati dell'archivio sono stati modificati.") from error
    return data, data_key
 
 
def save_vault(data, data_key, vault_file=VAULT_FILE):
    """Sostituisce i dati nell'archivio. Password e salt restano uguali."""
    fields = _read_vault(vault_file)
    fields["data"] = encrypt(data, data_key)
    _write_vault(fields, vault_file)
 