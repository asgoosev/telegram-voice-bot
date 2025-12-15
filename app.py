# Telegram Voice Bot - Бот для преобразования голоса в текст
# Этот код будет работать на сервере

import os
import speech_recognition as sr
from pydub import AudioSegment
import asyncio
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
import tempfile

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Конфигурация из переменных окружения
BOT_TOKEN = os.getenv('BOT_TOKEN')
SMTP_SERVER = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
EMAIL_FROM = os.getenv('EMAIL_FROM')
EMAIL_PASSWORD = os.getenv('EMAIL_PASSWORD')
EMAIL_TO = os.getenv('EMAIL_TO')
LANGUAGE = os.getenv('LANGUAGE', 'ru-RU')

class VoiceBot:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.application = Application.builder().token(BOT_TOKEN).build()
        self.setup_handlers()
        
    def setup_handlers(self):
        """Настройка обработчиков сообщений"""
        self.application.add_handler(
            MessageHandler(filters.VOICE, self.voice_message_handler)
        )
        self.application.add_error_handler(self.error_handler)
    
    async def voice_message_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик голосовых сообщений"""
        user = update.effective_user
        logger.info(f"Получено голосовое сообщение от {user.username or user.id}")
        
        try:
            await update.message.reply_text("🔄 Обрабатываю голосовое сообщение...")
            
            voice = update.message.voice
            file = await voice.get_file()
            
            # Создаем временную директорию для файлов
            with tempfile.TemporaryDirectory() as temp_dir:
                voice_path = os.path.join(temp_dir, f"voice_{update.update_id}.ogg")
                wav_path = os.path.join(temp_dir, f"audio_{update.update_id}.wav")
                
                # Скачивание голосового сообщения
                await file.download_to_drive(voice_path)
                
                # Конвертация OGG в WAV
                await self.convert_audio(voice_path, wav_path)
                
                # Распознавание текста
                text = await self.transcribe_audio(wav_path)
                
                # Обработка текста
                processed_text = self.process_text(text, user)
                
                # Отправка на почту
                email_success = self.send_email(
                    f"Голосовое сообщение от {user.username or user.id}",
                    processed_text
                )
                
                # Ответ пользователю
                if email_success:
                    await update.message.reply_text(
                        f"✅ Текст успешно отправлен на почту!\n\n"
                        f"📝 Распознанный текст:\n{text}"
                    )
                else:
                    await update.message.reply_text(
                        f"❌ Ошибка при отправке на почту, но вот распознанный текст:\n\n{text}"
                    )
                    
        except Exception as e:
            logger.error(f"Ошибка обработки голосового сообщения: {e}")
            await update.message.reply_text(
                "❌ Произошла ошибка при обработке голосового сообщения. Попробуйте еще раз."
            )
    
    async def convert_audio(self, input_path: str, output_path: str):
        """Конвертация аудио формата"""
        try:
            audio = AudioSegment.from_ogg(input_path)
            audio.export(output_path, format="wav")
        except Exception as e:
            logger.error(f"Ошибка конвертации аудио: {e}")
            raise
    
    async def transcribe_audio(self, audio_path: str) -> str:
        """Транскрибация аудио в текст"""
        try:
            with sr.AudioFile(audio_path) as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio_data = self.recognizer.record(source)
                
                text = self.recognizer.recognize_google(
                    audio_data, 
                    language=LANGUAGE
                )
                return text
                
        except sr.UnknownValueError:
            return "Не удалось распознать речь в аудио сообщении"
        except sr.RequestError as e:
            return f"Ошибка сервиса распознавания: {e}"
        except Exception as e:
            return f"Неожиданная ошибка при распознавании: {e}"
    
    def process_text(self, text: str, user) -> str:
        """Дополнительная обработка текста"""
        processed = (
            "🎤 ТРАНСКРИБИРОВАННОЕ ГОЛОСОВОЕ СООБЩЕНИЕ\n\n"
            f"От пользователя: {user.first_name} ({user.username or 'без username'})\n"
            f"ID пользователя: {user.id}\n\n"
            f"Текст: {text}\n\n"
            "---\n"
            "🤖 Отправлено Telegram Voice Bot"
        )
        return processed
    
    def send_email(self, subject: str, message: str) -> bool:
        """Отправка email"""
        try:
            msg = MIMEMultipart()
            msg['Subject'] = subject
            msg['From'] = EMAIL_FROM
            msg['To'] = EMAIL_TO
            
            body = MIMEText(message, 'plain', 'utf-8')
            msg.attach(body)
            
            with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
                server.starttls()
                server.login(EMAIL_FROM, EMAIL_PASSWORD)
                server.send_message(msg)
            
            logger.info("Письмо успешно отправлено")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка отправки email: {e}")
            return False
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Обработчик ошибок"""
        logger.error(f"Ошибка в боте: {context.error}")
    
    def start(self):
        """Запуск бота"""
        logger.info("Запуск Telegram Voice Bot...")
        self.application.run_polling()

def main():
    """Основная функция запуска"""
    # Проверка обязательных переменных
    required_vars = ['BOT_TOKEN', 'EMAIL_FROM', 'EMAIL_PASSWORD', 'EMAIL_TO']
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    
    if missing_vars:
        logger.error(f"Отсутствуют переменные окружения: {', '.join(missing_vars)}")
        return
    
    try:
        bot = VoiceBot()
        bot.start()
    except Exception as e:
        logger.critical(f"Критическая ошибка при запуске бота: {e}")

if __name__ == "__main__":
    main()