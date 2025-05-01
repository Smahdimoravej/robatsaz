import os
import re


# تابع برای پیدا کردن متن‌های فارسی در یک فایل
def find_persian_texts_in_file(file_path):
    with open(file_path, "r", encoding="utf-8") as f:
        code = f.read()

    # استفاده از الگوی جدید برای پیدا کردن تمام متن‌های فارسی
    persian_texts = re.findall(
        r'(["\'])(.*?[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+.*?)\1',
        code,
    )

    # فقط متن‌های فارسی داخل رشته‌ها رو استخراج می‌کنیم
    return [text[1].strip() for text in persian_texts]


# تابع برای پیدا کردن همه متون فارسی در تمام فایل‌های داخل پوشه src
def find_all_persian_texts_in_src(src_folder):
    all_persian_texts = []
    for root, dirs, files in os.walk(src_folder):
        for file in files:
            if file.endswith(".py"):  # فقط فایل‌های پایتون را بررسی می‌کنیم
                file_path = os.path.join(root, file)
                persian_texts = find_persian_texts_in_file(file_path)
                if persian_texts:  # اگر متنی یافت شد
                    all_persian_texts.append(
                        (file, persian_texts)
                    )  # نام فایل و متون فارسی
    return all_persian_texts


# تابع برای تولید کلید معنادار برای هر متن
def generate_key_from_text(text):
    key = text.strip().replace(" ", "_")  # فاصله‌ها را با خط زیرین جایگزین کنیم
    key = re.sub(r"[^a-zA-Z0-9_[]]", "", key)  # فقط کاراکترهای مجاز را نگه داریم

    # بررسی محتوای متن برای تولید کلید
    if "ثبت نام" in key:
        key = "sabtnam"  # برای پیام‌های ثبت‌نام
    elif "ورود" in key:
        key = "vorod"  # برای پیام‌های ورود
    elif "خطا" in key:
        key = "error_" + key
    elif "موفقیت" in key:
        key = "success_" + key
    elif "ویرایش" in key:
        key = "edit_" + key
    else:
        key = "general_" + key  # برای پیام‌های عمومی

    return key.lower()


# تابع برای ذخیره‌سازی متون فارسی در فایل با کلیدهای معنادار
def save_messages(messages, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("messages = {\n")
        for file, texts in messages:
            f.write(
                f"\n# --------------------------------------------------------------------------------\n"
            )
            f.write(f"# متون فارسی در فایل: {file}\n")
            for text in texts:
                key = generate_key_from_text(text)  # تولید کلید معنادار برای هر متن
                f.write(f'    "{key}": "{text}",\n')
        f.write("}\n")


if __name__ == "__main__":
    src_folder = os.path.join(os.getcwd(), "src")
    output_file = os.path.join(os.getcwd(), "messages.py")

    messages = find_all_persian_texts_in_src(src_folder)
    save_messages(messages, output_file)

    print(f"✅ استخراج متون فارسی انجام شد و در messages.py ذخیره شد.")
