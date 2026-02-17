import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, CallbackQueryHandler, ContextTypes, \
    ConversationHandler
import json
import os
from datetime import datetime

# Настройка логирования
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = '8182763496:AAEQiRsFK4aq8z_cxuOxluDwMqSJ3GjHuGY'  # Замените на ваш токен
TEACHER_PASSWORD = '12345678'  # Пароль для учителя
TEACHER_CHAT_ID = None  # Сюда сохранится chat_id учителя после входа

# Состояния для ConversationHandler
NAME, SURNAME = range(2)

# Словарь для хранения данных пользователей
if os.path.exists('users_data.json'):
    with open('users_data.json', 'r', encoding='utf-8') as f:
        users_data = json.load(f)
else:
    users_data = {}

# Словарь для хранения домашних заданий
if os.path.exists('homeworks.json'):
    with open('homeworks.json', 'r', encoding='utf-8') as f:
        homeworks = json.load(f)
else:
    homeworks = []

# Словарь для хранения временных данных ответов учителя
teacher_reply_cache = {}


def save_data():
    """Сохранение данных в файлы"""
    with open('users_data.json', 'w', encoding='utf-8') as f:
        json.dump(users_data, f, ensure_ascii=False, indent=2)
    with open('homeworks.json', 'w', encoding='utf-8') as f:
        json.dump(homeworks, f, ensure_ascii=False, indent=2)


def get_full_name(user_id):
    """Получает полное имя пользователя"""
    user_data = users_data.get(str(user_id), {})
    name = user_data.get('name', '')
    surname = user_data.get('surname', '')
    return f"{name} {surname}".strip()


# --- Команда /start ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)

    # Очищаем данные пользователя из контекста
    context.user_data.clear()

    # Всегда запрашиваем имя заново
    await update.message.reply_text(
        "👋 Добро пожаловать! Давайте познакомимся.\n"
        "Введите ваше имя:"
    )
    return NAME


async def show_role_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показывает выбор роли"""
    keyboard = [
        [InlineKeyboardButton("👨‍🏫 Я преподаватель", callback_data='role_teacher')],
        [InlineKeyboardButton("🧑‍🎓 Я ученик", callback_data='role_student')],
        [InlineKeyboardButton("🧪 Тест-режим", callback_data='role_test')],
        [InlineKeyboardButton("🔄 Перезагрузить бота", callback_data='restart')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    if update.message:
        await update.message.reply_text(
            "👋 Выберите вашу роль:",
            reply_markup=reply_markup
        )
    else:
        await update.callback_query.edit_message_text(
            "👋 Выберите вашу роль:",
            reply_markup=reply_markup
        )


# --- Сбор имени и фамилии ---
async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    name = update.message.text.strip()

    if user_id not in users_data:
        users_data[user_id] = {}

    users_data[user_id]['name'] = name
    save_data()

    await update.message.reply_text(
        f"✅ Приятно познакомиться, {name}!\n"
        f"Теперь введите вашу фамилию:"
    )
    return SURNAME


async def get_surname(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    surname = update.message.text.strip()

    users_data[user_id]['surname'] = surname
    users_data[user_id]['username'] = update.effective_user.username
    users_data[user_id]['full_telegram_name'] = update.effective_user.full_name
    save_data()

    full_name = get_full_name(user_id)

    await update.message.reply_text(
        f"✅ Спасибо, {full_name}!\n"
        f"Теперь выберите вашу роль:"
    )

    await show_role_selection(update, context)
    return ConversationHandler.END


# --- Обработка нажатий на кнопки ---
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = str(update.effective_user.id)
    full_name = get_full_name(user_id)

    if query.data == 'restart':
        await query.edit_message_text(
            "🔄 Перезагрузка бота...\n"
            "Бот будет перезапущен через 2 секунды."
        )

        context.user_data.clear()
        await start(update, context)

    elif query.data == 'role_teacher':
        context.user_data['role'] = 'teacher_pending'
        await query.edit_message_text(
            f"🔐 Введите пароль для входа в панель преподавателя.\n"
            f"👤 Ваши данные: {full_name}"
        )

    elif query.data == 'role_student':
        context.user_data['role'] = 'student'
        await query.edit_message_text(
            f"✅ Вы зарегистрированы как ученик!\n"
            f"👤 {full_name}\n\n"
            f"📤 Отправьте мне ваше домашнее задание (фото, документ или текст), "
            f"и оно будет передано преподавателю."
        )

    elif query.data == 'role_test':
        context.user_data['role'] = 'test'
        await show_test_mode_menu(query, context)

    elif query.data.startswith('test_'):
        action = query.data.replace('test_', '')

        if action == 'back':
            await show_role_selection(update, context)

        elif action == 'status':
            status_text = (
                f"🧪 **ТЕСТ-РЕЖИМ**\n\n"
                f"👤 Ваши данные:\n"
                f"Имя: {full_name}\n"
                f"ID: {user_id}\n\n"
                f"📊 Статистика:\n"
                f"Учитель авторизован: {'✅' if TEACHER_CHAT_ID else '❌'}\n"
                f"Всего заданий: {len(homeworks)}\n"
                f"Пользователей: {len(users_data)}\n\n"
                f"📝 **Как пользоваться тест-режимом:**\n"
                f"1. Выберите 'Отправить как ученик' - имитация отправки ДЗ\n"
                f"2. Выберите 'Ответить как учитель' - имитация ответа учителя\n"
                f"3. Все сообщения будут показаны вам для проверки"
            )
            await query.edit_message_text(
                status_text,
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Назад", callback_data='test_back')
                ]])
            )

        elif action == 'send_as_student':
            context.user_data['test_mode'] = 'sending_as_student'
            await query.edit_message_text(
                "🧪 **Режим: Отправка как ученик**\n\n"
                "Теперь отправьте любое сообщение (текст, фото, документ).\n"
                "Бот покажет, как это сообщение будет выглядеть для учителя.\n\n"
                "Для выхода из режима нажмите кнопку ниже:",
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Выйти из режима", callback_data='test_back')
                ]])
            )

        elif action == 'reply_as_teacher':
            context.user_data['test_mode'] = 'replying_as_teacher'
            await query.edit_message_text(
                "🧪 **Режим: Ответ как учитель**\n\n"
                "1. Сначала отправьте сообщение, которое будет 'заданием ученика'\n"
                "2. Затем ответьте на него (Reply) и напишите комментарий\n"
                "3. Бот покажет, как будет выглядеть ответ ученику\n\n"
                "Для выхода из режима нажмите кнопку ниже:",
                parse_mode='Markdown',
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Выйти из режима", callback_data='test_back')
                ]])
            )

        elif action == 'clear_test_data':
            context.user_data['test_messages'] = []
            await query.edit_message_text(
                "🧹 Тестовые данные очищены!",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Назад", callback_data='test_back')
                ]])
            )

    # Обработка подтверждения/отмены feedback
    elif query.data.startswith('feedback_'):
        parts = query.data.split('_')
        action = parts[1]  # confirm или cancel
        student_id = int(parts[2])
        cache_key = f"{user_id}_{student_id}"
        teacher_reply = teacher_reply_cache.get(cache_key)

        if teacher_reply:
            if action == 'confirm':
                # Проверяем, тестовый ли это режим
                if teacher_reply.get('is_test'):
                    # В тестовом режиме просто показываем результат
                    await query.edit_message_text(
                        f"🧪 **ТЕСТ-РЕЖИМ: Комментарий готов к отправке!**\n\n"
                        f"👨‍🏫 Преподаватель: {teacher_reply['teacher_name']}\n"
                        f"👤 Ученик: {teacher_reply['student_name']}\n\n"
                        f"📌 **Задание ученика:**\n{teacher_reply['original_homework'].get('text', 'Медиафайл')}\n\n"
                        f"💬 **Ваш комментарий:**\n{teacher_reply['feedback_text']}\n\n"
                        f"✅ В реальном режиме это сообщение было бы отправлено ученику."
                    )
                else:
                    # В реальном режиме отправляем ученику
                    success = await send_feedback_to_student(context, student_id, teacher_reply)

                    if success:
                        await query.edit_message_text(
                            f"✅ Комментарий отправлен ученику!\n\n"
                            f"📝 Ваш комментарий:\n{teacher_reply['feedback_text']}"
                        )
                    else:
                        await query.edit_message_text(
                            f"❌ Не удалось отправить комментарий ученику.\n"
                            f"Возможные причины:\n"
                            f"• Ученик не начал диалог с ботом\n"
                            f"• Ученик заблокировал бота\n"
                            f"• Техническая ошибка"
                        )
            else:  # cancel
                await query.edit_message_text(
                    f"❌ Отправка отменена.\n"
                    f"Вы можете написать новый комментарий, ответив на сообщение ученика еще раз."
                )

            # Очищаем кеш
            teacher_reply_cache.pop(cache_key, None)


async def show_test_mode_menu(query, context):
    """Показывает меню тест-режима"""
    keyboard = [
        [InlineKeyboardButton("📤 Отправить как ученик", callback_data='test_send_as_student')],
        [InlineKeyboardButton("📥 Ответить как учитель", callback_data='test_reply_as_teacher')],
        [InlineKeyboardButton("📊 Статус системы", callback_data='test_status')],
        [InlineKeyboardButton("🧹 Очистить тестовые данные", callback_data='test_clear_test_data')],
        [InlineKeyboardButton("🔙 Назад к выбору роли", callback_data='test_back')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        "🧪 **ТЕСТ-РЕЖИМ**\n\n"
        "Здесь вы можете протестировать работу бота без реальных учеников и учителя.\n"
        "Все сообщения будут показаны вам для проверки.\n\n"
        "Выберите режим:",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )


# --- Обработка пароля учителя ---
async def handle_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    full_name = get_full_name(user_id)

    if context.user_data.get('role') == 'teacher_pending':
        password = update.message.text
        if password == TEACHER_PASSWORD:
            global TEACHER_CHAT_ID
            TEACHER_CHAT_ID = update.effective_user.id
            context.user_data['role'] = 'teacher'

            await update.message.reply_text(
                f"✅ Доступ разрешен!\n"
                f"👨‍🏫 Вы вошли как преподаватель: {full_name}\n\n"
                f"📥 Все присланные учениками домашние задания будут появляться здесь.\n\n"
                f"📝 **Как отвечать ученикам:**\n"
                f"1. Получите задание от ученика\n"
                f"2. Ответьте на сообщение с заданием (используйте Reply)\n"
                f"3. Напишите ваш комментарий\n"
                f"4. Подтвердите отправку\n\n"
                f"Команды:\n"
                f"/list - просмотр всех заданий\n"
                f"/profile - ваш профиль\n"
                f"/test - войти в тест-режим"
            )

            if homeworks:
                await update.message.reply_text(f"📚 У вас {len(homeworks)} заданий в истории:")
                for hw in homeworks[-5:]:
                    await forward_to_teacher(update, context, hw, is_history=True)
        else:
            await update.message.reply_text(
                "❌ Неверный пароль. Попробуйте снова /start"
            )
            context.user_data['role'] = None
    else:
        await handle_homework(update, context)


# --- Обработка ответов учителя на сообщения учеников ---
async def handle_teacher_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    role = context.user_data.get('role')
    full_name = get_full_name(user_id)

    # Проверяем, что это учитель или тест-режим
    if role not in ['teacher', 'test']:
        return

    # Проверяем, что это ответ на сообщение
    if not update.message.reply_to_message:
        return

    original_msg = update.message.reply_to_message

    # Тест-режим: ответ как учитель
    if role == 'test' and context.user_data.get('test_mode') == 'replying_as_teacher':
        # Создаем виртуального ученика для теста
        test_student_id = 999999999
        hw_info = {
            'student_id': test_student_id,
            'student_name': 'Тестовый',
            'student_surname': 'Ученик',
            'student_username': 'test_student',
            'text': original_msg.text or "Медиафайл",
            'caption': original_msg.caption or "",
            'date': str(datetime.now())
        }

        teacher_reply = {
            'teacher_id': user_id,
            'teacher_name': full_name,
            'student_id': test_student_id,
            'student_name': "Тестовый Ученик",
            'homework': hw_info,
            'feedback_text': update.message.text,
            'original_homework': hw_info,
            'is_test': True
        }

        cache_key = f"{user_id}_{test_student_id}"
        teacher_reply_cache[cache_key] = teacher_reply

        keyboard = [
            [
                InlineKeyboardButton("✅ Отправить (тест)", callback_data=f"feedback_confirm_{test_student_id}"),
                InlineKeyboardButton("❌ Отменить", callback_data=f"feedback_cancel_{test_student_id}")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            f"🧪 **ТЕСТ-РЕЖИМ: Предпросмотр комментария**\n\n"
            f"👨‍🏫 Преподаватель: {full_name}\n"
            f"👤 Ученик: Тестовый Ученик\n\n"
            f"📌 **Задание ученика:**\n{original_msg.text or 'Медиафайл'}\n\n"
            f"💬 **Ваш комментарий:**\n{update.message.text}\n\n"
            f"Отправить этот комментарий?",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        return

    # Поиск реального ученика (для обычного режима)
    target_homework = None
    student_id = None

    for hw in homeworks:
        if original_msg.text and str(hw['student_id']) in original_msg.text:
            target_homework = hw
            student_id = hw['student_id']
            break
        elif original_msg.caption and str(hw['student_id']) in original_msg.caption:
            target_homework = hw
            student_id = hw['student_id']
            break

    if not target_homework:
        await update.message.reply_text(
            "❌ Не удалось определить, какому ученику предназначен ответ.\n"
            "Убедитесь, что вы отвечаете на сообщение с заданием ученика."
        )
        return

    student_user_id = str(student_id)
    student_full_name = get_full_name(student_user_id)

    teacher_reply = {
        'teacher_id': user_id,
        'teacher_name': full_name,
        'student_id': student_id,
        'student_name': student_full_name,
        'homework': target_homework,
        'feedback_text': update.message.text,
        'original_homework': target_homework
    }

    cache_key = f"{user_id}_{student_id}"
    teacher_reply_cache[cache_key] = teacher_reply

    keyboard = [
        [
            InlineKeyboardButton("✅ Отправить", callback_data=f"feedback_confirm_{student_id}"),
            InlineKeyboardButton("❌ Отменить", callback_data=f"feedback_cancel_{student_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        f"📝 **Предпросмотр комментария:**\n\n"
        f"👨‍🏫 Преподаватель: {full_name}\n"
        f"👤 Ученик: {student_full_name}\n\n"
        f"💬 Комментарий:\n{update.message.text}\n\n"
        f"Отправить этот комментарий ученику?",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )


async def send_feedback_to_student(context, student_id, teacher_reply):
    """Отправляет feedback ученику"""
    try:
        feedback_message = (
            f"📝 **Ответ от преподавателя!**\n\n"
            f"👨‍🏫 Преподаватель: {teacher_reply['teacher_name']}\n\n"
            f"📌 **Ваше задание:**\n"
        )

        homework = teacher_reply['original_homework']
        if homework.get('text'):
            feedback_message += f"{homework['text']}\n\n"
        elif homework.get('caption'):
            feedback_message += f"{homework['caption']}\n\n"
        else:
            feedback_message += "Медиафайл\n\n"

        feedback_message += f"💬 **Комментарий преподавателя:**\n{teacher_reply['feedback_text']}"

        # Отправляем ученику
        await context.bot.send_message(
            chat_id=student_id,
            text=feedback_message,
            parse_mode='Markdown'
        )

        # Сохраняем feedback в историю
        for hw in homeworks:
            if (hw.get('student_id') == student_id and
                    hw.get('date') == homework.get('date') and
                    not teacher_reply.get('is_test')):
                hw['feedback'] = {
                    'teacher_id': teacher_reply['teacher_id'],
                    'teacher_name': teacher_reply['teacher_name'],
                    'feedback_text': teacher_reply['feedback_text'],
                    'date': str(datetime.now())
                }
                break
        save_data()

        return True

    except Exception as e:
        logger.error(f"Ошибка при отправке feedback ученику {student_id}: {e}")
        return False


# --- Обработка домашних заданий ---
async def handle_homework(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = str(user.id)
    role = context.user_data.get('role')
    test_mode = context.user_data.get('test_mode')
    full_name = get_full_name(user_id)

    # Тест-режим: отправка как ученик
    if role == 'test' and test_mode == 'sending_as_student':
        hw_info = {
            'student_id': 999999999,
            'student_name': users_data.get(user_id, {}).get('name', 'Тестовый'),
            'student_surname': users_data.get(user_id, {}).get('surname', 'Ученик'),
            'student_username': user.username,
            'message_id': update.message.message_id,
            'date': str(datetime.now()),
            'has_photo': bool(update.message.photo),
            'has_document': bool(update.message.document),
            'has_text': bool(update.message.text),
            'caption': update.message.caption or "",
            'text': update.message.text or "",
            'file_id': None,
            'is_test': True
        }

        if update.message.photo:
            hw_info['file_id'] = update.message.photo[-1].file_id
            hw_info['file_type'] = 'photo'
        elif update.message.document:
            hw_info['file_id'] = update.message.document.file_id
            hw_info['file_type'] = 'document'
            hw_info['file_name'] = update.message.document.file_name

        await update.message.reply_text(
            f"🧪 **ТЕСТ-РЕЖИМ: Задание отправлено!**\n\n"
            f"👤 Отправитель: {full_name}\n"
            f"📤 Режим: Отправка как ученик\n\n"
            f"📋 Вот как это задание увидит учитель:"
        )

        # Показываем, как задание выглядит для учителя
        await show_test_homework(update, context, hw_info)
        return

    # Обычный режим ученика
    elif role == 'student':
        hw_info = {
            'student_id': user.id,
            'student_name': users_data.get(user_id, {}).get('name', ''),
            'student_surname': users_data.get(user_id, {}).get('surname', ''),
            'student_username': user.username,
            'student_full_telegram': user.full_name,
            'message_id': update.message.message_id,
            'date': str(datetime.now()),
            'has_photo': bool(update.message.photo),
            'has_document': bool(update.message.document),
            'has_text': bool(update.message.text),
            'caption': update.message.caption or "",
            'text': update.message.text or "",
            'file_id': None,
            'feedback': None
        }

        if update.message.photo:
            hw_info['file_id'] = update.message.photo[-1].file_id
            hw_info['file_type'] = 'photo'
        elif update.message.document:
            hw_info['file_id'] = update.message.document.file_id
            hw_info['file_type'] = 'document'
            hw_info['file_name'] = update.message.document.file_name

        homeworks.append(hw_info)
        save_data()

        await update.message.reply_text(
            f"✅ Ваше домашнее задание отправлено преподавателю!\n"
            f"👤 {full_name}\n"
            f"📬 Когда преподаватель оставит комментарий, вы получите уведомление."
        )

        if TEACHER_CHAT_ID:
            await forward_to_teacher(update, context, hw_info)

    # Проверка на ответ учителя
    elif role in ['teacher', 'test'] and update.message.reply_to_message:
        await handle_teacher_reply(update, context)

    else:
        await update.message.reply_text(
            "❌ Сначала выберите роль через /start или войдите в тест-режим"
        )


async def show_test_homework(update: Update, context: ContextTypes.DEFAULT_TYPE, hw_info: dict):
    """Показывает тестовое задание как его увидит учитель"""
    user_id = update.effective_user.id

    student_info = (f"📌 **Тестовое задание**\n\n"
                    f"👤 От: {hw_info['student_name']} {hw_info['student_surname']}\n"
                    f"📱 Username: @{hw_info['student_username']}\n"
                    f"📅 Дата: {hw_info['date']}")

    try:
        if hw_info.get('file_type') == 'photo':
            await context.bot.send_photo(
                chat_id=user_id,
                photo=hw_info['file_id'],
                caption=f"{student_info}\n\n📝 Описание: {hw_info['caption']}",
                parse_mode='Markdown'
            )
        elif hw_info.get('file_type') == 'document':
            await context.bot.send_document(
                chat_id=user_id,
                document=hw_info['file_id'],
                caption=f"{student_info}\n\n📎 Файл: {hw_info.get('file_name', 'документ')}\n📝 Описание: {hw_info['caption']}",
                parse_mode='Markdown'
            )
        elif hw_info.get('text'):
            await context.bot.send_message(
                chat_id=user_id,
                text=f"{student_info}\n\n📝 Задание:\n{hw_info['text']}",
                parse_mode='Markdown'
            )

        # Добавляем подсказку
        await context.bot.send_message(
            chat_id=user_id,
            text="💡 **Подсказка:** Чтобы ответить на это задание как учитель, "
                 "перейдите в режим 'Ответить как учитель' и ответьте на это сообщение.",
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Ошибка при показе тестового задания: {e}")


async def forward_to_teacher(update: Update, context: ContextTypes.DEFAULT_TYPE, hw_info: dict,
                             is_history: bool = False):
    """Пересылает задание учителю"""
    if not TEACHER_CHAT_ID:
        return

    student_full_name = f"{hw_info['student_name']} {hw_info['student_surname']}".strip()

    student_info = (f"📌 От: {student_full_name}\n"
                    f"📱 Telegram: @{hw_info['student_username']}\n"
                    f"🆔 ID: {hw_info['student_id']}\n"
                    f"📅 Дата: {hw_info['date']}")

    if hw_info.get('is_test'):
        student_info = "🧪 **ТЕСТОВОЕ ЗАДАНИЕ**\n" + student_info

    if hw_info.get('feedback'):
        student_info += f"\n💬 **Есть ответ преподавателя от {hw_info['feedback'].get('date', 'неизвестно')}**"

    try:
        if hw_info.get('file_type') == 'photo':
            await context.bot.send_photo(
                chat_id=TEACHER_CHAT_ID,
                photo=hw_info['file_id'],
                caption=f"{student_info}\n\n📝 Описание: {hw_info['caption']}",
                parse_mode='Markdown'
            )
        elif hw_info.get('file_type') == 'document':
            await context.bot.send_document(
                chat_id=TEACHER_CHAT_ID,
                document=hw_info['file_id'],
                caption=f"{student_info}\n\n📎 Файл: {hw_info.get('file_name', 'документ')}\n📝 Описание: {hw_info['caption']}",
                parse_mode='Markdown'
            )
        elif hw_info.get('text'):
            await context.bot.send_message(
                chat_id=TEACHER_CHAT_ID,
                text=f"{student_info}\n\n📝 Задание:\n{hw_info['text']}",
                parse_mode='Markdown'
            )

        if not is_history and not hw_info.get('is_test'):
            await context.bot.send_message(
                chat_id=TEACHER_CHAT_ID,
                text="✅ **Новое домашнее задание!**\n_Ответьте на это сообщение, чтобы оставить комментарий ученику._",
                parse_mode='Markdown'
            )
    except Exception as e:
        logger.error(f"Ошибка при отправке учителю: {e}")


# --- Команда для входа в тест-режим ---
async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Команда для быстрого входа в тест-режим"""
    user_id = str(update.effective_user.id)

    if user_id not in users_data:
        await update.message.reply_text(
            "❌ Сначала зарегистрируйтесь через /start"
        )
        return

    context.user_data['role'] = 'test'
    await show_test_mode_menu(update, context)


# --- Команда для просмотра всех заданий ---
async def list_homeworks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)

    if context.user_data.get('role') not in ['teacher', 'test']:
        await update.message.reply_text("❌ Эта команда только для преподавателей и тест-режима.")
        return

    if not homeworks:
        await update.message.reply_text("📭 Нет сохраненных заданий.")
        return

    full_name = get_full_name(user_id)

    students_hw = {}
    for hw in homeworks:
        student_key = f"{hw.get('student_name', '')} {hw.get('student_surname', '')}".strip()
        if student_key not in students_hw:
            students_hw[student_key] = []
        students_hw[student_key].append(hw)

    stats_message = (
        f"📊 **Статистика:**\n"
        f"👤 Пользователь: {full_name}\n"
        f"📚 Всего заданий: {len(homeworks)}\n"
        f"👥 Учеников: {len(students_hw)}\n"
        f"💬 С ответами: {sum(1 for hw in homeworks if hw.get('feedback'))}\n\n"
        f"📋 **Последние 5 заданий:**"
    )

    await update.message.reply_text(stats_message, parse_mode='Markdown')

    for hw in homeworks[-5:]:
        await forward_to_teacher(update, context, hw, is_history=True)


# --- Профиль пользователя ---
async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)

    if user_id in users_data:
        role = context.user_data.get('role', 'не выбрана')
        full_name = get_full_name(user_id)

        if role == 'teacher':
            stats = f"📊 Получено заданий: {len(homeworks)}"
        elif role == 'test':
            stats = f"🧪 ТЕСТ-РЕЖИМ\n📊 Всего заданий в системе: {len(homeworks)}"
        else:
            student_hw = [hw for hw in homeworks if hw.get('student_id') == update.effective_user.id]
            with_feedback = sum(1 for hw in student_hw if hw.get('feedback'))
            stats = f"📊 Отправлено заданий: {len(student_hw)}\n💬 С ответами: {with_feedback}"

        profile_text = (
            f"👤 **Ваш профиль:**\n"
            f"📝 Имя: {full_name}\n"
            f"📱 Telegram: @{users_data[user_id].get('username', 'Не указан')}\n"
            f"🎭 Роль: {role}\n"
            f"{stats}"
        )
    else:
        profile_text = "❌ Профиль не найден. Используйте /start для регистрации."

    await update.message.reply_text(profile_text, parse_mode='Markdown')


# --- Команда отмены ---
async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❌ Действие отменено. Используйте /start для начала работы."
    )
    return ConversationHandler.END


# --- Обработка неизвестных команд ---
async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❓ Неизвестная команда. Используйте:\n"
        "/start - начать работу\n"
        "/profile - просмотр профиля\n"
        "/list - список заданий\n"
        "/test - войти в тест-режим\n"
        "/cancel - отменить текущее действие"
    )


# --- Главная функция ---
def main():
    application = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            SURNAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_surname)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
    )

    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("profile", profile))
    application.add_handler(CommandHandler("list", list_homeworks))
    application.add_handler(CommandHandler("test", test_command))
    application.add_handler(CommandHandler("cancel", cancel))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_password))
    application.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL | filters.TEXT, handle_homework))
    application.add_handler(MessageHandler(filters.COMMAND, unknown))

    print("Бот запущен...")
    print("Загружено пользователей:", len(users_data))
    print("Загружено заданий:", len(homeworks))
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()