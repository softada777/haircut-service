from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date, time
import sqlite3
import json
from contextlib import asynccontextmanager
import os


class AppointmentCreate(BaseModel):
    client_name: str = Field(..., min_length=2, max_length=100)
    service_type: str = Field(..., min_length=2, max_length=100)
    phone: str = Field(..., min_length=5, max_length=20)
    appointment_date: date
    appointment_time: str = Field(..., pattern="^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$")


class AppointmentUpdate(BaseModel):
    new_date: date


class AppointmentResponse(BaseModel):
    id: int
    client_name: str
    service_type: str
    phone: str
    appointment_date: date
    appointment_time: str
    created_at: datetime


DATABASE_URL = "haircut.db"


def init_db():
    conn = sqlite3.connect(DATABASE_URL)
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

    cursor.execute('''
    CREATE INDEX IF NOT EXISTS idx_appointment_date 
    ON appointments(appointment_date)
    ''')

    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print("База данных инициализирована")
    yield
    print("Приложение завершает работу")


app = FastAPI(
    title="Парикмахерская 'СВАГА'",
    description="Сервис управления заявками парикмахерской",
    version="1.0.0",
    lifespan=lifespan
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


def get_db_connection():
    conn = sqlite3.connect(DATABASE_URL)
    conn.row_factory = sqlite3.Row  # Для доступа к колонкам по имени
    return conn


import asyncio
from functools import partial


async def run_db_operation(func, *args):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, partial(func, *args))


def fetch_appointments_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, client_name, service_type, phone, 
               appointment_date, appointment_time, created_at
        FROM appointments 
        ORDER BY appointment_date, appointment_time
    ''')
    appointments = cursor.fetchall()
    conn.close()

    return [
        {
            "id": row["id"],
            "client_name": row["client_name"],
            "service_type": row["service_type"],
            "phone": row["phone"],
            "appointment_date": row["appointment_date"],
            "appointment_time": row["appointment_time"],
            "created_at": row["created_at"]
        }
        for row in appointments
    ]


def add_appointment_db(appointment: AppointmentCreate):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        INSERT INTO appointments 
        (client_name, service_type, phone, appointment_date, appointment_time)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        appointment.client_name,
        appointment.service_type,
        appointment.phone,
        appointment.appointment_date.isoformat(),
        appointment.appointment_time
    ))

    appointment_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return appointment_id


def delete_appointment_db(appointment_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('DELETE FROM appointments WHERE id = ?', (appointment_id,))
    deleted = cursor.rowcount > 0

    conn.commit()
    conn.close()

    return deleted


def reschedule_appointment_db(appointment_id: int, new_date: date):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        UPDATE appointments 
        SET appointment_date = ? 
        WHERE id = ?
    ''', (new_date.isoformat(), appointment_id))

    updated = cursor.rowcount > 0

    conn.commit()
    conn.close()

    return updated


@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/appointments", response_model=List[AppointmentResponse])
async def get_appointments():
    appointments = await run_db_operation(fetch_appointments_db)
    return appointments


@app.post("/api/appointments", response_model=dict)
async def create_appointment(appointment: AppointmentCreate):
    try:
        appointment_id = await run_db_operation(add_appointment_db, appointment)
        return {
            "message": "Заявка успешно создана",
            "id": appointment_id,
            "appointment": appointment.dict()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка при создании заявки: {str(e)}")


@app.delete("/api/appointments/{appointment_id}")
async def delete_appointment(appointment_id: int):
    deleted = await run_db_operation(delete_appointment_db, appointment_id)

    if not deleted:
        raise HTTPException(status_code=404, detail="Заявка не найдена")

    return {"message": "Заявка успешно удалена"}


@app.put("/api/appointments/{appointment_id}/reschedule")
async def reschedule_appointment(appointment_id: int, update: AppointmentUpdate):
    updated = await run_db_operation(reschedule_appointment_db, appointment_id, update.new_date)

    if not updated:
        raise HTTPException(status_code=404, detail="Заявка не найдена")

    return {"message": "Заявка успешно перенесена", "new_date": update.new_date}


@app.get("/api/appointments/{appointment_id}", response_model=AppointmentResponse)
async def get_appointment(appointment_id: int):
    appointments = await run_db_operation(fetch_appointments_db)
    for appointment in appointments:
        if appointment["id"] == appointment_id:
            return appointment

    raise HTTPException(status_code=404, detail="Заявка не найдена")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)