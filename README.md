# Приложение для фиксации подтверждённых достижений студентов

Веб-приложение на Flask для учёта достижений студентов по направлениям ИБ, ИТ и сети:
- хранение студентов, преподавателей и мероприятий;
- добавление достижений и подтверждающих документов;
- подтверждение достижений преподавателями;
- формирование отчётов по кафедре, студентам, преподавателям и мероприятиям.

## Стек
- Python 3.12+
- Flask
- MySQL
- Flask-Login
- reportlab

## Быстрый запуск
```bash
chmod +x setup.sh
./setup.sh
source venv/bin/activate
python app.py
```

## Что уже исправлено
- `schema.sql` приведён в соответствие с SQL-запросами из `app.py`;
- добавлены поля `start_date`, `end_date`, `document_type`, `document_original_name`;
- `setup.sh` теперь создаёт `.env`, виртуальное окружение, импортирует схему и тестовые данные;
- `.gitignore` больше не скрывает `schema.sql`, но исключает реальные загруженные документы;
- добавлен `.env.example`.

## GitHub
```bash
git init
git add .
git commit -m "Initial commit: student achievements tracker"
git branch -M main
git remote add origin https://github.com/USERNAME/REPOSITORY.git
git push -u origin main
```

## Тестовые аккаунты
- `admin / admin`
- `a.evgenievich / teacher`
- `ivan.petrov / student`

## Важно
В `app.py` ещё есть несколько несоответствий вне `setup.sh` и `schema.sql`, которые стоит добить перед защитой:
1. маршрут `student_documents.html` используется, но шаблон отсутствует;
2. в коде есть дублирование `student_achievements`;
3. логика входа сейчас учебная: пароль равен роли пользователя.

Для полноценной сдачи лучше переделать это в следующем коммите.
