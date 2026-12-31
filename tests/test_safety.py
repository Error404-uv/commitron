from commitron.safety import find_secret_warnings


def _token(prefix: str, body: str = "abcdefghijklmnopqrstuvwxyz0123456789") -> str:
    """Assemble a token-shaped value at run time instead of writing one in the source.

    A key-shaped literal in a repository is a liability even when it is fake: GitHub
    push protection and every secret scanner in a CI pipeline will flag it, and a
    reviewer looking at the diff cannot tell a fixture from a leaked credential. The
    detector needs the shape, not a particular string, so the shape is built here.
    """
    return prefix + body


def test_detects_private_key_marker():
    marker = "-----BEGIN " + "PRIVATE KEY-----"
    assert "private key" in find_secret_warnings(marker)


def test_clean_diff_has_no_warning():
    assert find_secret_warnings("diff --git a/readme b/readme\n+hello world") == []


def test_detects_common_provider_tokens():
    sample = "\n".join([
        "GITHUB_TOKEN=" + _token("ghp_"),
        "SLACK=" + _token("xoxb-", "0123456789-abcdefghijklmnop"),
        "STRIPE=" + _token("sk_" + "live_"),
    ])
    warnings = find_secret_warnings(sample)
    assert "GitHub token" in warnings
    assert "Slack token" in warnings
    assert "Stripe secret key" in warnings


def test_detects_password_assignment():
    assert "generic credential assignment" in find_secret_warnings("password=correct-horse-battery")