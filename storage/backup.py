import shutil

from storage import encryption as crypt

BACKUP_FILE = crypt.VAULT_FILE.parent / "backups" / "vault_previous.blitz"

##crea la cartella nuova (se non c'è), poi copio il vault che è già cifrato 
##poi alla fine salvo il nuovo vault cifrato
def save_with_backup(data, data_key):
    BACKUP_FILE.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(crypt.VAULT_FILE, BACKUP_FILE)  # copia, non sposta
    crypt.save_vault(data, data_key)