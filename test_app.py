import pytest
from fastapi.testclient import TestClient
from datetime import date, datetime
import os
import sqlite3
from app_main import app, DATABASE_URL


@pytest.fixture(scope="module")
def test_client():
    test_db = "test_haircut.db"
    original_db = DATABASE_URL

    import app_main
    app_main.DATABASE_URL = test_db

    conn = sqlite3.connect(test_db)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS appointments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_name TEXT NOT NULL,
        service_type TEXT NOT NULL,
        phone TEXT NOT NULL,
        appointment_date DATE NOT NULL,
        appointment_time TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    conn.commit()
    conn.close()

    # Создаем тестового клиента
    with TestClient(app) as client:
        yield client

    # Очистка после тестов
    if os.path.exists(test_db):
        os.remove(test_db)

    # Восстанавливаем оригинальный путь
    app_main.DATABASE_URL = original_db


# Тест 1: Получение всех заявок (пустой список)
def test_get_empty_appointments(test_client):
    response = test_client.get("/api/appointments")
    assert response.status_code == 200
    assert response.json() == []


# Тест 2: Создание новой заявки
def test_create_appointment(test_client):
    appointment_data = {
        "client_name": "Иван Иванов",
        "service_type": "Мужская стрижка",
        "phone": "+7 (999) 123-45-67",
        "appointment_date": "2024-12-20",
        "appointment_time": "14:00"
    }

    response = test_client.post("/api/appointments", json=appointment_data)
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Заявка успешно создана"
    assert "id" in data
    assert data["appointment"]["client_name"] == "Иван Иванов"


# Тест 3: Получение созданной заявки
def test_get_appointments_after_create(test_client):
    response = test_client.get("/api/appointments")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["client_name"] == "Иван Иванов"
    assert data[0]["service_type"] == "Мужская стрижка"


# Тест 4: Перенос заявки на другую дату
def test_reschedule_appointment(test_client):
    response = test_client.get("/api/appointments")
    appointment_id = response.json()[0]["id"]

    update_data = {"new_date": "2024-12-25"}
    response = test_client.put(f"/api/appointments/{appointment_id}/reschedule", json=update_data)
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Заявка успешно перенесена"
    assert data["new_date"] == "2024-12-25"


# Тест 5: Удаление заявки
def test_delete_appointment(test_client):
    response = test_client.get("/api/appointments")
    appointment_id = response.json()[0]["id"]

    response = test_client.delete(f"/api/appointments/{appointment_id}")
    assert response.status_code == 200
    data = response.json()