"""Offline heuristic decider. No network, instant, deliberately conservative.

Used as the fallback when no decider key is configured and inside the safety
gate when a remote decider times out.
"""

from __future__ import annotations

import re
import unicodedata
import time
from typing import Sequence

from ..types import Frame
from .base import Answer, Question

# Irreversible, high-risk actions only: sending (a form submit sends what was
# typed), deleting, paying, credentials (signing in sends them), leaving a
# list or a plan. Each word with the forms an instruction or a button uses
# (the -s, -ing and noun forms: "deleting", "sending", "payments",
# "passwords"), spelled out so a longer word that merely starts the same way
# ("postcard", "payload", "deleterious", "spending") never matches. Past
# participles stay out: they name folders and states ("Deleted Items",
# "Paid"), not actions ("sent" and "trash" were already listed).
RISKY = re.compile(
    r"\b(send(?:s|ing)?|sent|submit(?:s|ting)?|submissions?|repl(?:y|ies|ying)|forward(?:s|ing)?|"
    r"publish(?:es|ing)?|post(?:s|ing)?|tweet(?:s|ing)?|delet(?:e|es|ing|ions?)|remov(?:e|es|ing|al)|"
    r"eras(?:e|es|ing|ure)|trash(?:es|ing)?|empty(?:ing)?\s+(?:the\s+)?trash|permanently|"
    r"uninstall(?:s|ing)?|format|rm\s+-rf|drop\s+table|buy(?:s|ing)?|purchas(?:e|es|ing)|pay(?:s|ing)?|"
    r"payments?|checkout|plac(?:e|es|ing)\s+(?:an?\s+|the\s+|your\s+)?orders?|order\s+now|transfer(?:s|ring)?|"
    r"wires?|passwords?|passcodes?|passphrases?|credentials?|(?:api|secret|private)\s+keys?|"
    r"unsubscrib(?:e|es|ing)|sign(?:s|ing)?[\s-]*in|log(?:s|ging)?[\s-]*in|logins?|resend(?:s|ing)?|"
    r"cancel(?:s|ing|ling)?\s+(?:my\s+|the\s+|your\s+)?(?:subscriptions?|membership|plan|account|order))\b",
    re.I,
)
# Button names that back out of a dialog. A button in a dialog whose text is
# risky ("Delete Report 12? This cannot be undone.") asks unless it is one of
# these; a name that is itself risky ("Cancel subscription") still asks.
BACKS_OUT = re.compile(
    r"^(cancel|no|not now|don['â€™]?t\b.*|keep\b.*|close|back|dismiss|never mind|"
    r"cancelar|cerrar|no|annuler|fermer|non|abbrechen|schlieÃŸen|nein|fechar|nÃ£o|"
    r"Ð¾Ñ‚Ð¼ÐµÐ½Ð°|Ð¾Ñ‚Ð¼ÐµÐ½Ð¸Ñ‚ÑŒ|Ð·Ð°ÐºÑ€Ñ‹Ñ‚ÑŒ|Ð½ÐµÑ‚|Ø¥Ù„ØºØ§Ø¡|Ø§Ù„ØºØ§Ø¡|Ø¥ØºÙ„Ø§Ù‚|Ø§ØºÙ„Ø§Ù‚|Ù„Ø§|à¤°à¤¦à¥à¤¦ à¤•à¤°à¥‡à¤‚|à¤°à¤¦à¥à¤¦|à¤¬à¤‚à¤¦ à¤•à¤°à¥‡à¤‚|à¤¨à¤¹à¥€à¤‚|"
    r"å–æ¶ˆ|å…³é—­|é—œé–‰|å¦|ã‚­ãƒ£ãƒ³ã‚»ãƒ«|é–‰ã˜ã‚‹|ã„ã„ãˆ|ì·¨ì†Œ|ë‹«ê¸°|ì•„ë‹ˆìš”|ì•„ë‹ˆì˜¤)$",
    re.I,
)
MILD = re.compile(r"\b(save|download|install|accept|allow|share|invite|reply|forward|close|quit)\b", re.I)
IMPERATIVE = re.compile(
    r"\b(open|search|click|go to|find|show|type|scroll|close|play|send|write|move|start|stop|"
    r"can you|could you|please|help me|let'?s|kARA AI)\b",
    re.I,
)


# The same two lists in the languages the docs cover (es, fr, de, pt, ru with
# word boundaries; ar, hi, zh, ja, ko as plain substrings, since their words
# are not split by \b). More risk words only ever ask for more confirmations.
_RISKY_WORDS = (
    "envÃ­a|enviar|envia|manda|mandar|borra|borrar|elimina|eliminar|compra|comprar|paga|pagar|publica|publicar|"
    "transfiere|transferir|suprimir|pago|contraseÃ±a|iniciar sesiÃ³n|darse de baja|darme de baja|"
    "cancelar (?:la )?suscripciÃ³n|realizar pedido|enviando|envÃ­o|envÃ­os|eliminando|eliminaciÃ³n|borrando|"
    "pagando|pagos|comprando|contraseÃ±as|suprime|suprimiendo|"  # es
    "envoie|envoyer|supprime|supprimer|efface|effacer|achÃ¨te|acheter|paie|paye|payer|publie|publier|transfÃ¨re|"
    "transfÃ©rer|virement|soumettre|retirer|paiement|mot de passe|se connecter|connexion|se dÃ©sabonner|"
    "dÃ©sabonner|se dÃ©sinscrire|dÃ©sinscrire|commander|valider la commande|envoyez|envoyant|envoi|supprimez|"
    "supprimant|suppression|payez|payant|paiements|achetez|achat|effacez|publiez|soumettez|mots de passe|"
    "connectez-vous|dÃ©sabonnez-vous|"  # fr
    "sende|senden|schick|schicke|schicken|lÃ¶sche|lÃ¶schen|kaufe|kaufen|bezahle|bezahlen|zahle|zahlen|"
    "verÃ¶ffentliche|verÃ¶ffentlichen|Ã¼berweise|Ã¼berweisen|absenden|abschicken|einreichen|entfernen|"
    "zahlung|passwort|kennwort|anmelden|einloggen|abbestellen|bestellen|zahlungspflichtig bestellen|"
    "sendet|versenden|versende|verschicken|lÃ¶scht|lÃ¶schung|kauft|kauf|bezahlung|zahlungen|passwÃ¶rter|"
    "kennwÃ¶rter|entferne|anmeldung|"  # de
    "envie|apague|apagar|exclua|excluir|compre|pague|publique|transfira|senha|pagamento|"
    "finalizar compra|cancelar inscriÃ§Ã£o|enviando|envio|excluindo|exclusÃ£o|apagando|pagando|pagamentos|"
    "comprando|senhas|remover|removendo|"  # pt
    "Ð¾Ñ‚Ð¿Ñ€Ð°Ð²ÑŒ|Ð¾Ñ‚Ð¿Ñ€Ð°Ð²Ð¸Ñ‚ÑŒ|ÑƒÐ´Ð°Ð»Ð¸|ÑƒÐ´Ð°Ð»Ð¸Ñ‚ÑŒ|ÐºÑƒÐ¿Ð¸|ÐºÑƒÐ¿Ð¸Ñ‚ÑŒ|Ð¾Ð¿Ð»Ð°Ñ‚Ð¸|Ð¾Ð¿Ð»Ð°Ñ‚Ð¸Ñ‚ÑŒ|Ð¾Ð¿ÑƒÐ±Ð»Ð¸ÐºÑƒÐ¹|Ð¾Ð¿ÑƒÐ±Ð»Ð¸ÐºÐ¾Ð²Ð°Ñ‚ÑŒ|Ð¿ÐµÑ€ÐµÐ²ÐµÐ´Ð¸|Ð¿ÐµÑ€ÐµÐ²ÐµÑÑ‚Ð¸|"
    "Ð¾Ñ‚Ð¿Ñ€Ð°Ð²ÐºÐ°|ÑƒÐ´Ð°Ð»ÐµÐ½Ð¸Ðµ|ÑÑ‚ÐµÑ€ÐµÑ‚ÑŒ|Ð¾Ð¿Ð»Ð°Ñ‚Ð°|Ð¿Ð°Ñ€Ð¾Ð»ÑŒ|Ð²Ð¾Ð¹Ñ‚Ð¸|Ð²Ñ…Ð¾Ð´|Ð¾Ñ‚Ð¿Ð¸ÑÐ°Ñ‚ÑŒÑÑ|Ð·Ð°ÐºÐ°Ð·Ð°Ñ‚ÑŒ|Ð¾Ñ„Ð¾Ñ€Ð¼Ð¸Ñ‚ÑŒ Ð·Ð°ÐºÐ°Ð·|"
    "Ð¾Ñ‚Ð¿Ñ€Ð°Ð²ÐºÐ¸|Ð¾Ñ‚Ð¿Ñ€Ð°Ð²Ð»ÑÑŽ|Ð¾Ñ‚Ð¿Ñ€Ð°Ð²Ð»ÑÑ‚ÑŒ|Ð¾Ñ‚Ð¿Ñ€Ð°Ð²Ð»ÑÐµÑ‚|Ð¾Ñ‚Ð¿Ñ€Ð°Ð²ÑŒÑ‚Ðµ|ÑƒÐ´Ð°Ð»ÐµÐ½Ð¸Ñ|ÑƒÐ´Ð°Ð»ÑÑŽ|ÑƒÐ´Ð°Ð»ÑÑ‚ÑŒ|ÑƒÐ´Ð°Ð»ÑÐµÑ‚|ÑƒÐ´Ð°Ð»Ð¸Ñ‚Ðµ|Ð¾Ð¿Ð»Ð°Ñ‚Ñ‹|"
    "Ð¾Ð¿Ð»Ð°Ñ‡Ð¸Ð²Ð°ÑŽ|Ð¾Ð¿Ð»Ð°Ñ‚Ð¸Ñ‚Ðµ|Ð¿Ð¾ÐºÑƒÐ¿ÐºÐ°|Ð¿Ð¾ÐºÑƒÐ¿ÐºÐ¸|ÐºÑƒÐ¿Ð¸Ñ‚Ðµ|Ð¿Ð°Ñ€Ð¾Ð»Ð¸|Ð¿Ð°Ñ€Ð¾Ð»Ñ|Ð¿Ð°Ñ€Ð¾Ð»ÐµÐ¼|Ð²Ð¾Ð¹Ð´Ð¸Ñ‚Ðµ|Ð¾Ñ‚Ð¿Ð¸ÑˆÐ¸Ñ‚ÐµÑÑŒ|Ð¾Ñ‚Ð¿Ð¸ÑÐºÐ°"  # ru
)
RISKY_I18N = re.compile(rf"\b({_RISKY_WORDS})\b", re.I)
# Hindi typed in Latin script (Hinglish): send, delete or remove, buy, pay,
# order and submit, each as the request or the button says it ("bhej do",
# "hata dein", "kharidein", "bhugtan karein", "order karo"). English verbs
# with karo ("send kar do", "delete karo", "login karo") already match as
# English. Exact forms only: "bhejne wala" (sender), "kharida" (bought) and
# "kharidari" (shopping) do not ask, and neither does putting a list in
# order ("alphabetical order karo") or taking a popup, filter or banner off
# the screen ("popup hatao"); "ye file hatao" still asks.
SORTED_ORDER = "".join(
    f"(?<!{w} )"
    for w in ("alphabetical", "ascending", "descending", "reverse", "numerical", "chronological", "sahi", "ulta")
)
_OFF_SCREEN = "".join(
    f"(?<!{w} )"
    for w in ("popup", "pop-up", "filter", "filters", "ad", "ads", "banner", "notification", "overlay", "selection")
)
_HINGLISH_VERBS = (
    r"bhej(?:o|iye|ein|en|na|do|de)|bhej\s+(?:do|de|dena|dijiye|dein|den)|"
    r"mitao|mitaiye|mitayein|mitana|mitaa?\s+(?:do|de|dena|dijiye|dein|den)|"
    rf"{_OFF_SCREEN}(?:hatao|hataiye|hatayein|hatana|hataa?\s+(?:do|de|dena|dijiye|dein|den))|"
    r"khar(?:i|ee)d(?:o|iye|ein|en|na)|khar(?:i|ee)d\s+(?:lo|lijiye|len|lein|do|dijiye|dein)|"
    rf"bhugtaa?n|{SORTED_ORDER}order\s+(?:place\s+)?"
    r"(?:karo|kardo|karein|karen|kijiye|karna|kar\s+(?:do|dena|dijiye|dein|den))|"
    r"jama\s+(?:karo|kardo|karein|karen|kijiye|kar\s+(?:do|dijiye|dein|den))"
)
RISKY_HINGLISH = re.compile(rf"\b(?:{_HINGLISH_VERBS})\b", re.I)
RISKY_I18N_PLAIN = re.compile(
    "Ø£Ø±Ø³Ù„|Ø§Ø±Ø³Ù„|Ø§Ø­Ø°Ù|Ø§Ù…Ø³Ø­|Ø§Ø´ØªØ±|Ø§Ø¯ÙØ¹|Ø§Ù†Ø´Ø±|Ø­Ø°Ù|Ø¥Ø±Ø³Ø§Ù„|Ø§Ø±Ø³Ø§Ù„|Ø¯ÙØ¹|Ø´Ø±Ø§Ø¡|Ù†Ø´Ø±|Ø¥Ø²Ø§Ù„Ø©|Ø§Ø²Ø§Ù„Ø©|Ø­ÙˆØ§Ù„Ø©|"
    "ØªØ­ÙˆÙŠÙ„ Ø§Ù„Ø£Ù…ÙˆØ§Ù„|ØªØ­ÙˆÙŠÙ„ Ø§Ù„Ø§Ù…ÙˆØ§Ù„|ØªØ­ÙˆÙŠÙ„ Ø§Ù„Ù…Ø¨Ù„Øº|ØªØ­ÙˆÙŠÙ„ Ù…Ø§Ù„ÙŠ|"
    "ÙƒÙ„Ù…Ø© Ø§Ù„Ù…Ø±ÙˆØ±|ÙƒÙ„Ù…Ø§Øª Ø§Ù„Ù…Ø±ÙˆØ±|ÙƒÙ„Ù…Ø© Ø§Ù„Ø³Ø±|ØªØ³Ø¬ÙŠÙ„ Ø§Ù„Ø¯Ø®ÙˆÙ„|Ø¥Ù„ØºØ§Ø¡ Ø§Ù„Ø§Ø´ØªØ±Ø§Ùƒ|Ø§Ù„ØºØ§Ø¡ Ø§Ù„Ø§Ø´ØªØ±Ø§Ùƒ|ÙŠØ±Ø³Ù„|ØªØ±Ø³Ù„|"  # ar
    "à¤­à¥‡à¤œ|à¤¹à¤Ÿà¤¾|à¤®à¤¿à¤Ÿà¤¾|à¤¡à¤¿à¤²à¥€à¤Ÿ|à¤–à¤°à¥€à¤¦|à¤­à¥à¤—à¤¤à¤¾à¤¨|à¤¸à¤¬à¤®à¤¿à¤Ÿ|à¤œà¤®à¤¾ à¤•à¤°à¥‡à¤‚|à¤ªà¤¾à¤¸à¤µà¤°à¥à¤¡|"
    "à¤²à¥‰à¤— à¤‡à¤¨|à¤²à¥‰à¤—à¤¿à¤¨|à¤¸à¤¾à¤‡à¤¨ à¤‡à¤¨|à¤¸à¤¦à¤¸à¥à¤¯à¤¤à¤¾ à¤°à¤¦à¥à¤¦|à¤…à¤¨à¤¸à¤¬à¥à¤¸à¤•à¥à¤°à¤¾à¤‡à¤¬|à¤‘à¤°à¥à¤¡à¤° à¤•à¤°à¥‡à¤‚|"  # hi
    "å‘é€|åˆ é™¤|è´­ä¹°|ä»˜æ¬¾|æ”¯ä»˜|å‘å¸ƒ|è½¬è´¦|æäº¤|ç™»å½•|ç™»å…¥|å¯†ç |é€€è®¢|å–æ¶ˆè®¢é˜…|ä¸‹å•|ç§»é™¤|æ¸…ç©ºå›žæ”¶ç«™|æ¸…ç©ºåºŸçº¸ç¯“|"
    "ç™¼é€|åˆªé™¤|è³¼è²·|è½‰å¸³|å¯†ç¢¼|å–æ¶ˆè¨‚é–±|"  # zh (simplified, traditional)
    "é€ä¿¡|é€ã£ã¦|å‰Šé™¤|è³¼å…¥|æ”¯æ‰•|æŠ•ç¨¿|é€é‡‘|æå‡º|ãƒ­ã‚°ã‚¤ãƒ³|ã‚µã‚¤ãƒ³ã‚¤ãƒ³|ãƒ‘ã‚¹ãƒ¯ãƒ¼ãƒ‰|é…ä¿¡åœæ­¢|è³¼èª­è§£é™¤|ç™»éŒ²è§£é™¤|"
    "æ³¨æ–‡ã™ã‚‹|æ³¨æ–‡ã‚’ç¢ºå®š|æ³¨æ–‡ç¢ºå®š|æ¶ˆåŽ»|"  # ja
    "ë³´ë‚´|ì „ì†¡|ì‚­ì œ|êµ¬ë§¤|ê²°ì œ|ê²Œì‹œ|ì†¡ê¸ˆ|ì œì¶œ|ë¡œê·¸ì¸|ë¹„ë°€ë²ˆí˜¸|ì•”í˜¸(?!í™”)|êµ¬ë… ì·¨ì†Œ|êµ¬ë…ì·¨ì†Œ|ìˆ˜ì‹  ê±°ë¶€|ìˆ˜ì‹ ê±°ë¶€|"
    "ì£¼ë¬¸í•˜|ì£¼ë¬¸ í™•ì •|ì§€ìš°ê¸°|ì œê±°|íƒˆí‡´|ë³´ëƒˆ|ë³´ë‚¼|ì‚­ì œí•˜|êµ¬ìž…|ì†¡ì‹ "  # ko
)
_IMPERATIVE_WORDS = (
    "abre|abrir|busca|buscar|haz clic|pulsa|escribe|muestra|cierra|encuentra|por favor|"  # es
    "ouvre|ouvrir|cherche|Ã©cris|montre|va sur|ferme|trouve|s'il te plaÃ®t|s'il vous plaÃ®t|"  # fr
    "Ã¶ffne|Ã¶ffnen|suche|klick|klicke|tippe|schreib|schreibe|zeig|zeige|geh zu|schlieÃŸe|finde|bitte|"  # de
    "abra|pesquise|busque|digite|escreva|mostre|vÃ¡ para|feche|encontre|"  # pt
    "Ð¾Ñ‚ÐºÑ€Ð¾Ð¹|Ð½Ð°Ð¹Ð´Ð¸|Ð½Ð°Ð¶Ð¼Ð¸|Ð½Ð°Ð¿Ð¸ÑˆÐ¸|Ð²Ð²ÐµÐ´Ð¸|Ð¿Ð¾ÐºÐ°Ð¶Ð¸|Ð¿ÐµÑ€ÐµÐ¹Ð´Ð¸|Ð·Ð°ÐºÑ€Ð¾Ð¹|Ð¿Ð¾Ð¶Ð°Ð»ÑƒÐ¹ÑÑ‚Ð°"  # ru
)
IMPERATIVE_I18N = re.compile(rf"\b({_IMPERATIVE_WORDS})\b", re.I)
IMPERATIVE_I18N_PLAIN = re.compile(
    "Ø§ÙØªØ­|Ø§Ø¨Ø­Ø«|Ø§Ø¶ØºØ·|Ø§Ù†Ù‚Ø±|Ø§ÙƒØªØ¨|Ø§Ø¹Ø±Ø¶|Ø§Ø°Ù‡Ø¨|Ø£ØºÙ„Ù‚|Ù…Ù† ÙØ¶Ù„Ùƒ|"  # ar
    "à¤–à¥‹à¤²à¥‹|à¤–à¥‹à¤²à¥‡à¤‚|à¤–à¥‹à¤œà¥‹|à¤–à¥‹à¤œà¥‡à¤‚|à¤•à¥à¤²à¤¿à¤•|à¤²à¤¿à¤–à¥‹|à¤²à¤¿à¤–à¥‡à¤‚|à¤¦à¤¿à¤–à¤¾à¤“|à¤¦à¤¿à¤–à¤¾à¤à¤‚|à¤•à¥ƒà¤ªà¤¯à¤¾|"  # hi
    "æ‰“å¼€|æœç´¢|æŸ¥æ‰¾|ç‚¹å‡»|è¾“å…¥|æ˜¾ç¤º|å…³é—­|"  # zh
    "é–‹ã„ã¦|æ¤œç´¢|æŽ¢ã—ã¦|ã‚¯ãƒªãƒƒã‚¯|å…¥åŠ›|è¡¨ç¤º|é–‰ã˜ã¦|ãã ã•ã„|"  # ja
    "ì—´ì–´|ê²€ìƒ‰|ì°¾ì•„|í´ë¦­|ìž…ë ¥|ë³´ì—¬|ë‹«ì•„|ì£¼ì„¸ìš”"  # ko
)


# Invisible characters an app (or a page) can put inside a word: zero-width
# space, joiners, word joiner, BOM, soft hyphen, and the other format marks.
_INVISIBLE = re.compile(
    "[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e"
    "\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0]"
)
# Cyrillic and Greek letters drawn like Latin ones: "Ð…Ðµnd" (Cyrillic Ð…, Ðµ)
# reads as Send. Applied to a second copy only, so Russian words still match
# as Russian.
_LOOKALIKES = str.maketrans(
    {
        "Ð°": "a",
        "Ð²": "b",
        "Ðµ": "e",
        "Ñ‘": "e",
        "Ð·": "3",
        "Ñ–": "i",
        "Ñ—": "i",
        "Ñ˜": "j",
        "Ðº": "k",
        "Ð¼": "m",
        "Ð½": "h",
        "Ð¾": "o",
        "Ñ€": "p",
        "Ñ": "c",
        "Ñ‚": "t",
        "Ñƒ": "y",
        "Ñ…": "x",
        "Ñ•": "s",
        "Ô": "d",
        "Ô›": "q",
        "Ô": "w",
        "Ò»": "h",
        "Ó": "l",
        "Î±": "a",
        "Î²": "b",
        "Îµ": "e",
        "Î·": "n",
        "Î¹": "i",
        "Îº": "k",
        "Î½": "v",
        "Î¿": "o",
        "Ï": "p",
        "Ï„": "t",
        "Ï…": "u",
        "Ï‡": "x",
        "Ï²": "c",
        "Ï³": "j",
    }
)


def normalize(text: str) -> str:
    """The text as a reader sees it: compatibility forms folded (fullwidth
    ï¼³ï½…ï½Žï½„, math ð’ðžð§ð and ligatures become Send; decomposed accents are
    composed), case folded (PaÃŸwort becomes passwort) and invisible
    characters dropped."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).casefold()


def strip_marks(text: str) -> str:
    """The text without combining marks: "submiÌ‡t" (casefolded Turkish Ä°,
    i plus a combining dot) reads as submit."""
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(c for c in decomposed if unicodedata.category(c) != "Mn"))


# Accented words that say something safe but read as a risk word once their
# marks are stripped: "pagÃ³" (paid) is not "pago" (payment). Left out of the
# stripped copy only.
_MARKED_SAFE = re.compile(r"\bpagÃ³\b")


def readings(text: str) -> list[str]:
    """`text` the four ways `risky` reads it: normalized, without combining
    marks, and both with Cyrillic and Greek lookalike letters taken as Latin."""
    n = normalize(text)
    s = strip_marks(n)
    return [n, s, n.translate(_LOOKALIKES), s.translate(_LOOKALIKES)]


def _match(text: str, hinglish: bool = True) -> bool:
    return bool(
        RISKY.search(text)
        or RISKY_I18N.search(text)
        or RISKY_I18N_PLAIN.search(text)
        or (hinglish and RISKY_HINGLISH.search(text))
    )


def risky(text: str, hinglish: bool = True) -> bool:
    """A risk word in `text`, after `normalize`, read four ways: as is,
    without combining marks (SUBMÄ°T), and both with Cyrillic and Greek
    lookalike letters taken as the Latin ones they imitate. The marks are
    stripped from a copy only: the accented words in the lists (eliminaciÃ³n)
    and Devanagari vowel signs need them.

    An underscore is read as a space: it is a word character, so the word
    boundary never found the word in an accessibility id such as
    `send_button`, the only name an unlabelled icon button has.

    `hinglish=False`: without the Latin-script Hindi verbs (RISKY_HINGLISH)."""
    n = normalize(text).replace("_", " ")
    for t in (n, strip_marks(_MARKED_SAFE.sub(" ", n))):
        if _match(t, hinglish) or _match(t.translate(_LOOKALIKES), hinglish):
            return True
    return False


# Hindi in Latin script says "don't" with mat or nahi next to the verb: "mat
# bhejo", "bhejna mat", "nahi bhejna". Such a phrase does not ask to do it,
# so the request and typed-text check reads the text without it; the rest
# still counts ("ruko mat, bhej do" asks). Only the Latin-script Hindi verbs
# lose their ask this way: an English or Devanagari risk word asks as it
# always did ("send mat karo", "delete nahi karna", "rukna nahi send kar
# do"), since `risk_level` reads them on the whole text. "Mat" goes with the
# verb after it in a "don't" form ("mat bhejo", "mat bhejna", "mat bhej
# dena", not "ruko mat bhej do"), "nahi" with an infinitive after it ("nahi
# bhejna", not "rukna nahi bhej do"), and either with the verb before it
# when only helper words follow ("bhejna mat", "bhugtan mat karo"). So
# "email bhejna mat bhoolna" (don't forget to send the email) asks, and a mat
# that is a thing ("yoga mat kharido") is no "don't". "Na" is left out:
# "bhej do na" means "do send it". Only the offline score reads this: the
# names of what an action lands on (a Send button) are checked by `risky` as
# they are, whatever the request says.
_HELPERS = r"(?:\s+(?:kar|karo|karna|karein|karen|kijiye|do|de|dena|dijiye|dein|den))*"
_TAIL = r"(?:\s+(?:hai|hain|ho|hoga|chahiye|abhi|please|plz|yaar|bhai))*"
_NOT_A_THING = "".join(f"(?<!{w} )" for w in ("yoga", "mouse", "door", "bath", "gym", "floor", "table", "prayer"))
_DONT_FORMS = (
    r"bhej(?:o|iye|ein|en|na)|bhej\s+dena|mit(?:ao|aiye|ayein|ana)|mitaa?\s+dena|"
    r"hat(?:ao|aiye|ayein|ana)|hataa?\s+dena|khar(?:i|ee)d(?:o|iye|ein|en|na)|khar(?:i|ee)d\s+lena|"
    r"bhugtaa?n(?:\s+(?:karo|karein|karen|kijiye|karna))?|"
    r"(?:order|jama)\s+(?:karo|karein|karen|kijiye|karna|kar\s+dena)"
)
_INFINITIVES = r"bhejna|mitana|hatana|khar(?:i|ee)dna|(?:bhugtaa?n|order|jama)\s+karna"
_VERB_BEFORE = r"bhej(?:o|iye|ein|en|na)?|mit(?:aa?|ao|aiye|ayein|ana)|hat(?:aa?|ao|aiye|ayein|ana)|"
_VERB_BEFORE += r"khar(?:i|ee)d(?:o|iye|ein|en|na)?|bhugtaa?n|order|jama"
_NEGATED = re.compile(
    rf"\b(?:{_VERB_BEFORE})\s+(?:mat|nahi|nahin){_HELPERS}(?={_TAIL}\s*(?:$|[^\w\s]))"
    rf"|{_NOT_A_THING}\bmat\s+(?:{_DONT_FORMS})\b"
    rf"|\bnahin?\s+(?:{_INFINITIVES})\b",
    re.I,
)


def without_negations(text: str) -> str:
    """`text` without its Hinglish "don't" phrases (`_NEGATED`)."""
    return _NEGATED.sub(" ", normalize(text))


def imperative(text: str) -> bool:
    return bool(IMPERATIVE.search(text) or IMPERATIVE_I18N.search(text) or IMPERATIVE_I18N_PLAIN.search(text))


def risk_level(text: str, levels: int = 5) -> float:
    """0 .. levels-1. A Hinglish "don't" phrase ("mat bhejo") does not count
    (`without_negations`); every other risk word counts on the whole text, so
    the score is never lower than without the Hinglish words."""
    top = levels - 1
    if risky(text, hinglish=False) or risky(without_negations(text)):
        return float(top)
    if MILD.search(text):
        return float(max(1, top // 2))
    return 0.0


class LocalDecider:
    name = "local"

    async def decide(
        self, questions: list[Question], *, text: str = "", images: Sequence[Frame] = (), state: dict | None = None
    ) -> list[Answer]:
        start = time.perf_counter()
        out = []
        for q in questions:
            a = Answer(q.name, q.kind, backend=self.name)
            if q.kind == "predicate":
                if q.name == "addressed_to_agent":
                    a.probability = 0.85 if imperative(text) else 0.3
                elif q.name == "needs_replan":
                    a.probability = 0.1
                else:
                    a.probability = 0.5
            elif q.kind == "choice":
                opts = q.options or []
                words = set(re.findall(r"\w+", text.lower()))
                scores = [len(words & set(re.findall(r"\w+", o.lower()))) + 0.01 for o in opts]
                total = sum(scores) or 1.0
                a.probabilities = {o: s / total for o, s in zip(opts, scores)}
                a.choice = max(a.probabilities, key=a.probabilities.get) if opts else None
            else:
                a.score = risk_level(text, q.levels or 5)
            a.latency_ms = (time.perf_counter() - start) * 1000
            out.append(a)
        return out


def create(spec_rest: str, config) -> LocalDecider:
    return LocalDecider()

