"""Безопасное окно ввода GitHub-токена (PAT) для push в репозиторий.

Запуск на своём компьютере:
    python tools\\enter_github_token.py

Токен вводится в маскированное поле (show="*"), не печатается в консоль
и не попадает в репозиторий: сохраняется только в локальный файл
``.github-token.local`` рядом с этим скриптом (добавлен в .gitignore),
после чего этот файл нужно прикрепить к чату с Manus — агент использует
токен один раз для push и удаляет файл.

Рекомендуемый токен: Fine-grained PAT только для репозитория
7EnKo/pvpn-next-win, право Contents: Read and write, срок — короткий.
После push токен можно отозвать на GitHub.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", ".github-token.local")


def main():
    root = tk.Tk()
    root.title("GitHub-токен для push — PVPN-Next")
    root.geometry("520x280")
    root.minsize(480, 260)
    root.configure(bg="#1C1B24")

    tk.Label(root, text="Вставьте GitHub-токен (PAT)", bg="#1C1B24", fg="#FFFFFF",
             font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=20, pady=(18, 6))
    tk.Label(root,
             text=("Токен нужен только для загрузки (push) изменений UI в репозиторий\n"
                   "7EnKo/pvpn-next-win. Поле маскированное, токен не выводится на экран,\n"
                   "не печатается в консоль и не сохраняется в git — он запишется\n"
                   "в локальный файл .github-token.local, который вы прикрепите к чату."),
             bg="#1C1B24", fg="#A7A4B5", font=("Segoe UI", 10), justify="left").pack(
        anchor="w", padx=20, pady=(0, 12))

    var = tk.StringVar()
    ent = tk.Entry(root, textvariable=var, show="*", bg="#292733", fg="#FFFFFF",
                   insertbackground="#FFFFFF", relief="flat", bd=0,
                   highlightthickness=0, font=("Segoe UI", 12))
    ent.pack(fill="x", padx=20, pady=(0, 10))
    ent.focus_set()

    status = tk.Label(root, text="", bg="#1C1B24", fg="#4AB89A", font=("Segoe UI", 10))
    status.pack(anchor="w", padx=20)

    def save():
        token = var.get().strip()
        if not token:
            messagebox.showwarning("Токен", "Поле пустое — вставьте токен.")
            return
        # Basic sanity: GitHub PATs look like ghp_..., github_pat_..., or hex.
        if len(token) < 20:
            messagebox.showwarning("Токен", "Похоже, токен слишком короткий. Проверьте, что вставили его целиком.")
            return
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(token + "\n")
        try:
            os.chmod(OUT, 0o600)
        except Exception:
            pass
        var.set("")
        status.configure(text="Готово. Файл .github-token.local сохранён — прикрепите его к чату.")
        root.title("Готово — прикрепите файл к чату")

    btn = tk.Button(root, text="Сохранить токен", bg="#6D4AFF", fg="#FFFFFF", relief="flat",
                    font=("Segoe UI", 12, "bold"), command=save)
    btn.pack(fill="x", padx=20, pady=(8, 0), ipady=6)
    ent.bind("<Return>", lambda _e: save())

    tk.Label(root,
             text=("Рекомендуется: fine-grained PAT → только 7EnKo/pvpn-next-win → "
                   "Contents: Read and write.\nОтзовите токен на GitHub после push."),
             bg="#1C1B24", fg="#6D697D", font=("Segoe UI", 9), justify="left").pack(
        anchor="w", padx=20, pady=(14, 0))

    root.mainloop()


if __name__ == "__main__":
    main()
