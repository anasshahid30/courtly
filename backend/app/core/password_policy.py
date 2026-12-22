"""Offline common-password policy; candidate passwords are never sent to an external service."""

COMMON_PASSWORDS = frozenset(
    """
    password password1 password12 password123 password1234 password! password1! password123! passw0rd
    p@ssword p@ssw0rd p@ssword1 p@ssw0rd1 p@ssw0rd123 pa55word 12345678 123456789 1234567890 12345678910
    0123456789 987654321 9876543210 87654321 11111111 00000000 22222222 88888888 99999999 12121212 11223344
    12341234 123123123 123321123 147258369 qwertyui qwertyuiop qwerty12 qwerty123 qwerty1234 qwerty12345
    1q2w3e4r 1q2w3e4r5t 1qaz2wsx 1qaz2wsx3edc zaq12wsx qazwsxedc asdfghjkl asdfasdf zxcvbnm1 abcd1234
    abc12345 abcdefgh abcdefg1 a1b2c3d4 aa123456 a12345678 iloveyou iloveyou1 sunshine sunshine1 princess
    princess1 football football1 baseball baseball1 superman superman1 batman123 pokemon123 starwars
    michael1 jennifer computer whatever trustno1 dragon123 monkey123 letmein1 letmein123 welcome1 welcome12
    welcome123 welcome123! admin123 admin1234 admin12345 administrator adminadmin root1234 changeme
    changeme1 changeme123 default1 secret123 test1234 test12345 testtest guest123 user1234 login123
    pakistan pakistan1 pakistan12 pakistan123 pakistan786 lahore123 karachi123 islamabad allah786
    bismillah bismillah786 786786786 cricket123 student1 student123 lawyer123 lawstudent courtly1
    courtly12 courtly123 courtly1234
    """.split()  # noqa: SIM905 - a wrapped word list stays reviewable
)


def password_problem(password: str, email: str | None = None) -> str | None:
    """Return a user-facing reason when a new password is trivially guessable, else None."""
    lowered = password.strip().casefold()
    if lowered in COMMON_PASSWORDS or len(set(lowered)) <= 2:
        return "This password is too common. Choose a longer, less predictable password."
    if email:
        address = email.casefold()
        if lowered in {address, address.split("@", 1)[0]}:
            return "The password must not be the same as your email address."
    return None
