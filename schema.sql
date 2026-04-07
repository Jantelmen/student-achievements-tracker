CREATE DATABASE IF NOT EXISTS student_achievements CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE student_achievements;

CREATE TABLE IF NOT EXISTS students (
    student_id INT AUTO_INCREMENT PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    group_name VARCHAR(50) NOT NULL,
    enrollment_year INT NOT NULL,
    avatar_path VARCHAR(255) DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS teachers (
    teacher_id INT AUTO_INCREMENT PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    department VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS competitions (
    competition_id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    competition_type ENUM('CTF', 'Olympiad', 'Contest', 'Hackathon', 'Other') NOT NULL DEFAULT 'Other',
    level ENUM('University', 'City', 'Regional', 'National', 'International') NOT NULL DEFAULT 'University',
    start_date DATE NOT NULL,
    end_date DATE DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS achievements (
    achievement_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    competition_id INT NOT NULL,
    result VARCHAR(255) NOT NULL,
    teacher_id INT DEFAULT NULL,
    date_achieved DATE NOT NULL,
    diploma_path VARCHAR(255) DEFAULT NULL,
    document_type ENUM('diploma', 'certificate', 'diploma_winner', 'thankyou', 'other') DEFAULT 'other',
    document_original_name VARCHAR(255) DEFAULT NULL,
    is_confirmed BOOLEAN DEFAULT FALSE,
    confirmed_by INT DEFAULT NULL,
    confirmed_at TIMESTAMP NULL DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_achievements_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    CONSTRAINT fk_achievements_competition FOREIGN KEY (competition_id) REFERENCES competitions(competition_id) ON DELETE CASCADE,
    CONSTRAINT fk_achievements_teacher FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id) ON DELETE SET NULL,
    CONSTRAINT fk_achievements_confirmed_by FOREIGN KEY (confirmed_by) REFERENCES teachers(teacher_id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    user_name VARCHAR(100) NOT NULL UNIQUE,
    role ENUM('admin', 'teacher', 'student') NOT NULL,
    student_id INT DEFAULT NULL,
    teacher_id INT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_student FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    CONSTRAINT fk_users_teacher FOREIGN KEY (teacher_id) REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    UNIQUE KEY unique_student_user (student_id),
    UNIQUE KEY unique_teacher_user (teacher_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS audit_log (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT DEFAULT NULL,
    event_type VARCHAR(100) NOT NULL,
    details TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL
) ENGINE=InnoDB;

INSERT IGNORE INTO students (student_id, first_name, last_name, email, group_name, enrollment_year) VALUES
(1, 'Иван', 'Петров', 'ivan.petrov@student.ru', 'КЗИ-241', 2024),
(2, 'Мария', 'Иванова', 'maria.ivanova@student.ru', 'КЗИ-241', 2024),
(3, 'Алексей', 'Сидоров', 'alexey.sidorov@student.ru', 'КЗИ-242', 2024),
(4, 'Екатерина', 'Смирнова', 'ekaterina.smirnova@student.ru', 'КЗИ-242', 2024);

INSERT IGNORE INTO teachers (teacher_id, first_name, last_name, email, department) VALUES
(1, 'Александр', 'Евгеньевич', 'a.evgenievich@university.ru', 'Комплексная защита информации'),
(2, 'Елена', 'Владимировна', 'e.vladimirovna@university.ru', 'Комплексная защита информации');

INSERT IGNORE INTO competitions (competition_id, title, description, competition_type, level, start_date, end_date) VALUES
(1, 'CTF Siberia 2025', 'Межвузовские соревнования по информационной безопасности', 'CTF', 'Regional', '2025-03-15', '2025-03-16'),
(2, 'Олимпиада по программированию', 'Университетская олимпиада по программированию', 'Olympiad', 'University', '2025-02-10', '2025-02-10'),
(3, 'Хакатон "Цифровой прорыв"', 'Всероссийский хакатон', 'Hackathon', 'National', '2025-01-20', '2025-01-21');

INSERT IGNORE INTO users (user_id, user_name, role, student_id, teacher_id) VALUES
(1, 'admin', 'admin', NULL, NULL),
(2, 'ivan.petrov', 'student', 1, NULL),
(3, 'maria.ivanova', 'student', 2, NULL),
(4, 'alexey.sidorov', 'student', 3, NULL),
(5, 'ekaterina.smirnova', 'student', 4, NULL),
(6, 'a.evgenievich', 'teacher', NULL, 1),
(7, 'e.vladimirovna', 'teacher', NULL, 2);

INSERT IGNORE INTO achievements (
    achievement_id, student_id, competition_id, result, teacher_id, date_achieved,
    diploma_path, document_type, document_original_name, is_confirmed, confirmed_by, confirmed_at
) VALUES
(1, 1, 1, '2 место', 1, '2025-03-16', NULL, 'diploma_winner', NULL, TRUE, 1, CURRENT_TIMESTAMP),
(2, 2, 1, '3 место', 1, '2025-03-16', NULL, 'diploma_winner', NULL, TRUE, 1, CURRENT_TIMESTAMP),
(3, 3, 2, '1 место', 2, '2025-02-11', NULL, 'diploma_winner', NULL, TRUE, 2, CURRENT_TIMESTAMP),
(4, 4, 3, 'Приз зрительских симпатий', 2, '2025-01-21', NULL, 'certificate', NULL, FALSE, NULL, NULL);

INSERT IGNORE INTO audit_log (log_id, user_id, event_type, details) VALUES
(1, 1, 'SYSTEM_START', 'Система инициализирована с тестовыми данными');
