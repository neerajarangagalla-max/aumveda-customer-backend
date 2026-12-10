import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app.api.vendor import owner_password_recovery as recovery
from app.core.config import Settings


def _web_reset_url(scheme="https"):
    return f"{scheme}://{uuid4().hex}/reset-password"


def _mobile_reset_url():
    return f"vendor-{uuid4().hex}://reset-password"


class VendorOwnerRecoveryRedirectTests(unittest.TestCase):
    def test_selects_configured_mobile_redirect(self):
        url = _mobile_reset_url()

        with patch.object(
            recovery.settings,
            "vendor_mobile_reset_url",
            url,
        ):
            self.assertEqual(
                recovery._recovery_base_url("mobile"),
                url,
            )

    def test_selects_https_web_redirect(self):
        url = _web_reset_url()

        with patch.object(recovery.settings, "vendor_web_reset_url", url):
            self.assertEqual(
                recovery._recovery_base_url("web"),
                url,
            )

    def test_rejects_non_https_web_redirect(self):
        with patch.object(
            recovery.settings,
            "vendor_web_reset_url",
            _web_reset_url("http"),
        ):
            with self.assertRaises(RuntimeError):
                recovery._recovery_base_url("web")

    def test_settings_load_owner_recovery_values_from_environment(self):
        web_url = _web_reset_url()

        with patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": _web_reset_url(),
                "AUMVEDA_ENABLE_OWNER_PASSWORD_RECOVERY": "true",
                "AUMVEDA_VENDOR_WEB_RESET_URL": web_url,
            },
        ):
            settings = Settings(_env_file=None)

        self.assertTrue(settings.enable_owner_password_recovery)
        self.assertEqual(
            settings.vendor_web_reset_url,
            web_url,
        )

    def test_email_request_uses_requested_platform_redirect(self):
        url = _web_reset_url()
        email = f"{uuid4().hex}@example.com"
        request = SimpleNamespace(
            client=SimpleNamespace(host=uuid4().hex)
        )

        with (
            patch.object(recovery.settings, "vendor_web_reset_url", url),
            patch.object(recovery, "_allow_request", return_value=True),
            patch.object(recovery, "_eligible_owner_id", return_value="owner-id"),
            patch.object(
                recovery.supabase_admin.auth,
                "reset_password_for_email",
            ) as send_reset_email,
        ):
            response = recovery.request_owner_password_link(
                recovery.RequestLinkPayload(
                    email=email,
                    platform="web",
                ),
                request,
            )

        self.assertEqual(response["status"], "success")
        send_reset_email.assert_called_once_with(
            email,
            {"redirect_to": url},
        )


if __name__ == "__main__":
    unittest.main()
