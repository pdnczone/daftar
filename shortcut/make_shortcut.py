#!/usr/bin/env python3
"""Build the iPhone shortcut that sends a bank SMS to Daftar and shows the category list.

  python3 make_shortcut.py                      asks for the address when someone imports it
  python3 make_shortcut.py https://.../KEY      the address is built in (keep that file private)

Then sign it on a Mac signed in to iCloud:
  shortcuts sign --mode anyone --input daftar-sms.unsigned.shortcut --output daftar-sms.shortcut
"""
import plistlib, sys, uuid

URL = sys.argv[1] if len(sys.argv) > 1 else ''
ACTIONS = []


def act(name, **params):
    u = str(uuid.uuid4()).upper()
    ACTIONS.append({'WFWorkflowActionIdentifier': 'is.workflow.actions.' + name,
                    'WFWorkflowActionParameters': {'UUID': u, **params}})
    return u


def out(u, name):
    return {'Type': 'ActionOutput', 'OutputUUID': u, 'OutputName': name}


def att(value):
    return {'Value': value, 'WFSerializationType': 'WFTextTokenAttachment'}


def text(*parts):
    s, at = '', {}
    for p in parts:
        if isinstance(p, str):
            s += p
        else:
            at['{%d, 1}' % len(s)] = p
            s += '￼'
    return {'Value': {'string': s, 'attachmentsByRange': at}, 'WFSerializationType': 'WFTextTokenString'}


def post(url, **fields):
    items = [{'WFItemType': 0, 'WFKey': text(k), 'WFValue': v} for k, v in fields.items()]
    return act('downloadurl', WFURL=url, WFHTTPMethod='POST', WFHTTPBodyType='JSON', ShowHeaders=False,
               WFJSONValues={'Value': {'WFDictionaryFieldValueItems': items}, 'WFSerializationType': 'WFDictionaryFieldValue'})


def get(u, key):
    return act('getvalueforkey', WFDictionaryKey=key, WFInput=att(out(u, 'Contents of URL')))


url = act('gettext', WFTextActionText=URL)
r = post(text(out(url, 'Text')), text=text({'Type': 'ExtensionInput'}))
title, options, sid = get(r, 'title'), get(r, 'options'), get(r, 'id')
choice = act('choosefromlist', WFInput=att(out(options, 'Dictionary Value')),
             WFChooseFromListActionPrompt=text(out(title, 'Dictionary Value')))
r2 = post(text(out(url, 'Text'), '/set'), id=text(out(sid, 'Dictionary Value')), choice=text(out(choice, 'Chosen Item')))
act('notification', WFNotificationActionBody=text(out(get(r2, 'message'), 'Dictionary Value')), WFNotificationActionTitle='دفتر')

plistlib.dump({
    'WFWorkflowActions': ACTIONS, 'WFWorkflowClientVersion': '2607.0.5', 'WFWorkflowMinimumClientVersion': 900,
    'WFWorkflowMinimumClientVersionString': '900',
    'WFWorkflowIcon': {'WFWorkflowIconStartColor': 4274264319, 'WFWorkflowIconGlyphNumber': 59511},
    'WFWorkflowTypes': [], 'WFWorkflowHasShortcutInputVariables': True,
    'WFWorkflowInputContentItemClasses': ['WFStringContentItem', 'WFRichTextContentItem'],
    'WFWorkflowOutputContentItemClasses': [],
    # Run by hand, it takes the SMS you copied.
    'WFWorkflowNoInputBehavior': {'Name': 'WFWorkflowNoInputBehaviorGetClipboard', 'Parameters': {}},
    'WFWorkflowImportQuestions': [] if URL else [
        {'ActionIndex': 0, 'Category': 'Parameter', 'ParameterKey': 'WFTextActionText',
         'Text': 'آدرس صفحهٔ ثبت خرج دفتر رو بچسبون', 'DefaultValue': ''}],
}, open('daftar-sms.unsigned.shortcut', 'wb'), fmt=plistlib.FMT_BINARY)
print('daftar-sms.unsigned.shortcut')
