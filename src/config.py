import yaml
import logging  # احتمالا logging هم نیاز دارید

logger = logging.getLogger(__name__)  # تعریف logger برای این ماژول


def load_texts(filepath="src/texts.yaml"):
    print(
        f"Attempting to load texts from: {filepath}"
    )  # اضافه کردن این خط برای دیدن مسیر
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            loaded_data = yaml.safe_load(f)
            print(
                f"Successfully loaded data from {filepath}. Content: {loaded_data}"
            )  # اضافه کردن این خط برای دیدن محتوا
            return loaded_data
    except FileNotFoundError:
        print(
            f"Error: Text file NOT FOUND at {filepath}"
        )  # مطمئن شوید این پیغام چاپ می‌شود اگر فایل نباشد
        return {}
    except yaml.YAMLError as e:
        print(
            f"Error loading YAML from {filepath}: {e}"
        )  # مطمئن شوید این پیغام چاپ می‌شود اگر سینتکس اشتباه باشد
        return {}


# بارگذاری متون هنگام import شدن این ماژول
texts = load_texts()

# اضافه کردن این خط برای دیدن محتوای نهایی config.texts
print(f"Final config.texts dictionary content: {texts}")

# می‌توانید متغیرهای تنظیمات دیگر (مثل توکن ربات) را هم اینجا اضافه کنید
# TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") # مثال
