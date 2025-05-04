import config
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, ConversationHandler, CallbackQueryHandler, MessageHandler, filters
from database import insert_seller, insert_buyer, fetch_latest_sellers, fetch_latest_buyers, find_sellers_by_quantity, find_buyers_by_quantity, find_sellers_within_buyer_price, find_buyers_willing_to_pay, get_seller_requests_by_user, get_buyer_requests_by_user, delete_seller_request, delete_buyer_request, get_seller_request_by_id, get_buyer_request_by_id, update_seller_request, update_buyer_request
import logging
import sqlite3
import re
logging.basicConfig(format=
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)
(SELLER_ASK_QUANTITY, SELLER_ASK_PRICE, SELLER_ASK_TELEGRAM,
    SELLER_ASK_DESCRIPTION, SELLER_HANDLE_CUSTOM_QUANTITY,
    SELLER_HANDLE_CUSTOM_PRICE) = map(str, range(6))
(BUYER_ASK_QUANTITY, BUYER_ASK_PRICE, BUYER_ASK_TELEGRAM,
    BUYER_ASK_DESCRIPTION, BUYER_HANDLE_CUSTOM_QUANTITY,
    BUYER_HANDLE_CUSTOM_PRICE) = map(str, range(6, 12))
(VIEWING_HISTORY, EDIT_CHOOSE_FIELD, EDIT_GET_NEW_VALUE, EDIT_GET_QUANTITY,
    EDIT_GET_PRICE, EDIT_GET_TELEGRAM, EDIT_GET_DESCRIPTION, EDIT_CONFIRM
    ) = map(str, range(12, 20))


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) ->(str |
    None):
    user_id = update.effective_user.id
    logging.info(
        f'start called by user_id: {user_id}, context: {context.user_data}')
    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)
    has_history = bool(seller_requests or buyer_requests)
    keyboard_buttons = [[InlineKeyboardButton(_('msg_sbt_bh_anoan_froshnde'
        ), callback_data='seller_start_register')], [InlineKeyboardButton(_
        ('msg_sbt_bh_anoan_khrydar'), callback_data='buyer_start_register')]]
    if has_history:
        keyboard_buttons.append([InlineKeyboardButton(_(
            'edit_mshahdh_oiraish_hzf_soabgh'), callback_data=
            'view_edit_history')])
    reply_markup = InlineKeyboardMarkup(keyboard_buttons)
    await update.message.reply_text(
        """سلام! به ربات بازارچه مرغ خوش آمدید.
لطفاً یکی از گزینه‌های زیر را انتخاب کنید:"""
        , reply_markup=reply_markup)
    return None


async def view_edit_history_callback(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->(str | None):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    logging.info(f'view_edit_history_callback called by user_id: {user_id}')
    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)
    if not seller_requests and not buyer_requests:
        await query.edit_message_text(_(
            'msg_shma_hich_sabghh_sbt_shdhai_ndaryd'))
        return None
    response_text = _('msg_soabgh_sbt_shdh_shma')
    keyboard = []
    if seller_requests:
        response_text += _('msg_froshha')
        for req in seller_requests:
            req_id = req['id']
            response_text += f"""🔹 **شناسه:** {req_id}
تعداد: {req.get('quantity', 'N/A')}
قیمت هر عدد: {req.get('price', 'N/A')} تومان
تماس: {req.get('contact', 'N/A')}
توضیحات: {req.get('description', 'ندارد')}

"""
            keyboard.append([InlineKeyboardButton(_('edit_oiraish_frosh'),
                callback_data=f'edit_seller_{req_id}'),
                InlineKeyboardButton(_('delete_hzf_frosh'), callback_data=
                f'delete_seller_{req_id}')])
    if buyer_requests:
        response_text += _('msg_khrydha')
        for req in buyer_requests:
            req_id = req['id']
            response_text += f"""🔸 **شناسه:** {req_id}
تعداد: {req.get('quantity', 'N/A')}
حداکثر قیمت پیشنهادی: {req.get('price', 'N/A')} تومان
تماس: {req.get('contact', 'N/A')}
توضیحات: {req.get('description', 'ندارد')}

"""
            keyboard.append([InlineKeyboardButton(_('edit_oiraish_khryd'),
                callback_data=f'edit_buyer_{req_id}'), InlineKeyboardButton
                (_('delete_hzf_khryd'), callback_data=
                f'delete_buyer_{req_id}')])
    keyboard.append([InlineKeyboardButton(_('msg_bazgsht_bh_mnoi_asly'),
        callback_data='start_menu')])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(response_text, reply_markup=reply_markup,
        parse_mode='Markdown')
    return None


async def back_to_start_menu(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->None:
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)
    has_history = bool(seller_requests or buyer_requests)
    keyboard_buttons = [[InlineKeyboardButton(_('msg_sbt_bh_anoan_froshnde'
        ), callback_data='seller_start_register')], [InlineKeyboardButton(_
        ('msg_sbt_bh_anoan_khrydar'), callback_data='buyer_start_register')]]
    if has_history:
        keyboard_buttons.append([InlineKeyboardButton(_(
            'edit_mshahdh_oiraish_hzf_soabgh'), callback_data=
            'view_edit_history')])
    reply_markup = InlineKeyboardMarkup(keyboard_buttons)
    await query.edit_message_text(
        """سلام! به ربات بازارچه مرغ خوش آمدید.
لطفاً یکی از گزینه‌های زیر را انتخاب کنید:"""
        , reply_markup=reply_markup)
    return None


async def delete_request_callback(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->(str | None):
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    callback_data = query.data
    match = re.match('delete_(seller|buyer)_(\\d+)', callback_data)
    if not match:
        await query.message.reply_text(_(
            'error_khtai_dakhli_algoi_hzf_namatbr_ast'))
        return None
    req_type = match.group(1)
    req_id = int(match.group(2))
    logging.info(
        f'Attempting to delete {req_type} request id: {req_id} for user_id: {user_id}'
        )
    success = False
    if req_type == 'seller':
        success = delete_seller_request(req_id, user_id)
    elif req_type == 'buyer':
        success = delete_buyer_request(req_id, user_id)
    if success:
        await query.message.reply_text(_(
            'success_drkhoast_ba_shnash_ba_mofghit_hzf_shd'))
        await view_edit_history_callback(update, context)
        return None
    else:
        await query.message.reply_text(_(
            'error_khta_dr_hzf_drkhoast_ba_shnash_mmkn_ast_ain_drkhoast_mtalgh_bh_shma_nbashd_ia_ghblaan_hzf_shdh_bashd'
            ))
        return None


async def start_edit_request(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    callback_data = query.data
    match = re.match('edit_(seller|buyer)_(\\d+)', callback_data)
    if not match:
        await query.message.reply_text(_(
            'error_khtai_dakhli_algoi_oiraish_namatbr_ast'))
        return ConversationHandler.END
    req_type = match.group(1)
    req_id = int(match.group(2))
    logging.info(
        f'Starting edit for {req_type} request id: {req_id} for user_id: {user_id}'
        )
    current_request = None
    if req_type == 'seller':
        current_request = get_seller_request_by_id(req_id, user_id)
        context.user_data['edit_request_type'] = 'seller'
    elif req_type == 'buyer':
        current_request = get_buyer_request_by_id(req_id, user_id)
        context.user_data['edit_request_type'] = 'buyer'
    if not current_request:
        await query.edit_message_text(_(
            'error_khta_drkhoast_mord_nzr_iaft_nshd_ia_mtalgh_bh_shma_nist'))
        return ConversationHandler.END
    context.user_data['edit_request_id'] = req_id
    context.user_data['current_edit_data'] = current_request
    context.user_data['new_edit_data'] = {}
    current_text = _('edit_oiraish_drkhoast_ba_shnash_n')
    current_text += (
        f" - تعداد فعلی: {current_request.get('quantity', 'N/A')}\n")
    current_text += (
        f" - قیمت فعلی: {current_request.get('price', 'N/A')} تومان\n")
    current_text += f" - تماس فعلی: {current_request.get('contact', 'N/A')}\n"
    current_text += (
        f" - توضیحات فعلی: {current_request.get('description', 'ندارد')}\n\n")
    current_text += _('edit_kdam_mord_ra_mikhoahyd_oiraish_knyd')
    keyboard = [[InlineKeyboardButton(_('msg_tadad'), callback_data=
        'edit_field_quantity')], [InlineKeyboardButton(_('msg_ghimt'),
        callback_data='edit_field_price')], [InlineKeyboardButton(_(
        'msg_shmarh_tmas'), callback_data='edit_field_telegram')], [
        InlineKeyboardButton(_('msg_tozihat'), callback_data=
        'edit_field_description')], [InlineKeyboardButton(_(
        'edit_lgho_oiraish'), callback_data='edit_cancel')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(current_text, reply_markup=reply_markup)
    return EDIT_CHOOSE_FIELD


async def edit_choose_field_callback(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    query = update.callback_query
    await query.answer()
    chosen_field = query.data
    context.user_data['editing_field'] = chosen_field.split('_')[-1]
    field_name_fa = {'quantity': _('msg_tadad'), 'price': _(
        'msg_ghimt_bh_toman'), 'telegram': _(
        'msg_shmarh_tmas_ia_brai_rd_shdn'), 'description': _(
        'delete_tozihat_ia_ndard_brai_hzf')}
    prompt_text = (
        f"لطفاً مقدار جدید برای **{field_name_fa.get(context.user_data['editing_field'], 'فیلد نامشخص')}** را وارد کنید:"
        )
    await query.edit_message_text(prompt_text, parse_mode='Markdown')
    field_to_state = {'quantity': EDIT_GET_QUANTITY, 'price':
        EDIT_GET_PRICE, 'telegram': EDIT_GET_TELEGRAM, 'description':
        EDIT_GET_DESCRIPTION}
    return field_to_state.get(context.user_data['editing_field'],
        ConversationHandler.END)


async def edit_get_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    new_value_text = update.message.text.strip()
    field = 'quantity'
    editing_field_fa = _('msg_tadad')
    if not new_value_text.isdigit() or int(new_value_text) <= 0:
        await update.message.reply_text(_(
            'msg_ltfaan_ra_bh_sort_add_shih_msbt_oard_knyd'))
        return EDIT_GET_QUANTITY
    context.user_data['new_edit_data'][field] = int(new_value_text)
    logging.info(
        f"New value received for {field}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
        )
    return await ask_edit_confirmation(update, context)


async def edit_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    new_value_text = update.message.text.strip()
    field = 'price'
    editing_field_fa = _('msg_ghimt')
    req_type = context.user_data.get('edit_request_type')
    if not new_value_text.isdigit() or int(new_value_text) <= 0:
        await update.message.reply_text(_(
            'msg_ltfaan_ra_bh_sort_add_shih_msbt_toman_oard_knyd'))
        return EDIT_GET_PRICE
    db_field_name = ('seller_price_per_chicken' if req_type == 'seller' else
        'buyer_price_per_chicken')
    context.user_data['new_edit_data'][db_field_name] = int(new_value_text)
    logging.info(
        f"New value received for {db_field_name}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
        )
    return await ask_edit_confirmation(update, context)


async def edit_get_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    new_value_text = update.message.text.strip()
    field = 'telegram_id'
    editing_field_fa = _('msg_shmarh_tmas')
    if new_value_text == '1':
        context.user_data['new_edit_data'][field] = _('msg_ndard')
    elif not new_value_text.startswith('09') or len(new_value_text
        ) != 11 or not new_value_text.isdigit():
        await update.message.reply_text(_(
            'msg_shmarh_mobail_namatbr_ast_bayd_ba_09_shroa_shdh_o_11_rghm_bashd_ia_add_1_ra_arsal_knyd'
            ))
        return EDIT_GET_TELEGRAM
    else:
        context.user_data['new_edit_data'][field] = new_value_text
    logging.info(
        f"New value received for {field}: {context.user_data['new_edit_data'][field]}. New data: {context.user_data['new_edit_data']}"
        )
    return await ask_edit_confirmation(update, context)


async def edit_get_description(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    new_value_text = update.message.text.strip()
    field = 'description'
    editing_field_fa = _('msg_tozihat')
    if not new_value_text:
        await update.message.reply_text(_(
            'msg_ltfaan_ra_oard_knyd_ia_bnoisyd_ndard'))
        return EDIT_GET_DESCRIPTION
    context.user_data['new_edit_data'][field] = new_value_text
    logging.info(
        f"New value received for {field}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
        )
    return await ask_edit_confirmation(update, context)


async def ask_edit_confirmation(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    current_data = context.user_data.get('current_edit_data', {})
    new_data = context.user_data.get('new_edit_data', {})
    req_type = context.user_data.get('edit_request_type')
    req_id = context.user_data.get('edit_request_id')
    confirm_text = _(
        'msg_ltfaan_tghiirat_zir_ra_brai_drkhoast_ba_shnash_taiyd_knyd_n_n')
    quantity_key = ('quantity' if req_type == 'seller' else
        'interested_quantity')
    price_key = ('seller_price_per_chicken' if req_type == 'seller' else
        'buyer_price_per_chicken')
    contact_key = 'telegram_id'
    desc_key = 'description'
    current_quantity_key = 'quantity'
    current_price_key = 'price'
    current_contact_key = 'contact'
    current_desc_key = 'description'
    if quantity_key in new_data and new_data[quantity_key] != current_data.get(
        current_quantity_key):
        confirm_text += f"""تعداد: {current_data.get(current_quantity_key)} ⬅️ {new_data[quantity_key]}
"""
    else:
        confirm_text += (
            f'تعداد: {current_data.get(current_quantity_key)} (بدون تغییر)\n')
    if price_key in new_data and new_data[price_key] != current_data.get(
        current_price_key):
        confirm_text += (
            f'قیمت: {current_data.get(current_price_key)} ⬅️ {new_data[price_key]}\n'
            )
    else:
        confirm_text += (
            f'قیمت: {current_data.get(current_price_key)} (بدون تغییر)\n')
    if contact_key in new_data and new_data[contact_key] != current_data.get(
        current_contact_key):
        confirm_text += f"""تماس: {current_data.get(current_contact_key)} ⬅️ {new_data[contact_key]}
"""
    else:
        confirm_text += (
            f'تماس: {current_data.get(current_contact_key)} (بدون تغییر)\n')
    if desc_key in new_data and new_data[desc_key] != current_data.get(
        current_desc_key):
        confirm_text += f"""توضیحات: {current_data.get(current_desc_key, 'ندارد')} ⬅️ {new_data[desc_key]}
"""
    else:
        confirm_text += (
            f"توضیحات: {current_data.get(current_desc_key, 'ندارد')} (بدون تغییر)\n"
            )
    keyboard = [[InlineKeyboardButton(_('msg_taiyd_o_zkhirh_tghiirat'),
        callback_data='edit_confirm_save')], [InlineKeyboardButton(_(
        'edit_oiraish_fild_digr'), callback_data='edit_another_field')], [
        InlineKeyboardButton(_('edit_lgho_kaml_oiraish'), callback_data=
        'edit_cancel')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    if update.message:
        await update.message.reply_text(confirm_text, reply_markup=reply_markup
            )
    elif update.callback_query:
        await update.callback_query.edit_message_text(confirm_text,
            reply_markup=reply_markup)
    return EDIT_CONFIRM


async def edit_confirm_callback(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->(str | int):
    query = update.callback_query
    await query.answer()
    action = query.data
    if action == 'edit_confirm_save':
        user_id = update.effective_user.id
        req_id = context.user_data.get('edit_request_id')
        req_type = context.user_data.get('edit_request_type')
        new_data = context.user_data.get('new_edit_data', {})
        if not req_id or not req_type or not new_data:
            await query.edit_message_text(_(
                'error_khtai_dakhli_atlaaat_oiraish_iaft_nshd_ltfaan_dobarh_tlash_knyd'
                ))
            context.user_data.pop('edit_request_id', None)
            context.user_data.pop('edit_request_type', None)
            context.user_data.pop('current_edit_data', None)
            context.user_data.pop('new_edit_data', None)
            context.user_data.pop('editing_field', None)
            return ConversationHandler.END
        success = False
        if req_type == 'seller':
            success = update_seller_request(req_id, user_id, new_data)
        elif req_type == 'buyer':
            buyer_update_data = {}
            if 'quantity' in new_data:
                buyer_update_data['interested_quantity'] = new_data['quantity']
            if 'seller_price_per_chicken' in new_data:
                buyer_update_data['buyer_price_per_chicken'] = new_data[
                    'seller_price_per_chicken']
            if 'telegram_id' in new_data:
                buyer_update_data['telegram_id'] = new_data['telegram_id']
            if 'description' in new_data:
                buyer_update_data['description'] = new_data['description']
            success = update_buyer_request(req_id, user_id, buyer_update_data)
        if success:
            await query.edit_message_text(_(
                'success_drkhoast_ba_shnash_ba_mofghit_bhrozrsani_shd'))
        else:
            await query.edit_message_text(_(
                'error_khta_dr_zkhirh_tghiirat_ltfaan_dobarh_tlash_knyd'))
        context.user_data.pop('edit_request_id', None)
        context.user_data.pop('edit_request_type', None)
        context.user_data.pop('current_edit_data', None)
        context.user_data.pop('new_edit_data', None)
        context.user_data.pop('editing_field', None)
        return ConversationHandler.END
    elif action == 'edit_another_field':
        current_request = context.user_data.get('current_edit_data', {})
        req_type = context.user_data.get('edit_request_type')
        req_id = context.user_data.get('edit_request_id')
        current_text = _('edit_oiraish_drkhoast_ba_shnash_n')
        current_text += _('edit_kdam_mord_digr_ra_mikhoahyd_oiraish_knyd')
        keyboard = [[InlineKeyboardButton(_('msg_tadad'), callback_data=
            'edit_field_quantity')], [InlineKeyboardButton(_('msg_ghimt'),
            callback_data='edit_field_price')], [InlineKeyboardButton(_(
            'msg_shmarh_tmas'), callback_data='edit_field_telegram')], [
            InlineKeyboardButton(_('msg_tozihat'), callback_data=
            'edit_field_description')], [InlineKeyboardButton(_(
            'edit_lgho_oiraish'), callback_data='edit_cancel')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(current_text, reply_markup=reply_markup)
        return EDIT_CHOOSE_FIELD
    elif action == 'edit_cancel':
        return await edit_cancel(update, context)
    else:
        return ConversationHandler.END


async def edit_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->int:
    logging.info(f'Edit cancelled by user: {update.effective_user.id}')
    context.user_data.pop('edit_request_id', None)
    context.user_data.pop('edit_request_type', None)
    context.user_data.pop('current_edit_data', None)
    context.user_data.pop('new_edit_data', None)
    context.user_data.pop('editing_field', None)
    message_text = _('edit_amliat_oiraish_lgho_shd')
    if update.callback_query:
        await update.callback_query.answer()
        try:
            await update.callback_query.edit_message_text(message_text)
        except Exception:
            if update.effective_message:
                await update.effective_message.reply_text(message_text)
            elif update.effective_chat:
                await context.bot.send_message(chat_id=update.
                    effective_chat.id, text=message_text)
    elif update.message:
        await update.message.reply_text(message_text)
    return ConversationHandler.END


async def seller_start_register(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logging.info(
        f'seller_start_register called with update: {update} and context: {context.user_data}'
        )
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton(str(i), callback_data=f'quantity_{i}'
        ) for i in range(1, 6)], [InlineKeyboardButton(_('msg_sair_moard'),
        callback_data='custom_quantity')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(_(
        'msg_tadad_mrghhai_khod_ra_brai_frosh_antkhab_knyd'), reply_markup=
        reply_markup)
    return SELLER_ASK_QUANTITY


async def seller_get_quantity(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logger.info(
        f'seller_get_quantity called with update: {update} and context: {context.user_data}'
        )
    query = update.callback_query
    await query.answer()
    logger.info(f'Callback data received in seller_get_quantity: {query.data}')
    if query.data == 'custom_quantity':
        await query.edit_message_text(_(
            'msg_ltfaan_tadad_mord_nzr_khod_ra_oard_knyd'))
        return SELLER_HANDLE_CUSTOM_QUANTITY
    quantity_str = query.data.split('_')[1]
    if quantity_str.isdigit():
        quantity = int(quantity_str)
        context.user_data['quantity'] = quantity
        logger.info(
            f'Quantity selected: {quantity}, context.user_data: {context.user_data}'
            )
        keyboard = [[InlineKeyboardButton(str(i * 10000), callback_data=
            f'price_{i * 10000}') for i in range(5, 11)], [
            InlineKeyboardButton(_('msg_sair_moard'), callback_data=
            'custom_price')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(_(
            'msg_tadad_antkhab_shdh_nghimt_hr_mrgh_ra_antkhab_knyd_bh_toman'
            ), reply_markup=reply_markup)
        return SELLER_ASK_PRICE
    else:
        logger.warning(f'Invalid quantity data received: {query.data}')
        await query.edit_message_text(_(
            'msg_mghdar_oard_shdh_namatbr_ast_ltfaan_dobarh_tlash_knyd'))
        return SELLER_ASK_QUANTITY


async def seller_handle_custom_quantity(update: Update, context:
    ContextTypes.DEFAULT_TYPE) ->str:
    text = update.message.text.strip()
    if not text.isdigit():
        await update.message.reply_text(_('msg_ltfaan_fght_add_oard_knyd'))
        return SELLER_HANDLE_CUSTOM_QUANTITY
    context.user_data['quantity'] = int(text)
    keyboard = [[InlineKeyboardButton(str(i * 10000), callback_data=
        f'price_{i * 10000}') for i in range(5, 11)], [InlineKeyboardButton
        (_('msg_sair_moard'), callback_data='custom_price')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(_(
        'msg_tadad_oard_shdh_nghimt_hr_mrgh_ra_antkhab_knyd_bh_toman'),
        reply_markup=reply_markup)
    return SELLER_ASK_PRICE


async def seller_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    logger.info(
        f'seller_get_price called with update: {update} and context: {context.user_data}'
        )
    query = update.callback_query
    await query.answer()
    logger.info(f'Callback data received in seller_get_price: {query.data}')
    if query.data == 'custom_price':
        if update.message:
            await update.message.reply_text(_(
                'msg_ltfaan_ghimt_mord_nzr_khod_ra_oard_knyd'))
        elif update.callback_query:
            await update.callback_query.message.reply_text(_(
                'msg_ltfaan_ghimt_mord_nzr_khod_ra_oard_knyd'))
        return SELLER_HANDLE_CUSTOM_PRICE
    price_str = query.data.split('_')[1]
    if price_str.isdigit():
        price = int(price_str)
        context.user_data['seller_price_per_chicken'] = price
        logger.info(
            f'Price selected: {price}, context.user_data: {context.user_data}')
        keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
            'seller_skip_telegram')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"""تعداد انتخاب شده: {price} تومان
شماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید"""
            , reply_markup=reply_markup)
        return SELLER_ASK_TELEGRAM
    else:
        logger.warning(f'Invalid price data received: {query.data}')
        await query.edit_message_text(_(
            'msg_mghdar_oard_shdh_namatbr_ast_ltfaan_dobarh_tlash_knyd'))
        return SELLER_ASK_PRICE


async def seller_handle_custom_price(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logging.info(
        f'seller_handle_custom_price called with update: {update} and context: {context.user_data}'
        )
    text = update.message.text.strip()
    if not text.isdigit() or int(text) <= 0:
        await update.message.reply_text(_(
            'msg_ltfaan_ghimt_ra_fght_ba_add_oard_knyd'))
        return SELLER_HANDLE_CUSTOM_PRICE
    context.user_data['seller_price_per_chicken'] = int(text)
    keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
        'seller_skip_telegram')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"""قیمت وارد شده: {text} تومان
شماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید"""
        , reply_markup=reply_markup)
    return SELLER_ASK_TELEGRAM


async def seller_ask_telegram(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logger.info(
        f'seller_ask_telegram called with update: {update} and context: {context.user_data}'
        )
    keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
        'seller_skip_telegram')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(_(
        'msg_ltfaan_shmarh_tmas_khod_ra_oard_knyd_o_dr_ghir_ain_ain_sort_add_1_ra_arsal_knyd_ia_brai_rd_shdn_dkmh_zir_ra_bznyd'
        ), reply_markup=reply_markup)
    return SELLER_ASK_TELEGRAM


async def seller_get_telegram(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logger.info(
        f'seller_get_telegram called with update: {update} and context: {context.user_data}'
        )
    if update.message:
        telegram_id = update.message.text.strip()
        if telegram_id == _('msg_ndard'):
            context.user_data['telegram_id'] = _('msg_ndard')
            await update.message.reply_text(_(
                'msg_tozihat_azafi_ra_oard_knyd'), reply_markup=
                InlineKeyboardMarkup([[InlineKeyboardButton(_(
                'msg_tozihati_ndarm'), callback_data='enter_description')]]))
            return SELLER_ASK_DESCRIPTION
        elif not telegram_id.startswith('09') or len(telegram_id) != 11:
            await update.message.reply_text(_(
                'msg_shmarh_mobail_bayd_ba_09_shroa_shdh_o_11_rghm_bashd_ltfaan_dobarh_oard_knyd'
                ))
            return SELLER_ASK_TELEGRAM
        context.user_data['telegram_id'] = telegram_id
        logger.info(
            f'Telegram ID entered: {telegram_id}, context.user_data: {context.user_data}'
            )
        await update.message.reply_text(_('msg_tozihat_azafi_ra_oard_knyd'),
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(_(
            'msg_tozihati_ndarm'), callback_data='enter_description')]]))
        return SELLER_ASK_DESCRIPTION


async def seller_skip_telegram(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    await update.callback_query.answer()
    context.user_data['telegram_id'] = _('msg_ndard')
    await update.callback_query.message.edit_text(_(
        'msg_tozihat_azafi_ra_oard_knyd'), reply_markup=
        InlineKeyboardMarkup([[InlineKeyboardButton(_('msg_tozihati_ndarm'),
        callback_data='enter_description')]]))
    return SELLER_ASK_DESCRIPTION


async def seller_ask_description(update: Update, context: ContextTypes.
    DEFAULT_TYPE):
    logging.info(
        f'seller_ask_description called with update: {update} and context: {context.user_data}'
        )
    await update.message.reply_text(_('msg_tozihat_azafi_ra_bnoisyd_akhtiari'))
    return SELLER_ASK_DESCRIPTION


async def seller_get_description(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->int:
    """Gets description from the user and saves the seller data."""
    logger.info(
        f"seller_get_description called. update type: {'message' if update.message else 'callback_query' if update.callback_query else 'other'}"
        )
    description_text = _('msg_ndard')
    if update.callback_query:
        await update.callback_query.answer()
        callback_data = update.callback_query.data
        logger.info(
            f'seller_get_description received callback data: {callback_data}')
        if callback_data == 'enter_description':
            description_text = _('msg_ndard')
    elif update.message and update.message.text:
        description_text = update.message.text
        logger.info(
            f'seller_get_description received message text: {description_text}'
            )
    context.user_data['description'] = description_text
    seller_data = {'quantity': context.user_data.get('quantity'),
        'seller_price_per_chicken': context.user_data.get(
        'seller_price_per_chicken'), 'telegram_id': context.user_data.get(
        'telegram_id'), 'description': description_text}
    user_id = update.effective_user.id
    logger.info(_(
        'msg_taba_insert_seller_frakhoani_shd_brai_user_id_ba_dadhha'))
    success = insert_seller(user_id, seller_data)
    logger.info(_('msg_tlash_brai_zkhirh_dadhhai_froshndh_user_id_success'))
    if success:
        confirmation_text = _('success_drkhoast_frosh_shma_ba_mofghit_sbt_shd')
        if update.callback_query:
            await update.effective_message.edit_text(confirmation_text)
        elif update.message:
            await update.message.reply_text(confirmation_text)
        seller_quantity = seller_data.get('quantity')
        seller_price = seller_data.get('seller_price_per_chicken')
        logger.info(_('msg_pishnhad_khrydar_brai_tadad_ghimt'))
        matching_buyers_by_quantity = find_buyers_by_quantity(seller_quantity,
            tolerance=2)
        matching_buyers_by_price = find_buyers_willing_to_pay(seller_price)
        suggestions = []
        if matching_buyers_by_quantity:
            suggestions.append((_('msg_tadad_nzdik'),
                matching_buyers_by_quantity))
        if matching_buyers_by_price:
            suggestions.append((_('msg_ghimt_mnasb_ia_balatr'),
                matching_buyers_by_price))
        if suggestions:
            suggestion_message = _('msg_khrydaran_mrtbt_ba_drkhoast_shma')
            for category, buyer_list in suggestions:
                suggestion_message += f'<b>{category}:</b>\n'
                for buyer in buyer_list:
                    logger.info(f'Processing buyer tuple: {buyer}')
                    try:
                        quantity, price, contact, description = buyer
                        suggestion_message += _(
                            'msg_tadad_mord_niaz_hdaksr_ghimt_toman_tmas_tozihat_n'
                            )
                    except ValueError as e:
                        logger.error(
                            f'❌ Error unpacking buyer tuple {buyer}: {e}')
                        suggestion_message += _(
                            'error_khta_dr_nmaish_atlaaat_khrydar_n')
                suggestion_message += '\n'
            try:
                await context.bot.send_message(chat_id=update.
                    effective_chat.id, text=suggestion_message, parse_mode=
                    'HTML')
            except Exception as e:
                logger.error(f'❌ خطا در ارسال پیام پیشنهادات خریدار: {e}')
        else:
            await context.bot.send_message(chat_id=update.effective_chat.id,
                text=_(
                'msg_dr_hal_hazr_khrydar_mrtbti_ba_drkhoast_shma_ojod_ndard'))
    else:
        error_message = _(
            'error_khtaii_dr_sbt_drkhoast_frosh_rkh_dad_ltfaan_dobarh_tlash_knyd_ia_ba_admin_tmas_bgiryd'
            )
        if update.callback_query:
            await update.effective_message.edit_text(error_message)
        elif update.message:
            await update.message.reply_text(error_message)
    context.user_data.clear()
    return ConversationHandler.END


async def seller_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->int:
    """Cancels the seller registration conversation."""
    logger.info('Seller registration canceled.')
    await update.message.reply_text(_('msg_amliat_sbt_froshndh_lgho_shd'))
    context.user_data.clear()
    return ConversationHandler.END


async def buyer_start_register(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logging.info(
        f'buyer_start_register called with update: {update} and context: {context.user_data}'
        )
    if update.message:
        await update.message.reply_text(_(
            'signup_brai_shroa_sbt_nam_khrydar_ltfaan_roi_dkmh_zir_klik_knyd'
            ), reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(_(
            'msg_shroa_sbt_khrydar'), callback_data='buyer_start_register')]]))
        return None
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton(str(i), callback_data=
        f'buyer_quantity_{i}') for i in range(1, 6)], [InlineKeyboardButton
        (_('msg_sair_moard'), callback_data='buyer_custom_quantity')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(_(
        'msg_cheh_tadad_mrgh_brai_khryd_md_nzr_daryd'), reply_markup=
        reply_markup)
    return BUYER_ASK_QUANTITY


async def buyer_get_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    logging.info(
        f'buyer_get_quantity called with update: {update} and context: {context.user_data}'
        )
    query = update.callback_query
    await query.answer()
    if query.data == 'buyer_custom_quantity':
        await query.edit_message_text(_(
            'msg_ltfaan_tadad_mord_nzr_khod_ra_oard_knyd'))
        return BUYER_HANDLE_CUSTOM_QUANTITY
    quantity_str = query.data.split('_')[2]
    if quantity_str.isdigit():
        quantity = int(quantity_str)
        context.user_data['interested_quantity'] = quantity
        logger.info(
            f'Quantity selected: {quantity}, context.user_data: {context.user_data}'
            )
        keyboard = [[InlineKeyboardButton(str(i * 10000), callback_data=
            f'buyer_price_{i * 10000}') for i in range(5, 11)], [
            InlineKeyboardButton(_('msg_sair_moard'), callback_data=
            'buyer_custom_price')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(_(
            'msg_tadad_mord_nzr_nhdaksr_ghimti_kh_brai_hr_mrgh_dr_nzr_daryd_ra_antkhab_knyd_bh_toman'
            ), reply_markup=reply_markup)
        return BUYER_ASK_PRICE
    else:
        logger.warning(f'Invalid quantity data received: {query.data}')
        await query.edit_message_text(_(
            'msg_mghdar_oard_shdh_namatbr_ast_ltfaan_dobarh_tlash_knyd'))
        return BUYER_ASK_QUANTITY


async def buyer_handle_custom_quantity(update: Update, context:
    ContextTypes.DEFAULT_TYPE) ->str:
    logging.info(
        f'get_quantity called with update: {update} and context: {context.user_data}'
        )
    text = update.message.text.strip()
    if not text.isdigit():
        await update.message.reply_text(_('msg_ltfaan_fght_add_oard_knyd'))
        return BUYER_HANDLE_CUSTOM_QUANTITY
    context.user_data['interested_quantity'] = int(text)
    keyboard = [[InlineKeyboardButton(str(i * 10000), callback_data=
        f'buyer_price_{i * 10000}') for i in range(5, 11)], [
        InlineKeyboardButton(_('msg_sair_moard'), callback_data=
        'buyer_custom_price')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(_(
        'msg_tadad_oard_shdh_nhdaksr_ghimti_kh_brai_hr_mrgh_dr_nzr_daryd_ra_antkhab_knyd_bh_toman'
        ), reply_markup=reply_markup)
    return BUYER_ASK_PRICE


async def buyer_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    logging.info(
        f'buyer_get_price called with update: {update} and context: {context.user_data}'
        )
    query = update.callback_query
    await query.answer()
    logger.info(f'Callback data received in buyer_get_price: {query.data}')
    if query.data == 'buyer_custom_price':
        await query.edit_message_text(_(
            'msg_ltfaan_hdaksr_ghimt_mord_nzr_khod_ra_oard_knyd'))
        return BUYER_HANDLE_CUSTOM_PRICE
    price = int(query.data.split('_')[2])
    context.user_data['buyer_price_per_chicken'] = price
    keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
        'buyer_skip_telegram')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(
        f"""حداکثر قیمت انتخاب شده: {price} تومان
شماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید"""
        , reply_markup=reply_markup)
    return BUYER_ASK_TELEGRAM


async def buyer_handle_custom_price(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    logging.info(
        f'get_quantity called with update: {update} and context: {context.user_data}'
        )
    text = update.message.text.strip()
    if not text.isdigit() or int(text) <= 0:
        await update.message.reply_text(_(
            'msg_ltfaan_ghimt_ra_fght_ba_add_oard_knyd'))
        return BUYER_HANDLE_CUSTOM_PRICE
    context.user_data['buyer_price_per_chicken'] = int(text)
    keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
        'buyer_skip_telegram')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"""قیمت وارد شده: {text} تومان
شماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید"""
        , reply_markup=reply_markup)
    return BUYER_ASK_TELEGRAM


async def buyer_ask_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    logging.info(
        f'buyer_ask_telegram called with update: {update} and context: {context.user_data}'
        )
    keyboard = [[InlineKeyboardButton(_('msg_ndarm'), callback_data=
        'buyer_skip_telegram')]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(_(
        'msg_ltfaan_shmarh_tmas_khod_ra_oard_knyd_msal_09123456789_ia_brai_rd_shdn_az_ain_mrhlh_dkmh_zir_ra_bznyd'
        ), reply_markup=reply_markup)
    return BUYER_ASK_TELEGRAM


async def buyer_get_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->str:
    logging.info(
        f'buyer_get_telegram called with update: {update} and context: {context.user_data}'
        )
    if update.message:
        telegram_id = update.message.text.strip()
        if telegram_id == _('msg_ndard'):
            context.user_data['telegram_id'] = _('msg_ndard')
            await update.message.reply_text(_(
                'msg_tozihat_azafi_ra_oard_knyd_akhtiari'), reply_markup=
                InlineKeyboardMarkup([[InlineKeyboardButton(_(
                'msg_tozihati_ndarm'), callback_data=
                'buyer_enter_description')]]))
            return BUYER_ASK_DESCRIPTION
        elif not telegram_id.startswith('09') or len(telegram_id) != 11:
            await update.message.reply_text(_(
                'msg_shmarh_mobail_bayd_ba_09_shroa_shdh_o_11_rghm_bashd_ltfaan_dobarh_oard_knyd'
                ))
            return BUYER_ASK_TELEGRAM
        context.user_data['telegram_id'] = telegram_id
        await update.message.reply_text(_(
            'msg_tozihat_azafi_ra_oard_knyd_akhtiari'), reply_markup=
            InlineKeyboardMarkup([[InlineKeyboardButton(_(
            'msg_tozihati_ndarm'), callback_data='buyer_enter_description')]]))
        return BUYER_ASK_DESCRIPTION


async def buyer_skip_telegram(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->str:
    await update.callback_query.answer()
    context.user_data['telegram_id'] = _('msg_ndard')
    await update.callback_query.message.edit_text(_(
        'msg_tozihat_azafi_ra_oard_knyd_akhtiari'), reply_markup=
        InlineKeyboardMarkup([[InlineKeyboardButton(_('msg_tozihati_ndarm'),
        callback_data='buyer_enter_description')]]))
    return BUYER_ASK_DESCRIPTION


async def buyer_ask_description(update: Update, context: ContextTypes.
    DEFAULT_TYPE):
    logging.info(
        f'buyer_ask_description called with update: {update} and context: {context.user_data}'
        )
    if update.message:
        await update.message.reply_text(_('msg_tozihat_azafi_ra_bnoisyd'))
    elif update.callback_query:
        await update.callback_query.message.reply_text(_(
            'msg_tozihat_azafi_ra_bnoisyd'))
    return BUYER_ASK_DESCRIPTION


async def buyer_get_description(update: Update, context: ContextTypes.
    DEFAULT_TYPE) ->int:
    """Gets buyer description and saves the buyer data."""
    logger.info(
        f"buyer_get_description called. update type: {'message' if update.message else 'callback_query' if update.callback_query else 'other'}"
        )
    description_text = _('msg_ndard')
    if update.callback_query:
        await update.callback_query.answer()
        callback_data = update.callback_query.data
        logger.info(
            f'buyer_get_description received callback data: {callback_data}')
        if callback_data == 'buyer_enter_description':
            description_text = _('msg_ndard')
    elif update.message and update.message.text:
        description_text = update.message.text
        logger.info(
            f'buyer_get_description received message text: {description_text}')
    context.user_data['description'] = description_text
    buyer_data = {'interested_quantity': context.user_data.get(
        'interested_quantity'), 'buyer_price_per_chicken': context.
        user_data.get('buyer_price_per_chicken'), 'telegram_id': context.
        user_data.get('buyer_telegram_id'), 'description': description_text}
    user_id = update.effective_user.id
    logger.info(_('msg_taba_insert_buyer_frakhoani_shd_brai_user_id_ba_dadhha')
        )
    success = insert_buyer(user_id, buyer_data)
    logger.info(_('msg_tlash_brai_zkhirh_atlaaat_khrydar_user_id_success'))
    if success:
        confirmation_text = _('success_drkhoast_khryd_shma_ba_mofghit_sbt_shd')
        if update.callback_query:
            await update.effective_message.edit_text(confirmation_text)
        elif update.message:
            await update.message.reply_text(confirmation_text)
        logger.info(f'Buyer data for suggestion search: {buyer_data}')
        buyer_quantity = buyer_data.get('interested_quantity')
        buyer_price_per_chicken = buyer_data.get('buyer_price_per_chicken')
        logger.info(
            f'Searching for sellers with quantity: {buyer_quantity}, price: {buyer_price_per_chicken}'
            )
        suggestions = []
        if buyer_quantity:
            matching_sellers_by_quantity = find_sellers_by_quantity(
                buyer_quantity, tolerance=2)
            logger.info(
                f'Matching sellers by quantity ({buyer_quantity}): {matching_sellers_by_quantity}'
                )
            if matching_sellers_by_quantity:
                suggestions.append((_('msg_tadad_nzdik'),
                    matching_sellers_by_quantity))
        if buyer_price_per_chicken:
            matching_sellers_by_price = find_sellers_within_buyer_price(
                buyer_price_per_chicken)
            logger.info(
                f'Matching sellers by price (max {buyer_price_per_chicken}): {matching_sellers_by_price}'
                )
            if matching_sellers_by_price:
                suggestions.append((_('msg_ghimt_mnasb'),
                    matching_sellers_by_price))
        logger.info(f'Final suggestions list: {suggestions}')
        if suggestions:
            suggestion_message = _('msg_froshndgan_mrtbt_ba_drkhoast_shma')
            for category, seller_list in suggestions:
                suggestion_message += f'<b>{category}:</b>\n'
                for seller in seller_list:
                    logger.info(f'Processing seller tuple: {seller}')
                    try:
                        quantity, price, contact, description = seller
                        suggestion_message += _(
                            'msg_tadad_ghimt_hr_mrgh_toman_tmas_tozihat_n')
                    except ValueError as e:
                        logger.error(
                            f'❌ Error unpacking seller tuple {seller}: {e}')
                        suggestion_message += _(
                            'error_khta_dr_nmaish_atlaaat_froshndh_n')
                suggestion_message += '\n'
            try:
                await context.bot.send_message(chat_id=update.
                    effective_chat.id, text=suggestion_message, parse_mode=
                    'HTML')
            except Exception as e:
                logger.error(f'❌ خطا در ارسال پیام پیشنهادات: {e}')
        else:
            await context.bot.send_message(chat_id=update.effective_chat.id,
                text=_(
                'msg_dr_hal_hazr_froshndh_mrtbti_ba_drkhoast_shma_ojod_ndard'))
    else:
        error_message = _(
            'error_khtaii_dr_sbt_drkhoast_khryd_rkh_dad_ltfaan_dobarh_tlash_knyd_ia_ba_admin_tmas_bgiryd'
            )
        if update.callback_query:
            await update.effective_message.edit_text(error_message)
        elif update.message:
            await update.message.reply_text(error_message)
    context.user_data.clear()
    return ConversationHandler.END


async def buyer_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE
    ) ->int:
    await update.message.reply_text(_('msg_amliat_sbt_khrydar_lgho_shd'))
    context.user_data.clear()
    return ConversationHandler.END
