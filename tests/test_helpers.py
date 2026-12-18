"""Tests for tools/webapi/_helpers.py module-level helpers.

The shared porcelain X/Y status constants were removed with the file-restore and
file-discard-hunk endpoints that moved into AstrBot core.
"""


def test_reason_code_has_new_patch_constants() -> None:
    """PR-of-file-discard-hunk: 9 new patch-related reason codes."""
    from tools.webapi._helpers import ReasonCode

    expected = {
        "patch_empty": "patch_empty",
        "patch_too_large": "patch_too_large",
        "patch_malformed": "patch_malformed",
        "patch_unsafe_path": "patch_unsafe_path",
        "multi_file_patch": "multi_file_patch",
        "patch_file_mismatch": "patch_file_mismatch",
        "patch_binary": "patch_binary",
        "patch_check_failed": "patch_check_failed",
        "patch_apply_failed": "patch_apply_failed",
    }
    for attr_name, string_value in expected.items():
        assert hasattr(ReasonCode, attr_name.upper()), f"missing {attr_name}"
        assert getattr(ReasonCode, attr_name.upper()) == string_value
