#!/bin/sh
# Khởi tạo lần đầu trong container: khóa phiên bền vững + CSDL demo; các lần sau chỉ migrate (giữ dữ liệu).
set -e
cd /app
if [ -z "$SECRET_KEY" ]; then
    # Nhiều worker Gunicorn phải dùng chung một khóa phiên – sinh một lần, lưu trong volume instance/
    if [ ! -s instance/.secret_key ]; then
        python -c "import secrets; print(secrets.token_hex(32))" > instance/.secret_key
        chmod 600 instance/.secret_key
    fi
    SECRET_KEY="$(cat instance/.secret_key)"
    export SECRET_KEY
fi
if [ ! -f "${CANHO_DATABASE:-instance/canho.sqlite3}" ]; then
    flask --app app init-db
else
    flask --app app migrate
fi
exec "$@"
