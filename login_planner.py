import sys
import os
import socket
import uuid
import json
from pathlib import Path
from tkinter import messagebox

# --- Dependências de terceiros ---
import requests
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtWidgets import QDialog, QMessageBox
from PyQt6.QtGui import QIcon

# ====================================================================================
#   CONFIGURAÇÃO E CONSTANTES GLOBAIS
# ====================================================================================
BASE_DIR = Path(__file__).resolve().parent

UI_LOGIN_FILENAME = "login_dialog.ui"
QSS_FILENAME = "login.qss"
CONFIG_JSON_FILENAME = "client_config.json"
SESSION_JSON_FILENAME = "planner_session.json"   # sessão do Planner

UI_LOGIN = BASE_DIR / UI_LOGIN_FILENAME
QSS_FILE = BASE_DIR / QSS_FILENAME
CONFIG_JSON = BASE_DIR / CONFIG_JSON_FILENAME
SESSION_JSON = BASE_DIR / SESSION_JSON_FILENAME

DEFAULT_SERVER = "https://user-ferranco.onrender.com"   # ajuste se mudar o servidor


def resource_path(relative_path: str) -> str:
    """Retorna o caminho absoluto para o recurso (dev e PyInstaller)."""
    try:
        base_path = sys._MEIPASS  # type: ignore
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# ====================================================================================
#   SESSÃO DO PLANNER (JSON SIMPLES)
# ====================================================================================

def write_session(username: str):
    """Cria/atualiza o arquivo de sessão do Planner."""
    data = {"username": username}
    try:
        with open(SESSION_JSON, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        print(f"[SESSION] Erro ao salvar sessão: {e}")


def read_session():
    """Lê a sessão atual (se existir). Retorna dict ou None."""
    if not SESSION_JSON.exists():
        return None
    try:
        with open(SESSION_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[SESSION] Erro ao ler sessão: {e}")
        return None


def delete_session():
    """Apaga o arquivo de sessão do Planner."""
    try:
        if SESSION_JSON.exists():
            SESSION_JSON.unlink()
    except Exception as e:
        print(f"[SESSION] Erro ao apagar sessão: {e}")


# ====================================================================================
#   ConfigStore  (igual ao seu login atual)
# ====================================================================================
class ConfigStore:
    def __init__(self, config_path: Path):
        self.path = config_path
        self.data = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return {}
        return {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value):
        self.data[key] = value

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4)
        except IOError as e:
            print(f"Erro ao salvar configuração: {e}")


# ====================================================================================
#   LicensingAPI (igual ao seu login atual)
# ====================================================================================
class LicensingAPI:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def set_base(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def ping(self) -> bool:
        try:
            self.session.get(self.base_url, timeout=25)
            return True
        except requests.RequestException:
            return False

    def login(self, username: str, password: str):
        try:
            r = self.session.post(
                f"{self.base_url}/login",
                json={"username": username, "password": password},
                timeout=20,
            )
            if r.status_code == 200:
                return True, "OK", r.json().get("auth_code")
            return False, f"{r.status_code}: {r.text}", None
        except Exception as e:
            return False, str(e), None

    def claim_auth(self, auth_code: str, installation_id: str):
        try:
            r = self.session.post(
                f"{self.base_url}/claim-auth",
                json={"auth_code": auth_code, "installation_id": installation_id},
                timeout=20,
            )
            if r.status_code == 200:
                return True, "OK", r.json().get("refresh_token")
            return False, f"{r.status_code}: {r.text}", None
        except Exception as e:
            return False, str(e), None

    def renew(self, refresh_token: str):
        try:
            headers = {"Authorization": f"Bearer {refresh_token}"}
            r = self.session.post(
                f"{self.base_url}/renew", headers=headers, json={}, timeout=20
            )
            return (True, "OK") if r.status_code == 200 else (False, f"{r.status_code}: {r.text}")
        except Exception as e:
            return False, str(e)


# ====================================================================================
#   LoginController (igual ao seu, apenas sem chamar MainWindow)
# ====================================================================================
class LoginController:
    def __init__(self, ui_dialog, api: LicensingAPI, config_store: ConfigStore):
        self.ui = ui_dialog
        self.api = api
        self.cfg = config_store

        if hasattr(self.ui, "loginButton"):
            self.ui.loginButton.clicked.connect(self.on_login_clicked)
        if hasattr(self.ui, "passwordLineEdit"):
            self.ui.passwordLineEdit.returnPressed.connect(self.on_login_clicked)
        if hasattr(self.ui, "cancelButton"):
            self.ui.cancelButton.clicked.connect(self.ui.reject)

    def prefill(self, default_server: str):
        if hasattr(self.ui, "installationLineEdit"):
            self.ui.installationLineEdit.setText(self.cfg.get("installation_id", ""))
            self.ui.installationLineEdit.setReadOnly(True)
        if hasattr(self.ui, "serverLineEdit"):
            self.ui.serverLineEdit.setText(self.cfg.get("server_base_url", default_server))
        if hasattr(self.ui, "usernameLineEdit"):
            self.ui.usernameLineEdit.setText(self.cfg.get("last_username", ""))

    def on_login_clicked(self):
        server = self._text("serverLineEdit")
        user = self._text("usernameLineEdit")
        pwd = self._text("passwordLineEdit")

        if not all([server, user, pwd]):
            QMessageBox.warning(self.ui, "Atenção", "Preencha servidor, usuário e senha.")
            return

        self.api.set_base(server)
        self._status("Autenticando...")
        self._enable_controls(False)

        ok, msg, auth_code = self.api.login(user, pwd)
        if not ok:
            self._status(msg)
            self._enable_controls(True)
            return

        inst_id = self.cfg.get("installation_id")
        ok, msg, refresh = self.api.claim_auth(auth_code, inst_id)
        if not ok:
            self._status(msg)
            self._enable_controls(True)
            return

        self.cfg.set("server_base_url", server)
        self.cfg.set("last_username", user)
        self.cfg.set("refresh_token", refresh)
        self.cfg.save()

        # Cria sessão do Planner usando o username
        write_session(user)

        self.ui.accept()

    def _text(self, widget_name):
        widget = getattr(self.ui, widget_name, None)
        return widget.text().strip() if widget else ""

    def _status(self, text):
        if hasattr(self.ui, "statusLabel"):
            self.ui.statusLabel.setText(text)

    def _enable_controls(self, enabled: bool):
        for name in [
            "serverLineEdit",
            "usernameLineEdit",
            "passwordLineEdit",
            "loginButton",
            "cancelButton",
        ]:
            widget = getattr(self.ui, name, None)
            if widget:
                widget.setEnabled(enabled)


# ====================================================================================
#   Worker (igual ao seu)
# ====================================================================================
class Worker(QObject):
    finished = pyqtSignal()
    task = None
    api: LicensingAPI | None = None

    def run(self):
        if self.task and self.api:
            self.task(self.api)
        self.finished.emit()


# ====================================================================================
#   Funções auxiliares
# ====================================================================================
def ensure_installation_id(cfg: ConfigStore) -> str:
    inst = cfg.get("installation_id")
    if not inst:
        inst = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
        cfg.set("installation_id", inst)
        cfg.save()
    return inst


# ====================================================================================
#   FUNÇÃO PRINCIPAL DE LOGIN PARA O PLANNER
# ====================================================================================
def run_login() -> tuple[bool, str | None]:
    """
    Executa a tela de login.
    Retorna: (success: bool, username: str | None)
    Se login OK, também grava planner_session.json com {"username": ...}
    """

    app = QtWidgets.QApplication.instance()
    created_app = False
    if app is None:
        created_app = True
        app = QtWidgets.QApplication(sys.argv)

    # Verifica arquivos UI / QSS
    if not UI_LOGIN.exists() or not QSS_FILE.exists():
        QMessageBox.critical(
            None,
            "Erro de Arquivo",
            f"Não foi possível encontrar {UI_LOGIN_FILENAME} ou {QSS_FILENAME}.",
        )
        return False, None

    # Aplica QSS
    try:
        with open(QSS_FILE, "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())
    except Exception as e:
        print(f"Erro ao carregar QSS: {e}")

    # Config / API
    cfg = ConfigStore(CONFIG_JSON)
    ensure_installation_id(cfg)
    api = LicensingAPI(cfg.get("server_base_url", DEFAULT_SERVER))

    # Carrega UI
    dialog = uic.loadUi(str(UI_LOGIN))
    icon_path = resource_path("ATS.ico")
    if os.path.exists(icon_path):
        dialog.setWindowIcon(QIcon(icon_path))

    controller = LoginController(dialog, api, cfg)
    controller.prefill(DEFAULT_SERVER)

    # Thread para ping inicial
    thread = QThread()
    worker = Worker()
    worker.api = api
    worker.task = lambda api_client: api_client.ping()
    worker.moveToThread(thread)

    def on_ping_finished():
        controller._status("Pronto para autenticação.")
        controller._enable_controls(True)
        dialog.activateWindow()
        if hasattr(controller.ui, "usernameLineEdit"):
            controller.ui.usernameLineEdit.setFocus()
        thread.quit()
        thread.wait()

    thread.started.connect(worker.run)
    worker.finished.connect(on_ping_finished)

    controller._status("Conectando ao servidor, por favor aguarde...")
    controller._enable_controls(False)
    dialog.show()
    thread.start()

    result = dialog.exec()
    if created_app:
        # se criamos o app aqui, encerramos ele agora
        app.quit()

    if result == QDialog.DialogCode.Accepted:
        username = cfg.get("last_username")
        return True, username
    else:
        return False, None


if __name__ == "__main__":
    ok, user = run_login()
    if not ok or not user:
        print("Login cancelado ou falhou.")
        sys.exit(1)

    print(f"Login OK para o usuário: {user}")

    # IMPORTA O PLANNER E ABRE A JANELA PRINCIPAL
    try:
        from planner_finaceiro import ProApp
        app = ProApp(username=user)
        app.mainloop()
    except Exception as e:
        print(f"Erro ao iniciar o Planner: {e}")
        messagebox.showerror("Erro", f"Falha ao iniciar o aplicativo: {e}")
    finally:
        # Ao fechar o Planner, apaga a sessão JSON
        delete_session()