FROM python:3.10-slim AS base

# تنظیم پوشه کاری
WORKDIR /app/chs/src
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# کپی کد پروژه
COPY src .
# اجرای فایل اصلی
CMD ["python", "main.py"]