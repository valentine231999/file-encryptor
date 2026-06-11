import os
import base64
import hashlib
import random
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path
from cryptography.fernet import Fernet

# --- КОНФИГУРАЦИЯ СИМУЛЯТОРА ---
ALPHABET = "12345678abcdfrgsnv"
KEY_LENGTH = 10


def generate_keys() -> tuple[str, bytes]:
    """Генерация читаемого пароля и AES-ключа."""
    user_code = "".join(random.choice(ALPHABET) for _ in range(KEY_LENGTH))
    raw_hash = hashlib.sha256(user_code.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(raw_hash)
    return user_code, fernet_key


def is_path_safe(path_str: str) -> bool:
    """Проверка безопасности папки (защита критических директорий ОС)."""
    if not path_str:
        return False

    p = Path(path_str).resolve()

    # 1. Проверка существования
    if not p.exists() or not p.is_dir():
        return False

    # 2. Защита по глубине вложенности (запрет на корни дисков и папки 1 уровня)
    if len(p.parts) <= 2:
        return False

    # 3. Проверка по реальным системным путям через переменные окружения
    critical_paths = []
    for env in ["SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "USERPROFILE", "ALLUSERSPROFILE"]:
        val = os.environ.get(env)
        if val:
            critical_paths.append(Path(val).resolve())

    for sys_path in critical_paths:
        if sys_path.name in ["Windows", "Program Files", "Program Files (x86)"]:
            if p.is_relative_to(sys_path) or p == sys_path:
                return False
        else:
            if p == sys_path:
                return False

    # 4. Эвристическая проверка на "цифровые отпечатки" ОС
    telltale_indicators = ["system32", "explorer.exe", "ntoskrnl.exe", "System32"]
    for indicator in telltale_indicators:
        if (p / indicator).exists():
            return False

    return True


def encrypt_file(file_path: Path, fernet: Fernet) -> None:
    """Шифрование одного файла и удаление оригинала."""
    data = file_path.read_bytes()
    new_path = file_path.with_suffix(file_path.suffix + ".locked")
    new_path.write_bytes(fernet.encrypt(data))
    file_path.unlink()


# --- ШАБЛОН ДЕШИФРАТОРА ДЛЯ КОНСОЛИ ---
DECRYPTOR_TEMPLATE = """# -*- coding: utf-8 -*-
import os
import sys
import base64
import hashlib
from pathlib import Path
from cryptography.fernet import Fernet

TARGET_DIR = Path(r"{target_path}")
BAT_PATH = Path(r"{bat_path}")
USER_CODE = "{user_code}"
FERNET_KEY = {fernet_key}

def decrypt_file(file_path, fernet):
    try:
        data = file_path.read_bytes()
        new_path = file_path.with_suffix("")
        new_path.write_bytes(fernet.decrypt(data))
        file_path.unlink()
    except Exception:
        pass

print("=" * 60)
print("             ОКНО РАЗБЛОКИРОВКИ ФАЙЛОВ (СИМУЛЯТОР)")
print("=" * 60)
print(f"[!] Целевая папка: {{TARGET_DIR}}")
print(f"[🔑] ВНИМАНИЕ! ТЕСТОВЫЙ ПАРОЛЬ ДЛЯ ВВОДА: {{USER_CODE}}")
print("-" * 60)

while True:
    code = input("Введите 10-значный ключ разблокировки > ").strip()
    if code == USER_CODE:
        print("[+] Ключ верный! Восстановление исходных файлов...")
        fernet = Fernet(FERNET_KEY)
        for file in TARGET_DIR.rglob("*"):
            if file.is_file() and file.suffix == ".locked":
                decrypt_file(file, fernet)

        print("[🎉] Симуляция успешно завершена! Данные восстановлены.")

        # Самоуничтожение дешифратора и bat-файла
        try:
            if BAT_PATH.exists():
                BAT_PATH.unlink()
            Path(__file__).unlink()
        except Exception:
            pass

        input("\\nНажмите Enter для выхода...")
        break
    else:
        print("[-] НЕВЕРНЫЙ КЛЮЧ! Попробуйте еще раз.")
"""


# --- ГРАФИЧЕСКИЙ ИНТЕРФЕЙС (GUI) ---
class SafeLockerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Safe Locker v1.0")
        self.geometry("460x160")
        self.resizable(False, False)
        self.configure(bg="#e0e0e0")

        # Список для междпоточного сбора ошибок файловой системы
        self.failed_files: list[str] = []

        # Заголовок
        tk.Label(
            self,
            text="Обучающий симулятор шифровальщика",
            font=("Arial", 11, "bold"),
            bg="#e0e0e0",
            fg="#222"
        ).pack(pady=10)

        # Контейнер для выбора пути
        frame = tk.Frame(self, bg="#e0e0e0")
        frame.pack(pady=5, fill="x", padx=20)

        self.path_entry = tk.Entry(frame, font=("Arial", 9), width=38)
        self.path_entry.pack(side="left", padx=5, expand=True, fill="x")

        browse_btn = tk.Button(frame, text="Выбрать папку...", command=self.browse_folder, font=("Arial", 9))
        browse_btn.pack(side="right", padx=5)

        # Кнопка запуска
        self.encrypt_btn = tk.Button(
            self,
            text="ЗАШИФРОВАТЬ",
            command=self.start_encryption,
            font=("Arial", 10, "bold"),
            bg="#cd5c5c",
            fg="white",
            width=22
        )
        self.encrypt_btn.pack(pady=15)

    def browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, folder)

    def start_encryption(self):
        path_str = self.path_entry.get().strip()
        if not path_str:
            messagebox.showwarning("Внимание", "Пожалуйста, выберите целевую папку!")
            return

        if not is_path_safe(path_str):
            messagebox.showerror(
                "Критическая блокировка",
                "ОБНАРУЖЕНА СИСТЕМНАЯ ИЛИ КРИТИЧЕСКАЯ ДИРЕКТОРИЯ!\n\n"
                "Скрипт заблокировал action. Пожалуйста, выберите безопасную тестовую папку."
            )
            return

        self.encrypt_btn.config(state="disabled", text="Шифрование...")

        # Запуск шифрования в отдельном потоке, чтобы GUI не зависал
        threading.Thread(target=self.encryption_worker, args=(path_str,), daemon=True).start()

    def encryption_worker(self, path_str: str):
        target_path = Path(path_str)
        user_code, fernet_key = generate_keys()
        fernet = Fernet(fernet_key)
        self.failed_files = []

        # 1. Пофайловый обход директории и шифрование
        for file in target_path.rglob("*"):
            if file.is_file() and file.name != "decryptor.py" and file.suffix != ".locked":
                try:
                    encrypt_file(file, fernet)
                except Exception as e:
                    # Логируем ошибки доступа (занятые файлы, системные ограничения)
                    self.failed_files.append(f"{file.name} ({e.__class__.__name__})")

        # 2. Поиск пути к Рабочему столу (с проверкой OneDrive и RU-локализации)
        desktop_path = Path.home() / "Desktop"
        if not desktop_path.exists():
            onedrive_desktop = Path.home() / "OneDrive" / "Desktop"
            ru_desktop = Path.home() / "Рабочий стол"

            if onedrive_desktop.exists():
                desktop_path = onedrive_desktop
            elif ru_desktop.exists():
                desktop_path = ru_desktop
            else:
                desktop_path = target_path  # Фолбек: сохраняем bat прямо в зашифрованную папку

        decryptor_path = target_path / "decryptor.py"
        bat_path = desktop_path / "РАЗБЛОКИРОВАТЬ.bat"

        formatted_code = DECRYPTOR_TEMPLATE.format(
            target_path=str(target_path),
            bat_path=str(bat_path),
            user_code=user_code,
            fernet_key=str(fernet_key)
        )

        try:
            decryptor_path.write_text(formatted_code, encoding="utf-8")
            # 3. Создание BAT-ярлыка для запуска скрипта через консоль
            bat_content = f'@echo off\nchcp 65001 > nul\npython "{decryptor_path}"\n'
            bat_path.write_text(bat_content, encoding="utf-8")
        except Exception as e:
            self.failed_files.append(f"Создание скриптов дешифрации ({e.__class__.__name__})")

        # Передача управления основному потоку GUI после завершения задач
        self.after(0, self.encryption_complete)

    def encryption_complete(self):
        self.encrypt_btn.config(state="normal", text="ЗАШИФРОВАТЬ")

        # Вывод результатов в зависимости от наличия ошибок
        if self.failed_files:
            errors_str = "\n".join(self.failed_files[:5])
            if len(self.failed_files) > 5:
                errors_str += f"\n...и еще {len(self.failed_files) - 5} файлов."

            messagebox.showwarning(
                "Завершено с предупреждениями",
                f"Часть файлов не удалось обработать:\n\n{errors_str}\n\n"
                "Проверьте права доступа к этим файлам."
            )
        else:
            messagebox.showinfo(
                "Симуляция успешна",
                "Все файлы в выбранной папке были зашифрованы алгоритмом AES.\n\n"
                "На вашем Рабочем столе создан файл 'РАЗБЛОКИРОВАТЬ.bat'.\n"
                "Запустите его, чтобы открыть терминал и восстановить данные."
            )

        self.destroy()  # Закрытие главного окна


if __name__ == "__main__":
    app = SafeLockerApp()
    app.mainloop()