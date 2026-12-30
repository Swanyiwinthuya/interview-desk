"""Use the login Keychain directly. No secret arguments or shell commands."""

import ctypes as c
import json

SERVICE = b"local.interview-assistant.private"
ACCOUNT = b"automation"
P = c.c_void_p
U = c.c_uint32
S = c.c_char_p


def keychain(action, value=None):
    sec = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

    def call(name, types, *args):
        fn = getattr(sec, name)
        fn.argtypes = types
        fn.restype = c.c_int32
        return fn(*args)

    def check(code):
        if code:
            raise RuntimeError(
                f"Keychain error {code}. Unlock the login Keychain or run setup again."
            )

    prefix = (None, len(SERVICE), SERVICE, len(ACCOUNT), ACCOUNT)
    types = [P, U, S, U, S]
    item, data, length = P(), P(), U()
    try:
        code = call(
            "SecKeychainFindGenericPassword",
            types + [P, P, P],
            *prefix,
            c.byref(length),
            c.byref(data),
            c.byref(item),
        )
        if code != -25300:
            check(code)
        if action == "save":
            raw = json.dumps(value).encode()
            if item:
                check(
                    call(
                        "SecKeychainItemModifyAttributesAndData",
                        [P, P, U, S],
                        item,
                        None,
                        len(raw),
                        raw,
                    )
                )
            else:
                check(
                    call(
                        "SecKeychainAddGenericPassword",
                        types + [U, S, P],
                        *prefix,
                        len(raw),
                        raw,
                        None,
                    )
                )
        elif action == "remove":
            if item:
                check(call("SecKeychainItemDelete", [P], item))
        elif action == "load":
            check(code)
            return json.loads(c.string_at(data, length.value))
        else:
            raise ValueError("Unknown Keychain operation")
    finally:
        if data:
            call("SecKeychainItemFreeContent", [P, P], None, data)
        if item:
            cf.CFRelease.argtypes = [P]
            cf.CFRelease.restype = None
            cf.CFRelease(item)
