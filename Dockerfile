FROM python:3.10-slim AS base

# تنظیم پوشه کاری
WORKDIR /app

# کپی و نصب وابستگی‌ها
COPY requirements.txt .
RUN cat requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# کپی کد پروژه
COPY . .
# اجرای فایل اصلی
CMD ["python", "src/main.py"]
