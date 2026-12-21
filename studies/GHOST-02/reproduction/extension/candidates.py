"""Local alternatives only. Never monkey-patch the installed standard library."""
import email
from functools import cache
from importlib.metadata import _adapters
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parent
ORIG=ROOT.parent/'clean'/'ghost-transfer'
sys.path.insert(0,str(ORIG))
from ghost import METHODS, check


def memo(rows,keys):
    """Negative results count, and a duplicate row must never replace the first."""
    found={}
    out=[]
    for key in keys:
        if key not in found:
            for row in rows:
                if row[0]==key:
                    found[key]=row
                    break
            else:
                found[key]=None
        out.append(found[key])
    return out


LOOKUP={**METHODS,'memo':memo}


def parse(raw):
    return _adapters.Message(email.message_from_string(raw.decode('utf-8')))


def wire(obj):
    # Order matters: do not sort the result as that could hide a regression.
    return json.dumps(obj, ensure_ascii=False, separators=(',',':')).encode('utf8')


def stock(msg):
    return msg.json


def _mapping(msg, use_cache):
    # Match 3.13 Message.json, but cache work on the *raw* spelling before
    # constructing FoldedCase. Keep the sequence of normalized assignments:
    # blindly dropping all repeated names would break X-Y, X_Y, X-Y.
    def field(raw_name):
        key=_adapters.FoldedCase(raw_name)
        if key in msg.multiple_use_keys:
            value=msg.get_all(key)
        else:
            value=msg[key]
        if key=='Keywords':
            value=re.split(r'\s+',value)
        return (key.lower().replace('-','_'),value)
    transform=cache(field) if use_cache else field
    return dict(map(transform,msg))


def uncached(msg):
    return _mapping(msg,False)


def cached(msg):
    return _mapping(msg,True)


CONVERT={'stdlib':stock,'uncached':uncached,'cached':cached}


def convert(raw,func):
    return wire(func(parse(raw)))


def count_get_all(raw,func):
    msg=parse(raw)
    original=msg.get_all
    calls=0
    def counted(*args,**kwargs):
        nonlocal calls
        calls+=1
        return original(*args,**kwargs)
    msg.get_all=counted
    try:
        func(msg)
    finally:
        del msg.get_all
    return calls
