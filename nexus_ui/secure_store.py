"""Android Keystore-backed encryption for small app secrets.

Secrets are encrypted with an AES-256 key generated inside AndroidKeyStore.
The key is non-exportable and scoped to this Android application.
On non-Android hosts this module fails closed instead of writing plaintext.
"""

from __future__ import annotations

import base64
from array import array


_ALIAS = "nexus-ai.settings.v1"
_PREFIX = "keystore:v1:"


class SecureStoreUnavailable(RuntimeError):
    """Raised when the platform secure store cannot be used."""


def _java_bytes(value: bytes):
    return array("b", (item if item < 128 else item - 256 for item in value))


def _python_bytes(value) -> bytes:
    return bytes(int(item) & 0xFF for item in value)


def _key():
    try:
        from jnius import autoclass, jarray
        KeyStore = autoclass("java.security.KeyStore")
        KeyGenerator = autoclass("javax.crypto.KeyGenerator")
        KeyProperties = autoclass("android.security.keystore.KeyProperties")
        Builder = autoclass("android.security.keystore.KeyGenParameterSpec$Builder")
        store = KeyStore.getInstance("AndroidKeyStore")
        store.load(None, None)
        if store.containsAlias(_ALIAS):
            return store.getKey(_ALIAS, None)

        purposes = KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
        builder = Builder(_ALIAS, purposes)
        builder.setBlockModes(jarray("java.lang.String")(["GCM"]))
        builder.setEncryptionPaddings(jarray("java.lang.String")(["NoPadding"]))
        builder.setKeySize(256)
        builder.setRandomizedEncryptionRequired(True)
        generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(builder.build())
        return generator.generateKey()
    except Exception as exc:
        raise SecureStoreUnavailable(
            "Android Keystore is unavailable; secret was not persisted."
        ) from exc


def encrypt_secret(value: str) -> str:
    """Encrypt UTF-8 text with an Android Keystore AES-GCM key."""
    if not value:
        return ""
    try:
        from jnius import autoclass
        Cipher = autoclass("javax.crypto.Cipher")
        cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, _key())
        encrypted = _python_bytes(cipher.doFinal(_java_bytes(value.encode("utf-8"))))
        iv = _python_bytes(cipher.getIV())
        packed = iv + encrypted
        return _PREFIX + base64.urlsafe_b64encode(packed).decode("ascii")
    except SecureStoreUnavailable:
        raise
    except Exception as exc:
        raise SecureStoreUnavailable(
            "Could not encrypt secret with Android Keystore."
        ) from exc


def decrypt_secret(value: str) -> str:
    """Decrypt an Android Keystore AES-GCM value; never falls back to plaintext."""
    if not value:
        return ""
    if not isinstance(value, str) or not value.startswith(_PREFIX):
        raise SecureStoreUnavailable("Unsupported encrypted secret format.")
    try:
        from jnius import autoclass
        Cipher = autoclass("javax.crypto.Cipher")
        GCMParameterSpec = autoclass("javax.crypto.spec.GCMParameterSpec")
        packed = base64.urlsafe_b64decode(value[len(_PREFIX):].encode("ascii"))
        if len(packed) <= 12:
            raise ValueError("Encrypted secret payload is incomplete.")
        iv, encrypted = packed[:12], packed[12:]
        cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, _key(), GCMParameterSpec(128, _java_bytes(iv)))
        clear = _python_bytes(cipher.doFinal(_java_bytes(encrypted)))
        return clear.decode("utf-8")
    except SecureStoreUnavailable:
        raise
    except Exception as exc:
        raise SecureStoreUnavailable(
            "Could not decrypt secret with Android Keystore."
        ) from exc
