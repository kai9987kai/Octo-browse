"""Shared, read-only safety checks for opt-in top-frame article tools."""

from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

from octobrowse.cortex.sources import check_plain, safe_address
from octobrowse.readability import MAX_READABLE_TITLE_CHARS

_RESTRICTED = re.compile(
    r"\b(?:sign[ _-]?in|log[ _-]?in|checkout|check out|enter passcode|one.time (?:code|password)|"
    r"verify (?:your )?(?:identity|account)|billing details|payment|credit card|bank transfer|"
    r"auth|oauth2?|authentication|reset password|two.factor|passkey|my account)\b", re.I
)


def public_title(address: str, title: str) -> str:
    """Refuse common sensitive routes before accessing even the isolated top-frame reader."""
    safe_address(address)
    title = title or "Untitled article"
    check_plain(title, MAX_READABLE_TITLE_CHARS)
    route = unquote(unquote(urlsplit(address).query)).replace("+", " ")
    if _RESTRICTED.search(title) or _RESTRICTED.search(route):
        raise ValueError("Choose a public web article outside account or payment pages.")
    return title


FRAME_GUARD = r"""    const denied = 'input[type="password" i],[autocomplete*="cc-" i],[autocomplete*="password" i],'
       + '[autocomplete*="one-time-code" i],[autocomplete~="username" i],input[name*="password" i],'
       + 'input[name*="cardnumber" i],input[name*="card-number" i],input[name*="card_number" i],'
       + 'form[action*="checkout" i],form[action*="login" i],form[action*="signin" i],'
       + 'form[action*="payment" i],form[action*="authorize" i],form[action*="purchase" i],'
       + 'input[name*="passcode" i],input[name*="securitycode" i],input[name*="cvv" i],'
       + 'input[name*="cvc" i],input[name*="otp" i],input[autocomplete~="webauthn" i],'
       + 'iframe[src*="stripe" i],iframe[src*="payment" i],iframe[src*="login" i],'
       + 'iframe[src*="checkout" i],iframe[src*="signin" i],iframe[src*="captcha" i],'
       + 'iframe[title*="payment" i],iframe[title*="card number" i],iframe[title*="sign in" i],'
       + '[data-stripe],[data-payment],[data-authentication],[data-credential],'
       + 'form[id*="login" i],form[id*="checkout" i],form[action*="oauth" i],'
       + '[aria-label*="password" i],[aria-label*="security code" i],[aria-label*="card number" i],'
       + '[aria-label*="one-time code" i],input[placeholder*="password" i],input[placeholder*="card number" i],'
       + 'input[id*="password" i],input[id*="cardnumber" i],input[id*="passcode" i],input[name*="passkey" i]';
    const doc = document;
    if (!doc.body || doc.body.isContentEditable || doc.designMode === 'on' || doc.querySelector(denied)) return null;
"""

CONTROL_GUARD = r"""    // A role may have whitespace and fallback tokens. Exclude the whole
    // control subtree, including light-DOM text outside a native form.
    const controls = ['form','button','switch','listbox','option','checkbox','radio','radiogroup',
        'textbox','searchbox','combobox','spinbutton','slider','scrollbar','tab','tablist','treeitem',
        'menu','menuitem','menuitemradio','menuitemcheckbox','dialog','alertdialog']
        .map(role => '[role~="' + role + '" i]').join(',');
    const excluded = 'script,style,noscript,template,svg,canvas,object,embed,iframe,form,fieldset,button,'
      + 'input,textarea,select,option,label,output,datalist,[hidden],[inert],[aria-hidden~="true" i],'
      + 'summary,details:not([open]),[contenteditable],dialog,[aria-modal~="true" i],[aria-autocomplete],'
      + '[aria-pressed],[aria-checked],[aria-valuenow],[aria-valuetext],'
      + 'nav,footer,aside,[data-private],[data-sensitive],' + controls;
"""

WATCH_ATTRIBUTES = """['class','style','hidden','aria-hidden','type','autocomplete','contenteditable',
            'role','open','aria-modal','aria-autocomplete','aria-pressed','aria-checked','aria-valuenow','aria-valuetext',
            'data-private','data-sensitive','inert','src','name','action',
            'aria-label','title','id','placeholder','data-stripe','data-payment','data-authentication','data-credential']"""
