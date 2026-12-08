"""Set or reset the parliamentary administrator and news-editor credentials."""

import argparse
import getpass

from werkzeug.security import generate_password_hash

from db_config import get_connection
from parliament_members import _ensure_voting_tables


def _read_password(role_label):
    while True:
        password = getpass.getpass(f"كلمة مرور {role_label} (12 حرفاً على الأقل): ")
        if len(password) < 12:
            print("كلمة المرور قصيرة؛ استخدم 12 حرفاً على الأقل.")
            continue
        confirmation = getpass.getpass("أعد كتابة كلمة المرور: ")
        if password != confirmation:
            print("كلمتا المرور غير متطابقتين.")
            continue
        return generate_password_hash(password)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--role",
        choices=("admin", "editor"),
        help="إعداد دور واحد فقط بدلاً من إعداد المسؤول والمحرر معاً.",
    )
    args = parser.parse_args()

    connection = get_connection()
    if connection is None:
        raise RuntimeError("تعذر الاتصال بقاعدة البيانات assemble_db.")

    try:
        _ensure_voting_tables(connection)
        cursor = connection.cursor()
        account_prompts = {
            "admin": ("اسم مستخدم المسؤول [admin]: ", "admin", "المسؤول"),
            "editor": (
                "اسم مستخدم محرر الأخبار [editor]: ",
                "editor",
                "محرر الأخبار",
            ),
        }
        roles = (args.role,) if args.role else ("admin", "editor")
        accounts = tuple(
            (role, input(account_prompts[role][0]).strip() or account_prompts[role][1])
            for role in roles
        )
        if any(len(username) > 120 for _, username in accounts):
            raise ValueError("يجب ألا يتجاوز اسم المستخدم 120 حرفاً.")
        if len(accounts) > 1 and accounts[0][1] == accounts[1][1]:
            raise ValueError("يجب اختيار اسمَي مستخدم مختلفين.")

        password_hashes = {
            role: _read_password(account_prompts[role][2])
            for role in roles
        }
        for role, username in accounts:
            cursor.execute(
                """
                UPDATE parliament_staff_accounts
                SET username = %s, password_hash = %s, is_active = TRUE
                WHERE role = %s
                """,
                (username, password_hashes[role], role),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"تعذر إعداد حساب الدور: {role}")
        connection.commit()
        if args.role:
            print("تم حفظ حساب الدور المحدد. كلمة المرور مخزنة بصيغة hash.")
        else:
            print("تم حفظ الحسابين في قاعدة البيانات. كلمات المرور مخزنة بصيغة hash.")
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


if __name__ == "__main__":
    main()
