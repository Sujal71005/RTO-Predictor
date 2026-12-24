from app.services.whatsapp_replies import ReplyType, parse_whatsapp_reply


def test_text_replies_and_normalization():
    assert parse_whatsapp_reply({"type": "text", "text": {"body": "  y-e-s!!! "}}).reply_type == ReplyType.YES
    assert parse_whatsapp_reply({"type": "text", "text": {"body": "prepaid"}}).reply_type == ReplyType.PREPAY
    assert parse_whatsapp_reply({"type": "text", "text": {"body": "unsubscribe"}}).reply_type == ReplyType.STOP


def test_interactive_button_id_and_title_are_supported():
    result = parse_whatsapp_reply({"type": "interactive", "interactive": {"button_reply": {"id": "confirm_order", "title": "YES"}}})
    assert result.reply_type == ReplyType.YES
    result = parse_whatsapp_reply({"type": "interactive", "interactive": {"button_reply": {"id": "prepay", "title": "Pay online"}}})
    assert result.reply_type == ReplyType.PREPAY


def test_unsupported_messages_are_not_interpreted_as_consent():
    result = parse_whatsapp_reply({"type": "text", "text": {"body": "please ship this now"}})
    assert not result.valid
    assert result.reply_type is None
    assert not parse_whatsapp_reply({"type": "image", "image": {}}).valid
