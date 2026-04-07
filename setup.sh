#!/usr/bin/env bash
set -euo pipefail

PROJECT_NAME="Студенческий трекер достижений"
DB_NAME="student_achievements"
DB_USER="web_user"
DB_PASS="WebUser2026!@#Strong"
PYTHON_BIN="python3"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

print_step() {
  echo
  echo "========================================="
  echo "$1"
  echo "========================================="
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "❌ Не найдена команда: $1"
    exit 1
  fi
}

print_step "🚀 Установка: ${PROJECT_NAME}"

require_cmd "$PYTHON_BIN"
require_cmd pip3
require_cmd mysql

if [ ! -d venv ]; then
  echo "📦 Создаю виртуальное окружение..."
  "$PYTHON_BIN" -m venv venv
else
  echo "✅ venv уже существует"
fi

# shellcheck disable=SC1091
source venv/bin/activate

echo "📦 Устанавливаю зависимости..."
pip install --upgrade pip
pip install -r requirements.txt

mkdir -p static/uploads/diplomas

if [ ! -f .env ]; then
  echo "📝 Создаю .env..."
  SECRET_KEY="$($PYTHON_BIN - <<'PY'
import secrets
print(secrets.token_hex(32))
PY
)"
  cat > .env <<EOF
SECRET_KEY=${SECRET_KEY}
MYSQL_HOST=localhost
MYSQL_USER=${DB_USER}
MYSQL_PASSWORD=${DB_PASS}
MYSQL_DB=${DB_NAME}
EOF
  echo "✅ .env создан"
else
  echo "✅ .env уже существует"
fi

print_step "🗄️ Настройка MySQL"
echo "Будет выполнено: создание БД, пользователя и импорт schema.sql"

if sudo -n true >/dev/null 2>&1; then
  MYSQL_RUNNER=(sudo mysql)
elif [ "$(id -u)" -eq 0 ]; then
  MYSQL_RUNNER=(mysql)
else
  echo "ℹ️ Для автоматической настройки MySQL нужен sudo без пароля или запуск от root."
  echo "Ниже готовые команды для ручного запуска:"
  cat <<EOF
sudo mysql <<SQL
CREATE DATABASE IF NOT EXISTS ${DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${DB_PASS}';
GRANT ALL PRIVILEGES ON ${DB_NAME}.* TO '${DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

mysql -u ${DB_USER} -p${DB_PASS} ${DB_NAME} < schema.sql
EOF
  echo
  echo "После этого запусти: source venv/bin/activate && python app.py"
  exit 0
fi

"${MYSQL_RUNNER[@]}" <<SQL
CREATE DATABASE IF NOT EXISTS ${DB_NAME} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost' IDENTIFIED BY '${DB_PASS}';
GRANT ALL PRIVILEGES ON ${DB_NAME}.* TO '${DB_USER}'@'localhost';
FLUSH PRIVILEGES;
SQL

mysql -u web_user -p'WebUser2026!@#Strong' student_achievements < schema.sql

print_step "✅ Готово"
echo "1. Активируй окружение: source venv/bin/activate"
echo "2. Запусти приложение: python app.py"
echo "3. Открой: http://127.0.0.1:5000"
echo
echo "Тестовые логины:"
echo "  admin / admin"
echo "  a.evgenievich / teacher"
echo "  ivan.petrov / student"
