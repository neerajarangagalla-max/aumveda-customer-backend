import unittest

from app.core.password_policy import validate_password


class PasswordPolicyTests(unittest.TestCase):
    def test_accepts_password_meeting_all_requirements(self):
        password = "Abcdef1!"

        self.assertEqual(validate_password(password), password)

    def test_rejects_password_missing_a_requirement(self):
        passwords = (
            "Abc1!",
            "abcdefg1!",
            "Abcdefgh!",
            "Abcdefg1",
            "Abcdef1 ",
        )

        for password in passwords:
            with self.subTest(password=password):
                with self.assertRaises(ValueError):
                    validate_password(password)


if __name__ == "__main__":
    unittest.main()
