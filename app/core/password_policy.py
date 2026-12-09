import re


PASSWORD_POLICY_ERROR = (
    "Password must be at least 8 characters and include "
    "an uppercase letter, a number, and a special character."
)


def validate_password(password: str) -> str:
    if (
        len(password) < 8
        or not any("A" <= character <= "Z" for character in password)
        or not any("0" <= character <= "9" for character in password)
        or not re.search(r"[^A-Za-z0-9\s]", password)
    ):
        raise ValueError(PASSWORD_POLICY_ERROR)

    return password
