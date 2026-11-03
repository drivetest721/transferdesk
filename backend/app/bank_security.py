import os
from cryptography.fernet import Fernet,InvalidToken
from fastapi import HTTPException


def cipher():
    key=os.environ.get('QBO_BANK_DATA_KEY','')
    if not key:raise HTTPException(503,'Bank-number encryption is not configured. Set QBO_BANK_DATA_KEY in the backend environment.')
    try:return Fernet(key.encode())
    except ValueError:raise HTTPException(503,'The bank-number encryption key is invalid')


def encrypt_number(value):return cipher().encrypt(value.encode()).decode()


def decrypt_number(value):
    try:return cipher().decrypt(value.encode()).decode()
    except InvalidToken:raise HTTPException(503,'The stored bank number cannot be read with the configured encryption key')
